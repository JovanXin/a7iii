// The Sony PC Remote protocol (PTP). It only needs PTPTransport.send, so it runs against a pretend camera too.
import Foundation
import ImageIO

struct PTPReply { var code: UInt16; var data: Data }
struct PTPError: Error { let text: String }
protocol PTPTransport: AnyObject {
    func send(_ op: UInt16, _ params: [UInt32], _ dataOut: Data?) throws -> PTPReply
}
/// Gives a connected camera, or nil and why not.
protocol PTPSource: AnyObject {
    func open() -> (PTPTransport?, String)
    func close()
}

let ptpOK: UInt16 = 0x2001
private let quiet: Set<UInt16> = [0xD213, 0xD217, 0xD218, 0xD1F2]      // change all the time

struct Prop { var code: UInt16, type: UInt16, access: UInt8, enabled: UInt8, current: Int64, values: [Int64], limits: [Int64]? }

struct Reader {
    let d: [UInt8]; var p = 0
    init(_ data: Data) { d = [UInt8](data) }
    mutating func uint(_ n: Int) throws -> UInt64 {
        if n < 0 || p + n > d.count { throw PTPError(text: "truncated data") }
        var v: UInt64 = 0
        for i in 0..<n { v |= UInt64(d[p + i]) << (8 * i) }
        p += n; return v
    }
    mutating func value(_ t: UInt16) throws -> Int64 {
        switch t {
        case 1: return Int64(Int8(truncatingIfNeeded: try uint(1)))
        case 2: return Int64(try uint(1))
        case 3: return Int64(Int16(truncatingIfNeeded: try uint(2)))
        case 4: return Int64(try uint(2))
        case 5: return Int64(Int32(truncatingIfNeeded: try uint(4)))
        case 6: return Int64(try uint(4))
        case 7, 8: return Int64(bitPattern: try uint(8))
        case 9, 10: _ = try uint(8); _ = try uint(8); return 0
        case 0xFFFF: let n = Int(try uint(1)); for _ in 0..<n { _ = try uint(2) }; return 0
        default:
            if t & 0x4000 != 0 {
                let n = try uint(4); if n > 65536 { throw PTPError(text: "oversized array") }
                for _ in 0..<n { _ = try value(t & ~0x4000) }
                return 0
            }
            throw PTPError(text: "unknown datatype")
        }
    }
}

func parseProperties(_ data: Data) throws -> [UInt16: Prop] {
    var r = Reader(data), out: [UInt16: Prop] = [:]
    let count = try r.uint(4)
    if try count > 4096 || r.uint(4) != 0 { throw PTPError(text: "bad property header") }
    for _ in 0..<count {
        let code = UInt16(try r.uint(2)), type = UInt16(try r.uint(2))
        let access = UInt8(try r.uint(1)), enabled = UInt8(try r.uint(1))
        _ = try r.value(type)
        let cur = try r.value(type), form = try r.uint(1)
        var values: [Int64] = [], limits: [Int64]? = nil
        if form == 1 { limits = [try r.value(type), try r.value(type), try r.value(type)] }
        else if form == 2 { let n = try r.uint(2); for _ in 0..<n { values.append(try r.value(type)) } }
        else if form != 0 { throw PTPError(text: "unknown property form") }
        out[code] = Prop(code: code, type: type, access: access, enabled: enabled, current: cur, values: values, limits: limits)
    }
    return out
}

/// 0x9202: version, then two arrays of codes (properties, controls)
func parseDeviceInfo(_ data: Data) -> Set<UInt16> {
    var r = Reader(data), out = Set<UInt16>()
    do {
        _ = try r.uint(2)
        for _ in 0..<2 { let n = try r.uint(4); if n > 4096 { break }; for _ in 0..<n { out.insert(UInt16(try r.uint(2))) } }
    } catch {}
    return out
}

/// The live view object: offset and length of the JPEG in the first 8 bytes.
func liveJPEG(_ data: Data) -> Data? {
    let d = [UInt8](data)
    if d.count < 12 { return nil }
    func u32(_ i: Int) -> Int { Int(d[i]) | Int(d[i+1]) << 8 | Int(d[i+2]) << 16 | Int(d[i+3]) << 24 }
    let off = u32(0), len = u32(4)
    guard off >= 8, len > 4, off + len <= d.count, d[off] == 0xFF, d[off+1] == 0xD8 else { return nil }
    var end = off + len                                    // allow a little padding after the end marker
    while end > off + 4 && end > off + len - 64 {
        if d[end-2] == 0xFF && d[end-1] == 0xD9 { return Data(d[off..<end]) }
        end -= 1
    }
    return nil
}

