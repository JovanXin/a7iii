// A7 Monitor for iPad (and iPhone): the same camera link, server and page as on the Mac, in one full-screen window.
import SwiftUI
import WebKit

let helpUSB = "On the camera: MENU, 5th tab (Setup), USB Connection: PC Remote. If it is greyed out: MENU, Network tab, Ctrl w/ Smartphone: Off. Then plug in the USB cable and switch the camera on."
let helpWiFi = "On the camera: MENU, Network tab, Ctrl w/ Smartphone: On. Then in this device's Settings join the Wi-Fi named DIRECT-xxxx:ILCE-7M3 with the password the camera shows."

func makeLink(_ s: String) -> CameraLink {
    switch s {
    case "usb": return SonyLink(name: "usb", USBFinder.shared)
    case "wifi": return WifiLink(base: "http://192.168.122.1:64321")
    default: return DemoLink()
    }
}
let linkNames = [("usb", "USB cable"), ("wifi", "Camera's Wi-Fi"), ("demo", "Demo (no camera)")]

@MainActor final class Pad: NSObject, ObservableObject, WKNavigationDelegate, WKUIDelegate, WKDownloadDelegate {
    let hub = Hub()
    let server: Server, sets: Sets, faces: FaceFinder
    let web: WKWebView
    @Published var link = UserDefaults.standard.string(forKey: "link") ?? "usb"
    @Published var note = ""
    @Published var port = 0
    @Published var phones = false
    @Published var saved: [URL] = []
    private var target: URL?

    override init() {
        server = Server(hub); server.page = Data(pageHTML.utf8)
        sets = Sets(hub); faces = FaceFinder(hub); server.sets = sets
        let c = WKWebViewConfiguration()
        c.mediaTypesRequiringUserActionForPlayback = []
        #if os(iOS)
        c.allowsInlineMediaPlayback = true
        #endif
        web = WKWebView(frame: .zero, configuration: c)
        super.init()
        web.navigationDelegate = self; web.uiDelegate = self
        #if os(iOS)
        web.scrollView.contentInsetAdjustmentBehavior = .never; web.scrollView.bounces = false; web.isOpaque = false; web.backgroundColor = .black
        #endif
        hub.onState = { s in Task { @MainActor in self.note = s.why.isEmpty ? s.camera : String(s.why.prefix { $0 != "." }) } }
        server.onPort = { p in Task { @MainActor in let new = self.port != Int(p); self.port = Int(p); if new { self.load() } } }
        connect(link)
        server.start(want: 8770, lan: false)
    }
    func load() { if port != 0 { web.load(URLRequest(url: URL(string: "http://127.0.0.1:\(port)/monitor")!)) } }
    func connect(_ s: String) {
        link = s; UserDefaults.standard.set(s, forKey: "link")
        hub.setLink(makeLink(s), name: s)
    }
    func share(_ on: Bool) { phones = on; server.setLAN(on) }
    /// The system cuts the app's own server while it is in the background.
    func back() { if port != 0 { server.restart(); DispatchQueue.main.asyncAfter(deadline: .now() + 0.8) { self.load() } } }
    func photos() -> [URL] {
        let walk = FileManager.default.enumerator(at: photoFolder(), includingPropertiesForKeys: [.isRegularFileKey], options: .skipsHiddenFiles)
        let l = (walk?.allObjects as? [URL] ?? []).filter { (try? $0.resourceValues(forKeys: [.isRegularFileKey]))?.isRegularFile == true }
        return l.sorted { $0.lastPathComponent < $1.lastPathComponent }
    }

