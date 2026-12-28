// Buttons: the camera's top and back as a plain drawing, with a line from C1, C2, C3 and Trash to what each one does.
import SwiftUI

struct ButtonsPage: View {
    var model: AppModel
    var body: some View {
        Waiting(model: model, commands: ["mods", "setup", "looks"]) {
            GeometryReader { g in
                PageScroll {
                    // The same size whether or not there is a bar below and steps under the drawing: nothing may jump when a button gets its first job.
                    let high = g.size.height + g.safeAreaInsets.bottom - BottomBar<EmptyView>.height
                    let scale = min(1.3, max(0.8, min((min(pageWidth, g.size.width - 48) - 290 - CameraMap.gutter) / CameraMap.size.width, (high - 240) / CameraMap.size.height)))
                    VStack(alignment: .leading, spacing: 16) {
                        Text(model.hasButtons ? "Give a button a job from the mods, then press it on the live picture. Off leaves the button to Sony."
                             : "The big pack in your mods folder has no button mods yet. Once it has them, you choose here what C1, C2, C3 and Trash do.").fixedSize(horizontal: false, vertical: true)
                        CameraMap(model: model, scale: scale)
                        if !steps.isEmpty {
                            VStack(alignment: .leading, spacing: 10) { Heading("On the camera"); CardBox { Numbered(steps: steps) } }
                        }
                    }
                    .font(.system(size: 13)).pageColumn()
                }
            }
            .safeAreaInset(edge: .bottom, spacing: 0) { SetupBar(model: model, width: pageWidth) }
        }
    }

    /// The one step in Sony's menu for the buttons in use, then what holds for all four, in the words of the mods themselves.
    private var steps: [String] {
        let used = CameraButton.allCases.filter { model.job(of: $0) != 0 }, all = CameraButton.allCases.compactMap { model.mod(for: $0)?.how }
        guard !used.isEmpty else { return [] }
        return Self.once(used.compactMap { b in model.mod(for: b)?.how.first { $0.contains("Custom Key") }.map { (b, $0) } })
            + (all.first ?? []).filter { s in all.allSatisfy { $0.contains(s) } }
    }
    /// The sentences differ in the number of the button only, so one does for all: "… → Custom Button 1 for C1, Custom Button 2 for C2 → …".
    static func once(_ all: [(CameraButton, String)]) -> [String] {
        let same = Set(all.map { b, s in s.replacingOccurrences(of: " \(b.custom) is the trash button.", with: "").replacingOccurrences(of: b.custom, with: "\u{1}") })
        guard all.count > 1, same.count == 1, let s = same.first else { return all.map(\.1) }
        return [s.replacingOccurrences(of: "\u{1}", with: all.map { "\($0.0.custom) for \($0.0.rawValue)" }.joined(separator: ", "))]
    }
}

/// The drawing and the four menus. Everything is measured in points of the drawing: 400 wide, top view above, back view below.
struct CameraMap: View {
    var model: AppModel, scale: CGFloat
    static let size = CGSize(width: 400, height: 446), gutter: CGFloat = 44
    static let rows: [CameraButton: CGFloat] = [.c1: 34, .c2: 148, .c3: 262, .trash: 376]      // height of each menu's title line

    var body: some View {
        HStack(alignment: .top, spacing: Self.gutter) {
            CameraDrawing(used: Set(CameraButton.allCases.filter { model.job(of: $0) != 0 }))
                .frame(width: Self.size.width, height: Self.size.height)
                .scaleEffect(scale, anchor: .topLeading)
                .frame(width: Self.size.width * scale, height: Self.size.height * scale, alignment: .topLeading)
                .accessibilityElement().accessibilityAddTraits(.isImage).accessibilityLabel("Drawing of the camera: C1 and C2 on the top beside the shutter button, C3 on the back at the top left, Trash on the back at the lower right.")
            ZStack(alignment: .topLeading) {
                ForEach(CameraButton.allCases) { b in ButtonMenu(model: model, button: b).offset(y: Self.rows[b]! * scale - 13) }
            }
            .frame(width: 290, height: Self.size.height * scale, alignment: .topLeading)
        }
        .background(alignment: .topLeading) {
            Leaders(scale: scale).stroke(Palette.accent.opacity(0.75), style: StrokeStyle(lineWidth: 1.25, lineCap: .round, lineJoin: .round)).accessibilityHidden(true)
        }
    }

