// An A7 III from above (lens pointing up) and from behind, drawn in lines. Only the four buttons with a menu are in colour.
import SwiftUI

struct CameraDrawing: View {
    var used: Set<CameraButton>
    static let place: [CameraButton: CGPoint] = [.c1: CGPoint(x: 354, y: 62), .c2: CGPoint(x: 330, y: 84), .c3: CGPoint(x: 44, y: 233), .trash: CGPoint(x: 349, y: 393)]
    static let radius: CGFloat = 7, gap: CGFloat = 162      // the free height between the two views

    var body: some View {
        Canvas { g, _ in
            let edge = Color.primary.opacity(0.5), soft = Color.primary.opacity(0.3)
            func shape(_ p: Path, fill: Double = 0, _ line: Color? = nil, _ width: CGFloat = 1) {
                if fill > 0 { g.fill(p, with: .color(.primary.opacity(fill))) }
                g.stroke(p, with: .color(line ?? soft), lineWidth: width)
            }
            func box(_ x: CGFloat, _ y: CGFloat, _ w: CGFloat, _ h: CGFloat, _ r: CGFloat) -> Path { Path(roundedRect: CGRect(x: x, y: y, width: w, height: h), cornerRadius: r, style: .continuous) }
            func ring(_ x: CGFloat, _ y: CGFloat, _ r: CGFloat) -> Path { Path(ellipseIn: CGRect(x: x - r, y: y - r, width: 2 * r, height: 2 * r)) }

            // From above
            shape(box(152, 4, 96, 44, 6), fill: 0.02)                                                       // lens
            for x in stride(from: CGFloat(162), through: 238, by: 7.6) { var p = Path(); p.move(to: CGPoint(x: x, y: 14)); p.addLine(to: CGPoint(x: x, y: 24)); g.stroke(p, with: .color(soft.opacity(0.7)), lineWidth: 1) }
            var top = Path()
            top.move(to: CGPoint(x: 24, y: 60)); top.addLine(to: CGPoint(x: 138, y: 60)); top.addLine(to: CGPoint(x: 156, y: 40)); top.addLine(to: CGPoint(x: 244, y: 40)); top.addLine(to: CGPoint(x: 262, y: 60))
            top.addCurve(to: CGPoint(x: 318, y: 12), control1: CGPoint(x: 296, y: 60), control2: CGPoint(x: 296, y: 12))
            top.addLine(to: CGPoint(x: 364, y: 12)); top.addArc(tangent1End: CGPoint(x: 386, y: 12), tangent2End: CGPoint(x: 386, y: 40), radius: 20)
            top.addLine(to: CGPoint(x: 386, y: 118)); top.addArc(tangent1End: CGPoint(x: 386, y: 130), tangent2End: CGPoint(x: 370, y: 130), radius: 12)
            top.addLine(to: CGPoint(x: 26, y: 130)); top.addArc(tangent1End: CGPoint(x: 14, y: 130), tangent2End: CGPoint(x: 14, y: 110), radius: 12)
            top.addLine(to: CGPoint(x: 14, y: 72)); top.addArc(tangent1End: CGPoint(x: 14, y: 60), tangent2End: CGPoint(x: 30, y: 60), radius: 12); top.closeSubpath()
            shape(top, fill: 0.055, edge, 1.25)
            shape(box(160, 122, 80, 18, 5), fill: 0.09, edge)                                               // eyepiece
            shape(box(178, 70, 44, 36, 3), fill: 0.04); shape(box(186, 74, 28, 28, 2))                      // shoe
            shape(ring(344, 34, 16), fill: 0.03); shape(ring(344, 34, 9.5), fill: 0.10, edge)               // power switch, shutter
            shape(box(328, 7, 32, 6, 2.5), fill: 0.10)                                                      // front dial
            shape(ring(293, 104, 17.5), fill: 0.06, edge); shape(ring(293, 104, 6))                         // mode dial
            shape(ring(357, 106, 15), fill: 0.06, edge)                                                     // exposure compensation
            for (x, y, r) in [(CGFloat(293), CGFloat(104), CGFloat(17.5)), (357, 106, 15)] {
                for k in 0..<18 { let a = Double(k) / 18 * 2 * .pi; var p = Path(); p.move(to: CGPoint(x: x + cos(a) * (r - 3.2), y: y + sin(a) * (r - 3.2))); p.addLine(to: CGPoint(x: x + cos(a) * r, y: y + sin(a) * r)); g.stroke(p, with: .color(soft), lineWidth: 1) }
            }

            // From behind
            shape(box(279, 200, 34, 22, 3), fill: 0.09); shape(box(341, 205, 32, 18, 3), fill: 0.09)        // the two dials behind the edge
            var hump = Path()
            hump.move(to: CGPoint(x: 134, y: 218)); hump.addLine(to: CGPoint(x: 156, y: 188)); hump.addLine(to: CGPoint(x: 244, y: 188)); hump.addLine(to: CGPoint(x: 266, y: 218))
            shape(box(6, 230, 12, 14, 4), fill: 0.05); shape(box(382, 230, 12, 14, 4), fill: 0.05)          // strap
            var back = Path()
            back.move(to: CGPoint(x: 30, y: 216)); back.addLine(to: CGPoint(x: 134, y: 216)); back.addLine(to: CGPoint(x: 155, y: 187)); back.addLine(to: CGPoint(x: 245, y: 187)); back.addLine(to: CGPoint(x: 266, y: 216))
            back.addLine(to: CGPoint(x: 368, y: 216)); back.addArc(tangent1End: CGPoint(x: 386, y: 216), tangent2End: CGPoint(x: 386, y: 240), radius: 16)
            back.addLine(to: CGPoint(x: 386, y: 426)); back.addArc(tangent1End: CGPoint(x: 386, y: 440), tangent2End: CGPoint(x: 366, y: 440), radius: 14)
            back.addLine(to: CGPoint(x: 28, y: 440)); back.addArc(tangent1End: CGPoint(x: 14, y: 440), tangent2End: CGPoint(x: 14, y: 420), radius: 14)
            back.addLine(to: CGPoint(x: 14, y: 232)); back.addArc(tangent1End: CGPoint(x: 14, y: 216), tangent2End: CGPoint(x: 34, y: 216), radius: 16); back.closeSubpath()
            g.blendMode = .normal
            shape(back, fill: 0.055, edge, 1.25)
            shape(box(156, 195, 88, 38, 9), fill: 0.10, edge); shape(box(174, 202, 52, 24, 4), fill: 0.12)  // viewfinder
            shape(box(36, 250, 224, 160, 6), fill: 0.05, edge); shape(box(46, 260, 204, 140, 3), fill: 0.09) // screen
            shape(ring(76, 233, 6.5), fill: 0.05)                                                           // MENU
            shape(ring(279, 238, 6), fill: 0.05); shape(ring(279, 238, 2.2), fill: 0.3)                     // movie
            shape(ring(308, 238, 9), fill: 0.05); shape(ring(350, 246, 9), fill: 0.05)                      // AF-ON, AEL
            shape(ring(314, 280, 11), fill: 0.05); shape(ring(314, 280, 5.5), fill: 0.12)                   // multi-selector
            shape(ring(284, 306, 7), fill: 0.05)                                                            // Fn
            shape(ring(322, 344, 28), fill: 0.05, edge); shape(ring(322, 344, 11), fill: 0.08)              // wheel
            shape(ring(298, 393, 7), fill: 0.05)                                                            // playback
            var thumb = Path(); thumb.move(to: CGPoint(x: 374, y: 262)); thumb.addCurve(to: CGPoint(x: 374, y: 428), control1: CGPoint(x: 364, y: 310), control2: CGPoint(x: 364, y: 380)); g.stroke(thumb, with: .color(soft), lineWidth: 1)

            // The four
            for b in CameraButton.allCases {
                let c = Self.place[b]!, p = ring(c.x, c.y, Self.radius)
                g.fill(p, with: .color(used.contains(b) ? Palette.accent : Color(nsColor: .windowBackgroundColor)))
                g.stroke(p, with: .color(Palette.accent), lineWidth: 2)
                let at = b == .c1 ? CGPoint(x: c.x - 15, y: c.y - 1) : b == .c3 ? CGPoint(x: c.x - 16, y: c.y) : CGPoint(x: c.x - 16, y: c.y)
                if b == .trash { g.draw(Text(Image(systemName: "trash")).font(.system(size: 10, weight: .medium)).foregroundStyle(.primary), at: at) } else { g.draw(Text(b.rawValue).font(.system(size: 10, weight: .semibold)).foregroundStyle(.primary), at: at) }
            }
        }
    }
}
