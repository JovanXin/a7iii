// The way in for test_app.py, only with A7MODS_SELFTEST=1: one JSON list per line on stdin, one JSON object per line on stdout.
// And A7MODS_SNAPSHOT: one picture, then quit. The window of a test is never on the screen and never takes the keyboard.
import AppKit
import SwiftUI

/// Off the screen, but drawn as if it were the window in front.
final class TestWindow: NSWindow {
    static let away = NSPoint(x: -20000, y: -20000)
    override var isKeyWindow: Bool { true }
    override var isMainWindow: Bool { true }
    override var canBecomeKey: Bool { true }
    override func constrainFrameRect(_ f: NSRect, to s: NSScreen?) -> NSRect { f }

    /// macOS pulls a window back on the screen as soon as it opens a sheet or a popover. In a test no window of the app may get there, so every such frame is moved away again.
    private static func keepAway() {
        func far(_ p: NSPoint) -> NSPoint { p.x > -10000 ? NSPoint(x: p.x + away.x, y: p.y + away.y) : p.x < -30000 ? away : p }
        func change(_ name: String, _ make: (IMP, Selector) -> Any) {
            let s = Selector((name)), m = class_getInstanceMethod(NSWindow.self, s)!
            method_setImplementation(m, imp_implementationWithBlock(make(method_getImplementation(m), s)))
        }
        for look in ["hasKeyAppearance", "hasMainAppearance", "_hasActiveAppearance", "_hasKeyAppearance", "_hasMainAppearance", "_hasActiveControls"] where class_getInstanceMethod(NSWindow.self, Selector((look))) != nil {
            change(look) { _, _ in { _ in true } as @convention(block) (NSWindow) -> Bool }      // drawn as if in front, sheets too
        }
        change("constrainFrameRect:toScreen:") { _, _ in { _, r, _ in r } as @convention(block) (NSWindow, NSRect, NSScreen?) -> NSRect }
        change("setFrameOrigin:") { old, s in
            let f = unsafeBitCast(old, to: (@convention(c) (NSWindow, Selector, NSPoint) -> Void).self)
            return { w, p in f(w, s, far(p)) } as @convention(block) (NSWindow, NSPoint) -> Void
        }
        change("setFrame:display:") { old, s in
            let f = unsafeBitCast(old, to: (@convention(c) (NSWindow, Selector, NSRect, Bool) -> Void).self)
            return { w, r, d in f(w, s, NSRect(origin: far(r.origin), size: r.size), d) } as @convention(block) (NSWindow, NSRect, Bool) -> Void
        }
        change("orderWindow:relativeTo:") { old, s in
            let f = unsafeBitCast(old, to: (@convention(c) (NSWindow, Selector, Int, Int) -> Void).self)
            return { w, how, n in if how != 0 { w.setFrameOrigin(w.frame.origin) }; f(w, s, how, n) } as @convention(block) (NSWindow, Int, Int) -> Void
        }
    }
    static var onScreen: Bool { NSApp.windows.contains { w in w.isVisible && NSScreen.screens.contains { $0.frame.intersects(w.frame) } } }

    static func show(_ w: NSWindow) {
        keepAway(); look(Env.dark)
        w.orderFrontRegardless()
        for n in [NSWindow.didBecomeKeyNotification, NSWindow.didBecomeMainNotification] { NotificationCenter.default.post(name: n, object: w) }
    }
    static func look(_ dark: Bool) { NSApp.appearance = NSAppearance(named: dark ? .darkAqua : .aqua) }

