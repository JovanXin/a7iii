// What is on the USB cable, live and without root: IOKit says which mode the camera is in, DiskArbitration whether a card is in it.
// Only the Mac's own lists are read. Nothing here ever talks to the camera.
import Foundation
import IOKit
import IOKit.usb
import DiskArbitration

enum CameraState: Equatable {
    case none, massStorage, pcRemote, auto, service, other
    case otherModel(String)

    static func of(product: Int) -> CameraState {
        switch product {
        case 0x0C02: return .massStorage
        case 0x0C34: return .pcRemote
        case 0x0C01: return .auto
        case 0x0336: return .service
        default: return .other
        }
    }
    var key: String {
        switch self {
        case .none: return "none"
        case .massStorage: return "mass_storage"
        case .pcRemote: return "pc_remote"
        case .auto: return "auto"
        case .service: return "service"
        case .other: return "other"
        case .otherModel(let m): return "model:" + m
        }
    }
    init(key: String) {
        switch key {
        case "none": self = .none
        case "mass_storage": self = .massStorage
        case "pc_remote": self = .pcRemote
        case "auto": self = .auto
        case "service": self = .service
        default: self = key.hasPrefix("model:") ? .otherModel(String(key.dropFirst(6))) : .other
        }
    }
}

struct CameraDisk: Equatable {
    var name: String      // disk4
    var bytes: Int64
    /// A card, not a small disk of the camera's own.
    var isCard: Bool { bytes > 256 << 20 }
}

@MainActor @Observable final class CameraWatch {
    private(set) var state = CameraState.none
    private(set) var disks: [CameraDisk] = []
    private(set) var unmounted: Set<String> = []
    var cards: [CameraDisk] { disks.filter(\.isCard) }

    @ObservationIgnored private var port: IONotificationPortRef?
    @ObservationIgnored private var iterators: [io_iterator_t] = []
    @ObservationIgnored private var session: DASession?
    @ObservationIgnored private let fake = Env.pretend

    func start() {
        let plan = Env.fakeCamera ?? ""
        if fake, !plan.hasPrefix("real") { return play(plan) }
        // "real" in a test listens to the Mac after all; "real:image" listens for disk images, which a test can plug in by itself.
        let image = plan == "real:image"
        watchUSB(image ? "IOMedia" : "IOUSBHostDevice"); watchDisks(image ? "Virtual Interface" : "USB")
    }

    // MARK: USB
    private func watchUSB(_ kindOfDevice: String) {
        guard let p = IONotificationPortCreate(kIOMainPortDefault) else { return }
        port = p
        IONotificationPortSetDispatchQueue(p, .main)
        let me = Unmanaged.passUnretained(self).toOpaque()
        for kind in [kIOFirstMatchNotification, kIOTerminatedNotification] {
            var it: io_iterator_t = 0
            let r = IOServiceAddMatchingNotification(p, kind, IOServiceMatching(kindOfDevice), { me, it in
                CameraWatch.empty(it)
                MainActor.assumeIsolated { log("usb: something was plugged in or out"); Unmanaged<CameraWatch>.fromOpaque(me!).takeUnretainedValue().look() }
            }, me, &it)
            if r == KERN_SUCCESS { Self.empty(it); iterators.append(it) } else { log("usb: no notification (\(r))") }
        }
        look()
    }
    nonisolated private static func empty(_ it: io_iterator_t) { while case let s = IOIteratorNext(it), s != 0 { IOObjectRelease(s) } }

    private func look() {
        var it: io_iterator_t = 0, found: [CameraState] = []
        guard IOServiceGetMatchingServices(kIOMainPortDefault, IOServiceMatching("IOUSBHostDevice"), &it) == KERN_SUCCESS else { return }
        while case let s = IOIteratorNext(it), s != 0 {
            func get(_ k: String) -> Any? { IORegistryEntryCreateCFProperty(s, k as CFString, kCFAllocatorDefault, 0)?.takeRetainedValue() }
            if (get("idVendor") as? NSNumber)?.intValue == 0x054C, let product = (get("idProduct") as? NSNumber)?.intValue { found += Self.camera(product, (get("kUSBProductString") ?? get("USB Product Name")) as? String).map { [$0] } ?? [] }
            IOObjectRelease(s)
        }
        IOObjectRelease(it)
        set(found.first { $0 == .massStorage } ?? found.first ?? .none)
    }
    /// Sony also makes game controllers and headphones: only a known camera mode, or a name that sounds like a camera, counts.
    nonisolated static func camera(_ product: Int, _ name: String?) -> CameraState? {
        let n = (name ?? "").uppercased(), s = CameraState.of(product: product)
        if n.hasPrefix("ILCE-"), !n.hasPrefix("ILCE-7M3") { return .otherModel(n) }
        if s != .other { return s }
        return n.isEmpty || ["ILCE", "DSC", "CAMERA", "ALPHA"].contains(where: n.contains) ? .other : nil
    }
    func set(_ s: CameraState) {
        guard s != state else { return }
        log("camera: \(s.key)")
        state = s
    }

