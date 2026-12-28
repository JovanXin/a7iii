// Photo sets (SETS.md): directs the camera through a series of photos and lets the stacking tool merge them.
// Published things live on Hub.q; the work itself runs on a thread of its own.
import Foundation
import ImageIO
import CoreGraphics
#if os(macOS)
import AppKit
#endif

struct Opt {
    let k, t, v: String; let o: [(String, String)]
    init(_ k: String, _ t: String, _ v: String, _ o: [(String, String)]) { self.k = k; self.t = t; self.v = v; self.o = o }
    init(_ k: String, _ t: String, _ v: String, _ o: [String], _ unit: String = "") { self.init(k, t, v, o.map { ($0, $0 + unit) }) }
    var json: [String: Any] { ["k": k, "t": t, "v": v, "o": o.map { [$0.0, $0.1] }] }
}
struct SetMode {
    let id, title, text: String
    var shoot = true, tap = false, ghost = "", least = 2, opt: [Opt] = [], again: [Opt] = []
}
private let stepOpt = Opt("step", "Step", "2", [("1", "Small"), ("2", "Medium"), ("3", "Large")])
private let perOpt = Opt("per", "Steps between photos", "1", ["1", "2", "3", "5", "8"])
private let looks = Opt("strength", "Look", "1", [("0.6", "Natural"), ("1", "Normal"), ("1.4", "Strong")])
private let edge = Opt("edge", "Edge", "medium", [("soft", "Soft"), ("medium", "Medium"), ("hard", "Hard")])
private let darker = Opt("stops", "Darker by", "0", [("0", "Automatic"), ("1", "1 EV"), ("2", "2 EV"), ("3", "3 EV")])
private let blend = Opt("blend", "Blend", "lighten", [("lighten", "Lighten"), ("darken", "Darken"), ("average", "Average"), ("screen", "Screen"), ("add", "Add")])
private let times = Opt("count", "How often", "0", [("0", "Automatic"), ("3", "3"), ("5", "5"), ("7", "7")])

let setModes: [SetMode] = [
    SetMode(id: "hdr", title: "HDR", text: "Bright sky and dark land in one picture.", least: 2,
            opt: [Opt("shots", "Photos", "5", ["3", "5", "7"]), Opt("step", "Apart", "2", ["1", "2", "3"], " EV"), looks], again: [looks]),
    SetMode(id: "focus", title: "Focus stack", text: "Sharp from front to back. Focus on the nearest thing, then start. Tripod.",
            opt: [Opt("shots", "Photos", "9", ["5", "9", "15", "25", "40"]), stepOpt, perOpt, Opt("dir", "Focus moves", "far", [("far", "Farther"), ("near", "Closer")])]),
    SetMode(id: "hdrstack", title: "Focus stack with HDR", text: "Sharp from front to back, with detail in the bright and the dark parts. Tripod.", least: 4,
            opt: [Opt("shots", "Focus positions", "5", ["3", "5", "9", "15"]), stepOpt, perOpt, looks], again: [looks]),
    SetMode(id: "nd", title: "Long exposure", text: "Smooth water and clouds in daylight, as with a grey filter. Tripod.",
            opt: [Opt("stops", "Filter", "4", [("2", "ND4, 4 photos"), ("3", "ND8, 8 photos"), ("4", "ND16, 16 photos"), ("5", "ND32, 32 photos"), ("6", "ND64, 64 photos")])]),
    SetMode(id: "clean", title: "Low noise", text: "Several photos become one with much less noise.", opt: [Opt("shots", "Photos", "8", ["4", "8", "16"])]),
    SetMode(id: "highres", title: "High resolution", text: "A larger picture with finer detail. Hold the camera in your hands, the tiny movements are needed.", least: 8,
            opt: [Opt("shots", "Photos", "12", ["8", "12", "16", "20"])], again: [Opt("scale", "Size", "0", [("0", "Automatic"), ("1.5", "1.5x"), ("2", "2x")])]),
    SetMode(id: "vanish", title: "Empty street", text: "People and cars that move disappear. Tripod.", least: 5,
            opt: [Opt("shots", "Photos", "12", ["7", "12", "20"]), Opt("pause", "Pause", "2", ["0", "1", "2", "5", "10"], " s")]),
    SetMode(id: "light", title: "Light trails", text: "Light painting, car lights, fireworks: all lights in one picture. Tripod.",
            opt: [Opt("shots", "Photos", "0", [("10", "10"), ("20", "20"), ("50", "50"), ("0", "Until I stop")])]),
    SetMode(id: "trails", title: "Star trails", text: "A night series without gaps in the trails. Tripod.", least: 3,
            opt: [Opt("shots", "Photos", "0", [("30", "30"), ("60", "60"), ("120", "120"), ("0", "Until I stop")]), Opt("comet", "Trails", "0", [("0", "Even"), ("1", "Fading")])],
            again: [Opt("comet", "Trails", "0", [("0", "Even"), ("1", "Fading")])]),
    SetMode(id: "gnd", title: "Graduated filter", text: "A darker sky, the land as it is.", opt: [darker, edge],
            again: [darker, edge, Opt("line", "Where", "", [("", "Automatic"), ("30", "30 %"), ("40", "40 %"), ("50", "50 %"), ("60", "60 %"), ("70", "70 %")]),
                    Opt("angle", "Tilt", "0", ["-15", "-10", "-5", "0", "5", "10", "15"], "°")]),
    SetMode(id: "pano", title: "Panorama", text: "Turn the camera a little for each photo and let a third overlap.", tap: true, ghost: "side"),
    SetMode(id: "double", title: "Multiple exposure", text: "2 to 9 photos laid over each other.", tap: true, ghost: "over", opt: [blend], again: [blend]),
    SetMode(id: "timelapse", title: "Time-lapse", text: "A film from photos at intervals, without flicker. ProRes for DaVinci Resolve.", least: 3,
            opt: [Opt("shots", "Photos", "120", [("60", "60"), ("120", "120"), ("300", "300"), ("600", "600"), ("0", "Until I stop")]),
                  Opt("every", "One every", "5", ["2", "3", "5", "10", "20", "30", "60"], " s"), Opt("fps", "Pictures per second", "24", ["24", "25", "30"])],
            again: [Opt("fps", "Pictures per second", "24", ["24", "25", "30"])]),
    SetMode(id: "motion", title: "Action", text: "The skater or bird several times in one picture. Take a burst with the camera, then merge it here.", shoot: false, least: 3, opt: [times], again: [times]),
    SetMode(id: "best", title: "Sharpest ones", text: "Copies the sharpest photos of a burst or a Pre-Capture series.", shoot: false,
            opt: [Opt("count", "Photos", "5", ["3", "5", "10"])]),
]

