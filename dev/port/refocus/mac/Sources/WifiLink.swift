// The camera's own Wi-Fi: Sony's Camera Remote API ("Ctrl w/ Smartphone").
import Foundation

final class WifiLink: NSObject, CameraLink, URLSessionDataDelegate {
    private let base: String
    private let lock = NSLock()
    private var alive = true
    private var sink: Sink!
    private var service = ""
    private var s = CamState()
    private var apis = Set<String>()
    private var cand: [String: [String]] = [:]         // choices per setting
    private var cur: [String: String] = [:]
    private var evStep = 1.0 / 3, evIndex = 0, evMin = 0, evMax = 0
    private var wbTemp = -1
    private var session: URLSession!
    private var stream: URLSessionDataTask? = nil, streamURL: URL? = nil
    private var buf = Data()
    private var lastFrame = Date()
    private let commands = DispatchQueue(label: "a7.wifi.cmd")
    private var generation = 0

    init(base: String) { self.base = base; super.init() }

    func start(_ sink: Sink) {
        self.sink = sink
        let c = URLSessionConfiguration.ephemeral
        c.connectionProxyDictionary = [:]; c.timeoutIntervalForRequest = 70
        session = URLSession(configuration: c, delegate: self, delegateQueue: nil)
        Thread { [self] in run() }.start()
    }
    func stop() { lock.lock(); alive = false; lock.unlock(); stream?.cancel(); session.invalidateAndCancel() }
    private var running: Bool { lock.lock(); defer { lock.unlock() }; return alive }

    private func fetch(_ req: URLRequest) -> (Data?, Error?) {
        let sem = DispatchSemaphore(value: 0)
        var out: (Data?, Error?) = (nil, PTPError(text: "stopped"))
        if !running { return out }
        // a separate shared session: the delegate session only carries the picture stream
        let t = URLSession.shared.dataTask(with: req) { d, r, e in
            out = ((r as? HTTPURLResponse)?.statusCode == 200 ? d : nil, e); sem.signal() }
        t.resume()
        while sem.wait(timeout: .now() + 0.2) == .timedOut { if !running { t.cancel() } }
        return out
    }

