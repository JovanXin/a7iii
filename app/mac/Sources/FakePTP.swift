// A pretend A7 III in PC Remote mode behind the same send() as the real one (--link fake-usb). Driven by the tests over stdin.
import Foundation

final class FakeCamera: PTPSource, PTPTransport {
    static let shared = FakeCamera()
    private let lock = NSLock()
    private var plugged = true, wrongUSBMode = false, badFrames = false
    private var phase = 0, propReads = 0, frameReads = 0
    private var iso: [Int64] = [0xFFFFFF, 100, 125, 160, 200, 250, 320, 400, 500, 640, 800]
    private var cur: [UInt16: Int64] = [0xD21E: 0xFFFFFF, 0xD20D: 0x00010064, 0x5007: 280, 0x5010: 0, 0x5005: 2, 0xD20F: 5500,
        0x500A: 0x8004, 0x5013: 1, 0x500E: 1, 0xD218: 73, 0xD21D: 0, 0xD215: 0, 0xD221: 0, 0xD213: 1]
    private var waiting: [(String, Data)] = [], noPhotos = false, both = false, focusAt = 0
    private var later: (UInt16, Int64, Date)? = nil
    private lazy var picture = jpegData(testPicture(1, focus: 0, point: nil, af: false, bright: 1), 0.5)

    func open() -> (PTPTransport?, String) {
        lock.lock(); defer { lock.unlock() }
        if !plugged { return (nil, "No camera on USB yet. " + helpUSB) }
        phase = 0; propReads = 0; frameReads = 0; cur[0xD221] = 0
        return (self, "")
    }
    func close() {}

    func control(_ w: [String]) {
        lock.lock(); defer { lock.unlock() }
        switch w.first {
        case "unplug": plugged = false
        case "plug": plugged = true
        case "usbmode": wrongUSBMode = w.last != "pcremote"; if wrongUSBMode { phase = 0 }
        case "expmode": cur[0x500E] = ["M": 1, "P": 2, "A": 3, "S": 4, "movie": 0x8053][w.last ?? "M"] ?? 1
        case "body": if w.count == 3, let c = UInt16(w[1], radix: 16), let v = Int64(w[2]) { cur[c] = v }
        case "isolimit": iso = [0xFFFFFF, 100, 125, 160, 200]     // lens or mode limit: the list stays, steps stop
        case "nophotos": noPhotos = w.last == "1"          // the camera keeps the photos to itself
        case "both": both = w.last == "1"                  // RAW+JPEG: two files for each photo
        case "badframes": badFrames = w.last == "1"
        default: break
        }
    }

    private func table(_ c: UInt16) -> [Int64] {
        switch c {
        case 0xD21E: return iso
        case 0xD20D: return shutterCandidates
        case 0x5007: return [280, 320, 350, 400, 450, 500, 560, 630, 710, 800]
        default: return [-1000, -700, -300, 0, 300, 700, 1000]
        }
    }

    private func properties() -> Data {
        var d = Data()
        func put(_ v: Int64, _ n: Int) { var x = v.littleEndian; d.append(Data(bytes: &x, count: n)) }
        let types: [UInt16: Int] = [0xD21E: 6, 0xD20D: 6, 0x5007: 4, 0x5010: 3, 0x5005: 4, 0xD20F: 4, 0x500A: 4, 0x5013: 4, 0x500E: 6, 0xD218: 1, 0xD21D: 2, 0xD215: 4, 0xD221: 2, 0xD213: 2]
        let lists: [UInt16: [Int64]] = [0xD21E: [0xFFFFFF, 100, 125, 160, 200, 250, 320, 400, 500, 640, 800], 0x5010: table(0x5010),
            0x5005: [2, 4, 0x8012], 0x500A: [1, 2, 0x8004, 0x8005, 0x8006], 0x5013: [1]]
        put(Int64(cur.count), 4); put(0, 4)
        for (code, value) in cur.sorted(by: { $0.key < $1.key }) {
            let t = types[code]!, size = t <= 2 ? 1 : t <= 4 ? 2 : 4
            var enabled: Int64 = 1
            let exp = cur[0x500E]!
            if (exp == 2 && (code == 0xD20D || code == 0x5007)) || (exp == 3 && code == 0xD20D) || (exp == 4 && code == 0x5007) { enabled = 0 }
            put(Int64(code), 2); put(Int64(t), 2); put(steppedNames.contains { codeOf[$0] == code } ? 0 : 1, 1); put(enabled, 1)
            put(0, size); put(value, size)
            if code == 0x5007 { put(1, 1); put(280, 2); put(1600, 2); put(1, 2) }
            else if code == 0xD20F { put(1, 1); put(2500, 2); put(9900, 2); put(100, 2) }
            else if let l = lists[code] { put(2, 1); put(Int64(l.count), 2); l.forEach { put($0, size) } }
            else { put(0, 1) }
        }
        return d
    }

