// A pretend camera that speaks all of LINK.md, with a drawn moving test picture.
import Foundation
import CoreGraphics
import CoreText
import ImageIO

func jpegData(_ img: CGImage, _ quality: Double) -> Data {
    let d = NSMutableData()
    guard let dst = CGImageDestinationCreateWithData(d, "public.jpeg" as CFString, 1, nil) else { return Data() }
    CGImageDestinationAddImage(dst, img, [kCGImageDestinationLossyCompressionQuality: quality] as CFDictionary)
    CGImageDestinationFinalize(dst)
    return d as Data
}

func testPicture(_ t: Double, focus: Int, point: (Double, Double)?, af: Bool, bright: Double) -> CGImage {
    let w = 1024, h = 680
    let g = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: 0,
                      space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
    func fill(_ r: Double, _ gr: Double, _ b: Double, _ rect: CGRect) {
        g.setFillColor(red: min(1, r * bright), green: min(1, gr * bright), blue: min(1, b * bright), alpha: 1); g.fill(rect) }
    for i in 0..<64 { let k = Double(i) / 63; fill(k, k, k, CGRect(x: i * 16, y: 60, width: 16, height: 120)) }
    let bars: [(Double, Double, Double)] = [(0.75,0.75,0.75),(0.75,0.75,0),(0,0.75,0.75),(0,0.75,0),(0.75,0,0.75),(0.75,0,0),(0,0,0.75)]
    for (i, c) in bars.enumerated() { fill(c.0, c.1, c.2, CGRect(x: Double(i) * 1024 / 7, y: 180, width: 1024 / 7 + 1, height: 440)) }
    let x = 512 + 380 * sin(t * 0.9), y = 400 + 140 * sin(t * 1.7)
    g.setFillColor(red: 1, green: 0.55, blue: 0.1, alpha: 1); g.fillEllipse(in: CGRect(x: x - 60, y: y - 60, width: 120, height: 120))
    let step = 4 + max(0, abs(focus) / 3)       // fine stripes for peaking; coarser when "out of focus"
    for i in stride(from: 0, to: 200, by: step * 2) { fill(1, 1, 1, CGRect(x: 412 + i, y: 250, width: step, height: 90)) }
    func text(_ s: String, _ x: Double, _ y: Double, _ size: Double) {
        let a = [kCTFontAttributeName: CTFontCreateWithName("Menlo-Bold" as CFString, size, nil),
                 kCTForegroundColorAttributeName: CGColor(red: 1, green: 1, blue: 1, alpha: 1)] as [CFString: Any]
        g.textPosition = CGPoint(x: x, y: y)
        CTLineDraw(CTLineCreateWithAttributedString(CFAttributedStringCreate(nil, s as CFString, a as CFDictionary)!), g)
    }
    fill(0, 0, 0, CGRect(x: 0, y: 620, width: 1024, height: 60)); fill(0, 0, 0, CGRect(x: 0, y: 0, width: 1024, height: 60))
    text(String(format: "DEMO CAMERA  %07.2f  focus %+d", t, focus), 30, 20, 26)
    if let p = point {
        g.setStrokeColor(red: af ? 0.2 : 1, green: 1, blue: 0.2, alpha: 1); g.setLineWidth(4)
        g.stroke(CGRect(x: p.0 * 1024 - 40, y: (1 - p.1) * 680 - 40, width: 80, height: 80))
    }
    return g.makeImage()!
}

final class DemoLink: CameraLink {
    private let q = DispatchQueue(label: "a7.demo")
    private var timer: DispatchSourceTimer?
    private var sink: Sink?
    private var s = CamState()
    private var focus = 0, point: (Double, Double)? = nil, af = false

