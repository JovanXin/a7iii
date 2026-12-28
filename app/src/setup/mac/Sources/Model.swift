// What the app knows and does. The views only show this and call its functions.
import SwiftUI

enum Page: String, CaseIterable, Identifiable {
    case load, mods, buttons, looks, test, help
    var id: String { rawValue }
    var title: String { rawValue.capitalized }
    var symbol: String {
        switch self {
        case .load: return "arrow.down.to.line"
        case .mods: return "switch.2"
        case .buttons: return "button.programmable"
        case .looks: return "camera.filters"
        case .test: return "checklist"
        case .help: return "questionmark.circle"
        }
    }
}

/// The checklist before a load, in its fixed order.
enum Step: Int, CaseIterable, Identifiable {
    case battery, clean, cards, bluetooth, usb, cable
    var id: Int { rawValue }
    var title: String {
        switch self {
        case .battery: return "Battery at least half full"
        case .clean: return "No mods in the camera from an earlier load"
        case .cards: return "Both memory cards out"
        case .bluetooth: return "Bluetooth off"
        case .usb: return "USB Connection on Mass Storage"
        case .cable: return "Camera on, cable in"
        }
    }
    /// The same as a request, for the line beside the button.
    var todo: String {
        switch self {
        case .battery: return "check the battery"
        case .clean: return "make sure that no mods are left in the camera"
        case .cards: return "take both memory cards out"
        case .bluetooth: return "switch Bluetooth off"
        case .usb: return "set USB Connection to Mass Storage"
        case .cable: return "switch the camera on and plug it in"
        }
    }
}
enum StepState { case complete, active, upcoming }

struct AddedLook: Equatable { var look: Look; var fit: String; var preview: String?; var said: [String] }

@MainActor @Observable final class AppModel {
    var page = Page(rawValue: Env.page ?? "") ?? .load
    private(set) var home: URL?
    private(set) var backend: Backend?
    let camera = CameraWatch()
    @ObservationIgnored private(set) lazy var loader = Loader(self)

    // What the backend said
    private(set) var overview = Overview(J(nil))
    private(set) var groups: [ModGroup] = []
    private(set) var mods: [Mod] = []
    private(set) var looks: [Look] = []
    private(set) var tests: [String: TestMark] = [:]
    private(set) var lastLoad: LastLoad?
    private(set) var setup = Setup()
    private(set) var usual: Setup?                 // the big pack as it is, without anything of the owner's
    private(set) var loaderHelp: [String] = []     // what to do when a part of the loader is missing
    private(set) var warnings: [String] = []       // from the last save of the setup
    private(set) var changes: [String] = []        // from the last build
    private(set) var troubles: [String: Trouble] = [:]      // by command
    private(set) var answered: Set<String> = []    // commands that have answered at least once

    // What is going on
    private(set) var running = 0      // calls of the backend at this moment
    private(set) var building = false
    private(set) var justBuilt = false
    private(set) var addingLook = false
    var modID: String?                // the mod shown on the Mods page
    var lookSlot: Int?                // the look shown on the Looks page
    var addFile: URL?                 // a .cube file that is being added

    // The Load page
    private(set) var ticks: Set<Step> = []
    private(set) var choice: String?

    @ObservationIgnored private let gate = Gate()
    private var checking = false      // changed just now; whether that makes the pack out of date is not back yet
    @ObservationIgnored private var edits = 0
    @ObservationIgnored private var savedEdits = 0
    @ObservationIgnored private var setupTimer: Task<Void, Never>?
    @ObservationIgnored private var noteTimers: [String: Task<Void, Never>] = [:]

    // MARK: start
    func start() {
        camera.start()
        choice = Memory.text("pack")
        open(Home.find())
    }
    func open(_ u: URL?) {
        home = u; backend = u.map(Backend.init)
        troubles = [:]; answered = []; warnings = []; changes = []; justBuilt = false
        log("mods folder: \(u?.path ?? "none")")
        if u != nil { Task { await reload(); loader.pickUp() } }
    }
    /// The owner picked a folder. false: it is not the mods folder.
    func pick(_ u: URL) -> Bool {
        guard let real = [u, u.appendingPathComponent(Home.name)].first(where: Home.isHome) else { return false }
        Memory.set("home", real.path); open(real)
        return true
    }
    func reload() async {
        await withTaskGroup(of: Void.self) { g in for c in ["overview", "mods", "setup", "looks", "tests"] { g.addTask { await self.refresh(c) } } }
    }