/// Ends a set early. stop = the user wanted it.
private struct Halt: Error { let why: String; var stop = false }

private struct Run {
    let id: Int, mode: SetMode
    var phase = "prepare", shot = 0, of = 0, part = 0.0, text = "", finish = false
    var json: [String: Any] { ["id": id, "mode": mode.id, "title": mode.title, "phase": phase, "shot": shot, "of": of, "part": part, "text": text, "finish": finish ? 1 : 0] }
}
private struct Done: Codable {
    var id = 0, mode = "", title = "", time = "", day = "", n = 0, w = 0, h = 0, text = "", bad = 0, film = 0
    var folder = "", photos: [String] = [], files: [String] = [], show = "", depth = "", used: [Int]? = nil
    var near: Int? = nil                                         // focus sets: 1 = the first photo is focused nearest, -1 = the last; nil = nobody knows
}

final class Sets {
    typealias Send = (String, String, Data, [String]) -> Void
    private let hub: Hub, tool: URL?
    private var version = Int(Date().timeIntervalSince1970) * 10, nextID = 1
    private var run: Run? = nil, done: [Done] = [], waiters: [Waiter] = [], wish = "", camWhy = "?"
    private var undo: [() throws -> Void] = []
    private var owed: [String: String] = [:], settling = false           // settings that are still to be put back, on Hub.q
    #if os(macOS)
    private var job: Process? = nil
    #endif
    private let small = DispatchQueue(label: "a7.small", qos: .userInitiated)

    init(_ hub: Hub) {
        self.hub = hub
        tool = Sets.findTool()
        hub.q.async {
            hub.onCam = { [unowned self] in let w = self.whyNot(nil); if w != self.camWhy { self.camWhy = w; self.bump() }; self.settle() }
            self.load()
        }
    }

    private static func findTool() -> URL? {
        #if os(macOS)
        let up = Bundle.main.bundleURL.deletingLastPathComponent().deletingLastPathComponent()
        let list = [ProcessInfo.processInfo.environment["A7_STACK"].map { URL(fileURLWithPath: $0) }, up.appendingPathComponent("stack-photos.sh"),
                    FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("a7iii-mods/stack-photos.sh")]
        return list.compactMap { $0 }.first { FileManager.default.isReadableFile(atPath: $0.path) }
        #else
        return nil
        #endif
    }

    // ------------------------------------------------------------ what the page sees (all on Hub.q)

    private func bump() { version += 1; let w = waiters; waiters = []; w.forEach { $0.done = true; $0.fire($0) } }

