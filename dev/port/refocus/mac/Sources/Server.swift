// The small HTTP/1.1 server of LINK.md. Runs on Hub.q.
import Foundation
import Network

private let addressLock = NSLock()
private var addressCache: (at: Date, list: [(name: String, ip: String)]) = (.distantPast, [])
/// This Mac's addresses, looked up at most every two seconds.
func ownAddresses() -> [(name: String, ip: String)] {
    addressLock.lock(); defer { addressLock.unlock() }
    if Date().timeIntervalSince(addressCache.at) > 2 { addressCache = (Date(), lookUpAddresses()) }
    return addressCache.list
}
private func lookUpAddresses() -> [(name: String, ip: String)] {
    var out: [(String, String)] = []
    var p: UnsafeMutablePointer<ifaddrs>?
    guard getifaddrs(&p) == 0 else { return [] }
    defer { freeifaddrs(p) }
    var c = p
    while let i = c {
        c = i.pointee.ifa_next
        guard let a = i.pointee.ifa_addr, a.pointee.sa_family == UInt8(AF_INET) || a.pointee.sa_family == UInt8(AF_INET6) else { continue }
        var host = [CChar](repeating: 0, count: Int(NI_MAXHOST))
        if getnameinfo(a, socklen_t(a.pointee.sa_len), &host, socklen_t(host.count), nil, 0, NI_NUMERICHOST) == 0 {
            out.append((String(cString: i.pointee.ifa_name), bare(String(cString: host))))
        }
    }
    return out
}
func bare(_ ip: String) -> String {
    var s = String(ip.split(separator: "%").first ?? "")
    if s.hasPrefix("::ffff:") { s = String(s.dropFirst(7)) }
    return s.lowercased()
}
func localName() -> String {
    var b = [CChar](repeating: 0, count: 256); gethostname(&b, 255)
    var n = String(cString: b).lowercased()
    if !n.hasSuffix(".local") { n = (n.split(separator: ".").first.map(String.init) ?? n) + ".local" }
    return n
}
/// The address to give to phones: Wi-Fi/Ethernet IPv4.
func lanIP() -> String? {
    let a = ownAddresses().filter { $0.ip.contains(".") && !$0.ip.hasPrefix("127.") && !$0.ip.hasPrefix("169.254") }
    return (a.first { $0.name == "en0" } ?? a.first { $0.name.hasPrefix("en") } ?? a.first)?.ip
}

struct Request { var method = "", path = "", query: [String: String] = [:], headers: [String: String] = [:], body = Data() }

func formDecode(_ s: String) -> [String: String] {
    var d: [String: String] = [:]
    for part in s.split(separator: "&") {
        let kv = part.split(separator: "=", maxSplits: 1, omittingEmptySubsequences: false).map {
            String($0).replacingOccurrences(of: "+", with: " ").removingPercentEncoding ?? "" }
        d[kv[0]] = kv.count > 1 ? kv[1] : ""
    }
    return d
}

final class Client {
    let conn: NWConnection
    var buf = Data()
    var busy = false, closed = false
    let local: Bool
    var lastUsed = Date()
    init(_ c: NWConnection) {
        conn = c
        var host = ""
        if case let .hostPort(h, _) = c.endpoint { host = bare("\(h)") }
        local = host.hasPrefix("127.") || host == "::1" || ownAddresses().contains { $0.ip == host }
    }
}

final class Server {
    let hub: Hub
    private var listener: NWListener?
    private(set) var port: UInt16 = 0
    private(set) var lan = false
    private var clients: [ObjectIdentifier: Client] = [:]
    let pin = String(format: "%04d", Int.random(in: 0...9999))
    private var keys = Set<String>()
    private var wrong = 0, lockedUntil = Date.distantPast
    var lockSeconds = 30.0, pinForAll = false      // test switches
    var sets: Sets? = nil                          // photo sets, SETS.md
    var page: Data? = nil                          // iPad: the page is part of the program
    var onPort: ((UInt16) -> Void)?

