// Looks: your own .cube files in the camera, and the favourites that a button goes through.
import SwiftUI
import UniformTypeIdentifiers

struct LooksPage: View {
    @Bindable var model: AppModel
    @State private var over = false
    private var own: [Look] { model.looks.filter(\.own) }
    private var theirs: [Look] { model.looks.filter { !$0.own } }
    var body: some View {
        Waiting(model: model, commands: ["looks", "setup"]) {
            HStack(spacing: 0) {
                VStack(spacing: 12) {
                    dropField
                    if let t = model.troubles["remove-look"] { Notice(t, button: nil) }
                    list
                }
                .padding(.leading, 24).padding(.trailing, 18).padding(.top, 14)
                Rectangle().fill(Palette.line).frame(width: 1).ignoresSafeArea()
                side.frame(width: 268)
            }
            .safeAreaInset(edge: .bottom, spacing: 0) { SetupBar(model: model) }
        }
        .plainTitle()
        .sheet(item: $model.addFile) { AddLook(model: model, file: $0) }
    }

    private var canAdd: Bool { model.canAddLook }
    private var dropField: some View {
        HStack(spacing: 12) {
            Image(systemName: "square.and.arrow.down.on.square").font(.system(size: 20)).foregroundStyle(canAdd ? Palette.accent : .secondary).accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 1) {
                Text(model.overview.looksOK ? "Drop a .cube file here" : "Your own looks cannot be added yet").font(.system(size: 13, weight: .semibold))
                Text(model.overview.looksOK ? "A look from DaVinci Resolve or any other program becomes one of the 56 looks in Film Sims 3D." : "The looks tool has to be set up once: open Terminal, drag the file add-look.sh from the mods folder into it and press Return.")
                    .font(.system(size: 12)).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }
            Spacer(minLength: 0)
            if model.overview.looksOK { Button("Choose a file…") { pickCube(model) }.disabled(!canAdd) } else { Button("Open the mods folder") { if let h = model.home { NSWorkspace.shared.open(h) } } }
        }
        .padding(.horizontal, 14).padding(.vertical, 12)
        .background(RoundedRectangle(cornerRadius: 12, style: .continuous).fill(over ? Palette.accent.opacity(0.12) : Palette.card))
        .overlay(RoundedRectangle(cornerRadius: 12, style: .continuous).strokeBorder(over ? Palette.accent : Color.secondary.opacity(0.5), style: StrokeStyle(lineWidth: over ? 2 : 1, dash: [5, 4])))
        .dropDestination(for: URL.self) { urls, _ in take(urls) } isTargeted: { over = $0 && canAdd }
    }
    private func take(_ urls: [URL]) -> Bool {
        guard canAdd, let u = urls.first(where: { $0.isFileURL && $0.pathExtension.lowercased() == "cube" }) else { return false }
        model.addFile = u
        return true
    }

    private var list: some View {
        List(selection: $model.lookSlot) {
            if !own.isEmpty { Section("Your own looks") { ForEach(own) { row($0).tag($0.slot) } } }
            Section("The author's looks") { ForEach(theirs) { row($0).tag($0.slot) } }
        }
        .listStyle(.inset).scrollContentBackground(.hidden)
    }
    private func row(_ l: Look) -> some View {
        let on = model.isFavourite(l.slot)
        return HStack(spacing: 10) {
            Text("\(l.slot)").monospacedDigit().foregroundStyle(.secondary).frame(width: 22, alignment: .trailing)
            Text(l.name).lineLimit(1)
            Spacer(minLength: 6)
            if let k = l.kind { Text(k == "slog3" ? "for S-Log3" : "for normal pictures").font(.system(size: 11)).foregroundStyle(.secondary) }
            Button { model.toggleFavourite(l.slot) } label: {
                Image(systemName: on ? "star.fill" : "star").foregroundStyle(on ? AnyShapeStyle(Palette.accent) : AnyShapeStyle(.secondary)).frame(width: 24, height: 22).contentShape(Rectangle())
            }
            .buttonStyle(.plain).disabled(!on && model.favouritesFull)
            .help(on ? "Take it out of the favourites" : model.favouritesFull ? "All \(Setup.mostFavourites) places are taken. Take one out first." : "Make it a favourite")
            .accessibilityLabel("Favourite: \(l.name)").accessibilityValue(on ? "on" : "off")
        }
        .font(.system(size: 13))
    }

    private var side: some View {
        VStack(alignment: .leading, spacing: 0) {
            if let l = model.lookSlot.flatMap(model.look), l.own || l.preview != nil {
                LookDetail(model: model, look: l).padding(.horizontal, 16).padding(.top, 14).padding(.bottom, 12)
                Rectangle().fill(Palette.line).frame(height: 1)
            }
            HStack(alignment: .firstTextBaseline) {
                Heading("Favourites")
                Spacer()
                Text("\(model.setup.favourites.count) of \(Setup.mostFavourites)").font(.system(size: 12)).monospacedDigit().foregroundStyle(.secondary)
                Menu {
                    Button("Take them all out") { model.clearFavourites() }.disabled(model.setup.favourites.isEmpty)
                    Button("Back to the big pack's favourites") { model.usualFavourites() }.disabled(model.usual == nil || model.usual?.favourites == model.setup.favourites)
                } label: { Image(systemName: "ellipsis.circle") }
                .menuStyle(.borderlessButton).menuIndicator(.hidden).fixedSize().accessibilityLabel("More for the favourites")
            }
            .padding(.horizontal, 16).padding(.top, 16)
            Text(about)
                .font(.system(size: 12)).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true).padding(.horizontal, 16).padding(.top, 4).padding(.bottom, 6)
            List {
                ForEach(Array(model.setup.favourites.enumerated()), id: \.element) { n, slot in favourite(n, slot) }
                    .onMove { model.moveFavourites($0, $1) }
            }
            .listStyle(.inset).scrollContentBackground(.hidden)
        }
    }
    private var about: String {
        if !model.hasButtons { return "They are for a button on the camera that goes through them one by one. The big pack in your mods folder has no button mods yet." }
        let job = "A button with the job “\(model.favouritesJob)” goes through them"
        if model.setup.favourites.isEmpty { return "Star up to \(Setup.mostFavourites) looks. \(job)." }
        return job + " in this order. Drag to change it." + (model.favouritesFull ? " To add another one, take one out first." : "")
    }
    private func favourite(_ n: Int, _ slot: Int) -> some View {
        let name = model.look(slot)?.name ?? "Place \(slot)", last = model.setup.favourites.count - 1
        return HStack(spacing: 8) {
            Text("\(n + 1)").monospacedDigit().foregroundStyle(.secondary).frame(width: 18, alignment: .trailing)
            Text(name).lineLimit(1)
            Spacer(minLength: 4)
            Button { model.toggleFavourite(slot) } label: { Image(systemName: "star.fill").foregroundStyle(Palette.accent).frame(width: 22, height: 22).contentShape(Rectangle()) }.buttonStyle(.plain).help("Take it out of the favourites")
            Image(systemName: "line.3.horizontal").font(.system(size: 11)).foregroundStyle(.tertiary).accessibilityHidden(true)
        }
        .font(.system(size: 13))
        .contextMenu {
            Button("Move up") { model.moveFavourite(slot, by: -1) }.disabled(n == 0)
            Button("Move down") { model.moveFavourite(slot, by: 1) }.disabled(n == last)
            Button("Take it out of the favourites") { model.toggleFavourite(slot) }
        }
        .accessibilityElement(children: .ignore).accessibilityAddTraits(.isStaticText).accessibilityLabel("Favourite \(n + 1): \(name)")
        .accessibilityAction(named: "Move up") { model.moveFavourite(slot, by: -1) }
        .accessibilityAction(named: "Move down") { model.moveFavourite(slot, by: 1) }
        .accessibilityAction(named: "Take it out") { model.toggleFavourite(slot) }
    }
}
/// The file picker, from the page and from the File menu.
@MainActor func pickCube(_ model: AppModel) {
    let p = NSOpenPanel()
    p.allowedContentTypes = [UTType(filenameExtension: "cube") ?? .data]; p.canChooseDirectories = false; p.prompt = "Choose"
    p.message = "Choose a look (.cube)."
    p.begin { r in if r == .OK, let u = p.url, model.canAddLook { model.addFile = u } }
}
extension URL: @retroactive Identifiable { public var id: String { absoluteString } }

