p='src/PadApp.swift'; s=open(p).read()
def rep(a,b):
    global s
    assert s.count(a)==1,a; s=s.replace(a,b)
i=s.index("        let dir = FileManager.default.temporaryDirectory"); j=s.index("if let t = target { saved = [t] } }")+len("if let t = target { saved = [t] } }")
s=s[:i]+'''        // Kept in the photo folder, which the Files app shows; never over an older file.
        let dir = photoFolder()
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let name = (suggestedFilename as NSString).lastPathComponent as NSString
        var u = dir.appendingPathComponent(name as String), i = 2
        while FileManager.default.fileExists(atPath: u.path) {
            u = dir.appendingPathComponent("\\(name.deletingPathExtension)-\\(i).\\(name.pathExtension)"); i += 1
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
    }'''+s[j:]
rep("@Environment(\\.scenePhase) private var phase\n","@Environment(\\.scenePhase) private var phase\n    @State private var away = false\n")
rep(".onChange(of: phase) { p in if p == .active { pad.back() } }      // iPadOS 16 spelling",
""".onChange(of: phase) { p in                                    // iPadOS 16 spelling
            // Not after Control Center, a banner or a permission question: those would reload the page for nothing.
            if p == .background { away = true }
            if p == .active && away { away = false; pad.back() }
        }""")
i=s.index("    func photos() -> [URL] {"); j=s.index("    // Pictures and LUTs the page")
s=s[:i]+'''    func photos() -> [URL] {
        let walk = FileManager.default.enumerator(at: photoFolder(), includingPropertiesForKeys: [.isRegularFileKey], options: .skipsHiddenFiles)
        let l = (walk?.allObjects as? [URL] ?? []).filter { (try? $0.resourceValues(forKeys: [.isRegularFileKey]))?.isRegularFile == true }
        return l.sorted { $0.lastPathComponent < $1.lastPathComponent }
    }

'''+s[j:]
open(p,'w').write(s)
p='src/Info.plist'; s=open(p).read()
s=s.replace("""    <key>UIFileSharingEnabled</key>""","""    <!-- "Save Image" in the share sheet ends the app without this -->
    <key>NSPhotoLibraryAddUsageDescription</key>
    <string>To put a picture you choose to save into your Photos.</string>
    <key>UIFileSharingEnabled</key>""")
open(p,'w').write(s)