    func start(_ sink: Sink) {
        q.async {
            self.sink = sink
            var s = CamState()
            s.link = "demo"; s.mode = "M"; s.movie = 1; s.area = [0, 52, 1024, 576]
            s.battery = 85; s.min = 34; s.shots = 512; s.format = "XAVC S 4K 24p 100M"; s.profile = "PP8"; s.log = "slog3"
            s.lens = "FE 35mm F1.8"; s.mm = 35
            func set(_ v: String, _ o: [String]) -> Setting { Setting(v: v, o: o, rw: 1) }
            s.set = [
                "iso": set("800", ["AUTO","100","125","160","200","250","320","400","500","640","800","1000","1250","1600","3200","6400","12800"]),
                "shutter": set("1/50", ["30\"","1\"","0.5\"","1/25","1/50","1/100","1/250","1/1000","1/8000"]),
                "aperture": set("2.8", ["1.8","2.0","2.8","3.5","4.0","5.6","8.0","11","16","22"]),
                "ev": set("0.0", ["-2.0","-1.0","-0.7","-0.3","0.0","+0.3","+0.7","+1.0","+2.0"]),
                "wb": set("AWB", ["AWB","Daylight","Shade","Cloudy","3200K","5600K"]),
                "focus": set("AF-C", ["AF-S","AF-C","MF"]),
                "drive": set("Single", ["Single","Continuous"]),
                "live": set("Balanced", ["Sharp","Balanced","Fast"])]
            s.can = ["rec", "photo", "af", "focus", "touch"]
            self.s = s; sink.why204(""); sink.state(s)
            let t = DispatchSource.makeTimerSource(queue: self.q)
            t.schedule(deadline: .now(), repeating: .milliseconds(40))
            t.setEventHandler { [weak self] in self?.tick() }
            t.resume(); self.timer = t
        }
    }
    private func tick() {
        guard let sink = sink, sink.wantsPictures else { return }
        let quality = ["Sharp": 0.85, "Fast": 0.4][s.set["live"]!.v] ?? 0.65
        let ev = Double(s.set["ev"]!.v) ?? 0
        let img = testPicture(Date().timeIntervalSince(startTime), focus: focus, point: point, af: af, bright: pow(2, ev / 3))
        sink.frame(jpegData(img, quality), time: nowMS())
    }
    func stop() { q.async { self.timer?.cancel(); self.timer = nil; self.sink = nil } }

    func command(_ c: Command, reply: @escaping (String?) -> Void) {
        q.async {
            guard let sink = self.sink else { return reply("Demo is not running") }
            var why: String? = nil
            let name = c["n"] ?? ""
            switch c["c"] {
            case "rec": self.s.setRec(c["on"] == "1")
            case "photo":
                if self.s.shots > 0 { self.s.shots -= 1 }
                let kind = DemoScene.set
                if !kind.isEmpty {                                  // photos are only drawn for a set
                    let n = DemoScene.next(), t = Sets.seconds(self.s.set["shutter"]!.v) ?? 0.02, f = Double(self.s.set["aperture"]!.v) ?? 2.8, i = Int(self.s.set["iso"]!.v) ?? 800
                    let d = DemoScene.photo(kind, n, ev: DemoScene.stops(t, f, Double(i)) + (Double(self.s.set["ev"]!.v) ?? 0), focus: self.focus, seconds: t, f: f, iso: i)
                    do { sink.photo(try savePhoto(d, String(format: "DSC%05d.JPG", 100 + n))) } catch { why = "Cannot save the photo" }
                }
            case "af": self.af = c["on"] == "1"
            case "focus":
                if let by = Int(c["by"] ?? ""), by != 0, abs(by) <= 3 { self.focus = max(-30, min(30, self.focus + by)) } else { why = "by: -3 to 3" }
            case "touch":
                if let x = Double(c["x"] ?? ""), let y = Double(c["y"] ?? ""), (0...1).contains(x), (0...1).contains(y) { self.point = (x, y) } else { why = "Outside the picture" }
            case "set":
                if let v = c["v"], self.s.set[name]?.o.contains(v) == true { self.s.set[name]!.v = v } else { why = "Not one of the choices" }
            case "step":
                if let st = self.s.set[name], let by = Int(c["by"] ?? ""), abs(by) == 1, let i = st.o.firstIndex(of: st.v) {
                    if st.o.indices.contains(i + by) { self.s.set[name]!.v = st.o[i + by] } else { why = "At the end" }
                } else { why = "Cannot step that" }
            default: why = "Unknown command"
            }
            sink.state(self.s)
            reply(why)
        }
    }
}