    init(_ hub: Hub) { self.hub = hub }

    /// want 0 = any free port
    func start(want: UInt16, lan: Bool) { hub.q.async { self.lan = lan; self.listen(want, 0) } }

    /// The iPad cuts all connections while the app is in the background: open the door again on the same number.
    func restart() {
        hub.q.async {
            let again = { self.listen(self.port, 0) }
            self.clients.values.forEach { self.drop($0) }
            guard let l = self.listener else { again(); return }
            self.listener = nil
            l.stateUpdateHandler = { s in if case .cancelled = s { again() } }
            l.cancel()
        }
    }

    func setLAN(_ on: Bool, done: (() -> Void)? = nil) {
        hub.q.async {
            if on == self.lan { done?(); return }
            self.lan = on
            if !on {
                self.keys = []
                self.clients.values.filter { !$0.local }.forEach { self.drop($0) }
            }
            let again = { self.listen(self.port, 0); done?() }
            guard let l = self.listener else { again(); return }
            self.listener = nil
            l.stateUpdateHandler = { s in if case .cancelled = s { again() } }
            l.cancel()
        }
    }

    private func occupied(_ p: UInt16) -> Bool {
        let s = socket(AF_INET, SOCK_STREAM, 0); defer { close(s) }
        var a = sockaddr_in(); a.sin_family = sa_family_t(AF_INET); a.sin_port = p.bigEndian
        a.sin_addr.s_addr = inet_addr("127.0.0.1")
        return withUnsafePointer(to: &a) { $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {
            connect(s, $0, socklen_t(MemoryLayout<sockaddr_in>.size)) == 0 } }
    }

    private func listen(_ want: UInt16, _ tries: Int) {
        if want == 8765 || (want != 0 && occupied(want)) { if tries < 50 { listen(want + 1, tries + 1) }; return }
        let params = NWParameters.tcp
        params.allowLocalEndpointReuse = true
        if !lan { params.requiredLocalEndpoint = .hostPort(host: "127.0.0.1", port: NWEndpoint.Port(rawValue: want)!) }
        let l: NWListener
        do { l = try (!lan || want == 0) ? NWListener(using: params) : NWListener(using: params, on: NWEndpoint.Port(rawValue: want)!) }
        catch { log("listen \(want): \(error)"); if tries < 50 && want != 0 { listen(want + 1, tries + 1) }; return }
        listener = l
        l.newConnectionHandler = { [unowned self] c in self.accept(c) }
        l.stateUpdateHandler = { [unowned self] s in
            switch s {
            case .ready:
                self.port = l.port?.rawValue ?? want
                self.onPort?(self.port)
            case .failed(let e), .waiting(let e):
                log("listen \(want): \(e)")
                l.stateUpdateHandler = nil; l.cancel()
                if tries < 50 && want != 0 { self.listen(want + 1, tries + 1) }
            default: break
            }
        }
        l.start(queue: hub.q)
    }

    private func accept(_ c: NWConnection) {
        let cl = Client(c)
        if (!lan && !cl.local) { c.cancel(); return }
        if clients.count >= 64, let old = clients.values.filter({ !$0.busy }).min(by: { $0.lastUsed < $1.lastUsed }) { drop(old) }
        if clients.count >= 96 { c.cancel(); return }
        clients[ObjectIdentifier(cl)] = cl
        c.stateUpdateHandler = { [unowned self, weak cl] s in
            guard let cl = cl else { return }
            switch s { case .failed, .cancelled: self.drop(cl); default: break }
        }
        c.start(queue: hub.q)
        receive(cl)
    }

    private func drop(_ c: Client) {
        if c.closed { return }
        c.closed = true; c.conn.cancel(); clients[ObjectIdentifier(c)] = nil
    }

    private func receive(_ c: Client) {
        c.conn.receive(minimumIncompleteLength: 1, maximumLength: 65536) { [unowned self] data, _, end, err in
            if c.closed { return }
            if let d = data { c.buf.append(d) }
            if c.buf.count > 200_000 { self.drop(c); return }
            self.process(c)
            if end || err != nil { self.drop(c); return }
            self.receive(c)
        }
    }

