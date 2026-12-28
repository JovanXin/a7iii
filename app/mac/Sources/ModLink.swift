// A camera with the Wi-Fi Sync mod serves the page itself: find it and open its address.
import Foundation

final class ModLink: CameraLink {
    static var onFound: ((URL) -> Void)?
    private let address: String?
    private var alive = true
    init(address: String?) { self.address = address }

    /// "host" or "host:udpport" (the camera answers UDP on 8766)
    static func ask(_ target: String?) -> URL? {
        var targets: [(String, UInt16)] = []
        if let t = target {
            let p = t.split(separator: ":").map(String.init)
            targets = [(p.first ?? t, p.count > 1 ? UInt16(p[1]) ?? 8766 : 8766)]
        } else {
            targets = [("192.168.122.1", 8766), ("255.255.255.255", 8766)]
            if let ip = lanIP() { targets.append((ip.split(separator: ".").dropLast().joined(separator: ".") + ".255", 8766)) }
        }
        let s = socket(AF_INET, SOCK_DGRAM, 0); defer { close(s) }
        var one: Int32 = 1; setsockopt(s, SOL_SOCKET, SO_BROADCAST, &one, 4)
        var tv = timeval(tv_sec: 1, tv_usec: 0); setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, &tv, socklen_t(MemoryLayout<timeval>.size))
        for (host, port) in targets {
            var hints = addrinfo(); hints.ai_family = AF_INET; hints.ai_socktype = SOCK_DGRAM
            var res: UnsafeMutablePointer<addrinfo>?
            guard getaddrinfo(host, String(port), &hints, &res) == 0, let r = res else { continue }
            _ = "A7SYNC?".withCString { sendto(s, $0, 7, 0, r.pointee.ai_addr, r.pointee.ai_addrlen) }
            freeaddrinfo(res)
        }
        var buf = [UInt8](repeating: 0, count: 200)
        var from = sockaddr_in(); var len = socklen_t(MemoryLayout<sockaddr_in>.size)
        let n = withUnsafeMutablePointer(to: &from) { $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { recvfrom(s, &buf, 200, 0, $0, &len) } }
        guard n > 0 else { return nil }
        let words = String(decoding: buf[0..<n], as: UTF8.self).split(separator: " ")
        guard words.count >= 2, words[0] == "A7SYNC", let p = UInt16(words[1]) else { return nil }
        var name = [CChar](repeating: 0, count: Int(INET_ADDRSTRLEN))
        inet_ntop(AF_INET, &from.sin_addr, &name, socklen_t(INET_ADDRSTRLEN))
        return URL(string: "http://\(String(cString: name)):\(p)/monitor")
    }

    func start(_ sink: Sink) {
        DispatchQueue.global().async {
            var s = CamState(); s.link = "mod"
            while self.alive {
                if let u = ModLink.ask(self.address) {
                    s.why = "Camera found: \(u.absoluteString)"; sink.state(s); ModLink.onFound?(u); return
                }
                s.why = "Searching for the camera with the Wi-Fi Sync mod... Switch the camera on and put the Mac on the same network as the camera."
                sink.state(s); sink.why204("off")
                Thread.sleep(forTimeInterval: 1)
            }
        }
    }
    func stop() { alive = false }
    func command(_ c: Command, reply: @escaping (String?) -> Void) { reply("The camera's own page controls it") }
}