struct LookDetail: View {
    var model: AppModel, look: Look
    @State private var ask = false
    @State private var big = false
    var body: some View {
        VStack(alignment: .leading, spacing: 9) {
            HStack(alignment: .firstTextBaseline) { Heading(look.name); Spacer(); Text("Place \(look.slot)").font(.system(size: 12)).foregroundStyle(.secondary) }
            LookPicture(path: look.preview, height: 150).onTapGesture { big = look.preview != nil }
            if look.preview != nil { Button("Show it larger") { big = true }.buttonStyle(.link).foregroundStyle(Palette.accent) }
            if look.own {
                Button("Put the author's look back…") { ask = true }.controlSize(.small).disabled(model.addingLook || model.loader.busy)
                    .confirmationDialog("Put the author's look back in place \(look.slot)?", isPresented: $ask) {
                        Button("Put it back") { Task { _ = await model.removeLook(look.slot) } }
                        Button("Cancel", role: .cancel) {}
                    } message: { Text("“\(look.name)” leaves the camera's list. Your .cube file is not deleted.") }
            }
        }
        .font(.system(size: 12))
        .sheet(isPresented: $big) {
            VStack(spacing: 12) {
                LookPicture(path: look.preview, height: 560).frame(minWidth: 520)
                HStack { Text(look.name).font(.system(size: 13, weight: .semibold)); Spacer(); Button("Close") { big = false }.keyboardShortcut(.cancelAction) }
            }
            .padding(16).frame(maxWidth: 860)
        }
    }
}