    private func call(_ c: String, _ args: [String] = [], input: Any? = nil) async throws -> J {
        guard let b = backend else { throw Trouble(text: "The mods folder is missing.") }
        running += 1; defer { running -= 1 }
        return try await b.call(c, args, input: input)
    }
    private func trouble(_ c: String, _ e: Error) -> Trouble {
        let t = e as? Trouble ?? Trouble(text: "This did not work.", detail: "\(e)")
        log("\(c): \(t.text) \(t.detail)")
        troubles[c] = t
        return t
    }

    func refresh(_ c: String) async {
        do {
            let a = try await call(c)
            switch c {
            case "overview": overview = Overview(a)
            case "mods":
                groups = a["groups"].list.map { ModGroup(id: $0["id"].str, name: $0["name"].str) }
                mods = a["mods"].list.enumerated().map { Mod($1, at: $0) }
                if modID == nil || !mods.contains(where: { $0.id == modID }) { modID = modsByGroup.first?.mods.first?.id }
            case "setup":
                usual = a["default"].dict == nil ? nil : Setup(a["default"])
                if edits == savedEdits { setup = Setup(a["setup"]); warnings = a["warnings"].texts }
            case "looks": looks = a["looks"].list.map(Look.init)
            case "tests": takeTests(a)
            default: break
            }
            troubles[c] = nil; answered.insert(c)
            if c == "overview" { loaderHelp = overview.pythonOK ? [] : await whatToDo() }
        } catch { _ = trouble(c, error) }
    }
    /// The setup tool says itself what is missing for a load, and how to get it.
    private func whatToDo() async -> [String] {
        guard let p = overview.packs.first(where: { $0.intact && !$0.folder.isEmpty }), let out = try? Loader.newFile("check") else { return [] }
        do { _ = try await call("load-command", [p.id, out]); return [] } catch { return (error as? Trouble)?.steps ?? [] }
    }
    private func takeTests(_ a: J) {
        var t: [String: TestMark] = [:]
        for (id, v) in a["tests"].dict ?? [:] { let j = J(v); t[id] = TestMark(state: Verdict(rawValue: j["state"].str), note: j["note"].str, when: when(j["when"].str)) }
        for (id, _) in noteTimers { t[id] = tests[id] }      // still being typed
        tests = t
        let l = a["camera"]["last_load"]
        lastLoad = l.dict == nil ? nil : LastLoad(when: when(l["when"].str), pack: l["pack"].str, state: l["state"].str)
    }

    // MARK: mods
    func mod(_ id: String?) -> Mod? { mods.first { $0.id == id } }
    func modName(_ id: String) -> String { mod(id)?.name ?? id }
    var modsByGroup: [(group: ModGroup, mods: [Mod])] {
        let known = groups.map { g in (group: g, mods: mods.filter { $0.group == g.id }) }.filter { !$0.mods.isEmpty }
        let rest = mods.filter { m in !groups.contains { $0.id == m.group } }
        return known + (rest.isEmpty ? [] : [(ModGroup(id: "", name: "More"), rest)])
    }
    var testOrder: [Mod] { mods.enumerated().sorted { ($0.element.testOrder, $0.offset) < ($1.element.testOrder, $1.offset) }.map(\.element) }

    // MARK: my setup
    func choice(_ m: Mod, _ o: ModOption) -> Int { let c = setup.options[m.id]?[o.id] ?? o.standard; return o.choices.indices.contains(c) ? c : o.standard }
    func isChanged(_ m: Mod, _ o: ModOption) -> Bool { choice(m, o) != o.standard }
    func isOn(_ m: Mod) -> Bool { m.isButton ? CameraButton.allCases.contains { $0.isFor(m) && (setup.buttons[$0.rawValue] ?? 0) != 0 } : setup.start.contains(m.id) }
    func isChanged(_ m: Mod) -> Bool { m.isButton ? isOn(m) : isOn(m) != m.start || m.options.contains { isChanged(m, $0) } }