    private func process(_ c: Client) {
        if c.busy || c.closed { return }
        guard let r = c.buf.range(of: Data("\r\n\r\n".utf8)) else {
            if c.buf.count > 16384 { drop(c) }
            return
        }
        let head = String(decoding: c.buf[c.buf.startIndex..<r.lowerBound], as: UTF8.self)
        var lines = head.components(separatedBy: "\r\n")
        let first = lines.removeFirst().split(separator: " ")
        guard first.count == 3 else { drop(c); return }
        var q = Request()
        q.method = String(first[0])
        let target = first[1].split(separator: "?", maxSplits: 1)
        q.path = target.first.map(String.init) ?? ""
        if target.count > 1 { q.query = formDecode(String(target[1])) }
        for l in lines {
            let kv = l.split(separator: ":", maxSplits: 1)
            if kv.count == 2 {
                let k = kv[0].lowercased(), v = kv[1].trimmingCharacters(in: .whitespaces)
                // two Host or Origin lines: never trust either
                if q.headers[k] != nil && (k == "host" || k == "origin" || k == "content-length") { drop(c); return }
                q.headers[k] = v
            }
        }
        if q.headers["transfer-encoding"] != nil { drop(c); return }
        let n = Int(q.headers["content-length"] ?? "0") ?? -1
        if n < 0 || n > 65536 { drop(c); return }
        if c.buf.endIndex - r.upperBound < n { return }
        q.body = Data(c.buf[r.upperBound..<(r.upperBound + n)])
        c.buf = Data(c.buf[(r.upperBound + n)...])
        c.busy = true; c.lastUsed = Date()
        route(c, q)
    }

    private func send(_ c: Client, _ status: String, _ type: String = "application/json", _ body: Data = Data(), _ extra: [String] = []) {
        if c.closed { return }
        var h = "HTTP/1.1 \(status)\r\nContent-Length: \(body.count)\r\nCache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\nX-Frame-Options: DENY\r\n"
        if !body.isEmpty { h += "Content-Type: \(type)\r\n" }
        extra.forEach { h += $0 + "\r\n" }
        var d = Data((h + "\r\n").utf8); d.append(body)
        c.conn.send(content: d, completion: .contentProcessed { [unowned self] e in
            if e != nil { self.drop(c); return }
            c.busy = false; c.lastUsed = Date()
            self.process(c)
        })
    }
    private func json(_ c: Client, _ status: String, _ o: [String: Any], _ extra: [String] = []) {
        send(c, status, "application/json", (try? JSONSerialization.data(withJSONObject: o, options: [.sortedKeys])) ?? Data(), extra)
    }

    private func ownHost(_ authority: String) -> Bool {
        var host = authority.lowercased(), p = "80"
        if host.hasPrefix("[") {
            guard let end = host.firstIndex(of: "]") else { return false }
            let rest = host[host.index(after: end)...]
            if rest.hasPrefix(":") { p = String(rest.dropFirst()) } else if !rest.isEmpty { return false }
            host = String(host[host.index(after: host.startIndex)..<end])
        } else if let i = host.lastIndex(of: ":") { p = String(host[host.index(after: i)...]); host = String(host[..<i]) }
        if p != String(port) { return false }
        return host == "localhost" || host == "127.0.0.1" || host == "::1" || host == localName() || ownAddresses().contains { $0.ip == host }
    }

    private func authorised(_ c: Client, _ q: Request) -> Bool {
        if c.local && !pinForAll { return true }
        if let k = q.headers["x-sync-key"], keys.contains(k) { return true }
        for part in (q.headers["cookie"] ?? "").split(separator: ";") {
            let kv = part.trimmingCharacters(in: .whitespaces).split(separator: "=", maxSplits: 1)
            if kv.count == 2 && kv[0] == "a7key\(port)" && keys.contains(String(kv[1])) { return true }
        }
        return false
    }