    // MARK: disks
    private func watchDisks(_ bus: String) {
        guard let s = DASessionCreate(kCFAllocatorDefault) else { return }
        session = s
        let me = Unmanaged.passUnretained(self).toOpaque()
        let match = [kDADiskDescriptionDeviceProtocolKey: bus, kDADiskDescriptionMediaWholeKey: true] as CFDictionary
        DARegisterDiskAppearedCallback(s, match, { d, me in MainActor.assumeIsolated { Unmanaged<CameraWatch>.fromOpaque(me!).takeUnretainedValue().came(d) } }, me)
        DARegisterDiskDisappearedCallback(s, match, { d, me in MainActor.assumeIsolated { Unmanaged<CameraWatch>.fromOpaque(me!).takeUnretainedValue().went(d) } }, me)
        DASessionSetDispatchQueue(s, .main)
    }
    private func came(_ d: DADisk) {
        guard let name = DADiskGetBSDName(d).map({ String(cString: $0) }), let about = DADiskCopyDescription(d) as? [CFString: Any] else { return }
        let names = [about[kDADiskDescriptionDeviceModelKey], about[kDADiskDescriptionMediaNameKey]].compactMap { ($0 as? String)?.trimmingCharacters(in: .whitespaces) }
        log("disk: \(name) \(names)")
        guard names.contains(where: { $0 == "DSC" || $0.hasPrefix("DSC ") || $0.hasSuffix(" DSC Media") }) else { return }
        let bytes = (about[kDADiskDescriptionMediaSizeKey] as? NSNumber)?.int64Value ?? 0
        setDisks(disks.filter { $0.name != name } + [CameraDisk(name: name, bytes: bytes)])
    }
    private func went(_ d: DADisk) { if let n = DADiskGetBSDName(d).map({ String(cString: $0) }) { setDisks(disks.filter { $0.name != n }) } }
    private func setDisks(_ d: [CameraDisk]) {
        guard d != disks else { return }
        log("camera's disks: \(d.map { "\($0.name) \($0.bytes >> 20) MB" })")
        disks = d; unmounted.formIntersection(d.map(\.name))
    }

    /// Puts the camera's disks away, so that nothing on a card is lost. The card itself stays where it is.
    func unmount() async throws {
        for d in disks where !unmounted.contains(d.name) {
            if !fake {
                let r = await Runner.run("/usr/sbin/diskutil", ["unmountDisk", "/dev/" + d.name], limit: 40)
                log("unmount \(d.name): \(r.code) \(r.errText)")
                guard r.code == 0 else {
                    throw Trouble(text: "Another program on the Mac is using the memory card in the camera.",
                                  steps: ["Close every program that shows photos or videos from it, and its windows in Finder.", "Then try again."], detail: r.errText)
                }
            } else { log("unmount \(d.name) (pretend)") }
            unmounted.insert(d.name)
        }
    }

    // MARK: pretend camera for tests: "none:3,mass_storage+card:5,mass_storage" = state, seconds
    private var plan = 0
    func play(_ text: String) {
        guard !text.isEmpty else { return }
        plan += 1
        let mine = plan
        let steps = text.split(separator: ",").map { s -> (CameraState, Bool, Double?) in
            var p = s.split(separator: ":").map(String.init)
            let time = p.count > 1 ? Double(p.last!) : nil
            if time != nil { p.removeLast() }
            let name = p.joined(separator: ":")
            return (CameraState(key: name.replacingOccurrences(of: "+card", with: "")), name.hasSuffix("+card"), time)
        }
        Task {
            for (state, card, time) in steps where mine == plan {
                set(state); setDisks(card ? [CameraDisk(name: "disk99", bytes: 64 << 30)] : [])
                guard let t = time else { return }
                try? await Task.sleep(for: .seconds(t))
            }
        }
    }
}
