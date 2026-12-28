// Help: the way back to a normal Sony, the three rules, the logs, the folder and the guide.
import SwiftUI

/// As the credits of the original pack say (its README.md, "Credits & Licensing"), plus who the 20 extra mods build on.
private let makers: [(String, String)] = [
    ("abetllacer", "The original pack for the A7 III, with Pro 422 Advanced, Cinema HUD, False Color, Face Track 120p and 6K 24p/30p"),
    ("nolan2628", "Film Sims 3D"),
    ("voxivoid", "Recipe Lab"),
    ("ivica00, AlphaPrism-dev", "The MODS tab, the loader, Arri Curves, Full Touch Menu and Mods Tab Look"),
    ("azarcoya97, ivica00", "Research and tests for Open Gate 3:2"),
    ("AlphaPrism-dev", "Rear LCD 60fps, S-Log3 Ext and Silent Unlock"),
    ("klauckter, amjadnab", "The idea behind HDMI 4K Info and the tested values in Encoder Modes"),
    ("yanispap", "Why the red frame of Cinema HUD stayed on, and the repair"),
    ("ma1co and others", "Sony-PMCA-RE, the USB connection to the camera"),
    ("This pack", "The other mods, and this app"),
]

struct HelpPage: View {
    @Bindable var model: AppModel
    @State private var guide = false
    var body: some View {
        PageScroll {
            VStack(alignment: .leading, spacing: 22) {
                VStack(alignment: .leading, spacing: 10) {
                    Heading("Take all mods out of the camera")
                    CardBox {
                        VStack(alignment: .leading, spacing: 12) {
                            Numbered(steps: batteryReset)
                            Text("Now it is a normal Sony again. The mods only live in the camera's working memory. Do this before you load another pack, and whenever the camera hangs.").foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                        }
                    }
                }
                VStack(alignment: .leading, spacing: 10) {
                    Heading("Three rules")
                    CardBox {
                        Numbered(steps: [
                            "One recording mod at a time: Pro 422 Advanced, 6K 24p/30p, Open Gate 3:2 or Encoder Modes.",
                            "After loading a pack with the author's own loader (The author's 12, for example), leave Film Sims 3D and Recipe Lab ON until the battery comes out.",
                            "Never switch a mod ON or OFF while the camera is recording.",
                        ])
                    }
                }
                VStack(alignment: .leading, spacing: 10) {
                    Heading("When something is odd")
                    CardBox { LogsBox(model: model) }
                }
                VStack(alignment: .leading, spacing: 10) {
                    Heading("Who made the mods")
                    CardBox {
                        Grid(alignment: .topLeading, horizontalSpacing: 18, verticalSpacing: 8) {
                            ForEach(makers, id: \.0) { m in
                                GridRow {
                                    Text(m.0).fontWeight(.medium)
                                    Text(m.1).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true).frame(maxWidth: .infinity, alignment: .leading)
                                }
                            }
                        }
                        .textSelection(.enabled)
                    }
                }
                VStack(alignment: .leading, spacing: 10) {
                    Heading("Folder and guide")
                    HStack(spacing: 10) {
                        Button("Open the mods folder") { if let h = model.home { NSWorkspace.shared.open(h) } }
                        Button("Open the guide") { guide = true }.disabled(Guide.all(model.home).isEmpty)
                    }
                    .controlSize(.large)
                }
            }
            .font(.system(size: 13)).pageColumn()
        }
        .sheet(isPresented: $guide) { GuideSheet(pages: Guide.all(model.home)) }
    }
}

