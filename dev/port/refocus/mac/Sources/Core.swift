// Shared state, newest picture, long polls. Everything in Hub runs on Hub.q.
import Foundation

struct Setting { var v: String; var o: [String] = []; var rw: Int = 1
    var json: [String: Any] { ["v": v, "o": o, "rw": rw] } }

struct CamState {
    var camera = "ILCE-7M3", link = "demo"
    var size = [1024, 680], area = [0, 0, 1024, 680]
    var mode = "", movie = 0, rec = 0
    var recSince: Date? = nil
    var busy = "", battery = -1, min = -1, shots = -1
    var format = "", profile = "", log = "", lens = "", mm = -1
    var set: [String: Setting] = [:]
    var can: [String] = []
    var af = ""             // the camera's own focus result: search, ok, fail
    var why = ""            // plain words for the user (extra to LINK.md); "" = all is well

    var stable: [String: Any] {
        ["camera": camera, "link": link, "size": size, "area": area, "mode": mode, "movie": movie, "rec": rec, "busy": busy,
         "battery": battery, "min": min, "shots": shots, "format": format, "profile": profile, "log": log, "lens": lens, "mm": mm,
         "set": set.mapValues { $0.json }, "can": can, "af": af, "why": why]
    }
    mutating func setRec(_ on: Bool) {
        rec = on ? 1 : 0
        if !on { recSince = nil } else if recSince == nil { recSince = Date() }
    }
}

typealias Command = [String: String]

protocol CameraLink: AnyObject {
    func start(_ sink: Sink)
    func stop()
    /// reply(nil) = the camera took it; otherwise a short text for the user. Called on Hub.q.
    func command(_ c: Command, reply: @escaping (String?) -> Void)
}

/// What a link may do to the hub. A stopped link's sink goes dead, so late answers cannot leak into the next link.
final class Sink {
    unowned let hub: Hub
    let gen: Int
    init(_ hub: Hub, _ gen: Int) { self.hub = hub; self.gen = gen }
    func state(_ s: CamState) { hub.q.async { if self.gen == self.hub.gen { self.hub.setState(s) } } }
    func frame(_ jpeg: Data, time: Int) { hub.q.async { if self.gen == self.hub.gen { self.hub.newFrame(jpeg, time) } } }
    /// a photo has arrived on this device
    func photo(_ u: URL) { hub.q.async { if self.gen == self.hub.gen { self.hub.photos.append(u); if self.hub.photos.count > 4000 { self.hub.photos.removeFirst(2000); self.hub.photosCut += 2000 } } } }
    func why204(_ w: String) { hub.q.async { if self.gen == self.hub.gen { self.hub.noPicture(w) } } }
    /// true while a page is asking for pictures
    var wantsPictures: Bool { hub.q.sync { gen == hub.gen && Date().timeIntervalSince(hub.lastLiveAsk) < 3 } }
}

/// What happened, for finding faults: ~/Library/Logs/A7 Monitor.log (only the app with a window writes it; no pictures, no passwords).
enum LogFile {
    private static let q = DispatchQueue(label: "a7.log")
    private static var file: FileHandle? = nil
    private static let clock: DateFormatter = { let f = DateFormatter(); f.locale = Locale(identifier: "en_US_POSIX"); f.dateFormat = "yyyy-MM-dd HH:mm:ss.SSS"; return f }()
    static func open() {
        #if os(iOS)
        let u = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0].appendingPathComponent("A7 Monitor.log")
        #else
        let u = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Logs/A7 Monitor.log")
        #endif
        q.async {
            let m = FileManager.default
            if let n = (try? m.attributesOfItem(atPath: u.path))?[.size] as? Int, n > 2_000_000 {      // one older file is kept
                let old = u.deletingPathExtension().appendingPathExtension("old.log")
                try? m.removeItem(at: old); try? m.moveItem(at: u, to: old)
            }
            if !m.fileExists(atPath: u.path) { try? m.createDirectory(at: u.deletingLastPathComponent(), withIntermediateDirectories: true); m.createFile(atPath: u.path, contents: nil) }
            file = try? FileHandle(forWritingTo: u); _ = try? file?.seekToEnd()
        }
    }
    static func add(_ s: String) { let d = Date(); q.async { if let f = file { try? f.write(contentsOf: Data("\(clock.string(from: d)) \(s)\n".utf8)) } } }
}
func log(_ s: String) { FileHandle.standardError.write(Data((s + "\n").utf8)); LogFile.add(s) }
let startTime = Date()
func nowMS() -> Int { Int(Date().timeIntervalSince(startTime) * 1000) }

