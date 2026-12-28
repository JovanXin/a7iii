// Other programs, started off the main thread and with a time limit; and the backend setup.py on top of that.
import Foundation

struct Finished {
    var code: Int32 = -1
    var out = Data(), err = Data()
    var timedOut = false
    var startError: String?
    var errText: String { String(decoding: err.suffix(4000), as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines) }
}

enum Runner {
    private static let queue = DispatchQueue(label: "a7mods.run", attributes: .concurrent)
    private static let most = 16 << 20      // bytes kept of one answer

    struct StartError: Error { var text: String }

    /// Starts a program in a process group of its own. `fds` become its 0, 1 and 2; nothing else stays open in it.
    static func spawn(_ path: String, _ args: [String], _ fds: [Int32]) throws -> pid_t {
        var fa: posix_spawn_file_actions_t?, at: posix_spawnattr_t?
        posix_spawn_file_actions_init(&fa); posix_spawnattr_init(&at)
        defer { posix_spawn_file_actions_destroy(&fa); posix_spawnattr_destroy(&at) }
        for (n, fd) in fds.enumerated() { posix_spawn_file_actions_adddup2(&fa, fd, Int32(n)) }
        var pipeSignal = sigset_t(); sigemptyset(&pipeSignal); sigaddset(&pipeSignal, SIGPIPE)      // this app ignores it, its helpers must not
        posix_spawnattr_setsigdefault(&at, &pipeSignal)
        posix_spawnattr_setflags(&at, Int16(POSIX_SPAWN_SETPGROUP | POSIX_SPAWN_CLOEXEC_DEFAULT | POSIX_SPAWN_SETSIGDEF))
        posix_spawnattr_setpgroup(&at, 0)
        var argv: [UnsafeMutablePointer<CChar>?] = ([path] + args).map { strdup($0) } + [nil]
        defer { argv.forEach { free($0) } }
        var pid: pid_t = 0
        let r = posix_spawn(&pid, path, &fa, &at, &argv, environ)
        if r != 0 { throw StartError(text: String(cString: strerror(r))) }
        return pid
    }
    /// Waits for a program this app started; the shell's way to count: 128 + signal when it was killed.
    static func wait(_ pid: pid_t) -> Int32 {
        var s: Int32 = 0
        while waitpid(pid, &s, 0) < 0 { if errno != EINTR { return -1 } }
        return s & 0x7f == 0 ? (s >> 8) & 0xff : 128 + (s & 0x7f)
    }
    static func onEnd(of pid: pid_t, _ then: @escaping (Int32) -> Void) { queue.async { then(wait(pid)) } }

    static func run(_ path: String, _ args: [String], input: Data? = nil, limit: TimeInterval) async -> Finished {
        await withCheckedContinuation { c in queue.async { c.resume(returning: now(path, args, input, limit)) } }
    }

    private final class Box { var out = Data(), err = Data(), code: Int32 = -1 }

    private static func now(_ path: String, _ args: [String], _ input: Data?, _ limit: TimeInterval) -> Finished {
        var r = Finished(), i: [Int32] = [-1, -1], o = i, e = i
        guard pipe(&i) == 0, pipe(&o) == 0, pipe(&e) == 0 else { r.startError = String(cString: strerror(errno)); return r }
        let pid: pid_t
        do { pid = try spawn(path, args, [i[0], o[1], e[1]]) } catch {
            (i + o + e).forEach { close($0) }
            r.startError = (error as? StartError)?.text ?? "\(error)"; return r
        }
        close(i[0]); close(o[1]); close(e[1])
        let box = Box(), readers = DispatchGroup(), ended = DispatchSemaphore(value: 0)
        let (inEnd, outEnd, errEnd) = (i[1], o[0], e[0])
        queue.async(group: readers) { box.out = drain(outEnd) }
        queue.async(group: readers) { box.err = drain(errEnd) }
        queue.async { feed(inEnd, input ?? Data()) }
        queue.async { box.code = wait(pid); ended.signal() }
        if ended.wait(timeout: .now() + limit) == .timedOut {
            r.timedOut = true
            killpg(pid, SIGTERM)
            if ended.wait(timeout: .now() + 2) == .timedOut { killpg(pid, SIGKILL); ended.wait() }
        }
        // Something it started itself may still hold the pipes.
        if readers.wait(timeout: .now() + 2) == .timedOut { killpg(pid, SIGKILL); r.timedOut = readers.wait(timeout: .now() + 2) == .timedOut || r.timedOut }
        r.code = box.code; r.out = box.out; r.err = box.err
        return r
    }
    private static func drain(_ fd: Int32) -> Data {
        var d = Data(), b = [UInt8](repeating: 0, count: 65536)
        while true {
            let n = read(fd, &b, b.count)
            if n > 0 { if d.count < most { d.append(contentsOf: b[0..<n]) } } else if n == 0 || errno != EINTR { break }
        }
        close(fd)
        return d
    }
    private static func feed(_ fd: Int32, _ d: Data) {
        d.withUnsafeBytes { p in
            var at = 0
            while at < p.count {
                let n = write(fd, p.baseAddress! + at, p.count - at)
                if n > 0 { at += n } else if errno != EINTR { break }
            }
        }
        close(fd)
    }
}

