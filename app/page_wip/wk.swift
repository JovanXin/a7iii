// opens the page in WebKit (the engine of Safari), runs steps, prints answers, saves a picture
import WebKit
import AppKit
class D: NSObject, WKNavigationDelegate, WKScriptMessageHandler {
  func userContentController(_ c: WKUserContentController, didReceive m: WKScriptMessage) { print("PAGE", m.body) }
}
setvbuf(stdout, nil, _IONBF, 0)
let app = NSApplication.shared; app.setActivationPolicy(.accessory)
let a = CommandLine.arguments, d = D(), conf = WKWebViewConfiguration()
conf.websiteDataStore = .nonPersistent()
conf.userContentController.add(d, name: "say")
conf.userContentController.addUserScript(WKUserScript(source: "addEventListener('error',e=>webkit.messageHandlers.say.postMessage('ERROR '+e.message+' '+e.lineno));addEventListener('unhandledrejection',e=>webkit.messageHandlers.say.postMessage('REJECTED '+e.reason));for(const k of['warn','error']){const f=console[k];console[k]=(...x)=>{webkit.messageHandlers.say.postMessage(k+' '+x.join(' '));f(...x)}}", injectionTime: .atDocumentStart, forMainFrameOnly: true))
let v = WKWebView(frame: NSRect(x: 0, y: 0, width: 390, height: 844), configuration: conf)
let w = NSWindow(contentRect: v.frame, styleMask: [.borderless], backing: .buffered, defer: false)
w.contentView = v; w.setFrameOrigin(NSPoint(x: -4000, y: -4000)); v.perform(NSSelectorFromString("_setWindowOcclusionDetectionEnabled:"), with: nil); w.orderBack(nil)
v.load(URLRequest(url: URL(string: a[1])!))
Task { @MainActor in
  try? await Task.sleep(nanoseconds: 300_000_000); while v.isLoading { try? await Task.sleep(nanoseconds: 50_000_000) }
  for s in try! String(contentsOfFile: a[2], encoding: .utf8).components(separatedBy: "\n---\n") {
    let p = s.trimmingCharacters(in: .whitespacesAndNewlines)
    if p.hasPrefix("shot ") {
      if let i = try? await v.takeSnapshot(configuration: nil), let t = i.tiffRepresentation, let b = NSBitmapImageRep(data: t) { try? b.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: String(p.dropFirst(5)))) }
      continue
    }
    do { let r = try await v.callAsyncJavaScript(p, arguments: [:], in: nil, contentWorld: .page); print("=>", r ?? "nil") } catch { print("FAILED", (error as NSError).userInfo["WKJavaScriptExceptionMessage"] ?? error) }
  }
  exit(0)
}
DispatchQueue.main.asyncAfter(deadline: .now() + 60) { print("too long"); exit(1) }
app.run()