    private func route(_ c: Client, _ q: Request) {
        guard let host = q.headers["host"], ownHost(host) else { return json(c, "403 Forbidden", ["ok": 0, "why": "wrong host"]) }
        if let o = q.headers["origin"], !(o.hasPrefix("http://") && ownHost(String(o.dropFirst(7)))) {
            return json(c, "403 Forbidden", ["ok": 0, "why": "wrong origin"])
        }
        if q.headers["sec-fetch-site"] == "cross-site" && q.path.hasPrefix("/api/") { return json(c, "403 Forbidden", ["ok": 0, "why": "cross-site"]) }

        if q.path == "/" || q.path == "/monitor" {
            guard q.method == "GET" else { return send(c, "405 Method Not Allowed") }
            let u = Bundle.main.resourceURL?.appendingPathComponent("monitor.html")
            guard let d = page ?? u.flatMap({ try? Data(contentsOf: $0) }) else { return send(c, "404 Not Found") }
            return send(c, "200 OK", "text/html; charset=utf-8", d)
        }
        if q.path == "/api/login" && q.method == "POST" { return login(c, q) }
        guard q.path.hasPrefix("/api/") else { return send(c, "404 Not Found") }
        guard authorised(c, q) else { return json(c, "401 Unauthorized", ["pin": 1]) }
        let after = Int(q.query["after"] ?? "0") ?? 0
        switch (q.method, q.path) {
        case ("GET", "/api/cam/live"):
            hub.waitFrame(after: after) { [unowned self] f, why in
                if let f = f { self.send(c, "200 OK", "image/jpeg", f.0, ["X-Frame: \(f.1)", "X-Time: \(f.2)"] + (self.hub.knownFaces.map { ["X-Faces: " + $0] } ?? [])) }
                else { self.send(c, "204 No Content", "", Data(), ["X-Why: \(why.isEmpty ? "busy" : why)"]) }
            }
        case ("GET", "/api/cam/state"):
            hub.waitState(after: after) { [unowned self] d in self.send(c, "200 OK", "application/json", d) }
        case ("POST", "/api/cam/do"):
            let cmd = formDecode(String(decoding: q.body, as: UTF8.self))
            if let w = sets?.blocks(cmd) { return json(c, "200 OK", ["ok": 0, "why": w]) }
            hub.command(cmd) { [unowned self] why in
                self.json(c, "200 OK", why == nil ? ["ok": 1] : ["ok": 0, "why": why!])
            }
        default:
            guard q.path.hasPrefix("/api/lab/"), let sets = sets else { return send(c, "404 Not Found") }
            sets.serve(q, local: c.local) { [unowned self] status, type, body, extra in self.send(c, status, type, body, extra) }
        }
    }

    private func login(_ c: Client, _ q: Request) {
        let left = lockedUntil.timeIntervalSinceNow
        if left > 0 { return json(c, "403 Forbidden", ["wrong": 1, "wait": Int(left.rounded(.up))]) }
        if formDecode(String(decoding: q.body, as: UTF8.self))["pin"] == pin {
            wrong = 0
            var g = SystemRandomNumberGenerator()
            let key = (0..<16).map { _ in String(format: "%02x", UInt8.random(in: 0...255, using: &g)) }.joined()
            keys.insert(key)
            return json(c, "200 OK", ["key": key], ["Set-Cookie: a7key\(port)=\(key); Path=/; HttpOnly; SameSite=Strict; Max-Age=86400"])
        }
        wrong += 1
        var wait = 0.0
        if wrong >= 5 {                 // 30 s, then each further wrong try doubles it (at most an hour)
            wait = Swift.min(lockSeconds * pow(2, Double(wrong - 5)), 3600)
            lockedUntil = Date().addingTimeInterval(wait)
        }
        json(c, "403 Forbidden", ["wrong": 1, "wait": Int(wait.rounded(.up))])
    }
}