func jpegSize(_ d: Data) -> (Int, Int)? {
    guard let s = CGImageSourceCreateWithData(d as CFData, nil),
          let p = CGImageSourceCopyPropertiesAtIndex(s, 0, nil) as? [CFString: Any],
          let w = p[kCGImagePropertyPixelWidth] as? Int, let h = p[kCGImagePropertyPixelHeight] as? Int else { return nil }
    return (w, h)
}

func objectName(_ d: Data) -> String? {
    var r = Reader(d); r.p = 52
    guard let n = try? r.uint(1) else { return nil }
    var u: [UInt16] = []
    for _ in 0..<n { guard let c = try? r.uint(2) else { return nil }; if c != 0 { u.append(UInt16(c)) } }
    let s = (String(decoding: u, as: UTF16.self) as NSString).lastPathComponent
    return s.isEmpty || s.hasPrefix(".") ? nil : s
}

/// While a set is being shot its photos go into the set's own folder.
enum PhotoPlace {
    private static let lock = NSLock()
    private static var _folder: URL? = nil
    static var folder: URL? { get { lock.lock(); defer { lock.unlock() }; return _folder } set { lock.lock(); _folder = newValue; lock.unlock() } }
}
func photoFolder() -> URL {
    if let d = ProcessInfo.processInfo.environment["A7_PHOTO_DIR"] { return URL(fileURLWithPath: d) }
    #if os(iOS)
    return FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0].appendingPathComponent("A7 Monitor")
    #else
    return FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Pictures/A7 Monitor")
    #endif
}

/// Writes under a new name; never replaces a file.
func savePhoto(_ data: Data, _ name: String) throws -> URL {
    let dir = PhotoPlace.folder ?? photoFolder()
    try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
    let base = (name as NSString).deletingPathExtension, ext = (name as NSString).pathExtension
    var u = dir.appendingPathComponent(name), i = 2
    while FileManager.default.fileExists(atPath: u.path) { u = dir.appendingPathComponent("\(base)-\(i).\(ext)"); i += 1 }
    try data.write(to: u, options: .withoutOverwriting)
    return u
}

// ---------------------------------------------------------------- values as text

let codeOf: [String: UInt16] = ["iso": 0xD21E, "shutter": 0xD20D, "aperture": 0x5007, "ev": 0x5010, "wb": 0x5005, "focus": 0x500A, "drive": 0x5013]
let steppedNames: Set<String> = ["iso", "shutter", "aperture", "ev"]
let apertures: [Int64] = [100,110,120,140,160,180,200,220,250,280,320,350,400,450,500,560,630,710,800,900,1000,1100,1300,1400,1600,1800,2000,2200]
let slowShutters: [Int] = [30,25,20,15,13,10,8,6,5,4,2,1]
let fastShutters: [Int] = [3,4,5,6,8,10,13,15,20,25,30,40,45,50,60,80,90,100,125,160,180,200,250,320,350,400,500,640,800,1000,1250,1600,2000,2500,3200,4000,5000,6400,8000]
let shutterCandidates: [Int64] = {
    var out: [Int64] = []
    for n in slowShutters { out.append(Int64(n) << 16 | 1) }
    for n in [32, 25, 16, 13, 8, 6, 5, 4] { out.append(Int64(n << 16 | 10)) }     // 3.2" down to 0.4"
    for d in fastShutters { out.append(Int64(1 << 16 | d)) }
    return out
}()
// enum meanings from the libgphoto2 reference; not proven on the A7 III
let wbNames: [Int64: String] = [2: "AWB", 4: "Daylight", 6: "Incandescent", 7: "Flash", 0x8001: "Fluor. warm", 0x8002: "Fluor. cool",
    0x8003: "Fluor. day white", 0x8004: "Fluor. daylight", 0x8010: "Cloudy", 0x8011: "Shade", 0x8012: "C.Temp", 0x8013: "Custom"]
