// The photos of the pretend cameras: a landscape with real exposure, depth of field and movement, so that every photo set can be tried and tested without a camera.
import Foundation
import CoreGraphics
import ImageIO

enum DemoScene {
    private static let lock = NSLock()
    private static var _set = "", _n = 0
    /// which set is running ("" = none); only the pretend cameras look at it
    static var set: String { get { lock.lock(); defer { lock.unlock() }; return _set } set { lock.lock(); _set = newValue; _n = 0; lock.unlock() } }
    static func next() -> Int { lock.lock(); defer { lock.unlock() }; _n += 1; return _n - 1 }

    private static let gamma: [UInt8] = (0...4096).map { i in
        let v = Double(i) / 4096; return UInt8(max(0, min(255, (v <= 0.0031308 ? 12.92 * v : 1.055 * pow(v, 1 / 2.4) - 0.055) * 255 + 0.5))) }
    @inline(__always) private static func hash(_ x: Int, _ y: Int, _ s: Int) -> Float {
        var h = UInt32(truncatingIfNeeded: x &* 374761393 &+ y &* 668265263 &+ s &* 1274126177)
        h = (h ^ (h >> 13)) &* 1274126177; h ^= h >> 16
        return Float(h & 0xFFFF) / 65535
    }
    @inline(__always) private static func smooth(_ x: Int, _ y: Int, _ cell: Int, _ s: Int) -> Float {
        let a = x / cell, b = y / cell, u = Float(x % cell) / Float(cell), v = Float(y % cell) / Float(cell)
        let p = hash(a, b, s) * (1 - u) + hash(a + 1, b, s) * u, q = hash(a, b + 1, s) * (1 - u) + hash(a + 1, b + 1, s) * u
        return p * (1 - v) + q * v
    }