    /// The window as macOS puts it together, with its materials. It is this app's own window, so no permission is needed.
    static func picture(_ w: NSWindow, _ path: String) -> Bool {
        typealias Make = @convention(c) (CGRect, UInt32, UInt32, UInt32) -> Unmanaged<CGImage>?
        var rep: NSBitmapImageRep?
        if let f = dlsym(UnsafeMutableRawPointer(bitPattern: -2), "CGWindowListCreateImage"), let i = unsafeBitCast(f, to: Make.self)(.null, 8, UInt32(w.windowNumber), 9)?.takeRetainedValue(), i.width > 10 {
            rep = NSBitmapImageRep(cgImage: i)
        }
        // Popovers are not there for the window server while they are off the screen: then the view draws itself.
        if (rep.flatMap { $0.colorAt(x: $0.pixelsWide / 2, y: $0.pixelsHigh / 2) }?.alphaComponent ?? 0) == 0, let v = w.contentView?.superview, let r = v.bitmapImageRepForCachingDisplay(in: v.bounds) { v.cacheDisplay(in: v.bounds, to: r); rep = r }
        guard let d = rep?.representation(using: .png, properties: [:]) else { return false }
        return (try? d.write(to: URL(fileURLWithPath: path))) != nil
    }
}

@MainActor enum Selftest {
    private static var app: AppDelegate!
    private static var model: AppModel { app.model }
    private static var closeAnswer: Bool?, questions: [String] = []
    /// The question before closing: answered by the test, or (nil) really asked.
    static func asked(_ title: String, _ text: String) -> Bool? { questions.append(title + " " + text); return closeAnswer }

    static func start(_ d: AppDelegate) {
        app = d
        if let path = Env.snapshot { Task { await settle(20); try? await Task.sleep(for: .seconds(0.8)); exit(shoot(path) ? 0 : 1) }; return }
        Stall.watch()
        let (lines, next) = AsyncStream.makeStream(of: String.self)
        Thread.detachNewThread { while let l = readLine() { next.yield(l) }; next.finish() }
        Task {
            for await l in lines {
                var a = await run(J(data: Data(l.utf8))?.list ?? [])
                a["ok"] = a["error"] == nil
                let d = (try? JSONSerialization.data(withJSONObject: a, options: [.sortedKeys])) ?? Data("{\"ok\":false,\"error\":\"answer\"}".utf8)
                FileHandle.standardOutput.write(d + Data("\n".utf8))
            }
            exit(0)
        }
    }

    /// Longest time the main thread did not answer: the app must never freeze.
    private enum Stall {
        nonisolated(unsafe) static var worst = 0.0
        static func watch() {
            Thread.detachNewThread {
                while true {
                    let t = Date(), s = DispatchSemaphore(value: 0)
                    DispatchQueue.main.async { s.signal() }
                    s.wait(); worst = max(worst, Date().timeIntervalSince(t)); usleep(20_000)
                }
            }
        }
    }

    private static func until(_ seconds: Double, _ ok: () -> Bool) async -> Bool {
        let end = Date().addingTimeInterval(seconds)
        while !ok() { if Date() > end { return false }; try? await Task.sleep(for: .milliseconds(20)) }
        return true
    }
    @discardableResult private static func settle(_ seconds: Double) async -> Bool {
        await until(seconds) { model.running == 0 && !model.unsaved && !model.building && (model.home == nil || !(model.answered.isEmpty && model.troubles.isEmpty)) }
    }
    private static var phase: String {
        switch model.loader.phase { case .idle: return "idle"; case .preparing: return "preparing"; case .opening: return "opening"; case .password: return "password"; case .running: return "running"; case .done: return "done" }
    }
    private static func shoot(_ path: String) -> Bool {
        var ok = TestWindow.picture(app.window, path)
        let base = (path as NSString).deletingPathExtension
        for (n, w) in NSApp.windows.filter({ $0 !== app.window && $0.isVisible && $0.frame.width > 60 }).enumerated() { ok = TestWindow.picture(w, "\(base)-\(n + 1).png") && ok }
        return ok
    }