    /// why nothing can be shot at the moment; mode = nil: for any set
    private func whyNot(_ m: SetMode?) -> String {
        let s = hub.now
        if s.link == "wifi" || s.link == "mod" { return "By cable only: over Wi-Fi the photos stay in the camera. Merge them from the card." }
        if settling { return "Putting your settings back." }
        if s.rec == 1 { return "Not while recording." }
        if s.link != "demo" && s.movie == 1 { return "Turn the mode dial to P, A, S or M." }
        if !s.can.contains("photo") { return s.why.isEmpty ? "The camera takes no photos in this mode." : "No camera." }
        if let m = m, m.id == "focus" || m.id == "hdrstack", !s.can.contains("focus") { return "This connection cannot move the focus." }
        return ""
    }
    private func json(_ local: Bool) -> Data {
        var why = ""
        if tool == nil {
            #if os(macOS)
            why = "The stacking tool was not found. Keep the app in the folder a7iii-mods/app."
            #else
            why = "This device only takes and keeps the photos. Merge them on the Mac."
            #endif
        }
        var modes: [[String: Any]] = [], list: [[String: Any]] = []
        for m in setModes {
            let w = m.shoot ? whyNot(m) : "From finished photos."
            var x: [String: Any] = ["id": m.id, "title": m.title, "text": m.text, "why": w, "ghost": m.ghost]
            x["shoot"] = m.shoot && w.isEmpty ? 1 : 0; x["tap"] = m.tap ? 1 : 0; x["opt"] = m.opt.map { $0.json }
            modes.append(x)
        }
        for d in done.prefix(20) {
            let again: [Opt] = tool == nil ? [] : (setModes.first { $0.id == d.mode }?.again ?? [])
            var x: [String: Any] = ["id": d.id, "mode": d.mode, "title": d.title, "time": d.time, "n": d.n, "w": d.w, "h": d.h]
            x["text"] = d.text; x["bad"] = d.bad; x["film"] = d.film; x["depth"] = d.depth.isEmpty ? 0 : 1; x["opt"] = again.map { $0.json }
            x["refocus"] = ["jpg", "png", "json"].allSatisfy { refocus(d, $0) != nil } ? 1 : 0; x["near"] = d.near ?? 0
            list.append(x)
        }
        let running: Any = run?.json ?? NSNull()
        #if os(iOS)
        let mac = 0                                              // no Finder and no folder window there
        #else
        let mac = local ? 1 : 0
        #endif
        let o: [String: Any] = ["v": version, "merge": tool == nil ? 0 : 1, "why": why, "local": mac, "modes": modes, "run": running, "done": list]
        return (try? JSONSerialization.data(withJSONObject: o, options: [.sortedKeys])) ?? Data("{}".utf8)
    }

    /// While the app directs the camera, nobody else may.
    func blocks(_ c: Command) -> String? {
        guard let r = run, r.phase != "merge" else { return nil }
        if r.phase == "wait" && c["c"] != "photo" && c["c"] != "rec" { return nil }
        return "A photo set is running"
    }

    func serve(_ q: Request, local: Bool, _ send: @escaping Send) {
        let id = Int(q.query["id"] ?? "") ?? -1, d = done.first { $0.id == id }
        func no() { send("404 Not Found", "", Data(), []) }
        switch (q.method, q.path) {
        case ("GET", "/api/lab/state"):
            let after = Int(q.query["after"] ?? "0") ?? 0
            if after != version { return send("200 OK", "application/json", json(local), []) }
            let w = Waiter(after) { _ in send("200 OK", "application/json", self.json(local), []) }
            waiters.append(w)
            hub.q.asyncAfter(deadline: .now() + 4) { if !w.done { w.done = true; self.waiters.removeAll { $0 === w }; w.fire(w) } }
        case ("POST", "/api/lab/do"):
            let why = command(formDecode(String(decoding: q.body, as: UTF8.self)), local)
            var answer: [String: Any] = ["ok": why == nil ? 1 : 0]
            if let w = why { answer["why"] = w }
            send("200 OK", "application/json", (try? JSONSerialization.data(withJSONObject: answer)) ?? Data(), [])
        case ("GET", "/api/lab/picture"):
            guard let d = d, !d.show.isEmpty, d.film == 0 else { return no() }
            let u = URL(fileURLWithPath: d.show)
            if let w = Int(q.query["w"] ?? "") { return shrink(u, w, send) }
            let name = u.lastPathComponent.filter { $0.isASCII && $0 != "\"" && $0 != "\\" }
            small.async {
                let b = try? Data(contentsOf: u)
                self.hub.q.async { b == nil ? no() : send("200 OK", "image/jpeg", b!, ["Content-Disposition: attachment; filename=\"\(name)\""]) }
            }
        case ("GET", "/api/lab/photo"):
            guard let d = d, let i = Int(q.query["i"] ?? ""), d.photos.indices.contains(i) else { return no() }
            shrink(URL(fileURLWithPath: d.photos[i]), Int(q.query["w"] ?? "") ?? 320, send)
        case ("GET", "/api/lab/depth"):
            guard let d = d, !d.depth.isEmpty, let b = try? Data(contentsOf: URL(fileURLWithPath: d.depth)) else { return no() }
            send("200 OK", "image/png", b, [])
        case ("GET", "/api/lab/refocus"):
            let kind = q.query["f"] ?? ""
            guard let d = d, let u = refocus(d, kind), let b = try? Data(contentsOf: u) else { return no() }
            send("200 OK", ["jpg": "image/jpeg", "png": "image/png"][kind] ?? "application/json", b, [])
        default: no()
        }
    }
    /// for "Refocus" the stacking tool puts three small files beside depth.png: depth_refocus.jpg, .png and .json
    private func refocus(_ d: Done, _ kind: String) -> URL? {
        guard !d.depth.isEmpty, ["jpg", "png", "json"].contains(kind) else { return nil }
        let u = URL(fileURLWithPath: (d.depth as NSString).deletingPathExtension + "_refocus." + kind)
        return FileManager.default.isReadableFile(atPath: u.path) ? u : nil
    }
    private func shrink(_ u: URL, _ w: Int, _ send: @escaping Send) {
        small.async {
            var b: Data? = nil
            autoreleasepool {
                let o: [CFString: Any] = [kCGImageSourceCreateThumbnailFromImageAlways: true, kCGImageSourceCreateThumbnailWithTransform: true,
                                          kCGImageSourceThumbnailMaxPixelSize: Swift.max(16, Swift.min(w, 12000)), kCGImageSourceShouldCacheImmediately: true]
                if let s = CGImageSourceCreateWithURL(u as CFURL, nil), let i = CGImageSourceCreateThumbnailAtIndex(s, 0, o as CFDictionary) { b = jpegData(i, 0.88) }
            }
            self.hub.q.async { b == nil ? send("404 Not Found", "", Data(), []) : send("200 OK", "image/jpeg", b!, []) }
        }
    }

