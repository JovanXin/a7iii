// The backend's answers (contract: app/setup/SETUP.md). Anything missing becomes a harmless default, so a newer or older backend still works.
import Foundation

/// A piece of JSON that never throws.
struct J {
    let v: Any?
    init(_ v: Any?) { self.v = v is NSNull ? nil : v }
    init?(data: Data) { guard let o = try? JSONSerialization.jsonObject(with: data, options: [.fragmentsAllowed]) else { return nil }; self.init(o) }
    subscript(k: String) -> J { J((v as? [String: Any])?[k]) }
    var dict: [String: Any]? { v as? [String: Any] }
    var list: [J] { (v as? [Any])?.map(J.init) ?? [] }
    var text: String? { v as? String }
    var str: String { text ?? "" }
    var texts: [String] { list.compactMap(\.text) }
    var num: Double? { (v as? NSNumber)?.doubleValue }
    var int: Int { (v as? NSNumber)?.intValue ?? Int(str) ?? 0 }
    var bool: Bool { (v as? NSNumber)?.boolValue ?? false }
}

struct Pack: Identifiable, Equatable {
    var id, name, what, folder, version: String
    var mods, real, simulated: Int
    var intact, main: Bool
    init(_ j: J) {
        id = j["id"].str; name = j["name"].text ?? j["id"].str; what = j["what"].str; folder = j["folder"].str; version = j["version"].str
        mods = j["mods"].int; real = j["real"].int; simulated = j["simulated"].int
        intact = j["intact"].v == nil || j["intact"].bool; main = j["main"].bool
    }
    init(id: String, name: String) { self.init(J(["id": id, "name": name])) }
    static let my = "my", big = "master", author = "v2"
}

struct Overview: Equatable {
    var packs: [Pack] = [], problems: [String] = []
    var myExists = false, myStale = false, pythonOK = true, looksOK = true
    var myMade: Date?
    var myIntact: Bool { packs.first { $0.id == Pack.my }?.intact ?? true }
    init(_ j: J) {
        packs = j["packs"].list.map(Pack.init); problems = j["problems"].texts
        // My setup is offered before it has been made for the first time.
        if !packs.contains(where: { $0.id == Pack.my }), let n = packs.firstIndex(where: { $0.id == Pack.big }) {
            var p = packs[n]
            p.id = Pack.my; p.name = "My setup"; p.what = "The big pack with your own settings, buttons and looks."; p.folder = ""; p.version = ""; p.intact = true
            packs.insert(p, at: n + 1)
        }
        myExists = j["my"]["exists"].bool; myStale = j["my"]["stale"].bool; myMade = when(j["my"]["made"].str)
        pythonOK = j["python_ok"].v == nil || j["python_ok"].bool; looksOK = j["looks_ok"].v == nil || j["looks_ok"].bool
    }
}

struct ModGroup: Identifiable, Equatable { var id, name: String }

struct ModOption: Identifiable, Equatable { var id: Int; var label: String; var choices: [String]; var standard: Int }

struct Mod: Identifiable, Equatable {
    var id, name, group, by, tested, what, kind: String
    var page, place, testOrder: Int
    var how, needs, notWith: [String]
    var warning: String?
    var startOK, start: Bool
    var options: [ModOption]
    init(_ j: J, at n: Int) {
        id = j["id"].str; name = j["name"].text ?? id; group = j["group"].str; by = j["by"].str; tested = j["tested"].str
        what = j["what"].str; kind = j["kind"].str; page = j["page"].int; place = j["place"].int; testOrder = j["test_order"].v == nil ? 1000 + n : j["test_order"].int
        how = j["how"].texts; needs = j["needs"].texts; notWith = j["not_with"].texts; warning = j["warning"].text
        startOK = j["start_ok"].bool; start = j["start"].bool
        options = j["options"].list.map { ModOption(id: $0["id"].int, label: $0["label"].str, choices: $0["choices"].texts, standard: $0["default"].int) }
    }
    var isButton: Bool { kind == "button" }
    /// Only what the data says ran on a real A7 III is ever called that.
    var ranOnRealCameras: Bool { tested == "real" || tested == "real-elsewhere" }
}

/// The four buttons a mod can give a job to, named as in the saved setup.
enum CameraButton: String, CaseIterable, Identifiable {
    case c1 = "C1", c2 = "C2", c3 = "C3", trash = "Trash"
    var id: String { rawValue }
    var custom: String { "Custom Button \(1 + (Self.allCases.firstIndex(of: self) ?? 0))" }      // Sony's name in the Custom Key menu
    func isFor(_ m: Mod) -> Bool { m.isButton && (m.id.hasSuffix(rawValue) || m.name.hasSuffix(rawValue)) }
}

struct Setup: Equatable {
    static let mostFavourites = 12
    var start: [String] = []
    var options: [String: [Int: Int]] = [:]
    var buttons: [String: Int] = [:]
    var favourites: [Int] = []
    private var rest = Data("{}".utf8)      // what this app does not know goes back unchanged

    init() {}
    init(_ j: J) {
        start = j["start"].texts
        for (id, v) in j["options"].dict ?? [:] {
            let own = (v as? [String: Any] ?? [:]).reduce(into: [Int: Int]()) { r, e in if let k = Int(e.key) { r[k] = J(e.value).int } }
            if !own.isEmpty { options[id] = own }
        }
        for (b, v) in j["buttons"].dict ?? [:] { buttons[b] = J(v).int }
        favourites = j["favourites"].list.map(\.int)
        if let d = j.dict { rest = (try? JSONSerialization.data(withJSONObject: d, options: [.sortedKeys])) ?? rest }
    }
    var json: [String: Any] {
        var d = J(data: rest)?.dict ?? [:]
        d["version"] = d["version"] ?? 1
        d["start"] = start
        d["options"] = options.mapValues { Dictionary(uniqueKeysWithValues: $0.map { (String($0.key), $0.value) }) }
        d["buttons"] = buttons; d["favourites"] = favourites
        return d
    }
    static func == (a: Setup, b: Setup) -> Bool {
        Set(a.start) == Set(b.start) && a.options == b.options && a.favourites == b.favourites && a.buttons.filter { $0.value != 0 } == b.buttons.filter { $0.value != 0 }
    }
}

struct Look: Identifiable, Equatable {
    var slot: Int
    var name: String
    var own: Bool
    var kind, preview, cube: String?
    var id: Int { slot }
    init(_ j: J) { slot = j["slot"].int; name = j["name"].str; own = j["own"].bool; kind = j["kind"].text; preview = j["preview"].text; cube = j["cube"].text }
}

enum Verdict: String, CaseIterable { case works, partly, broken }

struct TestMark: Equatable {
    var state: Verdict?
    var note = ""
    var when: Date?
}

struct LastLoad: Equatable {
    var when: Date?
    var pack, state: String
}

/// ISO time, with or without parts of a second.
func when(_ s: String) -> Date? {
    let f = ISO8601DateFormatter()
    if let d = f.date(from: s) { return d }
    f.formatOptions.insert(.withFractionalSeconds)
    return f.date(from: s)
}