    func send(_ op: UInt16, _ params: [UInt32], _ dataOut: Data?) throws -> PTPReply {
        lock.lock(); defer { lock.unlock() }
        if !plugged { throw PTPError(text: "cable unplugged or camera off") }
        func ok(_ d: Data = Data()) -> PTPReply { PTPReply(code: 0x2001, data: d) }
        func no(_ c: UInt16) -> PTPReply { PTPReply(code: c, data: Data()) }
        if let l = later, Date() >= l.2 { cur[l.0] = l.1; later = nil }
        let p = params.first ?? 0
        if wrongUSBMode { return no(0x2005) }
        if op == 0x9201 {
            if (p == 1 && phase == 0) || (p == 2 && phase == 1) || (p == 3 && phase == 3) { phase += 1; return ok() }
            phase = 0; return no(0x2002)
        }
        if op == 0x9202 {
            if phase != 2 { return no(0x2002) }
            phase = 3
            var d = Data([200, 0])
            func array(_ a: [UInt16]) { var n = UInt32(a.count).littleEndian; d.append(Data(bytes: &n, count: 4)); a.forEach { var x = $0.littleEndian; d.append(Data(bytes: &x, count: 2)) } }
            array(Array(cur.keys)); array([0xD2C1, 0xD2C2, 0xD2C8, 0xD2D1])
            return ok(d)
        }
        if phase != 4 { return no(0x2002) }
        switch op {
        case 0x9209:
            propReads += 1; if propReads >= 3 { cur[0xD221] = 1 }
            return ok(properties())
        case 0x9205:
            let code = UInt16(p)
            if [0xD21E, 0xD20D, 0x5007, 0x5010].contains(code) { log("fake: 9205 ignored"); return ok() }
            var v: Int64 = 0
            for (i, b) in (dataOut ?? Data()).enumerated() { v |= Int64(b) << (8 * i) }
            cur[code] = v; log("fake: 9205 \(String(code, radix: 16)) \(v)"); return ok()
        case 0x9207:
            let code = UInt16(p), b = [UInt8](dataOut ?? Data())
            if (0xD2C1...0xD2D1).contains(code) {
                log("fake: button \(String(code, radix: 16)) \(b)")
                if code == 0xD2C8 && b.first == 2 { cur[0xD21D] = cur[0xD21D] == 1 ? 0 : 1 }
                if code == 0xD2C1 { cur[0xD213] = b.first == 2 && cur[0x500A] != 1 ? 2 : 1 }
                if code == 0xD2C2 && b.first == 2 && !noPhotos {
                    let kind = DemoScene.set
                    if kind.isEmpty { waiting = [("DSC00042.JPG", picture)] } else {
                        let v = cur[0xD20D]!, t = v & 0xFFFF == 0 ? 0.02 : Double(v >> 16) / Double(v & 0xFFFF), i = cur[0xD21E]! == 0xFFFFFF ? 400 : Int(cur[0xD21E]!), n = DemoScene.next()
                        let d = DemoScene.photo(kind, n, ev: DemoScene.stops(t, Double(cur[0x5007]!) / 100, Double(i)) + 1 + Double(cur[0x5010]!) / 1000, focus: focusAt, seconds: t, f: Double(cur[0x5007]!) / 100, iso: i)
                        let name = String(format: "DSC%05d", 100 + n)
                        waiting = both ? [(name + ".ARW", Data("pretend raw".utf8)), (name + ".JPG", d)] : [(name + ".JPG", d)]
                    }
                    cur[0xD215] = 0x8000 + Int64(waiting.count)
                }
                if code == 0xD2D1 { let s = Int(Int16(bitPattern: UInt16(b[0]) | UInt16(b[1]) << 8)); focusAt += s < 0 ? -[0, 1, 1, 2, 2, 2, 2, 3][min(7, -s)] : [0, 1, 1, 2, 2, 2, 2, 3][min(7, s)] }
                if code == 0xD2D1 { log("fake: focus \(Int16(bitPattern: UInt16(b[0]) | UInt16(b[1]) << 8))") }
                return ok()
            }
            if b.count != 1 { return no(0x201D) }
            let t = table(code)
            guard let v = later.flatMap({ $0.0 == code ? $0.1 : nil }) ?? cur[code], let i = t.firstIndex(of: v) else { return no(0x2002) }
            let j = i + Int(Int8(bitPattern: b[0]))
            log("fake: step \(String(code, radix: 16)) \(Int8(bitPattern: b[0]))")
            if t.indices.contains(j) { later = (code, t[j], Date().addingTimeInterval(0.1)) }
            return ok()
        case 0x1008:
            if p != 0xFFFFC001 || cur[0xD215]! <= 0x8000 { return no(0x2009) }
            var d = Data(count: 52); let name = Array((waiting.first?.0 ?? "").utf16) + [0]
            d.append(UInt8(name.count)); name.forEach { d.append(UInt8($0 & 255)); d.append(UInt8($0 >> 8)) }
            return ok(d)
        case 0x1009:
            if p == 0xFFFFC001 {
                if cur[0xD215]! <= 0x8000 { return no(0x2009) }
                let d = waiting.removeFirst().1; cur[0xD215] = waiting.isEmpty ? 0 : 0x8000 + Int64(waiting.count); return ok(d)
            }
            if cur[0xD215]! > 0x8000 { return no(0x2019) }       // a waiting photo blocks
            frameReads += 1
            if frameReads <= 2 || cur[0xD221] != 1 { return no(0x200F) }
            var d = Data(count: 1012)
            for (i, v) in [UInt32(1012), UInt32(picture.count)].enumerated() {
                for k in 0..<4 { d[i * 4 + k] = UInt8(truncatingIfNeeded: v >> (8 * k)) }
            }
            d.append(picture); d.append(Data(count: 7))
            if badFrames { d = d.prefix(2000) }
            return ok(d)
        default: return no(0x2005)
        }
    }
}
