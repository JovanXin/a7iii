// The window: six pages at the left, one of them at the right, the camera at the lower left.
import SwiftUI
import UniformTypeIdentifiers

struct RootView: View {
    @Bindable var model: AppModel
    var body: some View {
        if model.home == nil { NoHome(model: model) } else { pages }
    }
    private var pages: some View {
        NavigationSplitView {
            List(selection: $model.page) {
                ForEach(Page.allCases) { p in
                    HStack(spacing: 9) {
                        Image(systemName: p.symbol).font(.system(size: 13, weight: .medium)).foregroundStyle(Palette.accent).frame(width: 20).accessibilityHidden(true)
                        Text(p.title)
                        Spacer(minLength: 0)
                        if p == .load, model.loader.busy, model.loader.job != .logs { ProgressView().controlSize(.mini).accessibilityLabel("Loading") }
                    }
                    .padding(.vertical, 2)
                    .tag(p)
                    .accessibilityElement(children: .combine)
                }
            }
            .navigationSplitViewColumnWidth(min: 168, ideal: 184, max: 240)
            .safeAreaInset(edge: .bottom, spacing: 0) { CameraLine(state: model.camera.state) }
        } detail: {
            Group {
                switch model.page {
                case .load: LoadPage(model: model)
                case .mods: ModsPage(model: model)
                case .buttons: ButtonsPage(model: model)
                case .looks: LooksPage(model: model)
                case .test: TestPage(model: model)
                case .help: HelpPage(model: model)
                }
            }
            .frame(minWidth: 0, maxWidth: .infinity, minHeight: 0, maxHeight: .infinity)      // the zeros: a long text must never push the window's content out of it
            .navigationTitle(model.page.title)
        }
    }
}

/// What the cable says, on every page.
struct CameraLine: View {
    var state: CameraState
    private var about: (symbol: String, text: String, on: Bool) {
        switch state {
        case .none: return ("camera", "No camera", false)
        case .massStorage: return ("camera.fill", "A7 III connected", true)
        case .pcRemote: return ("camera.fill", "A7 III on PC Remote", false)
        case .auto: return ("camera.fill", "A7 III on Auto", false)
        case .service: return ("camera.fill", "A7 III in service mode", false)
        case .other: return ("camera.fill", "Camera in another mode", false)
        case .otherModel(let m): return ("camera.fill", m, false)
        }
    }
    var body: some View {
        HStack(spacing: 7) {
            Image(systemName: about.symbol).foregroundStyle(about.on ? AnyShapeStyle(Palette.accent) : AnyShapeStyle(.secondary)).accessibilityHidden(true)
            Text(about.text).foregroundStyle(about.on ? .primary : .secondary).lineLimit(1)
            Spacer(minLength: 0)
        }
        .font(.system(size: 12)).padding(.horizontal, 18).padding(.vertical, 14)
        .accessibilityElement(children: .combine).accessibilityLabel("Camera: \(about.text)")
    }
}