final class Waiter { var done = false; let after: Int; let fire: (Waiter) -> Void
    init(_ after: Int, _ fire: @escaping (Waiter) -> Void) { self.after = after; self.fire = fire } }

final class Hub {
    let q = DispatchQueue(label: "a7.hub")
    private(set) var gen = 0
    private(set) var link: CameraLink?
    var lastLiveAsk = Date.distantPast
    var whyNoFrame = "starting"
    private var state = CamState()
    private var stable = Data()
    // Numbers start high and from the clock, so a page that survives a restart of the app still gets newer ones.
    private var version = Int(Date().timeIntervalSince1970) * 10
    private var frameNo = Int(Date().timeIntervalSince1970) * 100
    private var frame: (Data, Int)? = nil
    private var liveWaiters: [Waiter] = [], stateWaiters: [Waiter] = []
    var onState: ((CamState) -> Void)?
    var photos: [URL] = [], photosCut = 0          // what arrived from the camera since the start; photosCut = how many the list has forgotten
    var photoCount: Int { photosCut + photos.count }
    func photos(from n: Int) -> [URL] { Array(photos.suffix(max(0, photoCount - n))) }
    var now: CamState { state }
    var onCam: (() -> Void)?                       // the sets
    var onFrame: ((Data) -> Void)?                 // the face finder
    var faces = "", facesAt = Date.distantPast     // X-Faces of LINK.md, "" = none found
    var knownFaces: String? { onFrame == nil ? nil : Date().timeIntervalSince(facesAt) < 0.6 ? faces : "" }

    func setLink(_ l: CameraLink, name: String) {
        q.async {
            self.link?.stop()
            self.gen += 1; self.link = l; self.frame = nil; self.whyNoFrame = "starting"
            var s = CamState(); s.link = name; s.why = "Connecting..."
            self.setState(s)
            l.start(Sink(self, self.gen))
        }
    }
    /// "off": the camera is gone, so its last picture must not be handed out any more
    func noPicture(_ why: String) { whyNoFrame = why; if why == "off" { frame = nil } }
    func setState(_ s: CamState) {
        let d = (try? JSONSerialization.data(withJSONObject: s.stable, options: [.sortedKeys])) ?? Data()
        state = s
        if d == stable { return }
        stable = d; version += 1
        if !s.why.isEmpty { log("state: \(s.why)") }
        let w = stateWaiters; stateWaiters = []
        w.forEach { $0.done = true; $0.fire($0) }
        onState?(s); onCam?()
    }
    func stateJSON() -> Data {
        var d = state.stable
        d["v"] = version
        d["rec_s"] = state.recSince.map { Int(Date().timeIntervalSince($0)) } ?? 0
        return (try? JSONSerialization.data(withJSONObject: d, options: [.sortedKeys])) ?? Data("{}".utf8)
    }
    func waitState(after: Int, _ answer: @escaping (Data) -> Void) {
        if after != version { answer(stateJSON()); return }
        let w = Waiter(after) { _ in answer(self.stateJSON()) }
        stateWaiters.append(w)
        q.asyncAfter(deadline: .now() + 4) {
            if !w.done { w.done = true; self.stateWaiters.removeAll { $0 === w }; w.fire(w) }
        }
    }
    func newFrame(_ jpeg: Data, _ time: Int) {
        frameNo += 1; frame = (jpeg, time)
        onFrame?(jpeg)
        let w = liveWaiters.filter { $0.after < frameNo }
        liveWaiters.removeAll { $0.after < frameNo }
        w.forEach { $0.done = true; $0.fire($0) }
    }
    /// answer(jpeg, number, time) or answer(nil) after one second
    func waitFrame(after: Int, _ answer: @escaping ((Data, Int, Int)?, String) -> Void) {
        lastLiveAsk = Date()
        // a number from the future (clock set back) counts as "give me anything"
        let n = after > frameNo + 100_000 ? 0 : after
        if let f = frame, frameNo > n { answer((f.0, frameNo, f.1), ""); return }
        let w = Waiter(n) { _ in answer(self.frame.map { ($0.0, self.frameNo, $0.1) }, self.whyNoFrame) }
        liveWaiters.append(w)
        q.asyncAfter(deadline: .now() + 1) {
            if !w.done { w.done = true; self.liveWaiters.removeAll { $0 === w }; answer(nil, self.whyNoFrame) }
        }
    }
    func command(_ c: Command, reply: @escaping (String?) -> Void) {
        guard let l = link else { reply("No camera link"); return }
        var answered = false
        let once: (String?) -> Void = { r in self.q.async { if !answered { answered = true; reply(r) } } }
        q.asyncAfter(deadline: .now() + 8) { if !answered { answered = true; reply("The camera did not answer") } }
        l.command(c, reply: once)
    }
}
