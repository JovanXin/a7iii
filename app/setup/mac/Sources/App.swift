// Start-up: one window, the menus, and the question before the app closes while a loader is at work.
import AppKit
import SwiftUI

@main enum A7Mods {
    @MainActor static let delegate = AppDelegate()
    @MainActor static func main() {
        signal(SIGPIPE, SIG_IGN)
        LogFile.open(); log("A7 Mods starts as process \(getpid())")
        let app = NSApplication.shared
        app.setActivationPolicy(Env.testing ? .accessory : .regular)
        app.delegate = delegate
        app.run()
    }
}

@MainActor final class AppDelegate: NSObject, NSApplicationDelegate, NSWindowDelegate, NSMenuItemValidation {
    let model = AppModel()
    private(set) var window: NSWindow!
    private var sure = false, asking = false, saving = false

    func applicationDidFinishLaunching(_ n: Notification) {
        NSWindow.allowsAutomaticWindowTabbing = false
        makeMenus(); makeWindow()
        model.start()
        if Env.testing { Selftest.start(self) } else if !NSApp.isHidden { NSApp.activate() }
    }
    private func makeWindow() {
        let style: NSWindow.StyleMask = [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView]
        let place = NSRect(origin: Env.testing ? TestWindow.away : .zero, size: Env.size)
        window = Env.testing ? TestWindow(contentRect: place, styleMask: style, backing: .buffered, defer: false) : NSWindow(contentRect: place, styleMask: style, backing: .buffered, defer: false)
        let host = NSHostingController(rootView: RootView(model: model))
        host.sceneBridgingOptions = [.toolbars, .title]
        host.sizingOptions = []
        window.contentViewController = host
        window.title = "A7 Mods"
        window.titlebarSeparatorStyle = .none
        window.isReleasedWhenClosed = false; window.isRestorable = false; window.tabbingMode = .disallowed
        window.delegate = self
        window.minSize = NSSize(width: 900, height: 600)
        window.setFrame(place, display: false)
        if Env.testing { TestWindow.show(window) } else {
            window.center()
            window.setFrameAutosaveName("main")
            window.makeKeyAndOrderFront(nil)
        }
    }