let focusNames: [Int64: String] = [1: "MF", 2: "AF-S", 0x8004: "AF-C", 0x8005: "AF-A", 0x8006: "DMF"]      // as in libgphoto2, ptp2/config.c
let driveNames: [Int64: String] = [1: "Single", 2: "Continuous"]
let modeNames: [Int64: String] = [1: "M", 2: "P", 3: "A", 4: "S", 7: "SCN", 0x8000: "Auto", 0x8001: "Auto",
    0x8050: "P", 0x8051: "A", 0x8052: "S", 0x8053: "M"]

func shutterSeconds(_ v: Int64) -> Double? {
    let n = (v >> 16) & 0xFFFF, d = v & 0xFFFF
    return n > 0 && d > 0 ? Double(n) / Double(d) : nil
}
func label(_ name: String, _ v: Int64) -> String {
    switch name {
    case "iso": return v & 0xFFFFFF == 0xFFFFFF ? "AUTO" : String(v & 0xFFFFFF)
    case "aperture": return v <= 0 || v >= 0xFFFE ? "" : (v % 100 == 0 && v >= 1000 ? String(v / 100) : String(format: "%.1f", Double(v) / 100))
    case "ev": return v == 0 ? "0.0" : String(format: "%+.1f", Double(v) / 1000)
    case "shutter":
        if v == 0 { return "BULB" }
        guard let s = shutterSeconds(v) else { return "" }
        if s < 0.39 { return "1/\(Int((1 / s).rounded()))" }
        return String(format: "%g\"", (s * 10).rounded() / 10)
    case "wb": return wbNames[v] ?? String(format: "0x%04X", v)
    case "focus": return focusNames[v] ?? String(format: "0x%04X", v)
    case "drive": return driveNames[v] ?? String(format: "0x%04X", v)
    default: return String(v)
    }
}
/// Which way "+1 notch" goes: ISO by the camera's list, shutter towards shorter times, the others by number.
func order(_ name: String, _ v: Int64, _ p: Prop) -> Double? {
    switch name {
    case "iso": return p.values.firstIndex(of: v).map(Double.init)
    case "shutter": return shutterSeconds(v).map { -$0 }
    default: return Double(v)
    }
}
func choices(_ name: String, _ p: Prop) -> [Int64] {
    var v = p.values
    if v.isEmpty {
        if name == "aperture" { v = apertures } else if name == "shutter" { v = shutterCandidates }
        else if name == "ev", let l = p.limits, l[2] > 0 { v = Array(stride(from: l[0], through: l[1], by: Int(l[2]))) }
        if let l = p.limits, name != "shutter" { v = v.filter { $0 >= l[0] && $0 <= l[1] } }
    }
    if name == "shutter" { v.sort { (shutterSeconds($0) ?? 1e9) > (shutterSeconds($1) ?? 1e9) } }
    if name == "aperture" || name == "ev" { v.sort() }
    return v
}

// ---------------------------------------------------------------- the camera session

private struct Job { let name: String; let target: String; var from: Int64 = 0; var dir = 0; var sent: Date? = nil; var changed: Date? = nil
    var steps = 0; let deadline = Date().addingTimeInterval(20) }

final class SonyLink: CameraLink {
    private let source: PTPSource
    private let name: String
    private let lock = NSLock()
    private var queue: [(Command, (String?) -> Void)] = []
    private var alive = true
    private var sink: Sink!
    private var cam: PTPTransport!
    private var props: [UInt16: Prop] = [:]
    private var listed = Set<UInt16>()
    private var s = CamState()
    private var job: Job? = nil
    private var note = "", noteUntil = Date.distantPast
    private var recCheck: (Bool, Date)? = nil
    private var lastFront = Data(), lastBehind = -1, told = 0      // for the log
    private var halfPressed: Date? = nil             // let go by itself if the page forgets to
    private var pending: (Data, String)? = nil         // a fetched photo that could not be written yet
    private let wake = DispatchSemaphore(value: 0)

    init(name: String, _ source: PTPSource) { self.name = name; self.source = source }

