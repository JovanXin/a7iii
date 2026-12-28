// Loading a pack, and reading the logs: starts the loader through macOS's own password window and follows what it writes.
// The app never stops a loader, never sees the password, and sends nothing to the camera itself.
import Foundation
import SwiftUI

/// How a load ended, ready to be shown.
struct Outcome: Equatable {
    enum Kind: Equatable { case good, bad, unsure }
    var state = "", why = "", detail = ""
    var steps: [String] = [], notes: [String] = []

    var kind: Kind {
        switch state {
        case "INSTALLED", "LOGS": return .good
        case "UNKNOWN": return .unsure
        default: return .bad
        }
    }
    var sentence: String {
        switch state {
        case "INSTALLED": return "The mods are in the camera."
        case "NOT INSTALLED": return "The mods are not in the camera."
        case "UNKNOWN": return "It is not certain that the mods are in the camera."
        case "LOGS": return "The logs are on your Mac."
        case "NO LOGS": return "There are no logs."
        default: return "Nothing was sent to the camera."
        }
    }
}

@MainActor @Observable final class Loader {
    enum Job: Equatable { case load(Pack), logs }
    enum Phase: Equatable { case idle, preparing(String), password, running, done(Outcome) }
    struct Line: Identifiable, Equatable { var id: Int; var text: String }
    struct Progress: Equatable { var text: String; var share: Double? }

    private(set) var job: Job?
    private(set) var phase = Phase.idle
    private(set) var lines: [Line] = []
    private(set) var progress: Progress?
    private(set) var lastNews = Date()
    var cancelled = false      // macOS's password window was closed: a word on the checklist, no page of its own

    @ObservationIgnored unowned let model: AppModel
    @ObservationIgnored private var awake: NSObjectProtocol?
    init(_ m: AppModel) { model = m }

    var busy: Bool { switch phase { case .idle, .done: return false; default: return true } }
    /// The loader itself may be at work, so closing the app needs a word.
    var atWork: Bool { phase == .password || phase == .running }
    var outcome: Outcome? { if case .done(let o) = phase { return o }; return nil }

    func dismiss() { if !busy { phase = .idle; job = nil; lines = []; progress = nil } }

    func start(_ j: Job) {
        guard !busy else { return }
        job = j; lines = []; progress = nil; cancelled = false; lastNews = Date(); phase = .preparing("Getting ready")
        stayAwake(true)
        Task { end(await run(j)) }
    }

    /// nil: the password window was closed, nothing happened.
    private func run(_ j: Job) async -> Outcome? {
        do {
            if case .load(let p) = j, p.id == Pack.my, model.needsBuild || !model.overview.myExists {
                phase = .preparing("Making your pack")
                if let t = await model.build() { return Outcome(state: "STOPPED", why: "Your pack could not be made. " + t.text, detail: t.detail, steps: t.steps) }
            }
            if !model.camera.disks.isEmpty {
                phase = .preparing("Putting the camera's memory card away")
                try await model.camera.unmount()
            }
            phase = .preparing("Getting ready")
            let out = try Self.newFile(j == .logs ? "logs" : "load")
            guard let b = model.backend else { throw Trouble(text: "The mods folder is missing.") }
            let a: J
            switch j {
            case .load(let p): a = try await b.call("load-command", [p.id, out])
            case .logs: a = try await b.call("logs-command", [out])
            }
            guard let command = a["command"].text, !command.isEmpty else { throw Trouble(text: "The setup tool did not say how to load.") }
            let runner = try Self.startRunner(command, a["prompt"].text ?? "A7 Mods needs your Mac password to take over the camera's USB connection.", out)
            remember(out, runner.pid, j)
            phase = .password
            defer { remember(nil, 0, j) }
            return await follow(out, runner)
        } catch let t as Trouble {
            return Outcome(state: "STOPPED", why: t.text, detail: t.detail, steps: t.steps)
        } catch {
            return Outcome(state: "STOPPED", why: "This did not work.", detail: "\(error)")
        }
    }

    private func end(_ o: Outcome?) {
        stayAwake(false)
        progress = nil
        if let o {
            log("result: \(o.state) \(o.why)\(o.detail.isEmpty ? "" : " [\(o.detail)]")")
            phase = .done(o)
        } else {
            log("the password window was closed")
            cancelled = true; phase = .idle; job = nil; lines = []
        }
        model.afterLoad(o)
    }

    // MARK: the root call
    /// What is started: macOS's own password window around the command, or the stand-in of a test with the same two arguments.
    static func rootCall(_ command: String, _ prompt: String, standIn: String? = Env.rootRunner) -> (program: String, arguments: [String]) {
        if let r = standIn { return (r, [command, prompt]) }
        return ("/usr/bin/osascript", ["-e", "on run argv", "-e", "do shell script (item 1 of argv) with prompt (item 2 of argv) with administrator privileges", "-e", "end run", command, prompt])
    }
    final class Running { let pid: pid_t; var code: Int32?; init(_ p: pid_t) { pid = p } }