struct LookPicture: View {
    var path: String?
    var height: CGFloat
    var body: some View {
        if let p = path, let i = NSImage(contentsOfFile: p) {
            Image(nsImage: i).resizable().interpolation(.high).scaledToFit().clipShape(RoundedRectangle(cornerRadius: 6)).frame(maxHeight: height)
                .fixedSize(horizontal: false, vertical: true).accessibilityLabel("Preview of the look")
        } else {
            Text("There is no preview picture.").font(.system(size: 12)).foregroundStyle(.secondary).frame(maxWidth: .infinity, minHeight: 60).background(RoundedRectangle(cornerRadius: 6).fill(Palette.card))
        }
    }
}

/// The sheet after a file was dropped: name, what it is for, its place; then how close the camera comes.
struct AddLook: View {
    var model: AppModel, file: URL
    @State private var name = ""
    @State private var kind = ""
    @State private var slot = 0
    @State private var added: AddedLook?
    @State private var trouble: Trouble?
    @Environment(\.dismiss) private var dismiss
    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            if let a = added { result(a) } else { form }
        }
        .font(.system(size: 13)).padding(20).frame(width: 480)
        .onAppear {
            name = Self.suggest(file)
            if model.look(slot) == nil { slot = 0 }
        }
        .interactiveDismissDisabled(model.addingLook)
    }
    /// "Kodak_2383 D65.cube" becomes "Kodak 2383 D65".
    static func suggest(_ u: URL) -> String { String(u.deletingPathExtension().lastPathComponent.replacingOccurrences(of: "_", with: " ").trimmingCharacters(in: .whitespaces).prefix(24)) }

    @ViewBuilder private var form: some View {
        VStack(alignment: .leading, spacing: 3) {
            Text("Add a look").font(.system(size: 17, weight: .semibold)).accessibilityAddTraits(.isHeader)
            Text(file.lastPathComponent).foregroundStyle(.secondary).lineLimit(1).truncationMode(.middle)
        }
        Grid(alignment: .leadingFirstTextBaseline, horizontalSpacing: 14, verticalSpacing: 14) {
            GridRow {
                Text("Name").gridColumnAlignment(.trailing)
                TextField("Name", text: $name).textFieldStyle(.roundedBorder).labelsHidden().accessibilityLabel("Name of the look")
            }
            GridRow {
                Text("Made for")
                Picker("Made for", selection: $kind) {
                    Text("Find out from the file").tag("")
                    Text("Normal picture (Picture Profile Off)").tag("rec709")
                    Text("S-Log3 (Picture Profile PP8)").tag("slog3")
                }
                .pickerStyle(.radioGroup).labelsHidden().accessibilityLabel("Made for")
            }
            GridRow {
                Text("In place of")
                Picker("In place of", selection: $slot) {
                    Text("The least needed look").tag(0)
                    Divider()
                    ForEach(model.looks) { l in Text("\(l.slot)  \(l.name)\(l.own ? " (yours)" : "")").tag(l.slot) }
                }
                .labelsHidden().fixedSize().accessibilityLabel("In place of")
            }
        }
        .disabled(model.addingLook)
        if let t = trouble { Notice(t, button: nil) }
        HStack {
            if model.addingLook { ProgressView().controlSize(.small); Text("Working out the colours. This can take a minute.").foregroundStyle(.secondary) }
            Spacer()
            Button("Cancel") { dismiss() }.keyboardShortcut(.cancelAction).disabled(model.addingLook)
            Button("Add the look") { add() }.keyboardShortcut(.defaultAction).buttonStyle(.borderedProminent).tint(Palette.fill).disabled(model.addingLook || name.trimmingCharacters(in: .whitespaces).isEmpty)
        }
        .controlSize(.large)
    }
    private func add() {
        trouble = nil
        Task {
            switch await model.addLook(file, name: name.trimmingCharacters(in: .whitespaces), kind: kind.isEmpty ? nil : kind, slot: slot == 0 ? nil : slot) {
            case .success(let a): added = a
            case .failure(let t): trouble = t
            }
        }
    }
    @ViewBuilder private func result(_ a: AddedLook) -> some View {
        VStack(alignment: .leading, spacing: 3) {
            Text("“\(a.look.name)” is in place \(a.look.slot)").font(.system(size: 17, weight: .semibold)).accessibilityAddTraits(.isHeader)
            if !a.fit.isEmpty { Text("The camera comes \(a.fit).").foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true) }
        }
        LookPicture(path: a.preview, height: 260)
        if !a.said.isEmpty { TechnicalDetail(text: a.said.joined(separator: "\n"), title: "What the tool said") }
        HStack {
            let full = !model.isFavourite(a.look.slot) && model.favouritesFull
            Toggle("Favourite", isOn: Binding(get: { model.isFavourite(a.look.slot) }, set: { _ in model.toggleFavourite(a.look.slot) })).disabled(full)
            if full { Text("All \(Setup.mostFavourites) places are taken.").font(.system(size: 12)).foregroundStyle(.secondary) }
            Spacer()
            Button("Done") { dismiss() }.keyboardShortcut(.defaultAction).buttonStyle(.borderedProminent).tint(Palette.fill)
        }
        .controlSize(.large)
    }
}