    func start(_ sink: Sink) {
        self.sink = sink
        let t = Thread { [self] in run() }; t.stackSize = 1 << 20; t.start()
    }
    func stop() { lock.lock(); alive = false; let q = queue; queue = []; lock.unlock(); q.forEach { $0.1("Connection changed") }; wake.signal() }
    func command(_ c: Command, reply: @escaping (String?) -> Void) {
        lock.lock(); let ok = alive; if ok { queue.append((c, reply)) }; lock.unlock()
        if ok { wake.signal() } else { reply("Connection changed") }
    }
    private var running: Bool { lock.lock(); defer { lock.unlock() }; return alive }
    private func takeCommand() -> (Command, (String?) -> Void)? { lock.lock(); defer { lock.unlock() }; return queue.isEmpty ? nil : queue.removeFirst() }

    @discardableResult
    private func ptp(_ op: UInt16, _ params: [UInt32] = [], _ out: Data? = nil) throws -> PTPReply { try cam.send(op, params, out) }

    private func down(_ why: String) {
        var d = CamState(); d.link = name; d.why = why
        sink.why204("off"); sink.state(d)
        while let c = takeCommand() { c.1("No camera") }
    }

    private func run() {
        while running {
            let (t, why) = source.open()
            guard let t = t else { down(why); _ = wake.wait(timeout: .now() + 0.7); continue }
            cam = t
            do { try handshake(); try loop() }
            catch {
                let text = (error as? PTPError)?.text ?? "\(error)"
                log("usb: \(text)")
                if running { down("The camera connection broke (\(text)). Check the cable and that the camera is on. " + helpUSB) }
                source.close()
                if running { _ = wake.wait(timeout: .now() + 1) }
            }
        }
        source.close()
    }

    private func handshake() throws {
        job = nil; recCheck = nil; halfPressed = nil; props = [:]
        for (op, params) in [(UInt16(0x9201), [UInt32(1), 0, 0]), (0x9201, [2, 0, 0]), (0x9202, [0xC8]), (0x9201, [3, 0, 0])] {
            let r = try ptp(op, params)
            if r.code != ptpOK && r.code != 0xA101 { throw PTPError(text: String(format: "the camera refused PC Remote, code 0x%04X", r.code)) }
            if op == 0x9202 { listed = parseDeviceInfo(r.data) }
        }
        let until = Date().addingTimeInterval(6)
        sink.why204("starting")
        while running {
            try refresh()
            if props[0xD221] == nil || props[0xD221]!.current == 1 { break }
            if Date() > until { throw PTPError(text: "live view did not start") }
            Thread.sleep(forTimeInterval: 0.1)
        }
        sink.why204("")
    }

    private func refresh() throws {
        let r = try ptp(0x9209)
        if r.code == 0x2019 { return }
        if r.code != ptpOK { throw PTPError(text: String(format: "settings unreadable, code 0x%04X", r.code)) }
        let old = props
        props = try parseProperties(r.data)
        note(old)
        publish()
    }
    /// Into the log: every setting at the start, then each change. The codes' meanings on this body are only known from a real camera.
    private func note(_ old: [UInt16: Prop]) {
        func hex(_ v: Int64) -> String { v < 0 ? String(v) : "0x" + String(v, radix: 16) }
        if old.isEmpty { log("settings: \(props.count), listed: " + listed.sorted().map { String($0, radix: 16) }.joined(separator: " ")) }
        for (c, p) in props.sorted(by: { $0.key < $1.key }) {
            if let o = old[c], o.current == p.current, o.enabled == p.enabled, o.values.count == p.values.count { continue }
            if !old.isEmpty && quiet.contains(c) { continue }
            var t = "  \(String(c, radix: 16)) = \(hex(p.current)) type \(p.type) use \(p.enabled) write \(p.access)"
            if old[c]?.values.count != p.values.count && !p.values.isEmpty { t += " of " + p.values.prefix(80).map(hex).joined(separator: " ") }
            if old.isEmpty, let l = p.limits { t += " from " + l.map(hex).joined(separator: " ") }
            log(t)
        }
    }