    func setChoice(_ m: Mod, _ o: ModOption, _ c: Int) {
        change { s in
            var own = s.options[m.id] ?? [:]
            own[o.id] = c == o.standard ? nil : c
            s.options[m.id] = own.isEmpty ? nil : own
        }
    }
    func setOn(_ m: Mod, _ on: Bool) {
        guard m.startOK, !m.isButton else { return }
        change { s in
            s.start.removeAll { $0 == m.id }
            if on { s.start.append(m.id) }
            s.start = mods.map(\.id).filter(s.start.contains) + s.start.filter { id in !mods.contains { $0.id == id } }      // the order of the camera's pages
        }
    }
    func putBack(_ m: Mod) { change { $0.options[m.id] = nil }; if m.startOK { setOn(m, m.start) } }
    func mod(for b: CameraButton) -> Mod? { mods.first(where: b.isFor) }
    func job(of b: CameraButton) -> Int { setup.buttons[b.rawValue] ?? 0 }
    func setJob(_ b: CameraButton, _ c: Int) { change { $0.buttons[b.rawValue] = c } }

    func look(_ slot: Int) -> Look? { looks.first { $0.slot == slot } }
    func isFavourite(_ slot: Int) -> Bool { setup.favourites.contains(slot) }
    var favouritesFull: Bool { setup.favourites.count >= Setup.mostFavourites }
    func toggleFavourite(_ slot: Int) {
        if isFavourite(slot) { change { $0.favourites.removeAll { $0 == slot } } } else if !favouritesFull { change { $0.favourites.append(slot) } }
    }
    func clearFavourites() { change { $0.favourites = [] } }
    func usualFavourites() { if let u = usual { change { $0.favourites = u.favourites } } }
    /// Older big packs have no mods for the buttons.
    var hasButtons: Bool { mods.contains(where: \.isButton) }
    /// What the button's job is called that goes through the favourites.
    var favouritesJob: String { mods.lazy.filter(\.isButton).flatMap { $0.options.first?.choices ?? [] }.first { $0.localizedCaseInsensitiveContains("favourite") } ?? "Favourite looks" }
    func moveFavourites(_ from: IndexSet, _ to: Int) { change { $0.favourites.move(fromOffsets: from, toOffset: to) } }
    func moveFavourite(_ slot: Int, by n: Int) {
        guard let i = setup.favourites.firstIndex(of: slot), setup.favourites.indices.contains(i + n) else { return }
        change { $0.favourites.swapAt(i, i + n) }
    }

    private func change(_ f: (inout Setup) -> Void) {
        var s = setup; f(&s)
        guard s != setup else { return }
        setup = s; edits += 1; justBuilt = false; checking = true
        setupTimer?.cancel()
        setupTimer = Task { try? await Task.sleep(for: .milliseconds(350)); if !Task.isCancelled { await saveSetup() } }
    }
    private func saveSetup() async {
        await gate.enter(); defer { gate.leave() }
        guard edits != savedEdits else { return }
        let mine = edits
        do {
            let a = try await call("save-setup", input: setup.json)
            savedEdits = mine; troubles["save-setup"] = nil; warnings = a["warnings"].texts
            if edits == mine, a["setup"].dict != nil { setup = Setup(a["setup"]) }
            await refresh("overview")
            if edits == savedEdits { checking = false }
        } catch { _ = trouble("save-setup", error) }
    }
    var unsaved: Bool { edits != savedEdits || !noteTimers.isEmpty }
    /// Everything that is still waiting goes to the disk now.
    func flush() async {
        setupTimer?.cancel()
        await saveSetup()
        for id in Array(noteTimers.keys) { noteTimers[id]?.cancel(); await saveTest(id) }
    }
    func saveAgain() { Task { await saveSetup() } }