    /// result, or the Sony error code (-1: no answer, -2: timed out, -3: nonsense)
    private func rpc(_ method: String, _ params: [Any] = [], version: String = "1.0", timeout: Double = 5) -> (result: [Any]?, error: Int) {
        var r = URLRequest(url: URL(string: service + "/camera")!, timeoutInterval: timeout)
        r.httpMethod = "POST"; r.setValue("application/json", forHTTPHeaderField: "Content-Type")
        r.httpBody = try? JSONSerialization.data(withJSONObject: ["method": method, "params": params, "id": 1, "version": version])
        let (d, e) = fetch(r)
        guard let data = d else { return (nil, (e as? URLError)?.code == .timedOut ? -2 : -1) }
        guard let o = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] else { return (nil, -3) }
        if let err = o["error"] as? [Any] { return (nil, err.first as? Int ?? -3) }
        guard let res = (o["result"] ?? o["results"]) as? [Any] else { return (nil, -3) }
        return (res, 0)
    }

    private func findService() -> Bool {
        let host = URL(string: base)?.host ?? "192.168.122.1"
        if let u = URL(string: base + "/dd.xml"), let d = fetch(URLRequest(url: u, timeoutInterval: 3)).0 {
            let x = String(decoding: d, as: UTF8.self)
            // the ActionList URL that stands in the block of the "camera" service
            for block in x.components(separatedBy: "X_ScalarWebAPI_Service>") where block.contains(">camera<") {
                if let a = block.range(of: "ActionList_URL>"), let b = block.range(of: "<", range: a.upperBound..<block.endIndex) {
                    let found = String(block[a.upperBound..<b.lowerBound]).trimmingCharacters(in: .whitespacesAndNewlines)
                    if found.hasPrefix("http://") { service = found; return true }
                }
            }
        }
        for p in [10000, 8080] {
            service = "http://\(host):\(p)/sony"
            if rpc("getVersions", timeout: 2).result != nil { return true }
        }
        return false
    }

    private func down(_ why: String) {
        stream?.cancel(); stream = nil
        lock.lock(); s = CamState(); s.link = "wifi"; s.why = why; apis = []; cand = [:]; cur = [:]; let n = s; lock.unlock()
        sink.why204("off"); sink.state(n)
    }

    private func run() {
        down("Looking for the camera. " + helpWiFi)
        var first = true
        while running {
            if !first { Thread.sleep(forTimeInterval: 1) }
            first = false
            if !findService() { down("The camera does not answer on Wi-Fi. " + helpWiFi); continue }
            let versions = (rpc("getVersions").result?.first as? [String]) ?? ["1.0"]
            var version = ["1.3", "1.2", "1.1", "1.0"].first { versions.contains($0) } ?? "1.0"
            guard let list = rpc("getAvailableApiList").result?.first as? [String] else { down("The camera does not answer properly. " + helpWiFi); continue }
            lock.lock(); apis = Set(list); lock.unlock()
            if list.contains("startRecMode") { _ = rpc("startRecMode") }
            var poll = false, fails = 0
            sink.why204("starting")
            while running && fails < 3 {
                let r = rpc("getEvent", [poll], version: version, timeout: poll ? 25 : 5)
                if let res = r.result {
                    fails = 0; poll = true
                    apply(res)
                    liveview()
                } else if r.error == -2 && poll { poll = false; fails += 1 }        // quiet or gone: ask at once to see which
                else if r.error == 2 { poll = false }
                else if r.error == 14 || r.error == 6 || r.error == 12 { version = "1.0"; fails += 1 }
                else if r.error == 40402 { Thread.sleep(forTimeInterval: 0.5); poll = false }
                else { fails += 1; poll = false; Thread.sleep(forTimeInterval: 0.3) }
            }
            if running { down("The Wi-Fi connection to the camera broke. " + helpWiFi) }
        }
    }

    private func flatten(_ a: [Any], _ out: inout [[String: Any]]) {
        for x in a { if let d = x as? [String: Any] { out.append(d) } else if let l = x as? [Any] { flatten(l, &out) } }
    }

    private func apply(_ result: [Any]) {
        var events: [[String: Any]] = []; flatten(result, &events)
        lock.lock()
        for e in events {
            func take(_ name: String, _ value: String, _ list: String) {
                if let v = e[value] as? String { cur[name] = v }
                if let c = e[list] as? [String], !c.isEmpty { cand[name] = c }
            }
            switch e["type"] as? String {
            case "availableApiList": if let n = e["names"] as? [String] { apis = Set(n) }
            case "cameraStatus":
                let st = e["cameraStatus"] as? String ?? ""
                s.setRec(st == "MovieRecording" || st == "MovieWaitRecStop")
                s.busy = st == "StillSaving" || st == "MovieSaving" ? "writing" : ""
            case "isoSpeedRate": take("iso", "currentIsoSpeedRate", "isoSpeedRateCandidates")
            case "shutterSpeed": take("shutter", "currentShutterSpeed", "shutterSpeedCandidates")
            case "fNumber": take("aperture", "currentFNumber", "fNumberCandidates")
            case "focusMode": take("focus", "currentFocusMode", "focusModeCandidates")
            case "exposureCompensation":
                if let i = e["stepIndexOfExposureCompensation"] as? Int { evStep = i == 2 ? 0.5 : 1.0 / 3 }
                if let v = e["currentExposureCompensation"] as? Int { evIndex = v; cur["ev"] = evLabel(v) }
                if let a = e["minExposureCompensation"] as? Int { evMin = a }
                if let b = e["maxExposureCompensation"] as? Int { evMax = b }
                if evMax > evMin && evMax - evMin < 100 { cand["ev"] = (evMin...evMax).map { evLabel($0) } }
            case "whiteBalance":
                if let t = e["currentColorTemperature"] as? Int { wbTemp = t }
                if let m = e["currentWhiteBalanceMode"] as? String {
                    cur["wb"] = m == "Color Temperature" && wbTemp > 0 ? "\(wbTemp)K" : m == "Auto WB" ? "AWB" : m
                }
            case "exposureMode":
                let m = e["currentExposureMode"] as? String ?? ""
                s.mode = ["Program Auto": "P", "Aperture": "A", "Shutter": "S", "Manual": "M", "Intelligent Auto": "Auto", "Superior Auto": "Auto"][m] ?? m
            case "shootMode": let m = e["currentShootMode"] as? String ?? ""; s.movie = m == "movie" || m == "looprec" ? 1 : 0
            case "batteryInfo":
                for b in (e["batteryInfo"] as? [[String: Any]]) ?? [e] {
                    if let n = b["levelNumer"] as? Int, let d = b["levelDenom"] as? Int, d > 0, n >= 0 { s.battery = n * 100 / d; break }
                }
            case "storageInformation":
                if (e["recordTarget"] as? Bool) != false {
                    if let n = e["numberOfRecordableImages"] as? Int { s.shots = n }
                    if let n = e["recordableTime"] as? Int { s.min = n }
                }
            default: break
            }
        }
        lock.unlock()
        candidates()
        publish()
    }

    private func evLabel(_ i: Int) -> String { i == 0 ? "0.0" : String(format: "%+.1f", Double(i) * evStep) }

    /// choices the events did not carry
    private func candidates() {
        for (name, method) in [("iso", "getAvailableIsoSpeedRate"), ("shutter", "getAvailableShutterSpeed"), ("aperture", "getAvailableFNumber")] {
            if cand[name] == nil && apis.contains(method), let r = rpc(method).result, r.count > 1, let l = r[1] as? [String] { cand[name] = l }
        }
        if cand["wb"] == nil && apis.contains("getAvailableWhiteBalance"), let r = rpc("getAvailableWhiteBalance").result, r.count > 1, let l = r[1] as? [[String: Any]] {
            var out: [String] = []
            for w in l {
                guard let m = w["whiteBalanceMode"] as? String else { continue }
                if let range = w["colorTemperatureRange"] as? [Int], range.count == 3, m == "Color Temperature" {
                    out += [2500, 3200, 4300, 5000, 5600, 6500, 7500, 9900].filter { $0 <= range[0] && $0 >= range[1] }.map { "\($0)K" }
                } else { out.append(m == "Auto WB" ? "AWB" : m) }
            }
            cand["wb"] = out
        }
    }

    private func publish() {
        lock.lock()
        var n = s; n.link = "wifi"; n.why = ""; n.set = [:]; n.can = []
        for (name, setter) in [("iso", "setIsoSpeedRate"), ("shutter", "setShutterSpeed"), ("aperture", "setFNumber"), ("ev", "setExposureCompensation"), ("wb", "setWhiteBalance"), ("focus", "setFocusMode")] {
            guard let v = cur[name] else { continue }
            let o = cand[name] ?? []
            n.set[name] = Setting(v: v, o: o, rw: apis.contains(setter) && !o.isEmpty ? 1 : 0)
        }
        if apis.contains("startMovieRec") || apis.contains("stopMovieRec") { n.can.append("rec") }
        if apis.contains("actTakePicture") { n.can.append("photo") }
        if apis.contains("actHalfPressShutter") { n.can.append("af") }
        if apis.contains("setTouchAFPosition") { n.can.append("touch") }
        n.area = area(n.size, n.movie == 1 || n.rec == 1)
        s = n
        lock.unlock()
        sink.state(n)
    }
    private func area(_ size: [Int], _ movie: Bool) -> [Int] {
        let h = min(size[1], size[0] * 9 / 16)
        return movie ? [0, (size[1] - h) / 2, size[0], h] : [0, 0, size[0], size[1]]
    }

    // ------------------------------------------------------------ live picture
    private func liveview() {
        lock.lock()
        let stalled = stream != nil && Date().timeIntervalSince(lastFrame) > 3
        if stalled { stream?.cancel(); stream = nil }
        let need = stream == nil && apis.contains("startLiveview")
        lock.unlock()
        if need { startStream() }
    }
    private func startStream() {
        guard let u = (rpc("startLiveview").result?.first as? String).flatMap(URL.init(string:)), u.scheme == "http" else { return }
        lock.lock(); defer { lock.unlock() }
        if !alive || stream != nil { return }
        buf = Data(); lastFrame = Date(); streamURL = u
        stream = session.dataTask(with: u); stream!.resume()
    }
    func urlSession(_ s: URLSession, task: URLSessionTask, didCompleteWithError error: Error?) {
        lock.lock(); let mine = task === stream; if mine { stream = nil }; let go = alive && mine; lock.unlock()
        if go { sink.why204("starting"); DispatchQueue.global().asyncAfter(deadline: .now() + 0.5) { [self] in if running { liveview() } } }
    }
    func urlSession(_ session: URLSession, dataTask: URLSessionDataTask, didReceive data: Data) {
        lock.lock(); defer { lock.unlock() }
        if dataTask !== stream { return }
        buf.append(data)
        var i = buf.startIndex
        var latest: Data? = nil
        while buf.endIndex - i >= 136 {
            // common header FF type seq time, payload header starts 24 35 68 79
            if !(buf[i] == 0xFF && buf[i+8] == 0x24 && buf[i+9] == 0x35 && buf[i+10] == 0x68 && buf[i+11] == 0x79) { i += 1; continue }
            let size = Int(buf[i+12]) << 16 | Int(buf[i+13]) << 8 | Int(buf[i+14]), pad = Int(buf[i+15])
            if size > 4_000_000 { i += 1; continue }
            if buf.endIndex - i < 136 + size + pad { break }
            if buf[i+1] == 0x01 && size > 4 && buf[i+136] == 0xFF && buf[i+137] == 0xD8 && buf[i+136+size-2] == 0xFF && buf[i+136+size-1] == 0xD9 {
                latest = Data(buf[(i+136)..<(i+136+size)])
                i += 136 + size + pad
            } else if buf[i+1] != 0x01 { i += 136 + size + pad }
            else { i += 1 }                                  // broken: look for the next header
        }
        buf = Data(buf[i...])
        if buf.count > 8_000_000 { buf = Data() }
        guard let j = latest else { return }
        lastFrame = Date()
        if let (w, h) = jpegSize(j), [w, h] != s.size {
            s.size = [w, h]; s.area = area(s.size, s.movie == 1); sink.state(s)
        }
        sink.why204(""); sink.frame(j, time: nowMS())
    }

    // ------------------------------------------------------------ commands
    func command(_ c: Command, reply: @escaping (String?) -> Void) { commands.async { reply(self.perform(c)) } }

    private func perform(_ c: Command) -> String? {
        lock.lock(); let can = s.can, apis = self.apis, set = s.set; lock.unlock()
        func call(_ m: String, _ p: [Any] = []) -> String? {
            if !apis.contains(m) { return "The camera does not offer this right now" }
            let r = rpc(m, p, timeout: 7)
            return r.result != nil ? nil : r.error < 0 ? "The camera did not answer" : "The camera refused (error \(r.error))"
        }
        func choose(_ n: String, _ v: String) -> String? {
            switch n {
            case "iso": return call("setIsoSpeedRate", [v])
            case "shutter": return call("setShutterSpeed", [v])
            case "aperture": return call("setFNumber", [v])
            case "focus": return call("setFocusMode", [v])
            case "ev": lock.lock(); let i = cand["ev"]?.firstIndex(of: v); let lo = evMin; lock.unlock()
                return i.map { call("setExposureCompensation", [lo + $0]) } ?? "Not one of the choices"
            case "wb":
                if v.hasSuffix("K"), let k = Int(v.dropLast()) { return call("setWhiteBalance", ["Color Temperature", true, k]) }
                return call("setWhiteBalance", [v == "AWB" ? "Auto WB" : v, false, -1])
            default: return "Cannot be changed over Wi-Fi"
            }
        }
        let n = c["n"] ?? ""
        switch c["c"] {
        case "rec": return !can.contains("rec") ? "Set the camera's mode dial to Movie" : call(c["on"] == "1" ? "startMovieRec" : "stopMovieRec")
        case "photo": return !can.contains("photo") ? "Photos are not possible in this mode" : call("actTakePicture")
        case "af": return call(c["on"] == "1" ? "actHalfPressShutter" : "cancelHalfPressShutter")
        case "touch":
            guard let x = Double(c["x"] ?? ""), let y = Double(c["y"] ?? ""), (0...1).contains(x), (0...1).contains(y) else { return "Outside the picture" }
            return call("setTouchAFPosition", [x * 100, y * 100])
        case "set":
            guard let st = set[n], st.rw == 1, let v = c["v"], st.o.contains(v) else { return "Cannot be changed now" }
            return choose(n, v)
        case "step":
            guard let st = set[n], st.rw == 1, let by = Int(c["by"] ?? ""), abs(by) == 1, let i = st.o.firstIndex(of: st.v), st.o.indices.contains(i + by) else { return "Cannot step that now" }
            return choose(n, st.o[i + by])
        default: return "Not possible over the camera's Wi-Fi"
        }
    }
}