    /// nil = done; on Hub.q
    private func command(_ c: Command, _ local: Bool) -> String? {
        let id = Int(c["id"] ?? "") ?? -1
        switch c["c"] {
        case "start":
            guard let m = setModes.first(where: { $0.id == c["mode"] }), m.shoot else { return "Unknown set" }
            if run != nil { return "A set is already running" }
            let w = whyNot(m); if !w.isEmpty { return w }
            var o: [String: String] = [:]
            for x in m.opt { let v = c[x.k] ?? x.v; if !x.o.contains(where: { $0.0 == v }) { return "\(x.t): not one of the choices" }; o[x.k] = v }
            begin(m) { try self.shoot(m, o) }
        case "next", "finish":
            guard let r = run, r.phase != "merge", c["c"] != "next" || r.phase == "wait" else { return "No set is waiting" }
            if c["c"] == "finish" && !r.finish { return "Not enough photos yet" }
            wish = c["c"]!
        case "stop":
            if run == nil { return "No set is running" }
            wish = "stop"
            #if os(macOS)
            job?.terminate()
            #endif
        case "again":
            guard let d = done.first(where: { $0.id == id }), let m = setModes.first(where: { $0.id == d.mode }) else { return "This set is gone" }
            if run != nil { return "A set is already running" }
            if tool == nil { return "Merging needs the Mac" }
            var p = Array(d.photos.enumerated())
            if let a = Int(c["from"] ?? ""), let b = Int(c["to"] ?? "") { p = p.filter { $0.offset >= Swift.min(a, b) && $0.offset <= Swift.max(a, b) } }
            if p.isEmpty { return "No photos in that range" }
            var o: [String: String] = [:]
            for x in m.again { let v = c[x.k] ?? x.v; if !x.o.contains(where: { $0.0 == v }) { return "\(x.t): not one of the choices" }; o[x.k] = v }
            var n = Done(); n.mode = d.mode; n.title = d.title; n.folder = d.folder; n.photos = d.photos; n.used = p.count < d.photos.count ? p.map { $0.offset } : nil; n.near = d.near
            begin(m) { try self.merge(m, p.map { $0.element }, o, n) }
        #if os(macOS)
        case "open":
            guard local else { return "Only on the Mac" }
            guard let m = setModes.first(where: { $0.id == c["mode"] }) else { return "Unknown set" }
            if run != nil { return "A set is already running" }
            if tool == nil { return "The stacking tool was not found" }
            var o: [String: String] = [:]
            for x in m.opt where Sets.flags[x.k] != nil { let v = c[x.k] ?? x.v; if x.o.contains(where: { $0.0 == v }) { o[x.k] = v } }
            if m.id == "nd" { o["stops"] = nil }             // all photos that were chosen
            DispatchQueue.main.async { self.choose(m, o) }
        case "show":
            guard local, let d = done.first(where: { $0.id == id }) else { return "Only on the Mac" }
            let u = (d.files.isEmpty ? [d.folder] : d.files).map { URL(fileURLWithPath: $0) }
            DispatchQueue.main.async { NSWorkspace.shared.activateFileViewerSelecting(u) }
        #endif
        default: return "Only on the Mac"
        }
        return nil
    }

    // ------------------------------------------------------------ the thread that does the work

    private func begin(_ m: SetMode, _ work: @escaping () throws -> Void) {
        run = Run(id: nextID, mode: m); nextID += 1; wish = ""; undo = []; bump()
        let awake = ProcessInfo.processInfo.beginActivity(options: [.userInitiated, .idleSystemSleepDisabled], reason: "Photo set")
        let t = Thread {
            do { try work() } catch let h as Halt { self.failed(h.why.isEmpty ? "Stopped." : h.why) } catch { self.failed("\(error.localizedDescription)") }
            PhotoPlace.folder = nil
            ProcessInfo.processInfo.endActivity(awake)
            self.hub.q.async { self.run = nil; self.bump() }
        }
        t.stackSize = 1 << 20; t.start()
    }
    /// a set that never got as far as a result: say why in the list
    private func failed(_ why: String) {
        hub.q.sync { guard let r = run else { return }; var d = Done(); d.id = r.id; d.mode = r.mode.id; d.title = r.mode.title; d.bad = 1; d.text = why; stamp(&d); add(d) }
    }
    private func stamp(_ d: inout Done) {
        let f = DateFormatter(); f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "HH:mm"; d.time = f.string(from: Date()); f.dateFormat = "yyyy-MM-dd HH.mm.ss.SSS"; d.day = f.string(from: Date())
    }
    private func add(_ d: Done) { done.removeAll { $0.id == d.id }; done.insert(d, at: 0); if done.count > 40 { done.removeLast() }; bump() }