    private func publish() {
        var n = CamState(); n.link = name; n.recSince = s.recSince; n.size = s.size
        let exp = props[0x500E]?.current ?? 0
        n.mode = modeNames[exp] ?? ""
        n.movie = exp >= 0x8050 && exp < 0x8100 ? 1 : 0
        if let b = props[0xD218]?.current, (0...100).contains(b) { n.battery = Int(b) }
        n.setRec(props[0xD21D]?.current == 1)
        if pending != nil || (props[0xD215]?.current ?? 0) > 0x8000 { n.busy = "writing" }
        // Sony's focus result: 2 and 6 = in focus (AF-S, AF-C), 3 and 7 = not found, 5 = following; 1 = nothing going on
        n.af = [2: "ok", 6: "ok", 3: "fail", 7: "fail", 5: "search"][props[0xD213]?.current ?? 0] ?? ""
        let (w, h) = (n.size[0], n.size[1])
        let recorded = min(h, w * 9 / 16)
        n.area = n.movie == 1 || n.rec == 1 ? [0, (h - recorded) / 2, w, recorded] : [0, 0, w, h]
        for (key, code) in codeOf {
            guard let p = props[code] else { continue }
            var opts = choices(key, p).map { label(key, $0) }.filter { !$0.hasPrefix("0x") && !$0.isEmpty }
            var v = label(key, p.current)
            if key == "wb", let k = props[0xD20F] {
                if p.current == 0x8012 { v = "\(k.current)K" }
                if k.enabled == 1 {
                    opts.removeAll { $0 == "C.Temp" }
                    var temps = k.values.isEmpty ? [2500, 3200, 4300, 5000, 5600, 6500, 7500, 9900] : k.values
                    if let l = k.limits { temps = temps.filter { $0 >= l[0] && $0 <= l[1] } }
                    opts += temps.map { "\($0)K" }
                }
            }
            var seen = Set<String>(); opts = opts.filter { seen.insert($0).inserted }
            let usable = p.enabled == 1 && !v.isEmpty
            let stepOnly = steppedNames.contains(key) && opts.isEmpty
            n.set[key] = Setting(v: v, o: opts, rw: !usable ? 0 : stepOnly ? 2 : opts.isEmpty ? 0 : 1)
        }
        let has = { (c: UInt16) -> Bool in (self.listed.contains(c) || self.props[c] != nil) && self.props[c]?.enabled != 0 }
        if has(0xD2C8) { n.can.append("rec") }
        if has(0xD2C2) { n.can.append("photo") }
        if has(0xD2C1) { n.can.append("af") }
        if has(0xD2D1) { n.can.append("focus") }
        if Date() < noteUntil { n.why = note }
        lock.lock(); s = n; lock.unlock()
        sink.state(n)
    }

    private func say(_ t: String) { note = t; noteUntil = Date().addingTimeInterval(5); publish() }

    private func loop() throws {
        var lastProps = Date.distantPast, lastFrame = Date.distantPast, passed = Date.distantPast, before = Data()
        var asked = 0, came = 0, took = 0.0, since = Date()
        while running {
            while running, let c = takeCommand() { try handle(c.0, c.1) }
            if Date().timeIntervalSince(lastProps) > (job != nil ? 0.08 : 0.4) { try refresh(); lastProps = Date(); try stepJob() }
            try fetchPhotos()
            if let h = halfPressed, Date().timeIntervalSince(h) > 20 { halfPressed = nil; _ = try button(0xD2C1, false) }
            if let r = recCheck, Date() > r.1 {
                recCheck = nil
                if props[0xD21D] != nil && (s.rec == 1) != r.0 { say(r.0 ? "The camera did not start recording. Check the card and the mode dial." : "The camera did not stop recording.") }
            }
            // Ask again as soon as the last picture is here, but not more than about 60 times a second; the same picture twice is not passed on.
            var rest = 0.03
            if sink.wantsPictures {
                let left = 0.016 - Date().timeIntervalSince(lastFrame)
                if left > 0 { rest = left } else {
                    lastFrame = Date(); asked += 1
                    let r = try ptp(0x1009, [0xFFFFC002])
                    took += Date().timeIntervalSince(lastFrame)
                    if r.code == ptpOK { around(r.data) }
                    if r.code == ptpOK, let j = liveJPEG(r.data) {
                        if j == before && Date().timeIntervalSince(passed) < 0.1 { rest = 0.004 } else {      // a scene that stands still keeps coming, only slower
                            before = j; passed = Date(); came += 1; rest = 0
                            if let (w, h) = jpegSize(j), [w, h] != s.size { s.size = [w, h]; publish() }
                            sink.why204(""); sink.frame(j, time: nowMS())
                        }
                    } else { sink.why204(r.code == 0x200F ? "starting" : "busy") }
                }
            }
            let span = Date().timeIntervalSince(since)
            if span > 10 {
                if asked > 0 { log(String(format: "live: %.1f pictures a second, asked %.1f times, %.0f ms each", Double(came) / span, Double(asked) / span, took * 1000 / Double(asked))) }
                asked = 0; came = 0; took = 0; since = Date()
            }
            if rest > 0 { _ = wake.wait(timeout: .now() + rest) }
        }
    }

