// Load: which pack, the checklist, the one button; then the progress; then how it ended.
import SwiftUI

/// The way back to a normal Sony, as in the loader's own texts.
let batteryReset = [
    "Pull the USB cable.",
    "Switch the camera off and take the battery out. Switching it off is not enough: that is only standby.",
    "With the battery out, turn the power switch to ON for 5 seconds, then to OFF.",
    "Wait 10 seconds, put the battery back in and switch the camera on.",
]

struct LoadPage: View {
    var model: AppModel
    var body: some View {
        if model.loader.job != nil, model.loader.job != .logs {
            if let o = model.loader.outcome { ResultView(model: model, outcome: o) } else { WorkView(loader: model.loader) }
        } else {
            Waiting(model: model, commands: ["overview"]) { ReadyView(model: model) }
        }
    }
}

struct ReadyView: View {
    var model: AppModel
    private var main: [Pack] { model.overview.packs.filter(\.main) }
    private var others: [Pack] { model.overview.packs.filter { !$0.main } }
    var body: some View {
        PageScroll {
            VStack(alignment: .leading, spacing: 18) {
                if !model.overview.problems.isEmpty { Notice(text: model.overview.problems.joined(separator: "\n"), steps: model.loaderHelp, button: "Look again") { Task { await model.reload() } } }
                VStack(alignment: .leading, spacing: 10) {
                    HStack(alignment: .firstTextBaseline) {
                        Heading("What to load")
                        Spacer()
                        if !others.isEmpty {
                            Menu("Other packs") { ForEach(others) { p in Button(p.name) { model.choose(p) } } }.menuStyle(.borderlessButton).fixedSize().foregroundStyle(.secondary)
                        }
                    }
                    HStack(alignment: .top, spacing: 12) { ForEach(main) { card($0) } }.fixedSize(horizontal: false, vertical: true)
                    if let p = model.pack, !p.main { card(p) }
                    if !model.everLoaded, model.pack?.id == Pack.author {
                        Text("For the first time this one is the best choice: it shows whether loading works with your camera, before anything untested is in it.")
                            .font(.system(size: 12)).foregroundStyle(.secondary)
                    }
                }
                VStack(alignment: .leading, spacing: 10) {
                    Heading("Get the camera ready")
                    CardBox(padding: 0) {
                        VStack(spacing: 0) {
                            ForEach(Step.allCases) { s in
                                if s != .battery { Rectangle().fill(Palette.line).frame(height: 1).padding(.leading, 48) }
                                StepRow(model: model, step: s)
                            }
                        }
                    }
                }
            }
            .pageColumn()
        }
        .safeAreaInset(edge: .bottom, spacing: 0) { bar }
    }
    private func card(_ p: Pack) -> some View {
        var state: String?, usable = p.intact
        if p.id == Pack.my {
            if !model.hasSetup { state = "You have not changed anything yet."; usable = false }
            else if model.building { state = "It is being made." }
            else if !model.overview.myExists { state = "It is made when you load it." }
            else if !p.intact { state = "Damaged; it is made again when you load it." }
            else if model.needsBuild { state = "Changed; it is made again when you load it." }
            usable = usable || model.hasSetup
        } else if !p.intact { state = "Damaged, so it cannot be loaded." }
        return PackCard(pack: p, chosen: model.pack?.id == p.id, state: state, usable: usable) { model.choose(p) }
    }
    private var bar: some View {
        BottomBar(width: pageWidth) {
            if model.loader.cancelled {
                Text("No password was typed. Nothing was sent to the camera.").frame(maxWidth: .infinity, alignment: .leading)
            } else if model.loader.busy {
                ProgressView().controlSize(.small)
                Text("The logs are being read.").frame(maxWidth: .infinity, alignment: .leading)
            } else {
                Text(model.notReady ?? "Ready. A Terminal window will ask for your Mac password.").foregroundStyle(model.notReady == nil ? .primary : .secondary).frame(maxWidth: .infinity, alignment: .leading)
            }
            Button("Load into the camera") { model.load() }.mainButton().disabled(!model.canLoad).keyboardShortcut(.defaultAction)
        }
        .font(.system(size: 13))
    }
}