    private var cam: CamState { hub.q.sync { hub.now } }
    private var arrived: Int { hub.q.sync { hub.photoCount } }
    private func wished() throws -> String {
        let w = hub.q.sync { () -> String in let w = wish; if w != "stop" { wish = "" }; return w }
        if w == "stop" { throw Halt(why: "", stop: true) }
        return w
    }
    private func tell(_ f: @escaping (inout Run) -> Void) { hub.q.async { if var r = self.run { f(&r); self.run = r; self.bump() } } }

    /// true as soon as the condition holds, false when the time is over; ends with Halt when the user stops
    @discardableResult
    private func wait(_ s: Double, _ cond: () -> Bool = { false }) throws -> Bool {
        let end = Date().addingTimeInterval(s)
        while true {
            if cond() { return true }
            if hub.q.sync(execute: { wish == "stop" }) { throw Halt(why: "", stop: true) }
            let left = end.timeIntervalSinceNow
            if left <= 0 { return false }
            Thread.sleep(forTimeInterval: Swift.min(0.02, left))
        }
    }
    private func camera(_ c: Command) throws {
        let sem = DispatchSemaphore(value: 0); var r: String? = nil
        hub.q.async { self.hub.command(c) { r = $0; sem.signal() } }
        sem.wait()
        if let w = r { throw Halt(why: w + ".") }
    }
    private func put(_ n: String, _ v: String) throws {
        if cam.set[n]?.v == v { return }
        try camera(["c": "set", "n": n, "v": v])
        if try !wait(14, { self.cam.set[n]?.v == v }) { throw Halt(why: "The camera stayed at \(self.cam.set[n]?.v ?? "?") instead of \(v).") }
        try wait(0.15)
    }

    static func seconds(_ v: String) -> Double? {
        if v.hasPrefix("1/") { return Double(v.dropFirst(2)).map { 1 / $0 } }
        return v.hasSuffix("\"") ? Double(v.dropLast()) : nil
    }
    private var perShot = 0       // files of one photo, 2 with RAW+JPEG; known after the first one

    private func photo() throws -> [String] {
        let before = arrived, t = Sets.seconds(cam.set["shutter"]?.v ?? "") ?? 1
        try camera(["c": "photo", "half": "0"])
        if try !wait(t * 2 + 20, { self.arrived > before }) {
            throw Halt(why: "No photo came over the cable. Is there a card in the camera, and does it save photos to the computer too (PC Remote settings)?")
        }
        if perShot > 0 { try wait(12, { self.arrived >= before + self.perShot }) }
        else {
            var seen = arrived, since = Date()                                   // the second file of RAW+JPEG follows at once
            try wait(12, { let n = self.arrived; if n != seen { seen = n; since = Date() }; return self.cam.busy != "writing" && Date().timeIntervalSince(since) > 0.6 })
            perShot = arrived - before
        }
        return hub.q.sync { hub.photos(from: before).map { $0.path } }
    }

    /// Puts a setting back at the end of the set. If the camera is gone by then, or the app was closed, as soon as it is connected again.
    private func back(_ n: String, _ v: String) {
        hub.q.sync { owed[n] = v; keepOwed() }
        undo.append { try self.put(n, v); self.hub.q.sync { self.owed[n] = nil; self.keepOwed() } }
    }
    private var owedFile: URL { photoFolder().appendingPathComponent(".put-back.json") }
    private func keepOwed() {
        if owed.isEmpty { try? FileManager.default.removeItem(at: owedFile) } else { try? JSONEncoder().encode(owed).write(to: owedFile, options: .atomic) }
    }
    private func settle() {
        let s = hub.now
        guard run == nil, !settling, !owed.isEmpty, s.link == "usb" || s.link == "demo", s.can.contains("photo") else { return }
        settling = true; wish = ""; bump()
        Thread.detachNewThread {
            for (n, v) in self.hub.q.sync(execute: { self.owed }) {
                do { try self.put(n, v) } catch { if !self.cam.can.contains("photo") { continue } }      // gone again: next time; not possible in this mode: leave it
                self.hub.q.sync { self.owed[n] = nil }
            }
            self.hub.q.async { self.settling = false; self.keepOwed(); self.bump() }
        }
    }

    /// Focuses once, then holds the focus for the whole set.
    private func holdFocus() throws {
        let s = cam
        guard let f = s.set["focus"], f.rw == 1, f.v != "MF", f.o.contains("MF") else { return }
        tell { $0.text = "Focusing" }
        if s.can.contains("af") {
            try camera(["c": "af", "on": "1"]); undo.append { try self.camera(["c": "af", "on": "0"]) }
            try wait(0.4); try wait(1.6, { ["ok", "fail"].contains(self.cam.af) })
            undo.removeLast(); try camera(["c": "af", "on": "0"])
        }
        back("focus", f.v)
        try put("focus", "MF")
    }