    /// Into the log: what the camera sends in front of and behind each picture, whenever that changes. The A7 III may put more there than the picture's place.
    private func around(_ d: Data) {
        guard told < 300, d.count > 16 else { return }
        let u32 = { (i: Int) -> Int in (0..<4).reduce(0) { $0 | Int(d[d.startIndex + i + $1]) << (8 * $1) } }
        let off = u32(0), len = u32(4)
        guard off >= 8, off <= 4096, len > 0, off + len <= d.count else { return }
        let front = d.prefix(off).dropFirst(8), behind = d.dropFirst(off + len)
        if front == lastFront && behind.count == lastBehind { return }
        lastFront = Data(front); lastBehind = behind.count; told += 1
        let hex = { (x: Data) -> String in x.prefix(192).map { String(format: "%02x", $0) }.joined() }
        log("around the picture: in front \(off), picture \(len), behind \(behind.count): \(hex(Data(front)))" + (behind.isEmpty ? "" : " | " + hex(Data(behind.prefix(96)))))
    }

    private func fetchPhotos() throws {
        if let p = pending {
            do { let u = try savePhoto(p.0, p.1); pending = nil; sink.photo(u) } catch { if Date() > noteUntil { say("Cannot save the photo into Pictures/A7 Monitor. Make room on the Mac.") }; return }
        }
        guard let waiting = props[0xD215]?.current, waiting > 0x8000 else { return }
        do { try FileManager.default.createDirectory(at: PhotoPlace.folder ?? photoFolder(), withIntermediateDirectories: true) }
        catch { if Date() > noteUntil { say("Cannot create Pictures/A7 Monitor, so the photo stays in the camera.") }; return }
        let info = try ptp(0x1008, [0xFFFFC001])
        if info.code != ptpOK { return }
        let obj = try ptp(0x1009, [0xFFFFC001])
        if obj.code != ptpOK || obj.data.isEmpty { return }
        let f = DateFormatter(); f.dateFormat = "yyyyMMdd-HHmmss"
        let name = objectName(info.data) ?? "A7-\(f.string(from: Date())).jpg"
        pending = (obj.data, name)
        try refresh()
        do { let u = try savePhoto(obj.data, name); pending = nil; sink.photo(u); log("saved \(u.lastPathComponent)") }
        catch { say("Cannot save the photo into Pictures/A7 Monitor. Make room on the Mac.") }
    }

    private func button(_ code: UInt16, _ down: Bool) throws -> Bool {
        try ptp(0x9207, [UInt32(code)], Data([down ? 2 : 1, 0])).code == ptpOK
    }