struct PackCard: View {
    var pack: Pack, chosen: Bool, state: String?, usable: Bool
    var action: () -> Void
    private var numbers: [(real: Bool, text: String)] {
        if pack.simulated == 0 { return [(true, "All \(pack.real) ran on real cameras")] }
        return [(true, "\(pack.real) ran on real cameras"), (false, "\(pack.simulated) only in the simulator")]
    }
    var body: some View {
        Button(action: action) {
            VStack(alignment: .leading, spacing: 7) {
                HStack(alignment: .firstTextBaseline) {
                    Text(pack.name).font(.system(size: 15, weight: .semibold))
                    Spacer(minLength: 4)
                    Image(systemName: chosen ? "checkmark.circle.fill" : "circle").font(.system(size: 16)).foregroundStyle(chosen ? AnyShapeStyle(Palette.accent) : AnyShapeStyle(.tertiary))
                }
                Text(pack.what).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                Spacer(minLength: 2)
                VStack(alignment: .leading, spacing: 3) {
                    ForEach(numbers, id: \.text) { n in
                        Label { Text(n.text) } icon: { Image(systemName: RunBadge.symbol(n.real)).font(.system(size: 10)).foregroundStyle(.secondary).frame(width: 14) }.labelStyle(.tight)
                    }
                    if let state { Text(state).foregroundStyle(usable ? AnyShapeStyle(Palette.accent) : AnyShapeStyle(.secondary)).fixedSize(horizontal: false, vertical: true).padding(.top, 2) }
                }
            }
            .font(.system(size: 12)).padding(14).frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
            .background(RoundedRectangle(cornerRadius: 12, style: .continuous).fill(Palette.card))
            .overlay(RoundedRectangle(cornerRadius: 12, style: .continuous).strokeBorder(chosen ? Palette.accent : Palette.line, lineWidth: chosen ? 2 : 1))
            .contentShape(RoundedRectangle(cornerRadius: 12))
        }
        .buttonStyle(.plain).disabled(!usable)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("\(pack.name). \(pack.what) \(numbers.map(\.text).joined(separator: ", ")). \(state ?? "")")
        .accessibilityAddTraits(chosen ? [.isButton, .isSelected] : .isButton)
        .accessibilityAction { if usable { action() } }
    }
}

struct StepRow: View {
    var model: AppModel, step: Step
    @State private var how = false
    private var state: StepState { model.state(of: step) }
    private var said: String { switch state { case .complete: return "done"; case .active: return "do this now"; case .upcoming: return "later" } }
    var body: some View {
        HStack(spacing: 10) {
            if model.canTick(step) { Button { withAnimation(Motion.gentle) { model.tick(step) } } label: { words }.buttonStyle(.plain) } else { words }
            if step == .clean {
                Button("How") { how = true }.controlSize(.small).accessibilityLabel("How to take old mods out of the camera")
                    .popover(isPresented: $how, arrowEdge: .bottom) {
                        VStack(alignment: .leading, spacing: 10) {
                            Text("Take old mods out of the camera").font(.system(size: 13, weight: .semibold))
                            Numbered(steps: batteryReset)
                        }
                        .padding(16).frame(width: 380)
                    }
            }
            if step == .cards, let c = model.camera.cards.first, !model.camera.unmounted.contains(c.name) {
                Button("Eject the card") { Task { try? await model.camera.unmount() } }.controlSize(.small)
            }
        }
        .padding(.horizontal, 14).frame(minHeight: 45)
    }
    private var words: some View {
        HStack(spacing: 12) {
            StepCircle(state: state)
            VStack(alignment: .leading, spacing: 1) {
                Text(step.title).font(.system(size: 13, weight: .semibold)).foregroundStyle(state == .upcoming ? .secondary : .primary)
                Text(model.explanation(step)).font(.system(size: 12)).foregroundStyle(.secondary).lineLimit(1).help(model.explanation(step))
            }
            Spacer(minLength: 0)
        }
        .frame(maxHeight: .infinity).contentShape(Rectangle())
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("Step \(step.rawValue + 1) of \(Step.allCases.count): \(step.title)")
        .accessibilityValue(said).accessibilityHint(model.explanation(step))
        .accessibilityAddTraits(model.canTick(step) ? .isButton : [])
        .accessibilityAction { model.tick(step) }
    }
}