    private static func startRunner(_ command: String, _ prompt: String, _ out: String) throws -> Running {
        guard Env.rootRunner != nil || !Env.pretend else { throw Trouble(text: "A test may not open the password window.") }
        let (program, arguments) = rootCall(command, prompt)
        // Files, no pipes: the loader goes on undisturbed even if this app is closed.
        let null = open("/dev/null", O_RDONLY), said = open(out + ".runner", O_WRONLY | O_CREAT | O_TRUNC, 0o600)
        defer { close(null); close(said) }
        do {
            let r = Running(try Runner.spawn(program, arguments, [null, said, said]))
            Runner.onEnd(of: r.pid) { code in DispatchQueue.main.async { r.code = code } }
            return r
        } catch { throw Trouble(text: "macOS's password window could not be opened.", detail: (error as? Runner.StartError)?.text ?? "\(error)") }
    }
    static var folder: URL { (Env.text("TMP").map { URL(fileURLWithPath: $0) } ?? FileManager.default.temporaryDirectory).appendingPathComponent("A7 Mods") }
    static func newFile(_ kind: String) throws -> String {
        let f = FileManager.default
        do {
            try f.createDirectory(at: folder, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
            for old in (try? f.contentsOfDirectory(at: folder, includingPropertiesForKeys: [.contentModificationDateKey])) ?? [] {
                if let d = try? old.resourceValues(forKeys: [.contentModificationDateKey]).contentModificationDate, d.timeIntervalSinceNow < -7 * 86400 { try? f.removeItem(at: old) }
            }
        } catch { throw Trouble(text: "There is no room on this Mac for the loader's report.", detail: "\(error.localizedDescription)") }
        let c = DateFormatter(); c.locale = Locale(identifier: "en_US_POSIX"); c.dateFormat = "yyyyMMdd-HHmmss-SSS"
        return folder.appendingPathComponent("\(kind)-\(c.string(from: Date())).jsonl").path
    }

    // MARK: following
    /// New whole lines of a file that is still being written.
    private struct Tail {
        let path: String
        var at: UInt64 = 0, rest = Data()
        init(_ p: String) { path = p }
        mutating func more(last: Bool = false) -> [String] {
            guard let h = FileHandle(forReadingAtPath: path) else { return [] }
            defer { try? h.close() }
            if (try? h.seekToEnd()) ?? 0 < at { at = 0; rest = Data() }
            try? h.seek(toOffset: at)
            let new = (try? h.readToEnd()) ?? Data()
            at += UInt64(new.count); rest.append(new)
            var r: [String] = []
            while let n = rest.firstIndex(of: 10) { r.append(String(decoding: rest[rest.startIndex..<n], as: UTF8.self)); rest = Data(rest[(n + 1)...]) }
            if last, !rest.isEmpty { r.append(String(decoding: rest, as: UTF8.self)); rest = Data() }
            return r
        }
    }
    private static func exitCode(_ out: String) -> Int32? {
        guard let s = try? String(contentsOfFile: out + ".exit", encoding: .utf8), s.contains("\n") else { return nil }
        return Int32(s.trimmingCharacters(in: .whitespacesAndNewlines)) ?? -1
    }

    private func follow(_ out: String, _ runner: Running) async -> Outcome? {
        var tail = Tail(out), result: Outcome?, heard = false, over: Date?
        func hear(_ all: [String]) {
            for l in all where !l.trimmingCharacters(in: .whitespaces).isEmpty {
                heard = true; lastNews = Date(); phase = .running
                if let r = take(l) { result = r }
            }
        }
        while true {
            let code = Self.exitCode(out)      // first: whatever was written before the end is then complete
            hear(tail.more(last: code != nil))
            if let code { return result ?? noResult("The loader ended with code \(code).") }
            if let c = runner.code {      // the file with the exit code has to be there at once; give the disk a moment
                if over == nil { over = Date() }
                if Date().timeIntervalSince(over!) > (heard || c == 0 ? 2 : 0.6) {
                    if let result { return result }
                    let said = (try? String(contentsOfFile: out + ".runner", encoding: .utf8))?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
                    return heard ? noResult(said) : refused(c, said)
                }
            }
            try? await Task.sleep(for: .milliseconds(150))
        }
    }
    /// The runner ended and the loader was never heard: the password window was closed (nil), or macOS said no.
    private func refused(_ code: Int32, _ said: String) -> Outcome? {
        if said.contains("-128") || (said.isEmpty && code == 1) { return nil }
        if said.contains("-60005") || said.contains("-60007") || said.lowercased().contains("password was incorrect") {
            return Outcome(state: "STOPPED", why: "macOS did not accept the password.", detail: said, steps: ["Press the button again and type the password you log in to this Mac with.", "It has to be a person who may manage this Mac: System Settings → Users & Groups says Admin."])
        }
        if code == 0 { return noResult(said.isEmpty ? "There is no report." : said) }      // macOS did start it
        return Outcome(state: "STOPPED", why: "macOS did not start the loader.", detail: said.isEmpty ? "code \(code)" : said, steps: ["Try again.", "If it happens again, restart the Mac."])
    }
    private func noResult(_ detail: String) -> Outcome {
        if job == .logs { return Outcome(state: "NO LOGS", why: "The loader stopped before it was finished.", detail: detail, steps: ["Unplug the cable, switch the camera off and on, and try again."]) }
        return Outcome(state: "UNKNOWN", why: "The loader stopped before it could say how it went.", detail: detail, steps: [
            "Unplug the cable, wait for the live picture, then count to 20.",
            "Press MENU, close the menu again, and press MENU once more.",
            "Go to the last tab. A tab called MODS means the mods are in the camera. No such tab means they are not.",
            "If there is no such tab: battery out for 10 seconds, then load again."])
    }

    /// One line of the loader. The answer is not nil when it was the result.
    private func take(_ line: String) -> Outcome? {
        guard let j = J(data: Data(line.utf8)), j.dict != nil, let type = j["type"].text else { add(line); return nil }
        switch type {
        case "say": add(j["text"].str)
        case "progress":
            if j["done"].bool { progress = nil; add(j["text"].str) } else { progress = Progress(text: j["text"].str, share: j["share"].num.map { min(1, max(0, $0)) }) }
        case "result":
            return Outcome(state: j["state"].str, why: j["why"].str, detail: j["detail"].str, steps: j["steps"].texts.map(Self.plain), notes: j["notes"].texts.map(Self.plain))
        default: if let t = j["text"].text { add(t) }
        }
        return nil
    }
    private func add(_ text: String) {
        let t = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !t.isEmpty else { return }
        withAnimation(Motion.gentle) { lines.append(Line(id: (lines.last?.id ?? 0) + 1, text: t)) }
    }
    /// The loader also speaks to people in a Terminal; here a button does the same.
    nonisolated static func plain(_ s: String) -> String {
        var t = s
        for (pattern, with) in [
            (#"run (?:\./|~/a7iii-mods/)?load-mod\.sh logs"#, "press Get the logs on the Help page"),
            (#"run (?:\./|~/a7iii-mods/)?load-mod\.sh(?: [a-z0-9-]+)? again"#, "press Load into the camera again"),
            (#"run (?:\./|~/a7iii-mods/)?load-mod\.sh(?: [a-z0-9-]+)?"#, "press Load into the camera"),
            (#"run the load again"#, "press Load into the camera again"),
            (#"run Get the logs again"#, "press Get the logs again"),
            (#"click Get the logs on the page Help"#, "press Get the logs on the Help page"),
        ] { t = t.replacingOccurrences(of: pattern, with: with, options: .regularExpression) }
        return t
    }

    // MARK: a load outlives the app
    private func remember(_ out: String?, _ pid: pid_t, _ j: Job) {
        guard let out else { return Memory.set("running", nil) }
        var d: [String: Any] = ["out": out, "pid": Int(pid), "since": Date().timeIntervalSince1970]
        if case .load(let p) = j { d["pack"] = p.id; d["name"] = p.name }
        Memory.set("running", (try? JSONSerialization.data(withJSONObject: d)).map { String(decoding: $0, as: UTF8.self) })
    }
    /// The app was closed while a loader was at work: go on watching it, or show how it ended.
    func pickUp() {
        guard !busy, let j = Memory.text("running").flatMap({ J(data: Data($0.utf8)) }), let out = j["out"].text else { return }
        let runner = Running(pid_t(j["pid"].int)), since = j["since"].num ?? 0
        let began = FileManager.default.fileExists(atPath: out)      // if not, macOS's password window may still be open
        guard began || Self.lives(runner.pid, since: since), Date().timeIntervalSince1970 - since < 86400 else { return Memory.set("running", nil) }
        log("picking up \(out)")
        if let id = j["pack"].text { job = .load(model.overview.packs.first { $0.id == id } ?? Pack(id: id, name: j["name"].str)) } else { job = .logs }
        phase = began ? .running : .password; stayAwake(true)
        Task {
            let watch = Task { while !Task.isCancelled { if !Self.lives(runner.pid, since: since) { runner.code = 0; return }; try? await Task.sleep(for: .seconds(1)) } }
            let o = await follow(out, runner)
            watch.cancel(); Memory.set("running", nil)
            end(o)
        }
    }
    /// The process that was started then, and not another one that got its number, after a restart of the Mac for example.
    private static func lives(_ pid: pid_t, since: Double) -> Bool {
        var i = proc_bsdinfo()
        let size = Int32(MemoryLayout<proc_bsdinfo>.size)
        return proc_pidinfo(pid, PROC_PIDTBSDINFO, 0, &i, size) == size && Double(i.pbi_start_tvsec) < since + 5
    }
    private func stayAwake(_ on: Bool) {
        if on, awake == nil { awake = ProcessInfo.processInfo.beginActivity(options: [.userInitiated, .idleSystemSleepDisabled], reason: "Loading mods into the camera") }
        if !on, let a = awake { ProcessInfo.processInfo.endActivity(a); awake = nil }
    }
    var keepsAwake: Bool { awake != nil }
}
