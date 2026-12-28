// Start-up, window and menu.
import AppKit
import WebKit
import CoreImage

let helpUSB = "On the camera: MENU, 5th tab (Setup), USB Connection: PC Remote. If it is greyed out: MENU, Network tab, Ctrl w/ Smartphone: Off. Then plug in the USB cable and switch the camera on."
let helpWiFi = "On the camera: MENU, Network tab, Ctrl w/ Smartphone: On. Then on the Mac join the Wi-Fi named DIRECT-xxxx:ILCE-7M3 with the password the camera shows."

struct Options {
    var headless = false, port: UInt16 = 8770, link = "", lan = false, pinForAll = false, lock = 30.0
    var snapshot: String? = nil
    init(_ a: [String]) {
        var i = 1
        func next() -> String { i += 1; return i < a.count ? a[i] : "" }
        while i < a.count {
            switch a[i] {
            case "--headless": headless = true
            case "--port": port = UInt16(next()) ?? 8770
            case "--link": link = next()
            case "--lan": lan = true
            case "--pin-for-all": pinForAll = true          // tests only: adds a check, never removes one
            case "--lock-seconds": lock = Double(next()) ?? 30
            case "--snapshot": snapshot = next()
            default: break
            }
            i += 1
        }
    }
}

func makeLink(_ spec: String) -> (CameraLink, String) {
    let parts = spec.split(separator: "=", maxSplits: 1).map(String.init)
    let arg = parts.count > 1 ? parts[1] : nil
    switch parts.first {
    case "usb": return (SonyLink(name: "usb", USBFinder.shared), "usb")
    case "fake-usb": return (SonyLink(name: "usb", FakeCamera.shared), "usb")
    case "wifi": return (WifiLink(base: arg ?? "http://192.168.122.1:64321"), "wifi")
    case "mod": return (ModLink(address: arg), "mod")
    default: return (DemoLink(), "demo")
    }
}

final class WebDelegate: NSObject, WKNavigationDelegate, WKUIDelegate, WKDownloadDelegate {
    var onDownload: ((URL?) -> Void)?
    func webView(_ w: WKWebView, decidePolicyFor a: WKNavigationAction, decisionHandler: @escaping @MainActor (WKNavigationActionPolicy) -> Void) {
        if a.shouldPerformDownload { return decisionHandler(.download) }
        decisionHandler(.allow)
    }
    func webView(_ w: WKWebView, decidePolicyFor r: WKNavigationResponse, decisionHandler: @escaping @MainActor (WKNavigationResponsePolicy) -> Void) {
        let attach = (r.response as? HTTPURLResponse)?.value(forHTTPHeaderField: "Content-Disposition")?.hasPrefix("attachment") == true
        decisionHandler(attach || !r.canShowMIMEType ? .download : .allow)
    }
    func webView(_ w: WKWebView, navigationAction: WKNavigationAction, didBecome d: WKDownload) { d.delegate = self }
    func webView(_ w: WKWebView, navigationResponse: WKNavigationResponse, didBecome d: WKDownload) { d.delegate = self }
    func download(_ d: WKDownload, decideDestinationUsing r: URLResponse, suggestedFilename: String, completionHandler: @escaping @MainActor (URL?) -> Void) {
        let name = (suggestedFilename as NSString).lastPathComponent
        if let dir = ProcessInfo.processInfo.environment["A7_DOWNLOAD_DIR"] {      // tests: no panel
            let u = URL(fileURLWithPath: dir).appendingPathComponent(name)
            onDownload?(u); return completionHandler(u)
        }
        let p = NSSavePanel(); p.nameFieldStringValue = name
        p.begin { ok in
            if ok == .OK, let u = p.url { try? FileManager.default.removeItem(at: u); completionHandler(u) } else { completionHandler(nil) }
        }
    }
    func webView(_ w: WKWebView, createWebViewWith c: WKWebViewConfiguration, for a: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if a.targetFrame == nil { w.load(a.request) }
        return nil
    }
    func webView(_ w: WKWebView, runOpenPanelWith p: WKOpenPanelParameters, initiatedByFrame: WKFrameInfo, completionHandler: @escaping @MainActor ([URL]?) -> Void) {
        let o = NSOpenPanel(); o.allowsMultipleSelection = p.allowsMultipleSelection; o.canChooseDirectories = p.allowsDirectories
        o.begin { r in completionHandler(r == .OK ? o.urls : nil) }
    }
    func webView(_ w: WKWebView, runJavaScriptAlertPanelWithMessage m: String, initiatedByFrame: WKFrameInfo, completionHandler: @escaping @MainActor () -> Void) {
        let a = NSAlert(); a.messageText = m; a.runModal(); completionHandler()
    }
    func webView(_ w: WKWebView, runJavaScriptConfirmPanelWithMessage m: String, initiatedByFrame: WKFrameInfo, completionHandler: @escaping @MainActor (Bool) -> Void) {
        let a = NSAlert(); a.messageText = m; a.addButton(withTitle: "OK"); a.addButton(withTitle: "Cancel")
        completionHandler(a.runModal() == .alertFirstButtonReturn)
    }
}

