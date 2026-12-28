// Draws the app's icon: a camera body in charcoal, the orange ring of the lens mount, and an arrow into it. Usage: icon FOLDER (gets icon_*.png)
import AppKit

func draw(_ size: Int) -> CGImage {
    let c = CGContext(data: nil, width: size, height: size, bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    c.scaleBy(x: CGFloat(size) / 1024, y: CGFloat(size) / 1024)
    func rgb(_ h: UInt32) -> CGColor { CGColor(srgbRed: CGFloat(h >> 16 & 255) / 255, green: CGFloat(h >> 8 & 255) / 255, blue: CGFloat(h & 255) / 255, alpha: 1) }
    func ring(_ r: CGFloat, _ color: UInt32) { c.setFillColor(rgb(color)); c.fillEllipse(in: CGRect(x: 512 - r, y: 512 - r, width: 2 * r, height: 2 * r)) }
    let body = CGPath(roundedRect: CGRect(x: 100, y: 100, width: 824, height: 824), cornerWidth: 185, cornerHeight: 185, transform: nil)
    c.addPath(body); c.setFillColor(rgb(0x2A2B2E)); c.fillPath()
    ring(316, 0x17181A); ring(292, 0xE8662B); ring(244, 0x121315); ring(206, 0x222428)
    // the arrow that goes in
    c.setStrokeColor(rgb(0xFFFFFF)); c.setLineWidth(44); c.setLineCap(.round); c.setLineJoin(.round)
    c.move(to: CGPoint(x: 512, y: 622)); c.addLine(to: CGPoint(x: 512, y: 424)); c.strokePath()
    c.move(to: CGPoint(x: 424, y: 500)); c.addLine(to: CGPoint(x: 512, y: 412)); c.addLine(to: CGPoint(x: 600, y: 500)); c.strokePath()
    return c.makeImage()!
}
let folder = URL(fileURLWithPath: CommandLine.arguments[1])
for (points, scale) in [16, 32, 128, 256, 512].flatMap({ p in [(p, 1), (p, 2)] }) {
    let name = "icon_\(points)x\(points)\(scale == 2 ? "@2x" : "").png"
    try! NSBitmapImageRep(cgImage: draw(points * scale)).representation(using: .png, properties: [:])!.write(to: folder.appendingPathComponent(name))
}
