// Test: one line for each mod, in the safe order, with how it went on the owner's camera.
import SwiftUI

struct TestPage: View {
    var model: AppModel
    @State private var onlyLeft = false
    @State private var open: String?
    private var shown: [Mod] { model.testOrder.filter { !onlyLeft || model.mark($0.id).state == nil || $0.id == open } }
    /// The pack's author comes first; where the others begin, a line says why.
    private var parts: [(title: String, mods: [Mod])] {
        let all = model.testOrder, author = all.first?.by ?? "", n = all.prefix { $0.by == author }.count
        let first = Set(all.prefix(n).map(\.id))
        return [("First the author's \(n)", shown.filter { first.contains($0.id) }), ("Then the others, the harmless ones first", shown.filter { !first.contains($0.id) })].filter { !$0.1.isEmpty }
    }
    var body: some View {
        Waiting(model: model, commands: ["mods", "tests"]) {
            PageScroll {
                VStack(alignment: .leading, spacing: 18) {
                    HStack(alignment: .firstTextBaseline, spacing: 16) {
                        Text("Switch one mod ON in the camera, try it, switch it OFF, then mark it here.").fixedSize(horizontal: false, vertical: true)
                        Spacer(minLength: 0)
                        Toggle("Only what is left (\(model.mods.count - model.tested))", isOn: $onlyLeft).fixedSize()
                    }
                    if let t = model.troubles["save-test"] { Notice(text: "Your last mark could not be saved. " + t.text, detail: t.detail) }
                    ForEach(parts, id: \.title) { p in
                        VStack(alignment: .leading, spacing: 8) {
                            Heading(p.title)
                            CardBox(padding: 0) {
                                LazyVStack(spacing: 0) {
                                    ForEach(p.mods) { m in
                                        if m.id != p.mods.first?.id { Rectangle().fill(Palette.line).frame(height: 1).padding(.leading, 14) }
                                        TestRow(model: model, mod: m, open: open == m.id) { withAnimation(Motion.gentle) { open = open == m.id ? nil : m.id } }
                                    }
                                }
                            }
                        }
                    }
                    if parts.isEmpty { Text("Every mod is marked.").foregroundStyle(.secondary).frame(maxWidth: .infinity).padding(.top, 40) }
                }
                .font(.system(size: 13)).pageColumn()
            }
        }
    }
}

struct TestRow: View {
    var model: AppModel, mod: Mod, open: Bool
    var toggle: () -> Void
    @State private var note = ""
    private var mark: TestMark { model.mark(mod.id) }
    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack(spacing: 10) {
                Button(action: toggle) {
                    HStack(spacing: 10) {
                        Image(systemName: "chevron.right").font(.system(size: 10, weight: .semibold)).foregroundStyle(.secondary).rotationEffect(.degrees(open ? 90 : 0)).frame(width: 12).accessibilityHidden(true)
                        VStack(alignment: .leading, spacing: 1) {
                            Text(mod.name).font(.system(size: 13, weight: .semibold))
                            Text(!open && !mark.note.isEmpty ? mark.note : RunBadge.text(mod.ranOnRealCameras)).font(.system(size: 12)).foregroundStyle(.secondary).lineLimit(1)
                        }
                        Spacer(minLength: 0)
                    }
                    .frame(maxHeight: .infinity).contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityLabel("\(mod.name), \(RunBadge.text(mod.ranOnRealCameras))").accessibilityValue(open ? "open" : "closed").accessibilityHint("Shows how to use it and the note")
                VerdictPicker(name: mod.name, state: mark.state) { model.setTest(mod.id, $0) }
            }
            .padding(.leading, 12).padding(.trailing, 14).frame(minHeight: 46)
            if open { more.padding(.leading, 36).padding(.trailing, 14).padding(.bottom, 14).padding(.top, 2) }
        }
        .onAppear { note = mark.note }
        .onChange(of: mark.note) { _, n in if n != note { note = n } }
    }
    private var more: some View {
        VStack(alignment: .leading, spacing: 12) {
            if let w = mod.warning, !w.isEmpty { Label { Text(w).fixedSize(horizontal: false, vertical: true) } icon: { Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(Palette.accent) }.labelStyle(.tight) }
            if !mod.needs.isEmpty { Text("Set first: " + mod.needs.joined(separator: "; ") + ".").fixedSize(horizontal: false, vertical: true) }
            if !mod.notWith.isEmpty { Text("Switch off first: " + mod.notWith.map(model.modName).joined(separator: ", ") + ".").fixedSize(horizontal: false, vertical: true) }
            Numbered(steps: mod.how)
            if mark.state != nil {
                TextField("Note", text: $note, prompt: Text(mark.state == .works ? "A note, if you like" : "What did you see?"), axis: .vertical).lineLimit(1...4).textFieldStyle(.roundedBorder).labelsHidden()
                    .accessibilityLabel("Note about \(mod.name)").onChange(of: note) { _, n in model.setNote(mod.id, n) }
            } else { Text("Mark it Works, Partly or Doesn't work; then you can add a note.").foregroundStyle(.secondary) }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

/// Three buttons of which one can be on; pressing it again takes the mark away.
struct VerdictPicker: View {
    var name: String, state: Verdict?
    var set: (Verdict?) -> Void
    var body: some View {
        HStack(spacing: 5) {
            ForEach(Verdict.allCases, id: \.self) { v in
                let on = state == v
                Button { set(on ? nil : v) } label: {
                    ZStack {      // as wide as with bold letters, so that the three columns stay where they are
                        face(v, bold: true).hidden()
                        face(v, bold: on)
                    }
                        .padding(.horizontal, 10).frame(height: 25)
                        .foregroundStyle(on ? AnyShapeStyle(.white) : AnyShapeStyle(.primary))
                        .background(Capsule().fill(on ? AnyShapeStyle(v == .broken ? Palette.badFill : Palette.fill) : AnyShapeStyle(Color.primary.opacity(0.07))))
                        .contentShape(Capsule())
                }
                .buttonStyle(.plain)
                .accessibilityLabel("\(name): \(v.title)").accessibilityAddTraits(on ? .isSelected : [])
            }
        }
    }
    private func face(_ v: Verdict, bold: Bool) -> some View {
        HStack(spacing: 5) { Image(systemName: v.symbol).font(.system(size: 10, weight: .bold)); Text(v.title) }.font(.system(size: 12, weight: bold ? .semibold : .regular))
    }
}