    /// From the edge of each button to the title of its menu, without crossing one another.
    struct Leaders: Shape {
        var scale: CGFloat
        func path(in r: CGRect) -> Path {
            var p = Path()
            let end = CameraMap.size.width + CameraMap.gutter / scale - 7 / scale
            func line(_ pts: [CGPoint]) {
                p.move(to: pts[0])
                for i in 1..<(pts.count - 1) { p.addArc(tangent1End: pts[i], tangent2End: pts[i + 1], radius: 7) }
                p.addLine(to: pts.last!)
            }
            for b in CameraButton.allCases {
                let c = CameraDrawing.place[b]!, y = CameraMap.rows[b]!, rad = CameraDrawing.radius
                switch b {
                case .c1: line([CGPoint(x: c.x + rad, y: c.y), CGPoint(x: 408, y: c.y), CGPoint(x: 408, y: y), CGPoint(x: end, y: y)])
                case .c2: line([CGPoint(x: c.x + rad, y: c.y), CGPoint(x: 408, y: c.y), CGPoint(x: 408, y: y), CGPoint(x: end, y: y)])
                case .c3: line([CGPoint(x: c.x, y: c.y - rad), CGPoint(x: c.x, y: CameraDrawing.gap), CGPoint(x: 408, y: CameraDrawing.gap), CGPoint(x: 408, y: y), CGPoint(x: end, y: y)])
                case .trash: line([CGPoint(x: c.x + rad, y: c.y), CGPoint(x: 408, y: c.y), CGPoint(x: 408, y: y), CGPoint(x: end, y: y)])
                }
            }
            return p.applying(CGAffineTransform(scaleX: scale, y: scale))
        }
    }
}

struct ButtonMenu: View {
    var model: AppModel, button: CameraButton
    private var mod: Mod? { model.mod(for: button) }
    private var choices: [String] { mod?.options.first?.choices ?? [] }
    private var job: Int { model.job(of: button) }
    private var needsFavourites: Bool { choices[safe: job]?.localizedCaseInsensitiveContains("favourite") == true }
    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: 7) {
                Text(button.rawValue).font(.system(size: 15, weight: .semibold))
                if button == .trash { Image(systemName: "trash").font(.system(size: 12)).foregroundStyle(.secondary).accessibilityHidden(true) }
            }
            .frame(height: 26)
            if choices.isEmpty {
                if model.hasButtons { Text("The big pack has no mod for this button.").foregroundStyle(.secondary) }
            } else {
                HStack(spacing: 10) {
                    Picker(button.rawValue, selection: Binding(get: { job }, set: { model.setJob(button, $0) })) {
                        ForEach(Array(choices.enumerated()), id: \.offset) { n, c in Text(c).tag(n) }
                    }
                    .labelsHidden().fixedSize().accessibilityLabel("What \(button.rawValue) does")
                    if needsFavourites {
                        let n = model.setup.favourites.count
                        Button(n == 0 ? "Choose the looks" : n == 1 ? "1 look" : "\(n) looks") { model.page = .looks }.buttonStyle(.link).foregroundStyle(Palette.accent)
                            .help("Your favourites are on the page Looks").accessibilityLabel(n == 0 ? "No favourites yet, choose them on the page Looks" : "Goes through \(n) favourites, see the page Looks")
                    }
                }
            }
        }
        .font(.system(size: 12)).foregroundStyle(.primary).frame(width: 290, alignment: .leading)
    }
}