/// Getting the logs out of the camera, on the spot.
struct LogsBox: View {
    var model: AppModel
    private var loader: Loader { model.loader }
    var body: some View {
        if loader.job == .logs, let o = loader.outcome {
            VStack(alignment: .leading, spacing: 12) {
                HStack(alignment: .firstTextBaseline, spacing: 10) {
                    Image(systemName: o.kind == .good ? "checkmark.circle.fill" : "xmark.circle.fill").font(.system(size: 17)).foregroundStyle(o.kind == .good ? Palette.accent : Palette.bad).accessibilityHidden(true)
                    VStack(alignment: .leading, spacing: 4) {
                        Text(o.sentence).font(.system(size: 17, weight: .semibold))
                        if !o.why.isEmpty { Text(o.why).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true).textSelection(.enabled) }
                    }
                }
                if !o.steps.isEmpty { Numbered(steps: o.steps) }
                if !o.notes.isEmpty { VStack(alignment: .leading, spacing: 4) { ForEach(o.notes, id: \.self) { Text($0).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true) } }.textSelection(.enabled) }
                TechnicalDetail(loader: loader, outcome: o)
                HStack(spacing: 10) {
                    if o.kind == .good, let f = folder { Button("Open the logs folder") { NSWorkspace.shared.open(f) }.mainButton() }
                    Button("Done") { loader.dismiss() }.controlSize(.large)
                }
            }
        } else if loader.job == .logs {
            VStack(alignment: .leading, spacing: 10) {
                if loader.phase == .password { PasswordHelp(size: 13) } else {
                    Text(loader.phase == .opening ? "Opening Terminal" : loader.lines.last?.text ?? "Getting ready").fixedSize(horizontal: false, vertical: true)
                    ProgressBar(progress: loader.progress)
                    if loader.phase == .running, !loader.moving { Text(PasswordHelp.allow).fixedSize(horizontal: false, vertical: true) }
                    Text("Keep the cable in and leave the Terminal window open until this is done.").foregroundStyle(.secondary)
                }
            }
        } else {
            VStack(alignment: .leading, spacing: 12) {
                Text("Get the logs before you take the battery out; without the battery they are gone. They show whoever helps you what each mod did. Nothing in the camera is changed.").fixedSize(horizontal: false, vertical: true)
                HStack(spacing: 12) {
                    Button("Get the logs") { model.getLogs() }.controlSize(.large).disabled(!model.canGetLogs)
                    if loader.cancelled { Text("No password was typed.").foregroundStyle(.secondary) }
                    else if loader.busy { Text("Wait until the load is over.").foregroundStyle(.secondary) }
                    else if !model.canGetLogs { Text(model.camera.state == .none ? "Plug the camera in first, with USB Connection on Mass Storage." : "Set USB Connection to Mass Storage first.").foregroundStyle(.secondary) }
                }
            }
        }
    }
    private var folder: URL? { model.home.map { $0.appendingPathComponent("camera_logs") } }
}

/// The guide that comes with the pack: its README and one text for each of our mods.
struct Guide: Identifiable, Equatable, Hashable {
    var file: URL, title: String
    var id: URL { file }
    static func all(_ home: URL?) -> [Guide] {
        guard let pack = home?.appendingPathComponent("experimental/master_pack") else { return [] }
        let f = FileManager.default, readme = pack.appendingPathComponent("README.md")
        let more = ((try? f.contentsOfDirectory(at: pack.appendingPathComponent("guides"), includingPropertiesForKeys: nil)) ?? []).filter { $0.pathExtension == "md" }
        return ((f.fileExists(atPath: readme.path) ? [readme] : []) + more.sorted { $0.lastPathComponent < $1.lastPathComponent }).map { u in
            let first = (try? String(contentsOf: u, encoding: .utf8))?.split(separator: "\n").first { $0.hasPrefix("# ") }
            return Guide(file: u, title: first.map { $0.dropFirst(2).trimmingCharacters(in: .whitespaces) } ?? u.deletingPathExtension().lastPathComponent)
        }
    }
}

struct GuideSheet: View {
    var pages: [Guide]
    @State private var page: Guide?
    @Environment(\.dismiss) private var dismiss
    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 0) {
                List(pages, selection: $page) { g in Text(g.title).lineLimit(2).tag(g) }.listStyle(.sidebar).frame(width: 200)
                Rectangle().fill(Palette.line).frame(width: 1)
                ScrollView { MarkdownText(text: (page?.file).flatMap { try? String(contentsOf: $0, encoding: .utf8) } ?? "").padding(22).frame(maxWidth: .infinity, alignment: .leading) }.id(page)
            }
            Rectangle().fill(Palette.line).frame(height: 1)
            HStack { Spacer(); Button("Close") { dismiss() }.keyboardShortcut(.cancelAction).controlSize(.large) }.padding(12)
        }
        .frame(minWidth: 780, idealWidth: 860, minHeight: 480, idealHeight: 600)
        .onAppear { page = page ?? pages.first }
    }
}

