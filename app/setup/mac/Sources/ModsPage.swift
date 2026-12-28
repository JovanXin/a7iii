// Mods: what each one does, how to use it, and what of it goes into My setup.
import SwiftUI

struct ModsPage: View {
    @Bindable var model: AppModel
    @State private var search = ""
    private var found: [(group: ModGroup, mods: [Mod])] {
        let q = search.trimmingCharacters(in: .whitespaces)
        if q.isEmpty { return model.modsByGroup }
        return model.modsByGroup.map { g in (g.group, g.mods.filter { m in
            ([m.name, m.what, g.group.name] + m.options.map(\.label)).contains { $0.localizedCaseInsensitiveContains(q) }
        }) }.filter { !$0.1.isEmpty }
    }
    var body: some View {
        Waiting(model: model, commands: ["mods", "setup"]) {
            HStack(spacing: 0) {
                VStack(spacing: 0) {
                    SearchField(text: $search, hint: "Search the mods").padding(.horizontal, 12).padding(.vertical, 10)
                    list
                }
                .frame(width: 256)
                Rectangle().fill(Palette.line).frame(width: 1).ignoresSafeArea()
                if let m = model.mod(model.modID) { ModDetail(model: model, mod: m).id(m.id) } else { Text("Choose a mod at the left.").foregroundStyle(.secondary).frame(maxWidth: .infinity, maxHeight: .infinity) }
            }
            .safeAreaInset(edge: .bottom, spacing: 0) { SetupBar(model: model) }
        }
    }
    @ViewBuilder private var list: some View {
        if found.isEmpty {
            Text("No mod fits “\(search)”.").font(.system(size: 13)).foregroundStyle(.secondary).multilineTextAlignment(.center).padding(24).frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .top)
        } else {
            List(selection: $model.modID) {
                ForEach(found, id: \.group.id) { g in
                    Section(g.group.name) { ForEach(g.mods) { m in row(m).tag(m.id) } }
                }
            }
            .listStyle(.inset)
            .scrollContentBackground(.hidden)
        }
    }
    private func row(_ m: Mod) -> some View {
        HStack(spacing: 8) {
            VStack(alignment: .leading, spacing: 1) {
                Text(m.name).font(.system(size: 13))
                Text(RunBadge.text(m.ranOnRealCameras)).font(.system(size: 11)).foregroundStyle(.secondary)
            }
            Spacer(minLength: 0)
            if model.isChanged(m) { Circle().fill(Palette.accent).frame(width: 7, height: 7).help("Different from the big pack") }
        }
        .padding(.vertical, 2)
        .accessibilityElement(children: .ignore).accessibilityAddTraits(.isStaticText)
        .accessibilityLabel("\(m.name), \(RunBadge.text(m.ranOnRealCameras))\(model.isChanged(m) ? ", changed in my setup" : "")")
    }
}