    // MARK: closing
    func applicationShouldTerminateAfterLastWindowClosed(_ s: NSApplication) -> Bool { true }
    func applicationSupportsSecureRestorableState(_ s: NSApplication) -> Bool { true }
    func windowShouldClose(_ w: NSWindow) -> Bool {
        if !model.loader.busy || sure { return true }
        ask { [self] yes in if yes { sure = true; window.close() } }
        return false
    }
    func applicationShouldTerminate(_ s: NSApplication) -> NSApplication.TerminateReply {
        if model.loader.busy, !sure {
            ask { [self] yes in if yes { sure = true; quit() } }
            return .terminateCancel
        }
        guard model.unsaved, !saving else { return .terminateNow }
        saving = true      // the last change goes to the disk first, but a stuck backend does not hold the app for long
        RunLoop.main.add(Timer(timeInterval: 6, repeats: false) { _ in MainActor.assumeIsolated { NSApp.reply(toApplicationShouldTerminate: true) } }, forMode: .common)
        Task { await model.flush(); NSApp.reply(toApplicationShouldTerminate: true) }
        return .terminateLater
    }
    /// From the run loop, as a menu does it: AppKit waits for the answer above in a loop of its own, and called from a task that loop would keep the save from running.
    func quit() { NSApp.perform(#selector(NSApplication.terminate(_:)), with: nil, afterDelay: 0) }
    /// The loader goes on whatever the answer is; the question only makes sure the cable stays in.
    private func ask(_ then: @escaping (Bool) -> Void) {
        guard !asking else { return }
        let title: String, text: String
        if model.loader.phase == .opening || model.loader.phase == .password {
            title = "The Terminal window is still waiting for your password."
            text = "If you close A7 Mods now, close that window too. Otherwise the loader starts as soon as the password is typed."
        } else if model.loader.atWork {
            title = model.loader.job == .logs ? "The logs are still being read." : "The mods are still going into the camera."
            text = "The loader goes on without A7 Mods, so keep the cable in. Open A7 Mods again to see how it ended."
        } else { title = "The load is about to start."; text = "If you close A7 Mods now, nothing is sent to the camera." }
        if Env.testing, let answer = Selftest.asked(title, text) { return then(answer) }
        asking = true
        let a = NSAlert()
        a.messageText = title; a.informativeText = text
        a.addButton(withTitle: "Keep It Open"); a.addButton(withTitle: "Close Anyway")
        a.beginSheetModal(for: window) { [self] r in asking = false; if r == .alertSecondButtonReturn { then(true) } else { then(false) } }
    }

    // MARK: menus
    private func makeMenus() {
        let main = NSMenu()
        func menu(_ title: String, _ fill: (NSMenu) -> Void) { let i = NSMenuItem(), m = NSMenu(title: title); fill(m); i.submenu = m; main.addItem(i) }
        @discardableResult func item(_ m: NSMenu, _ title: String, _ action: Selector?, _ key: String = "", _ mask: NSEvent.ModifierFlags = .command, mine: Bool = false) -> NSMenuItem {
            let i = NSMenuItem(title: title, action: action, keyEquivalent: key)
            i.keyEquivalentModifierMask = mask; i.target = mine ? self : nil; m.addItem(i)
            return i
        }
        menu("A7 Mods") { m in
            item(m, "About A7 Mods", #selector(NSApplication.orderFrontStandardAboutPanel(_:)))
            m.addItem(.separator())
            item(m, "Hide A7 Mods", #selector(NSApplication.hide(_:)), "h")
            item(m, "Hide Others", #selector(NSApplication.hideOtherApplications(_:)), "h", [.command, .option])
            item(m, "Show All", #selector(NSApplication.unhideAllApplications(_:)))
            m.addItem(.separator())
            item(m, "Quit A7 Mods", #selector(NSApplication.terminate(_:)), "q")
        }
        menu("File") { m in
            item(m, "Add a Look…", #selector(addLook), "o", mine: true)
            m.addItem(.separator())
            item(m, "Choose Mods Folder…", #selector(chooseFolder), mine: true)
            item(m, "Open Mods Folder in Finder", #selector(openFolder), mine: true)
            m.addItem(.separator())
            item(m, "Close Window", #selector(NSWindow.performClose(_:)), "w")
        }
        menu("Edit") { m in
            item(m, "Undo", Selector(("undo:")), "z"); item(m, "Redo", Selector(("redo:")), "z", [.command, .shift])
            m.addItem(.separator())
            item(m, "Cut", #selector(NSText.cut(_:)), "x"); item(m, "Copy", #selector(NSText.copy(_:)), "c"); item(m, "Paste", #selector(NSText.paste(_:)), "v"); item(m, "Select All", #selector(NSText.selectAll(_:)), "a")
            m.addItem(.separator())
            item(m, "Search the Mods", #selector(search), "f", mine: true)
        }
        menu("View") { m in
            for (n, p) in Page.allCases.enumerated() { item(m, p.title, #selector(go(_:)), String(n + 1), mine: true).representedObject = p.rawValue }
            m.addItem(.separator())
            item(m, "Show or Hide Sidebar", #selector(NSSplitViewController.toggleSidebar(_:)), "s", [.command, .control])
            item(m, "Enter Full Screen", #selector(NSWindow.toggleFullScreen(_:)), "f", [.command, .control])
        }
        menu("Window") { m in
            item(m, "Minimize", #selector(NSWindow.performMiniaturize(_:)), "m"); item(m, "Zoom", #selector(NSWindow.performZoom(_:)))
            NSApp.windowsMenu = m
        }
        menu("Help") { m in item(m, "A7 Mods Help", #selector(help), "?", mine: true) }
        NSApp.mainMenu = main
    }
    func validateMenuItem(_ i: NSMenuItem) -> Bool {
        switch i.action {
        case #selector(go(_:)): i.state = i.representedObject as? String == model.page.rawValue ? .on : .off; return model.home != nil
        case #selector(chooseFolder): return !model.loader.busy && !model.building && !model.addingLook
        case #selector(addLook): return model.canAddLook
        case #selector(openFolder), #selector(search), #selector(help): return model.home != nil
        default: return true
        }
    }
    @objc private func go(_ i: NSMenuItem) { if let p = Page(rawValue: i.representedObject as? String ?? "") { model.page = p } }
    @objc private func help() { model.page = .help }
    @objc private func chooseFolder() { choose(model) { ok in if !ok { NSSound.beep() } } }
    @objc private func openFolder() { if let h = model.home { NSWorkspace.shared.open(h) } }
    @objc private func addLook() { model.page = .looks; pickCube(model) }
    @objc private func search() {
        model.page = .mods
        Task { for _ in 0..<20 { if let f = SearchField.current, f.window != nil { f.window?.makeFirstResponder(f); return }; try? await Task.sleep(for: .milliseconds(25)) } }
    }
}