    /// ev = stops above a good exposure of the land; focus 0 = the nearest thing is sharp, 16 = the horizon
    static func photo(_ set: String, _ n: Int, ev: Double, focus: Int, seconds: Double, f: Double, iso: Int) -> Data {
        let w = 1536, h = 1024, hz = h * 9 / 20
        let night = set == "light" || set == "trails", walk = ["vanish", "motion", "double", "nd", "best"].contains(set)
        let pan = set == "pano" ? n * w * 3 / 10 : 0
        let sx = set == "highres" ? hash(n, 1, 7) * 6 : 0, sy = set == "highres" ? Int(hash(n, 2, 7) * 6) : 0
        let k = Float(pow(2, ev)) * (night ? 0.02 : 1), noise = Float(0.006 * sqrt(Double(iso) / 100))
        var out = [UInt8](repeating: 255, count: w * h * 4), row = [Float](repeating: 0, count: (w + 2) * 3), sum = [Float](repeating: 0, count: w + 3)
        var rnd = UInt32(truncatingIfNeeded: 88172645 &+ n &* 7919) | 1
        for y in 0..<h {
            let wy = y + sy
            for x in 0..<(w + 2) {
                let wx = x + pan + Int(sx)
                var r: Float, g: Float, b: Float
                if wy < hz {
                    let c = smooth(wx, wy, 160, 1) * 0.6 + smooth(wx, wy, 40, 2) * 0.3 + hash(wx, wy, 3) * 0.1, d = Float(wy) / Float(hz)
                    r = 1.2 + 1.6 * c + 0.6 * d; g = 1.6 + 1.4 * c + 0.4 * d; b = 2.6 + 0.8 * c
                } else {
                    let t = 0.4 * smooth(wx, wy, 48, 4) + 0.25 * smooth(wx, wy, 9, 5) + 0.35 * hash(wx / 2, wy / 2, 6)
                    r = 0.05 + 0.14 * t; g = 0.07 + 0.16 * t; b = 0.03 + 0.08 * t
                }
                let col = wx / 150, top = hz - Int(60 + 200 * hash(col, 0, 8))                       // houses on the horizon
                if hash(col, 1, 8) > 0.35 && wx % 150 < 118 && wy > top && wy < hz + 40 {
                    let lit = (wx % 150) % 24 > 9 && (wy - top) % 30 > 14 && hash(wx / 24, (wy - top) / 30, 9) > 0.4
                    let t = 0.10 + 0.05 * hash(wx, wy, 10); r = lit ? 0.9 : t; g = lit ? 0.7 : t * 0.9; b = lit ? 0.35 : t * 0.85
                }
                row[x * 3] = r; row[x * 3 + 1] = g; row[x * 3 + 2] = b
            }
            let depth = y < hz ? 0 : Float(y - hz) / Float(h - hz), rad = Int(abs(depth - (1 - Float(focus) / 16)) * 14)
            if set == "focus" || set == "hdrstack", rad > 0 {
                for _ in 0..<2 { for c in 0..<3 {
                    sum[0] = 0
                    for x in 0..<(w + 2) { sum[x + 1] = sum[x] + row[x * 3 + c] }
                    for x in 0..<(w + 2) { let a = max(0, x - rad), e = min(w + 2, x + rad + 1); row[x * 3 + c] = (sum[e] - sum[a]) / Float(e - a) }
                } }
            }
            let fx = sx - sx.rounded(.down)
            for x in 0..<w {
                for c in 0..<3 {
                    rnd ^= rnd << 13; rnd ^= rnd >> 17; rnd ^= rnd << 5
                    let v = (row[x * 3 + c] * (1 - fx) + row[x * 3 + 3 + c] * fx) * k
                    let z = v + (Float(rnd & 0xFFFF) / 32768 - 1) * noise * (0.4 + v.squareRoot())
                    out[(y * w + x) * 4 + c] = gamma[Int(max(0, min(1, z)) * 4096)]
                }
            }
        }
        let g = CGContext(data: &out, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4, space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
        if walk {                                                       // people crossing the picture
            for i in 0..<3 {
                let x = Double((i * 520 + n * (170 + 60 * i)) % (w + 200)) - 100, y = 180.0 - Double(i) * 40
                g.setFillColor(red: [0.75, 0.15, 0.9][i], green: [0.1, 0.3, 0.75][i], blue: [0.1, 0.8, 0.1][i], alpha: 1)
                g.fill(CGRect(x: x - 34, y: y, width: 68, height: 190)); g.fillEllipse(in: CGRect(x: x - 30, y: y + 190, width: 60, height: 66))
            }
        }
        if set == "light" {
            let a = Double(n) * 0.33
            g.setFillColor(red: 1, green: 0.8, blue: 0.4, alpha: 1); g.fillEllipse(in: CGRect(x: 768 + 520 * cos(a) - 16, y: 420 + 300 * sin(a) - 16, width: 32, height: 32))
        }
        if set == "trails" {
            for i in 0..<70 {
                let r = 60 + 900 * Double(hash(i, 1, 11)), a = 6.283 * Double(hash(i, 2, 11)) + Double(n) * 0.011, v = 0.5 + 0.5 * Double(hash(i, 3, 11))
                let x = 768 + r * cos(a), y = 640 + r * sin(a)
                if y > Double(h - hz) { g.setFillColor(red: v, green: v, blue: v, alpha: 1); g.fillEllipse(in: CGRect(x: x - 2.5, y: y - 2.5, width: 5, height: 5)) }
            }
        }
        let d = NSMutableData(), now = Date(), df = DateFormatter()
        df.locale = Locale(identifier: "en_US_POSIX"); df.dateFormat = "yyyy:MM:dd HH:mm:ss"
        let time = df.string(from: now), sub = String(format: "%03d", Int(now.timeIntervalSince1970 * 1000) % 1000)
        guard let img = g.makeImage(), let dst = CGImageDestinationCreateWithData(d, "public.jpeg" as CFString, 1, nil) else { return Data() }
        CGImageDestinationAddImage(dst, img, [
            kCGImageDestinationLossyCompressionQuality: 0.93,
            kCGImagePropertyExifDictionary: [kCGImagePropertyExifExposureTime: seconds, kCGImagePropertyExifFNumber: f, kCGImagePropertyExifISOSpeedRatings: [iso],
                                             kCGImagePropertyExifDateTimeOriginal: time, kCGImagePropertyExifSubsecTimeOriginal: sub] as [CFString: Any],
            kCGImagePropertyTIFFDictionary: [kCGImagePropertyTIFFModel: "A7 Monitor demo", kCGImagePropertyTIFFDateTime: time] as [CFString: Any]] as CFDictionary)
        CGImageDestinationFinalize(dst)
        return d as Data
    }
    /// stops above the pretend scene's good exposure of 1/50 s, f/2.8, ISO 800
    static func stops(_ t: Double, _ f: Double, _ iso: Double) -> Double { log2(t * 50) - 2 * log2(f / 2.8) + log2(iso / 800) }
}
