// Colours and the small pieces that every page uses.
import SwiftUI

enum Palette {
    private static func both(_ light: UInt32, _ dark: UInt32) -> Color {
        func c(_ h: UInt32) -> NSColor { NSColor(srgbRed: CGFloat(h >> 16 & 255) / 255, green: CGFloat(h >> 8 & 255) / 255, blue: CGFloat(h & 255) / 255, alpha: 1) }
        return Color(nsColor: NSColor(name: nil) { $0.bestMatch(from: [.aqua, .darkAqua]) == .darkAqua ? c(dark) : c(light) })
    }
    // One accent, a warm orange. Contrast is checked in test_app.py: text at least 4.5 : 1, shapes at least 3 : 1.
    static let accentHex: (light: UInt32, dark: UInt32) = (0xB8440F, 0xFF8A4C)      // text, rings, symbols
    static let fillHex: (light: UInt32, dark: UInt32) = (0xC24A12, 0xC8501A)        // behind white text; also AccentColor in build.sh
    static let badHex: (light: UInt32, dark: UInt32) = (0xB3261E, 0xFF7B72)
    static let badFillHex: (light: UInt32, dark: UInt32) = (0xB3261E, 0xCC3D33)     // behind white text
    static let accent = both(accentHex.light, accentHex.dark)
    static let badFill = both(badFillHex.light, badFillHex.dark)
    static let fill = both(fillHex.light, fillHex.dark)
    static let bad = both(badHex.light, badHex.dark)
    static let card = Color.primary.opacity(0.045)
    static let line = Color.primary.opacity(0.12)
}

let pageWidth: CGFloat = 800

enum Motion {
    static var gentle: Animation? { NSWorkspace.shared.accessibilityDisplayShouldReduceMotion ? nil : .easeOut(duration: 0.28) }
}

struct StepCircle: View {
    var state: StepState
    var body: some View {
        ZStack {
            switch state {
            case .complete:
                Circle().fill(Palette.fill)
                Image(systemName: "checkmark").font(.system(size: 11, weight: .bold)).foregroundStyle(.white)
            case .active: Circle().strokeBorder(Palette.accent, lineWidth: 3)
            case .upcoming: Circle().strokeBorder(Color.secondary.opacity(0.55), lineWidth: 1.5)
            }
        }
        .frame(width: 22, height: 22)
        .accessibilityHidden(true)
    }
}

/// "Ran on real cameras" only where the data says so.
struct RunBadge: View {
    var real: Bool
    static func symbol(_ real: Bool) -> String { real ? "camera.fill" : "desktopcomputer" }
    static func text(_ real: Bool) -> String { real ? "Ran on real cameras" : "Only simulated so far" }
    var body: some View {
        Label { Text(Self.text(real)) } icon: { Image(systemName: Self.symbol(real)).foregroundStyle(real ? AnyShapeStyle(Palette.accent) : AnyShapeStyle(.secondary)) }
            .labelStyle(.tight)
    }
}

struct TightLabel: LabelStyle {
    func makeBody(configuration: Configuration) -> some View { HStack(alignment: .firstTextBaseline, spacing: 5) { configuration.icon.accessibilityHidden(true); configuration.title } }
}
extension LabelStyle where Self == TightLabel { static var tight: TightLabel { TightLabel() } }

struct Heading: View {
    var text: String
    init(_ t: String) { text = t }
    var body: some View { Text(text).font(.system(size: 15, weight: .semibold)).accessibilityAddTraits(.isHeader) }
}

struct CardBox<Content: View>: View {
    var padding: CGFloat = 14
    @ViewBuilder var content: Content
    var body: some View {
        content.padding(padding).frame(maxWidth: .infinity, alignment: .leading)
            .background(RoundedRectangle(cornerRadius: 12, style: .continuous).fill(Palette.card))
            .overlay(RoundedRectangle(cornerRadius: 12, style: .continuous).strokeBorder(Palette.line, lineWidth: 1))
    }
}

/// 1. 2. 3. with the numbers in a column of their own.
extension String {
    /// Names with a hyphen stay on one line. Only these names: a step can also be a command to copy.
    var whole: String {
        ["S-Log", "S-Gamut", "S-Cinetone", "Pre-Capture", "Wi-Fi", "D-Range"].reduce(self) { $0.replacingOccurrences(of: $1, with: $1.replacingOccurrences(of: "-", with: "\u{2011}")) }
    }
}
/// A page that scrolls when the window is small. Then the strip behind the title is opaque, so that nothing shines through the title; at the top there is no strip.
struct PageScroll<Content: View>: View {
    @ViewBuilder var content: Content
    @State private var scrolled = false
    var body: some View {
        let view = ScrollView { content }
        if #available(macOS 26.0, *) {
            view.onScrollGeometryChange(for: Bool.self) { $0.contentOffset.y + $0.contentInsets.top > 1 } action: { scrolled = $1 }.scrollEdgeEffectStyle(scrolled ? .hard : .automatic, for: .top)
        } else { view }
    }
}

extension View {
    /// For a page where nothing scrolls under the title: without a scroll view of its own, macOS keeps the strip that the page before had there.
    func plainTitle() -> some View { background(ScrollView { EmptyView() }.accessibilityHidden(true)) }
}

