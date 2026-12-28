// USB (PC Remote) through ImageCaptureCore. Callbacks come on the main thread; send() is called from the camera thread.
import Foundation
import ImageCaptureCore

final class USBFinder: NSObject, ICDeviceBrowserDelegate, ICCameraDeviceDelegate, PTPSource, PTPTransport {
    static let shared = USBFinder()
    private let lock = NSLock()
    private var browser: ICDeviceBrowser?
    private var device: ICCameraDevice?
    private var opened = false, opening = false, refused = false, missing = false, openError = ""
    private var since = Date.distantPast
    private var transaction: UInt32 = 1

    private func startBrowser() {
        if browser != nil { return }
        let b = ICDeviceBrowser()
        b.delegate = self
        browser = b
        #if os(iOS)
        b.browsedDeviceTypeMask = .camera
        // Apple's simulator has the class without this function, and calling it ends the app
        guard b.responds(to: NSSelectorFromString("requestControlAuthorizationWithCompletion:")) else {
            lock.lock(); missing = true; lock.unlock(); return
        }
        b.requestControlAuthorization { [weak self] s in          // iPad and iPhone ask the user once
            guard let self = self else { return }
            if s == .authorized { DispatchQueue.main.async { b.start() } }
            else { self.lock.lock(); self.refused = true; self.lock.unlock() }
        }
        #else
        b.browsedDeviceTypeMask = ICDeviceTypeMask(rawValue: ICDeviceTypeMask.camera.rawValue | ICDeviceLocationTypeMask.local.rawValue)!
        b.start()
        #endif
    }

    func open() -> (PTPTransport?, String) {
        DispatchQueue.main.async { self.startBrowser() }
        lock.lock(); defer { lock.unlock() }
        if missing { return (nil, "This device cannot use a camera by cable. Use Wi-Fi.") }
        if refused { return (nil, "A7 Monitor may not control cameras. Settings, A7 Monitor: allow it, then open the app again.") }
        guard let d = device else { return (nil, "No camera on USB yet. " + helpUSB) }
        if opened { return (self, "") }
        if !opening || Date().timeIntervalSince(since) > 8 {
            opening = true; since = Date()
            DispatchQueue.main.async { d.delegate = self; d.requestOpenSession() }
        }
        return (nil, openError.isEmpty ? "Opening the camera..." :
            "The camera could not be opened (\(openError)). Quit Photos, Image Capture or Imaging Edge if open, and replug the cable. " + helpUSB)
    }
    /// keeps the session: a failed handshake is simply tried again
    func close() {}

    func send(_ op: UInt16, _ params: [UInt32], _ dataOut: Data?) throws -> PTPReply {
        lock.lock(); let d = opened ? device : nil; transaction &+= 1; let id = transaction; lock.unlock()
        guard let cam = d else { throw PTPError(text: "cable unplugged or camera off") }
        var cmd = Data()
        func put32(_ v: UInt32) { var x = v.littleEndian; cmd.append(Data(bytes: &x, count: 4)) }
        func put16(_ v: UInt16) { var x = v.littleEndian; cmd.append(Data(bytes: &x, count: 2)) }
        put32(UInt32(12 + 4 * params.count)); put16(1); put16(op); put32(id); params.forEach(put32)
        let sem = DispatchSemaphore(value: 0)
        var reply: PTPReply? = nil, failure = "no answer"
        DispatchQueue.main.async {
            cam.requestSendPTPCommand(cmd, outData: dataOut) { data, response, error in
                let r = [UInt8](response)
                if let e = error { failure = e.localizedDescription }
                else if r.count >= 8 { reply = PTPReply(code: UInt16(r[6]) | UInt16(r[7]) << 8, data: data) }
                sem.signal()
            }
        }
        if sem.wait(timeout: .now() + 5) == .timedOut { drop(cam); throw PTPError(text: "the camera stopped answering") }
        guard let out = reply else { throw PTPError(text: failure) }
        return out
    }
    private func drop(_ cam: ICCameraDevice) {
        lock.lock(); opened = false; opening = false; lock.unlock()
        DispatchQueue.main.async { cam.requestCloseSession() }
    }

    func deviceBrowser(_ b: ICDeviceBrowser, didAdd d: ICDevice, moreComing: Bool) {
        guard let c = d as? ICCameraDevice, c.usbVendorID == 0x054C else { return }
        lock.lock(); device = c; opened = false; opening = false; openError = ""; lock.unlock()
        log("usb: found \(c.name ?? "Sony camera")")
    }
    func deviceBrowser(_ b: ICDeviceBrowser, didRemove d: ICDevice, moreGoing: Bool) { gone(d) }
    func didRemove(_ d: ICDevice) { gone(d) }
    private func gone(_ d: ICDevice) {
        lock.lock(); if d === device { device = nil; opened = false; opening = false }; lock.unlock()
    }
    func device(_ d: ICDevice, didOpenSessionWithError e: Error?) {
        lock.lock(); opening = e != nil; opened = e == nil; openError = e?.localizedDescription ?? ""; lock.unlock()
    }
    func device(_ d: ICDevice, didCloseSessionWithError e: Error?) { lock.lock(); opened = false; opening = false; lock.unlock() }
    func deviceDidBecomeReady(withCompleteContentCatalog d: ICCameraDevice) {}
    func cameraDevice(_ c: ICCameraDevice, didAdd items: [ICCameraItem]) {}
    func cameraDevice(_ c: ICCameraDevice, didRemove items: [ICCameraItem]) {}
    func cameraDevice(_ c: ICCameraDevice, didReceiveThumbnail t: CGImage?, for item: ICCameraItem, error: Error?) {}
    func cameraDevice(_ c: ICCameraDevice, didReceiveMetadata m: [AnyHashable: Any]?, for item: ICCameraItem, error: Error?) {}
    func cameraDevice(_ c: ICCameraDevice, didRenameItems items: [ICCameraItem]) {}
    func cameraDevice(_ c: ICCameraDevice, didReceivePTPEvent data: Data) {}
    func cameraDeviceDidChangeCapability(_ c: ICCameraDevice) {}
    func cameraDeviceDidRemoveAccessRestriction(_ d: ICDevice) {}
    func cameraDeviceDidEnableAccessRestriction(_ d: ICDevice) {}
}