    private static func run(_ c: [J]) async -> [String: Any] {
        func s(_ n: Int) -> String { c.indices.contains(n) ? c[n].str : "" }
        func i(_ n: Int) -> Int { c.indices.contains(n) ? c[n].int : 0 }
        func b(_ n: Int) -> Bool { c.indices.contains(n) && c[n].bool }
        func given(_ n: Int) -> J? { c.indices.contains(n) && c[n].v != nil ? c[n] : nil }
        switch s(0) {
        case "state": return state()
        case "wait":
            let t = given(2)?.num ?? 20, ok: Bool
            switch s(1) {
            case "settled": ok = await settle(t)
            case "camera": ok = await until(t) { model.camera.state.key == s(3) }
            case "seconds": try? await Task.sleep(for: .seconds(t)); ok = true
            case "over": ok = await until(t) { !model.loader.busy }
            case "line": ok = await until(t) { model.loader.lines.contains { $0.text.contains(s(3)) } }
            default: ok = await until(t) { phase == s(1) }
            }
            return ok ? [:] : ["error": "waited \(t) s for \(s(1)) in vain"]
        case "page": model.page = Page(rawValue: s(1)) ?? .load
        case "tree": return ["tree": await tree()]
        case "press":
            guard await press(s(1), nth: i(2)) else { return ["error": "no button \(s(1))"] }
            try? await Task.sleep(for: .milliseconds(120))      // a button does its work a moment later
        case "mod": model.modID = s(1)
        case "search":
            guard let f = SearchField.current, f.window != nil else { return ["error": "no search field"] }
            f.stringValue = s(1); f.delegate?.controlTextDidChange?(Notification(name: NSControl.textDidChangeNotification, object: f))
        case "lookslot": model.lookSlot = i(1)
        case "option": guard let m = model.mod(s(1)), let o = m.options.first(where: { $0.id == i(2) }) else { return ["error": "no such option"] }; model.setChoice(m, o, i(3))
        case "start": guard let m = model.mod(s(1)) else { return ["error": "no such mod"] }; model.setOn(m, b(2))
        case "back": guard let m = model.mod(s(1)) else { return ["error": "no such mod"] }; model.putBack(m)
        case "button": guard let k = CameraButton(rawValue: s(1)) else { return ["error": "no such button"] }; model.setJob(k, i(2))
        case "favourite": model.toggleFavourite(i(1))
        case "movefavourite": model.moveFavourite(i(1), by: i(2))
        case "dragfavourite": model.moveFavourites([i(1)], i(2))
        case "choose": guard let p = model.overview.packs.first(where: { $0.id == s(1) }) else { return ["error": "no such pack"] }; model.choose(p)
        case "tick": guard let x = Step(rawValue: i(1)) else { return ["error": "no such step"] }; model.tick(x)
        case "makepack": model.makePack()
        case "load": model.load()
        case "logs": model.getLogs()
        case "dismiss": model.loader.dismiss()
        case "test": model.setTest(s(1), Verdict(rawValue: s(2)))
        case "note": model.setNote(s(1), s(2))
        case "drop": model.addFile = s(1).isEmpty ? nil : URL(fileURLWithPath: s(1))
        case "addlook":
            switch await model.addLook(URL(fileURLWithPath: s(1)), name: s(2), kind: given(3)?.text, slot: given(4)?.int) {
            case .success(let a): return ["slot": a.look.slot, "name": a.look.name, "fit": a.fit, "said": a.said, "preview": a.preview ?? ""]
            case .failure(let t): return ["trouble": t.text, "steps": t.steps]
            }
        case "removelook": if let t = await model.removeLook(i(1)) { return ["trouble": t.text] }
        case "camera": model.camera.play(s(1))
        case "eject": do { try await model.camera.unmount() } catch { return ["error": "\(error)"] }
        case "pick": return ["picked": model.pick(URL(fileURLWithPath: s(1)))]
        case "reload": await model.reload()
        case "close": closeAnswer = given(1)?.bool; app.window.performClose(nil); try? await Task.sleep(for: .milliseconds(300)); return ["questions": questions]
        case "quit": closeAnswer = given(1)?.bool; app.quit(); try? await Task.sleep(for: .milliseconds(300)); return ["questions": questions]
        case "terminalcall": let r = Loader.terminalCall(s(1), standIn: nil); return ["program": r.program, "arguments": r.arguments]
        case "plain": return ["text": Loader.plain(s(1))]
        case "usb": return ["states": c.dropFirst().map { CameraWatch.camera($0["product"].int, $0["name"].text)?.key ?? "" }]
        case "size": app.window.setFrame(NSRect(origin: TestWindow.away, size: CGSize(width: i(1), height: i(2))), display: true)
        case "dark": TestWindow.look(b(1))
        case "scroll":      // everything in the window that can be scrolled, by so many points from its top
            func all(_ v: NSView) -> [NSScrollView] { (v as? NSScrollView).map { [$0] } ?? v.subviews.flatMap(all) }
            for v in app.window.contentView.map(all) ?? [] {
                guard let d = v.documentView else { continue }
                let top = d.isFlipped ? -v.contentInsets.top : d.frame.height - v.contentSize.height, end = max(-v.contentInsets.top, d.frame.height - v.contentView.bounds.height + v.contentInsets.bottom)
                v.contentView.scroll(to: NSPoint(x: v.contentView.bounds.minX, y: d.isFlipped ? min(end, top + CGFloat(i(1))) : top - CGFloat(i(1)))); v.reflectScrolledClipView(v.contentView)
            }
        case "snapshot": return shoot(s(1)) ? [:] : ["error": "no picture"]
        case "windows": return ["windows": NSApp.windows.map { w in ["class": "\(type(of: w))", "visible": w.isVisible, "alpha": w.alphaValue, "frame": [w.frame.minX, w.frame.minY, w.frame.width, w.frame.height], "sheet": w.isSheet, "level": w.level.rawValue, "drawn": w.occlusionState.contains(.visible)] as [String: Any] }]
        case "menu": return ["menu": (NSApp.mainMenu?.items ?? []).flatMap { m in (m.submenu?.items ?? []).map { "\(m.submenu!.title) > \($0.title) [\($0.keyEquivalent)]" } }]
        default: return ["error": "unknown command \(s(0))"]
        }
        return [:]
    }