func qrImage(_ s: String) -> NSImage? {
    guard let f = CIFilter(name: "CIQRCodeGenerator") else { return nil }
    f.setValue(Data(s.utf8), forKey: "inputMessage")
    guard let o = f.outputImage?.transformed(by: CGAffineTransform(scaleX: 8, y: 8)),
          let cg = CIContext().createCGImage(o, from: o.extent) else { return nil }
    return NSImage(cgImage: cg, size: NSSize(width: o.extent.width, height: o.extent.height))
}

final class AppDelegate: NSObject, NSApplicationDelegate, NSMenuDelegate {
    let hub: Hub, server: Server, sets: Sets, faces: FaceFinder
    var window: NSWindow!, web: WKWebView!
    let delegate = WebDelegate()
    var spec: String, why = ""
    var qrWindow: NSWindow?
    let connectionMenu = NSMenu(title: "Connection"), phoneMenu = NSMenu(title: "Phones")
    let specs = [("USB cable (PC Remote)", "usb"), ("Camera's Wi-Fi", "wifi"), ("Demo", "demo")]      // "mod" only from the command line: the Wi-Fi Sync mod serves its live picture to browsers

    init(_ hub: Hub, _ server: Server, _ spec: String) { self.hub = hub; self.server = server; self.spec = spec; sets = Sets(hub); faces = FaceFinder(hub); server.sets = sets }