    /// The exposures of a bracket: which setting, and its values from dark to bright.
    private func bracket(_ n: Int, _ step: Double) throws -> (String, [String]) {
        let s = cam, off = (0..<n).map { (Double($0) - Double(n - 1) / 2) * step }
        var name = "", vals: [String] = []
        func pick(_ o: [(String, Double)], _ goal: (Double) -> Double) {
            for x in off { if let b = o.min(by: { abs($0.1 - goal(x)) < abs($1.1 - goal(x)) }), !vals.contains(b.0) { vals.append(b.0) } }
        }
        if s.mode == "M" || s.link == "demo", let p = s.set["shutter"], p.rw != 0, let now = Sets.seconds(p.v) {
            if s.set["iso"]?.v == "AUTO" { throw Halt(why: "Set ISO to a fixed number first. With ISO AUTO all photos would come out equally bright.") }
            name = "shutter"; pick(p.o.compactMap { v in Sets.seconds(v).map { (v, log2($0)) } }) { log2(now) + $0 }
        } else if let p = s.set["ev"], p.rw != 0, let now = Double(p.v) {
            name = "ev"; pick(p.o.compactMap { v in Double(v).map { (v, $0) } }) { now + $0 }
        }
        if vals.count < Swift.min(3, n) { throw Halt(why: "The camera cannot change the exposure far enough here. Turn the mode dial to M and choose a time in the middle, for example 1/60.") }
        let old = s.set[name]!.v
        back(name, old)
        return (name, vals)
    }

    private func newFolder(_ title: String) throws -> URL {
        let f = DateFormatter(); f.locale = Locale(identifier: "en_US_POSIX"); f.dateFormat = "yyyy-MM-dd HH.mm"
        let base = "\(f.string(from: Date())) \(title)", fm = FileManager.default
        var u = photoFolder().appendingPathComponent(base), i = 2
        while fm.fileExists(atPath: u.path) { u = photoFolder().appendingPathComponent("\(base) \(i)"); i += 1 }
        do { try fm.createDirectory(at: u.appendingPathComponent("photos"), withIntermediateDirectories: true) }
        catch { throw Halt(why: "Cannot create a folder in Pictures/A7 Monitor.") }
        return u
    }

    private func shoot(_ m: SetMode, _ o: [String: String]) throws {
        let folder = try newFolder(m.title)
        PhotoPlace.folder = folder.appendingPathComponent("photos")
        DemoScene.set = m.id; defer { DemoScene.set = "" }                    // for the pretend cameras
        perShot = 0
        var got: [String] = [], groups = 0, of = 0, halt: Halt? = nil
        let n = { (k: String) in Int(o[k] ?? "") ?? 0 }
        func take(_ what: String) throws {
            try wait(0)
            tell { $0.phase = "shoot"; $0.shot = groups + 1; $0.of = of; $0.part = of > 0 ? Double(groups) / Double(of) : -1; $0.text = what
                   $0.finish = groups >= m.least && (m.tap || of == 0 || groups < of) }
            got += try photo(); groups += 1
        }
        func enough() throws -> Bool { try wished() == "finish" && groups >= m.least }
        do {
            if m.id != "motion" && m.id != "double" && m.id != "highres" { try holdFocus() }
            switch m.id {
            case "hdr", "gnd":
                let (name, vals) = try bracket(m.id == "gnd" ? 3 : n("shots"), m.id == "gnd" ? 2 : Double(n("step")))
                of = vals.count
                for v in vals { try put(name, v); try take(name == "ev" ? "\(v) EV" : v); if try enough() { break } }
            case "focus", "hdrstack":
                let by = n("step") * (o["dir"] == "near" ? -1 : 1), per = Swift.max(1, n("per"))
                var moved = 0
                func move(_ k: Int) throws { for _ in 0..<abs(k) { try camera(["c": "focus", "by": String(k > 0 ? by : -by)]); moved += k > 0 ? 1 : -1; try wait(0.12 + 0.08 * Double(abs(by))) } }
                undo.append { try move(-moved) }
                let b = m.id == "hdrstack" ? try bracket(3, 2) : ("", [""])
                of = n("shots") * b.1.count
                stack: for i in 0..<n("shots") {
                    if i > 0 { try move(per); try wait(0.25) }
                    for v in b.1 { if !v.isEmpty { try put(b.0, v) }; try take("Focus position \(i + 1) of \(n("shots"))" + (v.isEmpty ? "" : ", \(v)")) }
                    if try enough() { break stack }
                }
            case "pano", "double":
                let most = m.id == "pano" ? 12 : 9
                while groups < most {
                    try take("Photo \(groups + 1)")
                    if groups == most { break }
                    tell { $0.phase = "wait"; $0.shot = groups; $0.of = 0; $0.part = -1; $0.finish = groups >= m.least
                           $0.text = m.id == "pano" ? "\(groups) taken. Turn the camera until the faded part fits, then the next photo." : "\(groups) taken. Line up the next one." }
                    var w = ""
                    while w.isEmpty { try wait(0.05); w = try wished() }
                    if w == "finish" { break }
                }
            default:
                of = m.id == "nd" ? 1 << n("stops") : n("shots")
                let pause = Double(o["pause"] ?? "") ?? 0, every = Double(o["every"] ?? "") ?? 0, start = Date()
                while of == 0 || groups < of {
                    try take(of == 0 ? "Photo \(groups + 1)" : "Photo \(groups + 1) of \(of)")
                    if try enough() { break }
                    if of == 0 || groups < of {
                        let next = every > 0 ? start.addingTimeInterval(Double(groups) * every).timeIntervalSinceNow : pause
                        if next > 0 {
                            tell { $0.shot = groups; $0.part = of > 0 ? Double(groups) / Double(of) : -1; $0.finish = groups >= m.least }
                            let more = Date().addingTimeInterval(next)
                            var end = false
                            while more.timeIntervalSinceNow > 0 { try wait(Swift.min(0.1, Swift.max(0, more.timeIntervalSinceNow))); if try enough() { end = true; break } }
                            if end { break }
                        }
                    }
                }
            }
        } catch let h as Halt { halt = h }
        // everything back as it was, also after a stop or a mistake
        hub.q.sync { wish = "" }
        tell { $0.phase = "prepare"; $0.text = "Putting the settings back"; $0.finish = false }
        var left: [String] = []
        for u in undo.reversed() { do { try u() } catch let h as Halt { left.append(h.why) } catch {} }
        PhotoPlace.folder = nil
        var d = Done(); d.mode = m.id; d.title = m.title; d.folder = folder.path; d.photos = got
        if ["focus", "hdrstack"].contains(m.id) { d.near = o["dir"] == "near" ? -1 : 1 }
        let extra = left.isEmpty ? "" : hub.q.sync { owed.isEmpty } ? " Please check the camera's settings: \(left[0])" : " Your settings are put back as soon as the camera is connected again."
        if got.isEmpty { try? FileManager.default.removeItem(at: folder); throw Halt(why: (halt?.why ?? "No photos.") + extra) }
        if let h = halt, h.stop || groups < m.least || !h.why.isEmpty {
            hub.q.sync { d.id = run?.id ?? 0; d.bad = 1; d.n = groups; stamp(&d); d.text = (h.stop ? "Stopped." : h.why) + " \(groups) photo\(groups == 1 ? "" : "s") kept in \(self.short(folder.path))." + extra; save(d); add(d) }
            return
        }
        try merge(m, got, o, d, extra)
    }