/// Under Mods, Buttons and Looks: what has to be done with the changes made there.
struct SetupBar: View {
    var model: AppModel
    var width = CGFloat.infinity
    @State private var list = false
    var body: some View {
        VStack(spacing: 0) {
            if !model.warnings.isEmpty {
                VStack(alignment: .leading, spacing: 6) {
                    ForEach(model.warnings.prefix(4), id: \.self) { w in
                        Label { Text(w).fixedSize(horizontal: false, vertical: true).textSelection(.enabled) } icon: { Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(Palette.accent) }.labelStyle(.tight)
                    }
                }
                .font(.system(size: 12)).frame(maxWidth: width, alignment: .leading).padding(.horizontal, 24).padding(.vertical, 11).frame(maxWidth: .infinity)
                .background(.bar).overlay(alignment: .top) { Rectangle().fill(Palette.line).frame(height: 1) }
            }
            bar
        }
    }
    @ViewBuilder private var bar: some View {
        if let t = model.troubles["save-setup"] {
            BottomBar(width: width) {
                words("Your last change could not be saved.", t.text)
                Button("Try again") { model.saveAgain() }.controlSize(.large)
            }
        } else if model.building {
            BottomBar(width: width) { ProgressView().controlSize(.small); words("Making your pack", nil) }
        } else if let t = model.troubles["build"], model.needsBuild {
            BottomBar(width: width) {
                words("Your pack could not be made.", ([t.text] + t.steps).joined(separator: " "))
                Button("Try again") { model.makePack() }.controlSize(.large)
            }
        } else if model.needsBuild {
            BottomBar(width: width) {
                words("My setup changed.", model.overview.myExists ? "The pack for the camera has to be made again." : "The pack for the camera has to be made first.")
                Button("Make the pack") { model.makePack() }.mainButton().disabled(model.loader.busy)
            }
        } else if model.justBuilt {
            BottomBar(width: width) {
                Image(systemName: "checkmark.circle.fill").foregroundStyle(Palette.accent).accessibilityHidden(true)
                words("My setup is ready to load.", nil)
                if !model.changes.isEmpty {
                    Button("What is in it") { list.toggle() }.controlSize(.large).popover(isPresented: $list, arrowEdge: .top) {
                        VStack(alignment: .leading, spacing: 8) {
                            Text("Different from the big pack").font(.system(size: 13, weight: .semibold))
                            ForEach(model.changes, id: \.self) { Text($0).fixedSize(horizontal: false, vertical: true) }
                        }
                        .font(.system(size: 13)).padding(16).frame(width: 360, alignment: .leading)
                    }
                }
                Button("Go to Load") { if let p = model.overview.packs.first(where: { $0.id == Pack.my }) { model.choose(p) }; model.page = .load }.mainButton()
            }
        }
    }
    private func words(_ a: String, _ b: String?) -> some View {
        VStack(alignment: .leading, spacing: 1) {
            Text(a).font(.system(size: 13, weight: .semibold))
            if let b { Text(b).font(.system(size: 12)).foregroundStyle(.secondary).lineLimit(2).help(b) }
        }
        .frame(maxWidth: .infinity, alignment: .leading).accessibilityElement(children: .combine)
    }
}

/// The whole window while the mods folder is nowhere to be found.
struct NoHome: View {
    var model: AppModel
    @State private var wrong = false
    var body: some View {
        VStack(spacing: 14) {
            Image(systemName: "folder.badge.questionmark").font(.system(size: 44)).foregroundStyle(.secondary).accessibilityHidden(true)
            Text("Where is the folder with the mods?").font(.system(size: 20, weight: .semibold)).accessibilityAddTraits(.isHeader)
            Text("It is called \(Home.name) and is normally in your home folder. A7 Mods has its place in the folder “app” inside it.")
                .foregroundStyle(.secondary).multilineTextAlignment(.center).frame(maxWidth: 420)
            Button("Choose the folder…") { choose(model) { wrong = !$0 } }.mainButton().keyboardShortcut(.defaultAction).padding(.top, 6)
            if wrong { Text("That folder has no mods in it. Choose the one that holds the folders experimental and tools.").foregroundStyle(Palette.bad).multilineTextAlignment(.center).frame(maxWidth: 420) }
        }
        .padding(40).frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}

/// The folder picker, from the empty window and from the File menu.
@MainActor func choose(_ model: AppModel, _ then: @escaping (Bool) -> Void = { _ in }) {
    let p = NSOpenPanel()
    p.canChooseDirectories = true; p.canChooseFiles = false; p.prompt = "Use This Folder"
    p.message = "Choose the folder \(Home.name)."
    p.directoryURL = FileManager.default.homeDirectoryForCurrentUser
    p.begin { r in if r == .OK, let u = p.url { then(model.pick(u)) } }
}

/// While the first answer is on its way, and when it did not come.
struct Waiting<Content: View>: View {
    var model: AppModel
    var commands: [String]
    @ViewBuilder var content: () -> Content
    @State private var late = false
    var body: some View {
        if let t = commands.compactMap({ model.answered.contains($0) ? nil : model.troubles[$0] }).first {
            VStack { Notice(t) { Task { await model.reload() } }; Spacer() }.pageColumn().plainTitle()
        } else if commands.allSatisfy(model.answered.contains) {
            content()
        } else {
            ProgressView("Reading the mods folder").opacity(late ? 1 : 0).frame(maxWidth: .infinity, maxHeight: .infinity).plainTitle()
                .task { try? await Task.sleep(for: .milliseconds(400)); late = true }
        }
    }
}