/// Why something did not work, in one plain sentence, with what to do about it.
struct Trouble: Error, Equatable {
    var text: String
    var steps: [String] = []
    var detail = ""
}

/// The backend: one call = one start of setup.py, one JSON object as its answer.
struct Backend {
    let home: URL
    var script: String { home.appendingPathComponent("tools/setup/setup.py").path }
    var python: String {
        let own = home.appendingPathComponent(".venv/bin/python").path
        return FileManager.default.isExecutableFile(atPath: own) ? own : "/usr/bin/python3"
    }

    private static let limits: [String: TimeInterval] = ["overview": 40, "build": 180, "add-look": 300, "remove-look": 180, "looks": 30]

    func call(_ command: String, _ args: [String] = [], input: Any? = nil) async throws -> J {
        guard FileManager.default.fileExists(atPath: script) else {
            throw Trouble(text: "The mods folder has no setup tool in it.", steps: ["Get the mods folder again from where it came, or choose the right one: File → Choose Mods Folder…"], detail: script + " is missing")
        }
        let limit = (Self.limits[command] ?? 20) * Env.patience, begin = Date()
        let data = try input.map { try JSONSerialization.data(withJSONObject: $0, options: [.sortedKeys]) }
        let r = await Runner.run(python, ["-B", "-I", script, "--mods", home.path, command] + args, input: data, limit: limit)
        log("\(command) \(args.joined(separator: " ")): code \(r.code), \(r.out.count) bytes, \(String(format: "%.2f", Date().timeIntervalSince(begin))) s\(r.timedOut ? ", too slow" : "")\(r.errText.isEmpty ? "" : "\n" + r.errText)")
        if let e = r.startError { throw Trouble(text: "The setup tool could not be started.", detail: "\(python): \(e)") }
        if r.timedOut { throw Trouble(text: "The setup tool did not answer within \(Int(limit.rounded(.up))) seconds.", steps: ["Try again. If it happens again, restart the Mac."], detail: r.errText) }
        guard let j = J(data: r.out), j.dict != nil, j["ok"].v != nil else {
            throw Trouble(text: "The setup tool gave an answer that A7 Mods cannot read.", steps: ["Try again. If it happens again, the mods folder and this app may not belong together."],
                          detail: [r.errText, String(decoding: r.out.prefix(600), as: UTF8.self)].filter { !$0.isEmpty }.joined(separator: "\n"))
        }
        guard j["ok"].bool else { throw Trouble(text: j["error"].text ?? "The setup tool could not do that.", steps: j["steps"].texts, detail: r.errText) }
        return j
    }
}

/// One at a time: whoever writes waits for the one before.
@MainActor final class Gate {
    private var busy = false, line: [CheckedContinuation<Void, Never>] = []
    func enter() async { if busy { await withCheckedContinuation { line.append($0) } } else { busy = true } }
    func leave() { if line.isEmpty { busy = false } else { line.removeFirst().resume() } }
}