/// Just enough Markdown for our own guides: headings, paragraphs, lists, tables, code, bold and links.
struct MarkdownText: View {
    var text: String
    enum Block { case heading(Int, String), text(String), item(String, String), code(String), table([[String]]) }
    static func blocks(_ s: String) -> [Block] {
        var r: [Block] = [], para: [String] = [], code: [String]?, table: [[String]] = []
        func flush() { if !para.isEmpty { r.append(.text(para.joined(separator: " "))); para = [] }; if !table.isEmpty { r.append(.table(table)); table = [] } }
        for raw in s.components(separatedBy: "\n") {
            let l = raw.trimmingCharacters(in: .whitespaces)
            if l.hasPrefix("```") { if let c = code { r.append(.code(c.joined(separator: "\n"))); code = nil } else { flush(); code = [] }; continue }
            if code != nil { code!.append(raw); continue }
            if l.isEmpty { flush(); continue }
            if l.hasPrefix("|") {
                if !para.isEmpty { flush() }
                let cells = l.trimmingCharacters(in: CharacterSet(charactersIn: "|")).components(separatedBy: "|").map { $0.trimmingCharacters(in: .whitespaces) }
                if !cells.allSatisfy({ !$0.isEmpty && $0.allSatisfy { "-: ".contains($0) } }) { table.append(cells) }
                continue
            }
            if !table.isEmpty { flush() }
            if let h = l.range(of: "^#{1,4} ", options: .regularExpression) { flush(); r.append(.heading(l.distance(from: h.lowerBound, to: h.upperBound) - 1, String(l[h.upperBound...]))); continue }
            if raw.hasPrefix("    "), para.isEmpty { flush(); if case .code(let c)? = r.last { r[r.count - 1] = .code(c + "\n" + raw.dropFirst(4)) } else { r.append(.code(String(raw.dropFirst(4)))) }; continue }
            if let m = l.range(of: #"^([-*]|\d+\.) "#, options: .regularExpression) { flush(); let mark = l[m].trimmingCharacters(in: .whitespaces); r.append(.item(mark.hasSuffix(".") ? mark : "•", String(l[m.upperBound...]))); continue }
            if case .item(let k, let t)? = r.last, para.isEmpty, raw.hasPrefix(" ") { r[r.count - 1] = .item(k, t + " " + l); continue }
            para.append(l)
        }
        flush(); if let c = code { r.append(.code(c.joined(separator: "\n"))) }
        return r
    }
    private func inline(_ s: String) -> AttributedString { (try? AttributedString(markdown: s, options: .init(interpretedSyntax: .inlineOnlyPreservingWhitespace))) ?? AttributedString(s) }
    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            ForEach(Array(Self.blocks(text).enumerated()), id: \.offset) { _, b in
                switch b {
                case .heading(let n, let t): Text(inline(t)).font(.system(size: [20, 16, 14, 13][min(3, max(0, n - 1))], weight: .semibold)).padding(.top, n == 1 ? 0 : 8).accessibilityAddTraits(.isHeader)
                case .text(let t): Text(inline(t))
                case .item(let k, let t): HStack(alignment: .firstTextBaseline, spacing: 8) { Text(k).monospacedDigit().foregroundStyle(.secondary).frame(width: 22, alignment: .trailing); Text(inline(t)) }
                case .code(let t): Text(t).font(.system(size: 12, design: .monospaced)).padding(10).frame(maxWidth: .infinity, alignment: .leading).background(RoundedRectangle(cornerRadius: 6).fill(Palette.card))
                case .table(let rows): table(rows)
                }
            }
        }
        .font(.system(size: 13)).fixedSize(horizontal: false, vertical: true).textSelection(.enabled)
    }
    private func table(_ rows: [[String]]) -> some View {
        Grid(alignment: .topLeading, horizontalSpacing: 16, verticalSpacing: 7) {
            ForEach(Array(rows.enumerated()), id: \.offset) { n, r in
                if n > 0 { Rectangle().fill(Palette.line).frame(height: 1).gridCellUnsizedAxes(.horizontal) }
                GridRow { ForEach(Array(r.enumerated()), id: \.offset) { _, c in Text(inline(c)).fontWeight(n == 0 ? .semibold : .regular).fixedSize(horizontal: false, vertical: true) } }
            }
        }
    }
}