    /// Something of the owner's own is in the setup, compared with the big pack.
    var differs: Bool {
        if looks.contains(where: \.own) { return true }
        if let u = usual { return setup != u }
        return !setup.options.isEmpty || setup.buttons.contains { $0.value != 0 } || (!mods.isEmpty && Set(setup.start) != Set(mods.filter { $0.start && !$0.isButton }.map(\.id)))
    }
    /// My setup has to be made (again) before it can be loaded as it is shown here.
    var needsBuild: Bool { overview.myExists ? overview.myStale || checking || !overview.myIntact : differs }
    var hasSetup: Bool { overview.myExists || differs }

    func makePack() { if !building, !loader.busy { Task { await build() } } }
    @discardableResult func build() async -> Trouble? {
        building = true; defer { building = false }
        await flush()
        if let t = troubles["save-setup"] { return t }
        await gate.enter(); defer { gate.leave() }
        do {
            let a = try await call("build")
            changes = a["changes"].texts; troubles["build"] = nil; justBuilt = true
            if a["warnings"].v != nil { warnings = a["warnings"].texts }
            await refresh("overview")
            await refresh("mods")      // Film Sims 3D with an own look in it is no longer the file that ran on real cameras
            return nil
        } catch { return trouble("build", error) }
    }

    // MARK: looks
    var canAddLook: Bool { home != nil && overview.looksOK && !addingLook && !building && !loader.busy }
    func addLook(_ file: URL, name: String, kind: String?, slot: Int?) async -> Result<AddedLook, Trouble> {
        addingLook = true; defer { addingLook = false }
        await gate.enter(); defer { gate.leave() }
        do {
            // The tool gets a copy: macOS lets this app read what the owner chose, wherever it is, but not necessarily a tool of ours.
            let f = FileManager.default, box = Loader.folder.appendingPathComponent("look-\(UUID().uuidString.prefix(8))"), copy = box.appendingPathComponent(file.lastPathComponent)
            defer { try? f.removeItem(at: box) }
            do {
                try f.createDirectory(at: box, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
                try f.copyItem(at: file, to: copy)
            } catch { throw Trouble(text: "The file \(file.lastPathComponent) could not be read.", detail: error.localizedDescription) }
            let a = try await call("add-look", [copy.path, name] + (slot.map { ["--slot", String($0)] } ?? []) + (kind.map { ["--kind", $0] } ?? []))
            await afterLooks()
            let l = Look(a["look"])
            lookSlot = l.slot
            return .success(AddedLook(look: l, fit: a["fit"].str, preview: a["preview"].text ?? l.preview, said: a["said"].texts))
        } catch { return .failure(error as? Trouble ?? Trouble(text: "The look could not be added.", detail: "\(error)")) }
    }
    func removeLook(_ slot: Int) async -> Trouble? {
        addingLook = true; defer { addingLook = false }
        await gate.enter(); defer { gate.leave() }
        do { _ = try await call("remove-look", [String(slot)]); await afterLooks(); return nil } catch { return trouble("remove-look", error) }
    }
    private func afterLooks() async { justBuilt = false; await refresh("looks"); await refresh("setup"); await refresh("overview") }

    // MARK: tests
    func mark(_ id: String) -> TestMark { tests[id] ?? TestMark() }
    func setTest(_ id: String, _ v: Verdict?) {
        var m = mark(id); m.state = v; m.when = Date()
        if v == nil { m.note = "" }
        tests[id] = m
        noteTimers[id]?.cancel()
        noteTimers[id] = Task { await saveTest(id) }
    }
    func setNote(_ id: String, _ note: String) {
        guard mark(id).state != nil, mark(id).note != note else { return }
        tests[id]?.note = note
        noteTimers[id]?.cancel()
        noteTimers[id] = Task { try? await Task.sleep(for: .milliseconds(700)); if !Task.isCancelled { await saveTest(id) } }
    }
    private func saveTest(_ id: String) async {
        await gate.enter(); defer { gate.leave() }
        let m = mark(id), note = m.note.trimmingCharacters(in: .whitespacesAndNewlines)
        do {
            let a = try await call("save-test", [id, m.state?.rawValue ?? "none"] + (note.isEmpty || m.state == nil ? [] : [note]))
            if mark(id) == m { noteTimers[id] = nil }
            troubles["save-test"] = nil; takeTests(a)
        } catch { noteTimers[id] = nil; _ = trouble("save-test", error) }
    }
    var tested: Int { mods.filter { mark($0.id).state != nil }.count }

    // MARK: before a load
    var pack: Pack? {
        let all = overview.packs
        if let c = choice, let p = all.first(where: { $0.id == c }) { return p }
        // Nobody has loaded anything yet: the pack that ran on real cameras as a whole shows best whether loading works.
        return all.first { $0.id == (everLoaded ? Pack.big : Pack.author) } ?? all.first(where: \.main) ?? all.first
    }
    var everLoaded: Bool { lastLoad?.state == "INSTALLED" }
    func choose(_ p: Pack) { choice = p.id; Memory.set("pack", p.id) }

    func isDone(_ s: Step) -> Bool {
        switch s {
        case .battery, .clean, .bluetooth: return ticks.contains(s)
        case .cards: return ticks.contains(s) && camera.cards.isEmpty
        case .usb: return camera.state == .massStorage || (camera.state == .none && ticks.contains(s))
        case .cable:
            switch camera.state {
            case .none, .service, .otherModel: return false
            default: return true
            }
        }
    }
    var openStep: Step? { Step.allCases.first { !isDone($0) } }
    func state(of s: Step) -> StepState { isDone(s) ? .complete : s == openStep ? .active : .upcoming }
    /// The cable is the one step only the camera itself can tick.
    func canTick(_ s: Step) -> Bool { s != .cable && !(s == .usb && camera.state != .none) && !(s == .cards && !camera.cards.isEmpty) }
    func tick(_ s: Step) { if canTick(s) { if ticks.contains(s) { ticks.remove(s) } else { ticks.insert(s) } } }

    func explanation(_ s: Step) -> String {
        switch s {
        case .battery: return "The camera must stay on while it loads."
        case .clean: return "If there are some: take the battery out for 10 seconds first."
        case .cards:
            guard let c = camera.cards.first else { return "Put them back in when the mods are loaded." }
            return camera.unmounted.contains(c.name) ? "You can take the card out of the camera now." : "There is still a card in the camera."
        case .bluetooth: return "MENU → Network → Bluetooth Settings → Bluetooth Function → Off"
        case .usb:
            switch camera.state {
            case .pcRemote: return "The camera is on PC Remote; change it to Mass Storage: MENU → Setup → USB Connection"
            case .auto: return "The camera is on Auto; change it to Mass Storage: MENU → Setup → USB Connection"
            case .other: return "The camera is in another mode; change it to Mass Storage: MENU → Setup → USB Connection"
            default: return "MENU → Setup → USB Connection → Mass Storage"
            }
        case .cable:
            switch camera.state {
            case .none: return "Straight into the Mac, not through a hub. This step ticks itself."
            case .service: return "The camera is still busy with an earlier try. Pull the cable, switch the camera off and on, plug it in again."
            case .otherModel(let m): return "The camera says it is \(m). These mods are for the A7 III (ILCE-7M3) only."
            default: return "Your A7 III is connected."
            }
        }
    }
    /// Why the button is not ready, or nil.
    var notReady: String? {
        guard let p = pack else { return "There is no pack in the mods folder." }
        if !overview.pythonOK { return "The loader is not complete yet. See the note above." }
        if !p.intact, p.id != Pack.my { return "\(p.name) is damaged and cannot be loaded." }
        if building { return "Making your pack" }
        if case .otherModel = camera.state { return "This camera is not an A7 III, so nothing can be loaded into it." }
        if let s = openStep { return "Next: \(s.todo)." }
        return nil
    }
    var canLoad: Bool { notReady == nil && !loader.busy }
    func load() { if canLoad, let p = pack { loader.start(.load(p)) } }
    func getLogs() { loader.start(.logs) }
    var canGetLogs: Bool { !loader.busy && overview.pythonOK && (camera.state == .massStorage || camera.state == .service) }

    /// nil: the password window was closed, so everything is as it was.
    func afterLoad(_ o: Outcome?) {
        if let o, ["INSTALLED", "NOT INSTALLED", "UNKNOWN"].contains(o.state) { ticks = [] }
        if o != nil, backend != nil { Task { await refresh("tests"); await refresh("overview") } }
    }
}