    func applicationDidFinishLaunching(_ n: Notification) {
        buildMenu()
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1100, height: 760), styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        window.isReleasedWhenClosed = false
        window.collectionBehavior = [.fullScreenPrimary]
        let conf = WKWebViewConfiguration()
        conf.mediaTypesRequiringUserActionForPlayback = []
        conf.preferences.isElementFullscreenEnabled = true
        web = WKWebView(frame: window.contentView!.bounds, configuration: conf)
        web.autoresizingMask = [.width, .height]
        web.navigationDelegate = delegate; web.uiDelegate = delegate
        window.contentView!.addSubview(web)
        window.center()
        window.setFrameAutosaveName("monitor")
        window.makeKeyAndOrderFront(nil)
        NSApp.activate()
        hub.onState = { s in DispatchQueue.main.async { self.why = s.why; self.title() } }
        server.onPort = { _ in DispatchQueue.main.async { if self.web.url == nil { self.loadPage() }; self.title() } }
        ModLink.onFound = { url in DispatchQueue.main.async { if self.spec.hasPrefix("mod") { self.web.load(URLRequest(url: url)) } } }
        server.start(want: 8770, lan: false)
        connect(spec)
    }
    func loadPage() { if server.port != 0 { web.load(URLRequest(url: URL(string: "http://127.0.0.1:\(server.port)/monitor")!)) } }
    func title() {
        var t = "A7 Monitor"
        if server.lan { t += "  -  phones: \(phoneURL())  PIN \(server.pin)" }
        window.title = t
        window.subtitle = why
    }
    func phoneURL() -> String { "http://\(lanIP() ?? localName()):\(server.port)/" }
    func connect(_ s: String) {
        spec = s
        let (l, name) = makeLink(s)
        hub.setLink(l, name: name)
        loadPage()
    }
    @objc func pick(_ i: NSMenuItem) {
        guard var s = i.representedObject as? String else { return }
        if s == "mod" {
            let a = NSAlert(); a.messageText = "Camera with Wi-Fi Sync mod"
            a.informativeText = "Leave empty to search for the camera, or type its address."
            let f = NSTextField(frame: NSRect(x: 0, y: 0, width: 240, height: 24)); f.placeholderString = "192.168.122.1"
            a.accessoryView = f; a.addButton(withTitle: "Connect"); a.addButton(withTitle: "Cancel")
            if a.runModal() != .alertFirstButtonReturn { return }
            let t = f.stringValue.trimmingCharacters(in: .whitespaces)
            if !t.isEmpty { s = "mod=" + t }
            spec = "mod"
            let (l, name) = makeLink(s); hub.setLink(l, name: name); loadPage()
            UserDefaults.standard.set("mod", forKey: "link")
            return
        }
        UserDefaults.standard.set(s, forKey: "link")      // only what the user picked is remembered
        connect(s)
    }
    @objc func togglePhones() {
        server.setLAN(!server.lan) { DispatchQueue.main.async { self.title(); if !self.server.lan { self.qrWindow?.close() } } }
    }
    @objc func showQR() {
        let w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 340, height: 400), styleMask: [.titled, .closable], backing: .buffered, defer: false)
        w.isReleasedWhenClosed = false; w.title = "Open on a phone or tablet"
        let v = NSImageView(frame: NSRect(x: 30, y: 80, width: 280, height: 280)); v.image = qrImage(phoneURL()); v.imageScaling = .scaleProportionallyUpOrDown
        let l = NSTextField(labelWithString: "\(phoneURL())\nPIN \(server.pin)")
        l.alignment = .center; l.font = .monospacedSystemFont(ofSize: 15, weight: .semibold); l.isSelectable = true
        l.frame = NSRect(x: 10, y: 20, width: 320, height: 44)
        w.contentView!.addSubview(v); w.contentView!.addSubview(l); w.center(); w.makeKeyAndOrderFront(nil); qrWindow = w
    }
    @objc func reload() { if spec.hasPrefix("mod") { connect(spec) } else { loadPage() } }
    @objc func openPhotos() {
        let u = photoFolder(); try? FileManager.default.createDirectory(at: u, withIntermediateDirectories: true); NSWorkspace.shared.open(u)
    }
    @objc func mergePhotos(_ i: NSMenuItem) { if let id = i.representedObject as? String { sets.open(id) } }
    @objc func focusData() {
        let u = photoFolder().appendingPathComponent("focus data \(Int(Date().timeIntervalSince1970)).txt"), a = NSAlert()
        a.messageText = "Save Focus Data"
        a.informativeText = "Connect the camera by cable and point it at a face. For 20 seconds move the camera a little and half-press the shutter button a few times. The file shows whether the camera sends its focus boxes with the picture."
        a.addButton(withTitle: "Start"); a.addButton(withTitle: "Cancel")
        if a.runModal() != .alertFirstButtonReturn { return }
        _ = FocusData.record(u) { n in DispatchQueue.main.async {
            let b = NSAlert(); b.messageText = n > 0 ? "Saved: \(u.lastPathComponent)" : "No picture came over the cable."
            b.informativeText = n > 0 ? "\(n) pictures, in the folder A7 Monitor in Pictures." : ""; b.runModal()
            if n > 0 { NSWorkspace.shared.activateFileViewerSelecting([u]) } else { try? FileManager.default.removeItem(at: u) } } }
    }
    @objc func help() {
        let a = NSAlert(); a.messageText = "Connecting the camera"
        a.informativeText = "USB cable\n\(helpUSB)\n\nCamera's Wi-Fi\n\(helpWiFi)"
        a.runModal()
    }

    func menuNeedsUpdate(_ m: NSMenu) {
        if m === connectionMenu { m.items.forEach { $0.state = ($0.representedObject as? String) == String(spec.split(separator: "=").first ?? "") ? .on : .off } }
        if m === phoneMenu {
            m.removeAllItems()
            let t = NSMenuItem(title: "Allow Phones and Tablets", action: #selector(togglePhones), keyEquivalent: "")
            t.target = self; t.state = server.lan ? .on : .off; m.addItem(t)
            if server.lan {
                m.addItem(.separator())
                for s in ["Address: \(phoneURL())", "or http://\(localName()):\(server.port)/", "PIN: \(server.pin)"] { m.addItem(NSMenuItem(title: s, action: nil, keyEquivalent: "")) }
                let q = NSMenuItem(title: "Show QR Code...", action: #selector(showQR), keyEquivalent: ""); q.target = self; m.addItem(q)
            }
        }
    }
    func buildMenu() {
        let main = NSMenu()
        func sub(_ menu: NSMenu) { let i = NSMenuItem(); i.submenu = menu; main.addItem(i) }
        func item(_ m: NSMenu, _ t: String, _ a: Selector?, _ k: String = "", target: AnyObject? = nil) -> NSMenuItem {
            let i = NSMenuItem(title: t, action: a, keyEquivalent: k); i.target = target; m.addItem(i); return i }
        let app = NSMenu(title: "A7 Monitor"); sub(app)
        _ = item(app, "Show Photos Folder", #selector(openPhotos), target: self)
        let merge = NSMenu(title: "Merge Photos"), mi = NSMenuItem(title: "Merge Photos", action: nil, keyEquivalent: ""); mi.submenu = merge; app.addItem(mi)
        for m in setModes { item(merge, m.title + "...", #selector(mergePhotos(_:)), target: self).representedObject = m.id }
        app.addItem(.separator())
        _ = item(app, "Quit A7 Monitor", #selector(NSApplication.terminate(_:)), "q")
        let edit = NSMenu(title: "Edit"); sub(edit)
        _ = item(edit, "Cut", #selector(NSText.cut(_:)), "x"); _ = item(edit, "Copy", #selector(NSText.copy(_:)), "c")
        _ = item(edit, "Paste", #selector(NSText.paste(_:)), "v"); _ = item(edit, "Select All", #selector(NSText.selectAll(_:)), "a")
        let view = NSMenu(title: "View"); sub(view)
        _ = item(view, "Reload", #selector(reload), "r", target: self)
        item(view, "Enter Full Screen", #selector(NSWindow.toggleFullScreen(_:)), "f").keyEquivalentModifierMask = [.command, .control]
        _ = item(view, "Close Window", #selector(NSWindow.performClose(_:)), "w")
        sub(connectionMenu); connectionMenu.delegate = self
        for (t, s) in specs { item(connectionMenu, t, #selector(pick(_:)), target: self).representedObject = s }
        sub(phoneMenu); phoneMenu.delegate = self; menuNeedsUpdate(phoneMenu)
        let h = NSMenu(title: "Help"); sub(h)
        _ = item(h, "Connecting the Camera", #selector(help), target: self)
        _ = item(h, "Save Focus Data...", #selector(focusData), target: self)
        NSApp.mainMenu = main
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ s: NSApplication) -> Bool { true }
}

/// Test aid: load the page in an invisible web view, try a download, save a snapshot, leave.
func runSnapshot(_ server: Server, _ out: String) {
    let app = NSApplication.shared
    app.setActivationPolicy(.prohibited)
    let web = WKWebView(frame: NSRect(x: 0, y: 0, width: 1100, height: 760))
    let d = WebDelegate(); web.navigationDelegate = d; web.uiDelegate = d
    d.onDownload = { u in log("download \(u?.lastPathComponent ?? "")") }
    server.onPort = { p in DispatchQueue.main.async { web.load(URLRequest(url: URL(string: "http://127.0.0.1:\(p)/monitor")!)) } }
    DispatchQueue.main.asyncAfter(deadline: .now() + 3) {
        web.evaluateJavaScript("var a=document.createElement('a');a.href=URL.createObjectURL(new Blob(['still']));a.download='still.txt';document.body.appendChild(a);a.click();1")
    }
    DispatchQueue.main.asyncAfter(deadline: .now() + 4.5) {
        web.takeSnapshot(with: nil) { img, e in
            if let img = img, let t = img.tiffRepresentation, let r = NSBitmapImageRep(data: t), let png = r.representation(using: .png, properties: [:]) {
                try? png.write(to: URL(fileURLWithPath: out)); exit(0)
            }
            log("snapshot failed \(String(describing: e))"); exit(1)
        }
    }
    withExtendedLifetime((web, d)) { app.run() }
}

@main struct Main {
    static func main() {
        signal(SIGPIPE, SIG_IGN)
        let o = Options(CommandLine.arguments)
        let hub = Hub(), server = Server(hub)
        server.pinForAll = o.pinForAll; server.lockSeconds = o.lock
        if o.headless || o.snapshot != nil {
            let sets = Sets(hub), faces = FaceFinder(hub); server.sets = sets
            defer { withExtendedLifetime((sets, faces)) {} }
            let (l, name) = makeLink(o.link.isEmpty ? "demo" : o.link)
            ModLink.onFound = { u in print("MOD \(u.absoluteString)") }
            setvbuf(stdout, nil, _IOLBF, 0)
            var first = true
            hub.setLink(l, name: name)
            if let out = o.snapshot {
                let (port, lan) = (o.port, o.lan)
                DispatchQueue.main.async { server.start(want: port, lan: lan) }
                return runSnapshot(server, out)
            }
            server.onPort = { p in print("PORT \(p) PIN \(server.pin) LAN \(server.lan ? 1 : 0)"); first = false; _ = first }
            server.start(want: o.port, lan: o.lan)
            // test controls on stdin; end of input = quit
            DispatchQueue.global().async {
                while let line = readLine() {
                    let w = line.split(separator: " ").map(String.init)
                    if w.first == "lan" { server.setLAN(w.last == "1") }
                    else if w.first == "merge", w.count > 2, let m = setModes.first(where: { $0.id == w[1] }) { sets.take([URL(fileURLWithPath: w[2...].joined(separator: " "))], m, [:]) }   // tests: what the file dialog does
                    else if w.first == "focusdata" { _ = FocusData.record(URL(fileURLWithPath: w[1])) { n in log("focus data \(n)") } }
                    else if w.first == "link", w.count == 2 { let (l, n) = makeLink(w[1]); hub.setLink(l, name: n) }
                    else { FakeCamera.shared.control(w) }
                }
                exit(0)
            }
            RunLoop.main.run()
        } else {
            let app = NSApplication.shared
            app.setActivationPolicy(.regular)
            let spec = o.link.isEmpty ? (UserDefaults.standard.string(forKey: "link") ?? "usb") : o.link
            let d = AppDelegate(hub, server, spec)
            app.delegate = d
            withExtendedLifetime(d) { app.run() }
        }
    }
}