    private func short(_ p: String) -> String {
        let home = NSHomeDirectory(); return p.hasPrefix(home + "/") ? String(p.dropFirst(home.count + 1)) : p
    }

    // ------------------------------------------------------------ merging

    /// option of a set -> option of the stacking tool; "" and "0" mean: leave it to the tool
    static let flags = ["strength": "--strength", "edge": "--edge", "stops": "--stops", "line": "--line", "angle": "--angle", "scale": "--scale",
                        "blend": "--blend", "count": "--count", "comet": "--comet", "fps": "--fps"]

    private func merge(_ m: SetMode, _ photos: [String], _ o: [String: String], _ base: Done, _ extra: String = "") throws {
        var d = base
        let groups = perGroup(photos)
        func finish(_ bad: Int, _ text: String) { hub.q.sync { d.id = run?.id ?? 0; d.bad = bad; d.n = groups; stamp(&d); d.text = text + extra; save(d); add(d) } }
        #if os(macOS)
        guard let tool = tool else { return finish(1, "The photos are in \(short(d.folder)). The stacking tool was not found.") }
        tell { $0.phase = "merge"; $0.part = -1; $0.text = "Merging \(groups) photos"; $0.finish = false; $0.shot = groups; $0.of = groups }
        if d.folder.isEmpty { let u = try newFolder(m.title); try? FileManager.default.removeItem(at: u.appendingPathComponent("photos")); d.folder = u.path }
        var args = [tool.path, m.id] + photos + ["--out", d.folder, "--app"]
        for (k, v) in o.sorted(by: { $0.key < $1.key }) where !v.isEmpty && !(v == "0" && k != "angle") && !(m.id == "nd") {
            guard let f = Sets.flags[k] else { continue }
            args += k == "comet" ? [f] : [f, v]
        }
        let p = Process(), out = Pipe(), err = Pipe()
        p.executableURL = URL(fileURLWithPath: "/bin/bash"); p.arguments = args; p.standardOutput = out; p.standardError = err
        p.standardInput = FileHandle.nullDevice
        var wrong = Data(); let wl = NSLock()
        err.fileHandleForReading.readabilityHandler = { h in let b = h.availableData; wl.lock(); wrong.append(b); if wrong.count > 8000 { wrong.removeFirst(wrong.count - 8000) }; wl.unlock() }
        defer { err.fileHandleForReading.readabilityHandler = nil }
        do { try p.run() } catch { return finish(1, "The stacking tool did not start.") }
        hub.q.sync { job = p; if wish == "stop" { p.terminate() } }
        var buf = Data(), result: [String: Any]? = nil, last = Date.distantPast
        while true {
            let b = out.fileHandleForReading.availableData
            if b.isEmpty { break }
            buf.append(b)
            while let nl = buf.firstIndex(of: 10) {
                let line = buf[buf.startIndex..<nl]; buf = Data(buf[(nl + 1)...])
                guard let j = (try? JSONSerialization.jsonObject(with: line)) as? [String: Any] else { continue }
                if j["done"] != nil || j["error"] != nil { result = j }
                else if Date().timeIntervalSince(last) > 0.15, let t = j["text"] as? String {
                    last = Date(); let part = (j["part"] as? NSNumber)?.doubleValue ?? -1
                    tell { $0.text = t; $0.part = part }
                }
            }
        }
        p.waitUntilExit()
        let stopped = hub.q.sync { () -> Bool in job = nil; return wish == "stop" }
        let kept = "The photos are in \(short(photos.first.map { ($0 as NSString).deletingLastPathComponent } ?? d.folder))."
        if stopped { return finish(1, "Stopped. " + kept) }
        guard let r = result, let files = r["done"] as? [String], let show = r["show"] as? String ?? files.first else {
            wl.lock(); if !wrong.isEmpty { log("stack: " + String(decoding: wrong, as: UTF8.self)) }; wl.unlock()
            return finish(1, ((result?["error"] as? String) ?? "Merging did not work.") + " " + kept)
        }
        d.files = files; d.show = show; d.depth = r["depth"] as? String ?? ""
        d.film = ["mov", "mp4"].contains((show as NSString).pathExtension.lowercased()) ? 1 : 0
        if d.film == 0, let s = CGImageSourceCreateWithURL(URL(fileURLWithPath: show) as CFURL, nil), let q = CGImageSourceCopyPropertiesAtIndex(s, 0, nil) as? [CFString: Any] {
            d.w = q[kCGImagePropertyPixelWidth] as? Int ?? 0; d.h = q[kCGImagePropertyPixelHeight] as? Int ?? 0
            if (q[kCGImagePropertyOrientation] as? Int ?? 1) > 4 { swap(&d.w, &d.h) }
        }
        let names = files.map { ($0 as NSString).lastPathComponent }
        let list = names.count > 3 ? "\(names.count) files" : names.joined(separator: " and ")
        let notes = (r["notes"] as? [String] ?? []).joined(separator: " ")
        finish(0, "\(list), in \(short(d.folder))." + (notes.isEmpty ? "" : " " + notes))
        #else
        finish(0, "\(groups) photos kept. Merge them on the Mac.")
        #endif
    }
    /// RAW+JPEG of one photo count once
    private func perGroup(_ p: [String]) -> Int { Set(p.map { ($0 as NSString).deletingPathExtension }).count }