    private func handle(_ c: Command, _ reply: @escaping (String?) -> Void) throws {
        var answered = false
        func done(_ why: String?) { answered = true; reply(why) }
        defer { if !answered { reply("The camera connection broke") } }
        let refused = "The camera did not take it"
        let n = c["n"] ?? ""
        switch c["c"] {
        case "rec":
            guard s.can.contains("rec") else { return done("Recording is not possible in this mode") }
            let want = c["on"] == "1"
            if props[0xD21D] != nil && (s.rec == 1) == want { return done(nil) }
            let ok = try button(0xD2C8, true); Thread.sleep(forTimeInterval: 0.12); _ = try button(0xD2C8, false)
            recCheck = (want, Date().addingTimeInterval(2.5))
            done(ok ? nil : refused)
        case "photo":
            guard s.can.contains("photo") else { return done("Photos are not possible in this mode") }
            let half = s.can.contains("af")                              // half=0: the focus stays as it is, so there is nothing to wait for
            if half { _ = try button(0xD2C1, true); Thread.sleep(forTimeInterval: c["half"] == "0" ? 0.05 : 0.3) }
            let ok = try button(0xD2C2, true); Thread.sleep(forTimeInterval: 0.15)
            _ = try button(0xD2C2, false)
            if half { _ = try button(0xD2C1, false) }
            done(ok ? nil : refused)
        case "af":
            guard s.can.contains("af") else { return done("Not possible in this mode") }
            halfPressed = c["on"] == "1" ? Date() : nil
            done(try button(0xD2C1, c["on"] == "1") ? nil : refused)
        case "focus":
            guard s.can.contains("focus"), let by = Int(c["by"] ?? ""), by != 0, abs(by) <= 3 else { return done("Cannot move the focus") }
            var v = Int16([1, 3, 7][abs(by) - 1] * (by > 0 ? 1 : -1)).littleEndian
            let r = try ptp(0x9207, [0xD2D1], Data(bytes: &v, count: 2))
            done(r.code == ptpOK ? nil : "Set the focus mode to MF first")
        case "set", "step":
            guard let st = s.set[n], let code = codeOf[n], let p = props[code], st.rw != 0 else { return done("Cannot be changed now") }
            if c["c"] == "step" {
                guard let by = Int(c["by"] ?? ""), abs(by) == 1 else { return done("by: 1 or -1") }
                if steppedNames.contains(n) {
                    job = nil
                    let r = try ptp(0x9207, [UInt32(code)], Data([UInt8(bitPattern: Int8(by))]))
                    return done(r.code == ptpOK ? nil : refused)
                }
                guard let i = st.o.firstIndex(of: st.v), st.o.indices.contains(i + by) else { return done("At the end") }
                return try choose(n, st.o[i + by], code, p, done)
            }
            guard let v = c["v"], st.o.contains(v) else { return done("Not one of the choices") }
            try choose(n, v, code, p, done)
        case "touch": done("Touch focus does not work over USB")
        default: done("Unknown command")
        }
    }

    private func write(_ p: Prop, _ v: Int64) throws -> Bool {
        let size = [1: 1, 2: 1, 3: 2, 4: 2, 5: 4, 6: 4, 7: 8, 8: 8][Int(p.type)] ?? 2
        var x = v.littleEndian
        return try ptp(0x9205, [UInt32(p.code)], Data(bytes: &x, count: size)).code == ptpOK
    }

    private func choose(_ n: String, _ v: String, _ code: UInt16, _ p: Prop, _ done: (String?) -> Void) throws {
        if steppedNames.contains(n) {          // the camera ignores absolute values for these: walk there in notches
            job = Job(name: n, target: v)
            done(nil)
            return try stepJob()
        }
        var ok: Bool
        if n == "wb", v.hasSuffix("K"), let k = Int64(v.dropLast()), let kp = props[0xD20F] {
            ok = try write(p, 0x8012)
            Thread.sleep(forTimeInterval: 0.15)
            if ok { ok = try write(kp, k) }
        } else if let raw = p.values.first(where: { label(n, $0) == v }) {
            ok = try write(p, raw)
        } else { return done("Not one of the choices") }
        done(ok ? nil : "The camera did not take it")
    }

    /// One notch at a time, reading back in between; stops when the value is there, stops moving or overshoots.
    private func stepJob() throws {
        guard var j = job, let code = codeOf[j.name], let p = props[code] else { job = nil; return }
        let now = label(j.name, p.current)
        func end(_ why: String?) { job = nil; if let w = why { say(w) } }
        if now == j.target { return end(nil) }
        if Date() > j.deadline || j.steps > 80 || p.enabled != 1 { return end("\(j.name) stayed at \(now)") }
        if let sent = j.sent {
            if p.current == j.from {
                if Date().timeIntervalSince(sent) > 1.5 { end("\(j.name) stops at \(now) in this mode or with this lens") }
                return
            }
            if j.changed == nil { j.changed = Date(); job = j; return }
            if Date().timeIntervalSince(j.changed!) < 0.1 { return }
        }
        guard let target = choices(j.name, p).first(where: { label(j.name, $0) == j.target }),
              let t = order(j.name, target, p), let c = order(j.name, p.current, p) else { return end("\(j.name) cannot be reached from \(now)") }
        let dir = t > c ? 1 : -1
        if j.dir != 0 && dir != j.dir { return end("\(j.name): the camera skips \(j.target), it is at \(now)") }
        j.dir = dir; j.from = p.current; j.sent = Date(); j.changed = nil; j.steps += 1; job = j
        let r = try ptp(0x9207, [UInt32(code)], Data([UInt8(bitPattern: Int8(dir))]))
        if r.code != ptpOK && r.code != 0x2019 { end("The camera refused to change \(j.name)") }
    }
}