struct Numbered: View {
    var steps: [String]
    var size: CGFloat = 13
    /// The steps, each with the line for the Terminal that belongs to it.
    private var parts: [(text: String, line: String?)] {
        var out: [(text: String, line: String?)] = []
        for s in steps { if let last = out.last, last.line == nil, last.text.hasSuffix("paste this line:") { out[out.count - 1].line = s } else { out.append((s, nil)) } }
        return out
    }
    var body: some View {
        let number: CGFloat = steps.count > 9 ? 24 : 16
        VStack(alignment: .leading, spacing: size * 0.55) {
            ForEach(Array(parts.enumerated()), id: \.offset) { n, p in
                HStack(alignment: .firstTextBaseline, spacing: 8) {
                    Text("\(n + 1).").monospacedDigit().foregroundStyle(.secondary).frame(width: number, alignment: .trailing)
                    Text(p.text.whole).fixedSize(horizontal: false, vertical: true).textSelection(.enabled)
                }
                .accessibilityElement(children: .combine)
                if let l = p.line { CopyLine(line: l).padding(.leading, number + 8) }
            }
        }
        .font(.system(size: size))
    }
}

/// Something the owner has to know, with the steps against it and one button.
/// A line for the Terminal, to be copied with one click.
struct CopyLine: View {
    var line: String
    @State private var copied = false
    var body: some View {
        HStack(spacing: 10) {
            Text(line).font(.system(size: 12, design: .monospaced)).fixedSize(horizontal: false, vertical: true).textSelection(.enabled).frame(maxWidth: .infinity, alignment: .leading)
            Button(copied ? "Copied" : "Copy") {
                Env.clipboard.clearContents(); copied = Env.clipboard.setString(line, forType: .string)
                Task { try? await Task.sleep(for: .seconds(2)); copied = false }
            }
            .controlSize(.small).accessibilityLabel(copied ? "Copied" : "Copy the line")
        }
        .padding(.horizontal, 10).padding(.vertical, 8)
        .background(RoundedRectangle(cornerRadius: 6, style: .continuous).fill(Color.primary.opacity(0.06)))
    }
}

struct Notice: View {
    var symbol = "exclamationmark.triangle.fill"
    var text: String
    var steps: [String] = []
    var detail = ""
    var button: String?
    var action: () -> Void = {}
    @State private var open = false
    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: 10) {
            Image(systemName: symbol).foregroundStyle(Palette.accent).accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 8) {
                Text(text.whole).fixedSize(horizontal: false, vertical: true).textSelection(.enabled)
                if !steps.isEmpty { Numbered(steps: steps) }
                if !detail.isEmpty { TechnicalDetail(text: detail) }
            }
            Spacer(minLength: 8)
            if let button { Button(button, action: action) }
        }
        .padding(.horizontal, 14).padding(.vertical, 11)
        .background(RoundedRectangle(cornerRadius: 10, style: .continuous).fill(Palette.card))
        .overlay(RoundedRectangle(cornerRadius: 10, style: .continuous).strokeBorder(Palette.accent.opacity(0.55), lineWidth: 1))
    }
}
extension Notice {
    init(_ t: Trouble, button: String? = "Try again", action: @escaping () -> Void = {}) { self.init(text: t.text, steps: t.steps, detail: t.detail, button: button, action: action) }
}

struct TechnicalDetail: View {
    var text: String, title: String
    @State private var open = false
    init(text: String, title: String = "Technical detail") { self.text = text; self.title = title }
    var body: some View {
        DisclosureGroup(title, isExpanded: $open) {
            ScrollView { Text(text).font(.system(size: 11, design: .monospaced)).textSelection(.enabled).frame(maxWidth: .infinity, alignment: .leading).padding(8) }
                .frame(maxHeight: 130).background(RoundedRectangle(cornerRadius: 6).fill(Palette.card)).padding(.top, 4)
        }
        .font(.system(size: 12)).foregroundStyle(.secondary)
    }
}

/// Everything behind a result, word for word. Nothing to unfold when there is nothing more to say.
extension TechnicalDetail {
    @MainActor init?(loader: Loader, outcome: Outcome) {
        let said = loader.lines.map(\.text), all = said + (outcome.detail.isEmpty ? [] : [outcome.detail])
        if all.isEmpty { return nil }
        self.init(text: all.joined(separator: "\n"), title: said.isEmpty ? "Technical detail" : "What the loader said")
    }
}

/// The strip at the lower edge: what is going on at the left, the one button at the right.
struct BottomBar<Content: View>: View {
    static var height: CGFloat { 58 }
    var width = CGFloat.infinity
    @ViewBuilder var content: Content
    var body: some View {
        HStack(spacing: 12) { content }
            .frame(maxWidth: width).padding(.horizontal, 24).frame(maxWidth: .infinity, minHeight: Self.height)
            .background(.bar).overlay(alignment: .top) { Rectangle().fill(Palette.line).frame(height: 1) }
    }
}

struct MainButton: ViewModifier {
    func body(content: Content) -> some View { content.buttonStyle(.borderedProminent).tint(Palette.fill).controlSize(.large) }
}
extension View {
    /// The one filled button of a page.
    func mainButton() -> some View { modifier(MainButton()) }
    /// A page that scrolls when the window is small, and does not get too wide when it is large.
    func pageColumn(_ width: CGFloat = pageWidth) -> some View {
        frame(maxWidth: width, alignment: .leading).padding(.horizontal, 24).padding(.top, 18).padding(.bottom, 24).frame(maxWidth: .infinity)
    }
}