    private static func state() -> [String: Any] {
        let l = model.loader, worst = Stall.worst
        Stall.worst = 0
        var d: [String: Any] = [
            "page": model.page.rawValue, "home": model.home?.path ?? "", "title": app.window.title, "stall": worst, "onscreen": TestWindow.onScreen, "terminal_shown": TerminalApp.shown, "active": NSApp.isActive, "copied": Env.clipboard.string(forType: .string) ?? "",
            "camera": model.camera.state.key, "disks": model.camera.disks.map(\.name), "unmounted": model.camera.unmounted.sorted(),
            "packs": model.overview.packs.map { ["id": $0.id, "name": $0.name, "main": $0.main, "intact": $0.intact, "real": $0.real, "simulated": $0.simulated] },
            "pack": model.pack?.id ?? "", "problems": model.overview.problems, "groups": model.groups.count, "mods": model.mods.count, "order": model.testOrder.map(\.id),
            "looks": model.looks.map { ["slot": $0.slot, "name": $0.name, "own": $0.own] }, "looks_ok": model.overview.looksOK,
            "setup": model.setup.json, "needs_build": model.needsBuild, "has_setup": model.hasSetup, "building": model.building, "just_built": model.justBuilt,
            "warnings": model.warnings, "changes": model.changes, "troubles": model.troubles.mapValues { ["text": $0.text, "steps": $0.steps, "detail": $0.detail] },
            "tests": model.tests.mapValues { ["state": $0.state?.rawValue ?? "none", "note": $0.note] }, "tested": model.tested, "ever_loaded": model.everLoaded,
            "steps": Step.allCases.map { "\(model.state(of: $0))" }, "says": Step.allCases.map { model.explanation($0) }, "not_ready": model.notReady ?? "", "can_load": model.canLoad, "can_get_logs": model.canGetLogs, "can_add_look": model.canAddLook,
            "phase": phase, "lines": l.lines.map(\.text), "cancelled": l.cancelled, "awake": l.keepsAwake, "questions": questions,
        ]
        if let p = l.progress { d["progress"] = ["text": p.text, "share": p.share as Any? ?? NSNull()] }
        if let o = l.outcome { d["outcome"] = ["state": o.state, "sentence": o.sentence, "why": o.why, "detail": o.detail, "steps": o.steps, "notes": o.notes, "kind": "\(o.kind)"] }
        if case .preparing(let t) = l.phase { d["preparing"] = t }
        return d
    }