    // Pictures and LUTs the page wants to save
    func webView(_ w: WKWebView, decidePolicyFor a: WKNavigationAction, decisionHandler: @escaping @MainActor (WKNavigationActionPolicy) -> Void) {
        decisionHandler(a.shouldPerformDownload ? .download : .allow)
    }
    func webView(_ w: WKWebView, decidePolicyFor r: WKNavigationResponse, decisionHandler: @escaping @MainActor (WKNavigationResponsePolicy) -> Void) {
        decisionHandler(r.canShowMIMEType ? .allow : .download)
    }
    func webView(_ w: WKWebView, navigationAction: WKNavigationAction, didBecome d: WKDownload) { d.delegate = self }
    func webView(_ w: WKWebView, navigationResponse: WKNavigationResponse, didBecome d: WKDownload) { d.delegate = self }
    func webViewWebContentProcessDidTerminate(_ w: WKWebView) { load() }
    func download(_ d: WKDownload, decideDestinationUsing r: URLResponse, suggestedFilename: String, completionHandler: @escaping @MainActor (URL?) -> Void) {
        // Kept in the photo folder, which the Files app shows; never over an older file.
        let dir = photoFolder()
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let name = (suggestedFilename as NSString).lastPathComponent as NSString
        var u = dir.appendingPathComponent(name as String), i = 2
        while FileManager.default.fileExists(atPath: u.path) {
            u = dir.appendingPathComponent("\(name.deletingPathExtension)-\(i).\(name.pathExtension)"); i += 1
        }
        target = u
        completionHandler(u)
    }
    func downloadDidFinish(_ d: WKDownload) { if let t = target { saved = [t]; offer(t) } }
    /// The share sheet: Photos, Files, AirDrop. Without it a tap on "Save" seems to do nothing.
    private func offer(_ u: URL) {
        #if os(iOS)
        guard var top = web.window?.rootViewController else { return }
        while let next = top.presentedViewController { top = next }
        let share = UIActivityViewController(activityItems: [u], applicationActivities: nil)
        share.popoverPresentationController?.sourceView = web
        share.popoverPresentationController?.sourceRect = CGRect(x: web.bounds.midX, y: web.bounds.midY, width: 1, height: 1)
        top.present(share, animated: true)
        #endif
    }
}

#if os(iOS)
struct Web: UIViewRepresentable {
    let v: WKWebView
    func makeUIView(context: Context) -> WKWebView { v }
    func updateUIView(_ u: WKWebView, context: Context) {}
}
#else
struct Web: NSViewRepresentable {
    let v: WKWebView
    func makeNSView(context: Context) -> WKWebView { v }
    func updateNSView(_ u: WKWebView, context: Context) {}
}
#endif

struct PadView: View {
    @StateObject var pad = Pad()
    @State private var help = false
    @Environment(\.scenePhase) private var phase
    @State private var away = false

    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 14) {
                Menu {
                    ForEach(linkNames, id: \.0) { n in
                        Button { pad.connect(n.0) } label: { if pad.link == n.0 { Label(n.1, systemImage: "checkmark") } else { Text(n.1) } }
                    }
                    Divider()
                    Toggle("Show on other devices", isOn: Binding(get: { pad.phones }, set: { pad.share($0) }))
                    Button("Load the page again") { pad.load() }
                    Button("How to connect") { help = true }
                } label: { Label(linkNames.first { $0.0 == pad.link }?.1 ?? "", systemImage: "cable.connector").font(.footnote.weight(.semibold)).lineLimit(1) }.fixedSize()
                Text(pad.note).font(.footnote).foregroundStyle(.secondary).lineLimit(1)
                Spacer(minLength: 0)
                if pad.phones { Text("http://\(lanIP() ?? "?"):\(String(pad.port))  PIN \(pad.server.pin)").font(.footnote.monospacedDigit()).textSelection(.enabled).lineLimit(1).minimumScaleFactor(0.6) }
                if !pad.saved.isEmpty { ShareLink(items: pad.saved) { Label("Save picture", systemImage: "square.and.arrow.up").labelStyle(.iconOnly).frame(width: 36, height: 30) } }
                if !pad.photos().isEmpty { ShareLink(items: pad.photos()) { Label("Photos", systemImage: "photo.on.rectangle").labelStyle(.iconOnly).frame(width: 36, height: 30) } }
            }
            .padding(.horizontal, 14).frame(minHeight: 30)
            Web(v: pad.web).ignoresSafeArea(edges: [.bottom, .horizontal])
        }
        .background(Color.black).tint(.orange).preferredColorScheme(.dark)
        .alert("How to connect", isPresented: $help) { Button("OK") {} } message: { Text("USB cable\n\(helpUSB)\n\nCamera's Wi-Fi\n\(helpWiFi)") }
        #if os(iOS)
        .statusBarHidden()
        .onAppear { UIApplication.shared.isIdleTimerDisabled = true }      // the screen stays on
        #endif
        .onChange(of: phase) { p in                                    // iPadOS 16 spelling
            // Not after Control Center, a banner or a permission question: those would reload the page for nothing.
            if p == .background { away = true }
            if p == .active && away { away = false; pad.back() }
        }
    }
}

@main struct PadApp: App {
    var body: some Scene { WindowGroup { PadView() } }
}