    #if os(macOS)
    /// menu "Merge Photos"
    func open(_ id: String) { hub.q.async { _ = self.command(["c": "open", "mode": id], true) } }
    private func choose(_ m: SetMode, _ o: [String: String]) {
        let p = NSOpenPanel()
        p.message = "Photos for \(m.title), or the folder they are in"; p.prompt = "Merge"
        p.allowsMultipleSelection = true; p.canChooseDirectories = true; p.canChooseFiles = true
        p.begin { r in
            if r != .OK { return }
            self.take(p.urls, m, o)
        }
    }
    func take(_ urls: [URL], _ m: SetMode, _ o: [String: String]) {
        var list: [String] = []
        for u in urls {
            var dir: ObjCBool = false
            if FileManager.default.fileExists(atPath: u.path, isDirectory: &dir), dir.boolValue {
                let inside = (try? FileManager.default.contentsOfDirectory(at: u, includingPropertiesForKeys: nil, options: .skipsHiddenFiles)) ?? []
                list += inside.map { $0.path }.filter { ["jpg", "jpeg", "arw", "tif", "tiff", "png", "heic"].contains(($0 as NSString).pathExtension.lowercased()) }.sorted()
            } else { list.append(u.path) }
        }
        hub.q.async {
            if self.run != nil { return }
            var d = Done(); d.mode = m.id; d.title = m.title; d.photos = list
            if list.isEmpty { d.id = self.nextID; self.nextID += 1; d.bad = 1; d.text = "No photos there."; self.stamp(&d); return self.add(d) }
            self.begin(m) { try self.merge(m, list, o, d) }
        }
    }
    #endif

    // ------------------------------------------------------------ the list survives a restart

    private func save(_ d: Done) {
        if d.folder.isEmpty { return }
        let e = JSONEncoder(); e.outputFormatting = [.prettyPrinted, .sortedKeys]
        try? e.encode(d).write(to: URL(fileURLWithPath: d.folder).appendingPathComponent("set-\(d.day.replacingOccurrences(of: " ", with: "_")).json"))
    }
    private func load() {
        let fm = FileManager.default
        var found: [Done] = []
        for u in (try? fm.contentsOfDirectory(at: photoFolder(), includingPropertiesForKeys: nil, options: .skipsHiddenFiles)) ?? [] {
            for f in (try? fm.contentsOfDirectory(atPath: u.path)) ?? [] where f.hasPrefix("set-") && f.hasSuffix(".json") {
                if let b = try? Data(contentsOf: u.appendingPathComponent(f)), let d = try? JSONDecoder().decode(Done.self, from: b),
                   d.bad == 1 || fm.fileExists(atPath: d.show) { found.append(d) }
            }
        }
        if let b = try? Data(contentsOf: owedFile), let o = try? JSONDecoder().decode([String: String].self, from: b) { owed = o }
        for var d in found.sorted(by: { $0.day < $1.day }).suffix(20) { d.id = nextID; nextID += 1; d.depth = fm.fileExists(atPath: d.depth) ? d.depth : ""; done.insert(d, at: 0) }
        bump()
    }
}
