// Where things are, what the tests may change, and the app's own log.
import AppKit

/// Environment variables for tests. Without them the app is the real one.
enum Env {
    static let all = ProcessInfo.processInfo.environment
    static func text(_ name: String) -> String? { let v = all["A7MODS_" + name]; return v?.isEmpty == false ? v : nil }

    static let home = text("HOME")                    // the mods folder
    static let fakeCamera = text("FAKE_CAMERA")       // "none:3,mass_storage"; see Camera.swift
    static let rootRunner = text("ROOT_RUNNER")       // started in place of macOS's password window
    static let page = text("PAGE")                    // the page to open first
    static let snapshot = text("SNAPSHOT")            // draw the window into this PNG and quit
    static let selftest = text("SELFTEST") != nil     // commands on stdin, answers on stdout; see Selftest.swift
    static let memory = text("MEMORY")                // a file in place of the app's settings
    static let patience = Double(text("PATIENCE") ?? "") ?? 1      // factor for the time limits of the backend

    /// A test run: the window stays off the screen, and neither macOS's password window nor diskutil is ever used.
    static let testing = snapshot != nil || selftest
    static let pretend = testing || fakeCamera != nil || rootRunner != nil

    /// A test never touches what the owner has copied.
    static let clipboard = testing ? NSPasteboard(name: .init("local.a7mods.test")) : .general

    static let dark = text("DARK") == "1"
    static let size: CGSize = {
        let p = (text("SIZE") ?? "").lowercased().split(separator: "x").compactMap { Double($0) }
        return p.count == 2 ? CGSize(width: p[0], height: p[1]) : CGSize(width: 980, height: 680)
    }()
}

/// The mods folder: as told, two folders above the app, ~/a7iii-mods, or what the owner picked.
enum Home {
    static let name = "a7iii-mods"

    static func isHome(_ u: URL) -> Bool {
        let f = FileManager.default
        return ["tools/setup/setup.py", "tools/loader/a7m3_loader.py", "experimental"].contains { f.fileExists(atPath: u.appendingPathComponent($0).path) }
    }
    static func find() -> URL? {
        if let h = Env.home { let u = URL(fileURLWithPath: h); return isHome(u) ? u : nil }
        var places = [Bundle.main.bundleURL.deletingLastPathComponent().deletingLastPathComponent()]
        if !Env.testing { places.append(FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent(name)) }
        if let picked = Memory.text("home") { places.append(URL(fileURLWithPath: picked)) }
        return places.first(where: isHome)
    }
}

/// What the app remembers between two starts: UserDefaults, or a file (or nothing) in tests.
enum Memory {
    private static var box: [String: String] = {
        guard let f = Env.memory, let d = FileManager.default.contents(atPath: f) else { return [:] }
        return (try? JSONSerialization.jsonObject(with: d) as? [String: String]) ?? [:]
    }()
    static func text(_ key: String) -> String? { Env.testing || Env.memory != nil ? box[key] : UserDefaults.standard.string(forKey: key) }
    static func set(_ key: String, _ value: String?) {
        guard Env.testing || Env.memory != nil else { return UserDefaults.standard.set(value, forKey: key) }
        box[key] = value
        if let f = Env.memory, let d = try? JSONSerialization.data(withJSONObject: box) { try? d.write(to: URL(fileURLWithPath: f)) }
    }
}

/// ~/Library/Logs/A7 Mods.log: what the app did, for whoever has to help. Nothing about passwords ever comes near it.
enum LogFile {
    private static let q = DispatchQueue(label: "a7mods.log")
    private static var file: FileHandle?
    private static let clock: DateFormatter = {
        let f = DateFormatter(); f.locale = Locale(identifier: "en_US_POSIX"); f.dateFormat = "yyyy-MM-dd HH:mm:ss.SSS"; return f
    }()
    static let url = URL(fileURLWithPath: Env.text("LOG") ?? NSHomeDirectory() + "/Library/Logs/A7 Mods.log")

    static func open() {
        guard !Env.testing || Env.text("LOG") != nil else { return }
        q.async {
            let m = FileManager.default
            if let n = (try? m.attributesOfItem(atPath: url.path))?[.size] as? Int, n > 2_000_000 {      // one older file is kept
                let old = url.deletingPathExtension().appendingPathExtension("old.log")
                try? m.removeItem(at: old); try? m.moveItem(at: url, to: old)
            }
            if !m.fileExists(atPath: url.path) {
                try? m.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
                m.createFile(atPath: url.path, contents: nil)
            }
            file = try? FileHandle(forWritingTo: url); _ = try? file?.seekToEnd()
        }
    }
    static func add(_ s: String) { let d = Date(); q.async { try? file?.write(contentsOf: Data("\(clock.string(from: d)) \(s)\n".utf8)) } }
}
func log(_ s: String) { LogFile.add(s); if Env.testing { FileHandle.standardError.write(Data((s + "\n").utf8)) } }