/// While a loader is at work: what it says, line by line.
struct WorkView: View {
    var loader: Loader
    private var words: (String, String) {
        let what: String
        switch loader.job { case .load(let p): what = "Loading “\(p.name)” into the camera"; default: what = "Reading the logs from the camera" }
        switch loader.phase {
        case .preparing(let t): return (t, "")
        case .opening: return ("Opening Terminal", "")
        case .password: return ("Type your Mac password in Terminal", "")
        default: return (what, "Keep the cable in, leave the camera alone and leave the Terminal window open until this is done. It can take a minute or two.")
        }
    }
    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            VStack(alignment: .leading, spacing: 6) {
                Text(words.0).font(.system(size: 22, weight: .semibold)).accessibilityAddTraits(.isHeader)
                if !words.1.isEmpty { Text(words.1).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true) }
                if loader.phase == .running, !loader.moving { Text(PasswordHelp.allow).fixedSize(horizontal: false, vertical: true) }
            }
            if loader.phase == .password { PasswordHelp(size: 14).padding(.top, 18) } else { ProgressBar(progress: loader.progress).padding(.top, 18).padding(.bottom, 14) }
            ScrollViewReader { at in
                ScrollView {
                    VStack(alignment: .leading, spacing: 9) {
                        ForEach(loader.lines) { l in
                            HStack(alignment: .firstTextBaseline, spacing: 9) {
                                Group {
                                    if l.id == loader.lines.last?.id && loader.progress == nil { Image(systemName: "ellipsis").foregroundStyle(Palette.accent) } else { Image(systemName: "checkmark").foregroundStyle(.secondary) }
                                }
                                .font(.system(size: 11, weight: .semibold)).frame(width: 16).accessibilityHidden(true)
                                Text(l.text).textSelection(.enabled).fixedSize(horizontal: false, vertical: true)
                            }
                            .id(l.id).transition(.opacity)
                        }
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                }
                .onChange(of: loader.lines.last?.id) { _, n in if let n { withAnimation(Motion.gentle) { at.scrollTo(n, anchor: .bottom) } } }
            }
            TimelineView(.periodic(from: .now, by: 5)) { t in
                if loader.phase == .running, t.date.timeIntervalSince(loader.lastNews) > 60 {
                    Text("It has been quiet for a while. That can happen. Keep the cable in; the loader ends by itself.").foregroundStyle(.secondary).padding(.top, 10)
                }
            }
        }
        .font(.system(size: 13)).pageColumn().frame(maxHeight: .infinity, alignment: .top).plainTitle()
    }
}

/// While Terminal waits for the password: what to do there, and the way back to its window.
struct PasswordHelp: View {
    static let allow = "If macOS asks whether “Terminal” may access files on a removable volume, click Allow. That is the camera."
    var size: CGFloat
    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Numbered(steps: ["A Terminal window has opened. Type your Mac password there and press Return. Nothing shows while you type.", Self.allow], size: size)
            Text("The loader needs the password for the camera's USB connection. A7 Mods never sees it. To stop here, close that window and click Terminate.").foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            Button("Show the Terminal window") { TerminalApp.show() }.mainButton()
        }
    }
}

struct ProgressBar: View {
    var progress: Loader.Progress?
    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            if let s = progress?.share { ProgressView(value: s) } else { ProgressView().progressViewStyle(.linear) }
            Text(progress?.text ?? " ").font(.system(size: 12)).foregroundStyle(.secondary).monospacedDigit()
        }
        .tint(Palette.fill)
        .accessibilityElement(children: .ignore).accessibilityLabel("Progress").accessibilityValue(progress.map { p in p.text + (p.share.map { ", \(Int($0 * 100)) percent" } ?? "") } ?? "at work")
    }
}

/// How it ended: one sentence, then what to do.
struct ResultView: View {
    var model: AppModel, outcome: Outcome
    private var symbol: (String, Color) {
        switch outcome.kind {
        case .good: return ("checkmark.circle.fill", Palette.accent)
        case .bad: return ("xmark.circle.fill", Palette.bad)
        case .unsure: return ("questionmark.circle.fill", Palette.accent)
        }
    }
    var body: some View {
        PageScroll {
            VStack(alignment: .leading, spacing: 18) {
                HStack(alignment: .top, spacing: 14) {
                    Image(systemName: symbol.0).font(.system(size: 34)).foregroundStyle(symbol.1).accessibilityHidden(true)
                    VStack(alignment: .leading, spacing: 6) {
                        Text(outcome.sentence).font(.system(size: 26, weight: .semibold)).fixedSize(horizontal: false, vertical: true).accessibilityAddTraits(.isHeader)
                        if !outcome.why.isEmpty { Text(outcome.why).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true).textSelection(.enabled) }
                    }
                }
                if !outcome.steps.isEmpty {
                    VStack(alignment: .leading, spacing: 10) {
                        Heading(outcome.kind == .good ? "Now on the camera" : "What to do now")
                        Numbered(steps: outcome.steps, size: 14)
                    }
                }
                ForEach(outcome.notes, id: \.self) { Text($0).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true) }
                TechnicalDetail(loader: model.loader, outcome: outcome)
            }
            .font(.system(size: 13)).pageColumn()
        }
        .safeAreaInset(edge: .bottom, spacing: 0) {
            BottomBar(width: pageWidth) {
                Spacer()
                if outcome.kind == .good {
                    Button("Done") { model.loader.dismiss() }.controlSize(.large)
                    Button("Go to the test list") { model.loader.dismiss(); model.page = .test }.mainButton()
                } else { Button("Back to the checklist") { model.loader.dismiss() }.mainButton().keyboardShortcut(.defaultAction) }
            }
        }
    }
}