    // MARK: what VoiceOver sees
    private static var awake = false
    private static func text(_ o: AnyObject, _ name: String) -> String {
        let s = Selector((name))
        guard let v = (o.responds(to: s) ? o.perform(s)?.takeUnretainedValue() : nil) ?? old(o, name.replacingOccurrences(of: "accessibility", with: "AX")) else { return "" }
        return (v as? NSAttributedString)?.string ?? "\(v)"
    }
    /// The rows of a list still answer in the older way.
    private static func old(_ o: AnyObject, _ name: String) -> AnyObject? {
        let names = NSSelectorFromString("accessibilityAttributeNames"), value = NSSelectorFromString("accessibilityAttributeValue:")
        guard o.responds(to: names), o.responds(to: value), (o.perform(names)?.takeUnretainedValue() as? [String])?.contains(name) == true else { return nil }
        return o.perform(value, with: name)?.takeUnretainedValue()
    }
    private static func flag(_ o: AnyObject, _ name: String) -> Bool {
        let s = Selector((name))
        guard o.responds(to: s), let m = class_getMethodImplementation(type(of: o), s) else { return false }
        return unsafeBitCast(m, to: (@convention(c) (AnyObject, Selector) -> Bool).self)(o, s)
    }
    private static func children(_ o: AnyObject) -> [AnyObject] {
        for n in ["accessibilityChildrenInNavigationOrder", "accessibilityChildren"] {
            let s = Selector((n))
            if o.responds(to: s), let c = o.perform(s)?.takeUnretainedValue() as? [AnyObject], !c.isEmpty { return c }
        }
        return old(o, "AXChildren") as? [AnyObject] ?? []
    }
    private static func all() async -> [(AnyObject, Int)] {
        if !awake {      // SwiftUI only builds the tree when somebody reads it
            awake = true
            NSApp.perform(Selector(("setAccessibilityEnhancedUserInterface:")), with: true as NSNumber)
            NSApp.windows.forEach { _ = children($0) }
            try? await Task.sleep(for: .milliseconds(700))
        }
        var r: [(AnyObject, Int)] = [], seen = Set<ObjectIdentifier>()
        func walk(_ o: AnyObject, _ d: Int) { guard d < 60, seen.insert(ObjectIdentifier(o)).inserted else { return }; r.append((o, d)); children(o).forEach { walk($0, d + 1) } }
        for w in NSApp.windows where w.isVisible { walk(w, 0) }
        return r
    }
    private static func tree() async -> [[String: Any]] {
        await all().map { o, d in
            ["depth": d, "role": text(o, "accessibilityRole"), "label": text(o, "accessibilityLabel"), "title": text(o, "accessibilityTitle"), "value": text(o, "accessibilityValue"), "help": text(o, "accessibilityHelp"),
             "placeholder": text(o, "accessibilityPlaceholderValue"), "enabled": flag(o, "isAccessibilityEnabled"), "type": "\(type(of: o))"]
        }
    }
    private static func press(_ label: String, nth: Int) async -> Bool {
        let fit = await all().map(\.0).filter { o in
            ["AXButton", "AXCheckBox", "AXRadioButton", "AXLink", "AXDisclosureTriangle"].contains(text(o, "accessibilityRole")) && (text(o, "accessibilityLabel") == label || text(o, "accessibilityTitle") == label)
        }
        guard fit.indices.contains(nth), flag(fit[nth], "isAccessibilityEnabled") else { return false }
        if let b = (fit[nth] as? NSCell)?.controlView as? NSButton { b.performClick(nil); return true }      // the buttons of an alert
        return flag(fit[nth], "accessibilityPerformPress")
    }
}