struct ModDetail: View {
    var model: AppModel, mod: Mod
    private var own: TestMark { model.mark(mod.id) }
    var body: some View {
        PageScroll {
            VStack(alignment: .leading, spacing: 18) {
                VStack(alignment: .leading, spacing: 8) {
                    HStack(alignment: .firstTextBaseline) {
                        Text(mod.name).font(.system(size: 22, weight: .semibold)).accessibilityAddTraits(.isHeader)
                        Spacer(minLength: 8)
                        if mod.page > 0 { Text("MODS tab, page \(mod.page), line \(mod.place)").font(.system(size: 12)).foregroundStyle(.secondary) }
                    }
                    HStack(spacing: 16) {
                        RunBadge(real: mod.ranOnRealCameras)
                        if let v = own.state { Label(v.onYourCamera, systemImage: v.symbol).labelStyle(.tight) }
                    }
                    .font(.system(size: 12)).foregroundStyle(.secondary)
                    Text(mod.what.whole).font(.system(size: 14)).fixedSize(horizontal: false, vertical: true).textSelection(.enabled).padding(.top, 2)
                }
                if let w = mod.warning, !w.isEmpty { Notice(text: w) }
                if mod.isButton { buttonBox } else { settings }
                if !mod.how.isEmpty { VStack(alignment: .leading, spacing: 8) { Heading("How to use it"); Numbered(steps: mod.how) } }
                if !mod.needs.isEmpty {
                    VStack(alignment: .leading, spacing: 8) {
                        Heading("Set on the camera first")
                        VStack(alignment: .leading, spacing: 5) {
                            ForEach(mod.needs, id: \.self) { n in
                                HStack(alignment: .firstTextBaseline, spacing: 8) { Text("•").foregroundStyle(.secondary).frame(width: 16, alignment: .trailing).accessibilityHidden(true); Text(n.whole).fixedSize(horizontal: false, vertical: true).textSelection(.enabled) }
                            }
                        }
                    }
                }
                if !mod.notWith.isEmpty {
                    VStack(alignment: .leading, spacing: 8) {
                        Heading("Switch these off first")
                        Flow(spacing: 8) { ForEach(mod.notWith, id: \.self) { id in Button(model.modName(id)) { if model.mod(id) != nil { model.modID = id } }.disabled(model.mod(id) == nil) } }
                    }
                }
            }
            .font(.system(size: 13)).padding(.horizontal, 24).padding(.top, 16).padding(.bottom, 24).frame(maxWidth: 680, alignment: .leading).frame(maxWidth: .infinity, alignment: .leading)
        }
    }
    private var settings: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(alignment: .firstTextBaseline) {
                Heading("My setup")
                Spacer()
                if model.isChanged(mod) { Button("Back to the big pack's settings") { model.putBack(mod) }.controlSize(.small) }
            }
            CardBox(padding: 0) {
                VStack(spacing: 0) {
                    line {
                        VStack(alignment: .leading, spacing: 1) {
                            Text("On right after loading")
                            if !mod.startOK { Text("Always off at first. You switch it on in the camera, under MODS.").font(.system(size: 12)).foregroundStyle(.secondary) }
                        }
                    } control: {
                        if mod.startOK { Toggle("On right after loading", isOn: Binding(get: { model.isOn(mod) }, set: { model.setOn(mod, $0) })).toggleStyle(.switch).controlSize(.small).labelsHidden() } else { Text("Off").foregroundStyle(.secondary) }
                    }
                    ForEach(mod.options) { o in
                        Rectangle().fill(Palette.line).frame(height: 1).padding(.leading, 14)
                        line {
                            HStack(spacing: 7) {
                                Text(o.label)
                                if model.isChanged(mod, o) { Circle().fill(Palette.accent).frame(width: 7, height: 7).help("Big pack: \(o.choices[safe: o.standard] ?? "")").accessibilityHidden(true) }
                            }
                        } control: {
                            Picker(o.label, selection: Binding(get: { model.choice(mod, o) }, set: { model.setChoice(mod, o, $0) })) {
                                ForEach(Array(o.choices.enumerated()), id: \.offset) { n, c in Text(c).tag(n) }
                            }
                            .labelsHidden().fixedSize().accessibilityLabel(o.label)
                        }
                    }
                }
            }
        }
    }
    private var buttonBox: some View {
        let b = CameraButton.allCases.first { $0.isFor(mod) }
        let job = b.map(model.job) ?? 0
        return CardBox {
            HStack {
                Text(job == 0 ? "This button has no job yet." : "It does: \(mod.options.first?.choices[safe: job] ?? "")")
                Spacer()
                Button("Choose on the Buttons page") { model.page = .buttons }
            }
        }
    }
    private func line<A: View, B: View>(@ViewBuilder _ name: () -> A, @ViewBuilder control: () -> B) -> some View {
        HStack(spacing: 12) { name(); Spacer(minLength: 8); control() }.padding(.horizontal, 14).padding(.vertical, 6).frame(minHeight: 38)
    }
}

extension Verdict {
    var title: String { switch self { case .works: return "Works"; case .partly: return "Partly"; case .broken: return "Doesn't work" } }
    var symbol: String { switch self { case .works: return "checkmark"; case .partly: return "circle.lefthalf.filled"; case .broken: return "xmark" } }
    var onYourCamera: String { switch self { case .works: return "Works on your camera"; case .partly: return "Works partly on your camera"; case .broken: return "Doesn't work on your camera" } }
}
extension Array { subscript(safe i: Int) -> Element? { indices.contains(i) ? self[i] : nil } }

/// Buttons side by side that go to the next line when there is no more room.
struct Flow: Layout {
    var spacing: CGFloat = 8
    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize { place(subviews, proposal.width ?? .infinity).size }
    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        for (s, p) in zip(subviews, place(subviews, bounds.width).points) { s.place(at: CGPoint(x: bounds.minX + p.x, y: bounds.minY + p.y), proposal: .unspecified) }
    }
    private func place(_ all: Subviews, _ width: CGFloat) -> (size: CGSize, points: [CGPoint]) {
        var x: CGFloat = 0, y: CGFloat = 0, row: CGFloat = 0, wide: CGFloat = 0, r: [CGPoint] = []
        for s in all {
            let d = s.sizeThatFits(.unspecified)
            if x > 0, x + d.width > width { x = 0; y += row + spacing; row = 0 }
            r.append(CGPoint(x: x, y: y)); x += d.width + spacing; row = max(row, d.height); wide = max(wide, x - spacing)
        }
        return (CGSize(width: wide, height: y + row), r)
    }
}

/// macOS's own search field; Command-F goes there.
struct SearchField: NSViewRepresentable {
    @Binding var text: String
    var hint: String
    final class Coordinator: NSObject, NSSearchFieldDelegate {
        var set: (String) -> Void = { _ in }
        func controlTextDidChange(_ n: Notification) { if let f = n.object as? NSSearchField { set(f.stringValue) } }
    }
    func makeCoordinator() -> Coordinator { Coordinator() }
    func makeNSView(context: Context) -> NSSearchField {
        let f = NSSearchField(); f.placeholderString = hint; f.delegate = context.coordinator; f.cell?.setAccessibilityLabel(hint)
        f.sendsSearchStringImmediately = true; f.setContentHuggingPriority(.defaultLow, for: .horizontal)
        SearchField.current = f
        return f
    }
    func updateNSView(_ f: NSSearchField, context: Context) { context.coordinator.set = { text = $0 }; if f.stringValue != text { f.stringValue = text } }
    static weak var current: NSSearchField?
}
