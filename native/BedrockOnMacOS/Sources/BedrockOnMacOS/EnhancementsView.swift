import AppKit
import SwiftUI
import UniformTypeIdentifiers

struct EnhancementSnapshot: Decodable {
    struct Item: Decodable, Identifiable {
        let id: String
        let installed: Bool
        let version: String?
        let detail: String?
        let canInstall: Bool
    }
    struct Pack: Decodable, Identifiable {
        let id: String
        let name: String
    }
    let items: [Item]
    let packs: [Pack]
    var arkeDetected: Bool? = nil
}

struct EnhancementsView: View {
    @EnvironmentObject private var model: LauncherModel
    @State private var snapshot: EnhancementSnapshot?
    @State private var message: String?
    @State private var retry = 0
    @State private var removing: EnhancementSnapshot.Item?
    @State private var pack = ""
    @State private var fog = 1.0
    @State private var emissivity = 1.0
    @State private var roughness = 1.0
    @State private var operationID: String?
    @State private var operationTitle = ""
    private var context: String { model.selectedProfileID + "|" + model.engine + "|" + model.selectedPath }
    private var loadKey: String { context + "|\(model.busy)|\(retry)" }
    private var canChange: Bool { model.canOperate && model.selectedBuild != nil && snapshot != nil }

    private let previewSnapshot: EnhancementSnapshot?
    @State private var selectedID = "levilamina"
    private let identifiers = ["levilamina", "betterrtx", "vanillartx-tuner"]
    init(previewSnapshot: EnhancementSnapshot? = nil) {
        self.previewSnapshot = previewSnapshot
        _snapshot = State(initialValue: previewSnapshot)
    }
    private var selected: EnhancementSnapshot.Item? { snapshot?.items.first { $0.id == selectedID } }

    var body: some View {
        LauncherColumns {
            VStack(alignment: .leading, spacing: 20) {
                DashboardSection(title: "OPTIONAL ENHANCEMENTS") {
                    DashboardFrame {
                        VStack(spacing: 8) {
                            ForEach(identifiers, id: \.self) { id in libraryRow(id) }
                        }
                    }.fixedSize(horizontal: false, vertical: true)
                }
                if let message {
                    LauncherPanel(title: "COULDN’T CHECK ENHANCEMENTS") {
                        LauncherNote(message)
                        LauncherAction(title: "Try again", symbol: "arrow.clockwise") { retry += 1 }
                            .disabled(model.busy)
                    }
                }
                if selectedID == "vanillartx-tuner", selected?.installed == true {
                    LauncherPanel(title: "PACK TUNING") { tuner }
                }
                LauncherNote("Optional installs for this profile and build. Select an enhancement to manage it.")
            }
        } aside: {
            VStack(spacing: 20) {
                management
                LauncherPanel(title: "GRAPHICS") {
                    Label(snapshot?.arkeDetected == true ? "Arke detected" : "DirectX 12 recommended", systemImage: "sparkles.tv")
                        .font(.system(size: 12, weight: .semibold)).foregroundStyle(LauncherTheme.mint)
                    if snapshot?.arkeDetected == true && model.graphicsBackend.hasPrefix("fex-") {
                        LauncherNote("RTX and DLSS via MetalFX are enabled automatically when you launch Arke with VKD3D or Mullion.")
                    } else if snapshot?.arkeDetected == true && model.graphicsBackend == "d3dmetal" {
                        LauncherNote("Metal 3 fallback is enabled automatically for Arke with GPTK 4 to keep shaders rendering correctly.")
                    } else {
                        LauncherNote("BetterRTX needs ray tracing and an active RTX resource pack.")
                    }
                }
                if model.busy && !model.running && operationID == nil {
                    LauncherPanel(title: "PREPARING MINECRAFT") {
                        HStack(spacing: 12) {
                            LauncherProgressRing(symbol: "play.fill")
                            LauncherNote(model.status)
                        }
                    }
                }
                if model.graphicsBackend == "dxmt" {
                    LauncherPanel(title: "DIRECTX 12 REQUIRED") {
                        LauncherNote("You’re using DirectX 11. Choose a DirectX 12 renderer in Settings → Runtime for Arke or RTX shaders.")
                    }
                }
            }
        }
        .task(id: loadKey) {
            guard previewSnapshot == nil, !model.busy, model.selectedBuild != nil else { return }
            message = nil
            let current = context
            do {
                let next = try await model.request(["enhancements-status", "--game-dir", model.selectedPath], as: EnhancementSnapshot.self)
                try Task.checkCancellation()
                guard current == context else { return }
                snapshot = next
                if !next.packs.contains(where: { $0.id == pack }) { pack = next.packs.first?.id ?? "" }
            } catch {
                guard !Task.isCancelled, current == context else { return }
                snapshot = nil; message = error.localizedDescription
            }
        }
        .onChange(of: context) { snapshot = nil; removing = nil; pack = ""; fog = 1; emissivity = 1; roughness = 1 }
        .onChange(of: model.busy) { if !$0 { operationID = nil } }
        .confirmationDialog("Remove \(removing.map { title($0.id) } ?? "enhancement")?", isPresented: Binding(get: { removing != nil }, set: { if !$0 { removing = nil } })) {
            if let removing {
                Button("Remove", role: .destructive) { change(removing.id, remove: true) }
            }
        } message: {
            Text(removing?.id == "vanillartx-tuner" ? "Original files will be restored for packs tuned with these controls." : "This build will launch without this enhancement. Your worlds and resource packs are kept.")
        }
    }

    private func title(_ id: String) -> String {
        switch id {
        case "levilamina": "LeviLamina"
        case "betterrtx": "BetterRTX"
        default: "Vanilla RTX Tuner"
        }
    }
    private func detail(_ id: String) -> String {
        switch id {
        case "levilamina": "An experimental client mod loader for native Bedrock mods. Installs the loader and its matching dependencies. Requires a supported Release build; compatibility under Wine may vary."
        case "betterrtx": "Give ray tracing a new look. Download a preset from BetterRTX, then install its .rtpack file for this build. Choose a preset made for your Minecraft version."
        default: "Native controls for fog distance, emissivity and roughness in compatible RTX packs. Changes are backed up and each pass starts from the original. This provides a focused set of tuning tools; the Windows Vanilla RTX App has additional features."
        }
    }
    private func website(_ id: String) -> URL {
        URL(string: id == "levilamina" ? "https://docs.levimc.org/LeviLamina/user_guides/install_on_client/" : id == "betterrtx" ? "https://bedrock.graphics/install/" : "https://github.com/Vanilla-RTX/Vanilla-RTX-App")!
    }
    private func summary(_ id: String) -> String {
        switch id {
        case "levilamina": "Client mod loader"
        case "betterrtx": "Ray tracing shader presets"
        default: "Fog, emissivity & roughness controls"
        }
    }
    private func symbol(_ id: String) -> String {
        id == "levilamina" ? "puzzlepiece.extension" : id == "betterrtx" ? "sun.max" : "slider.horizontal.3"
    }
    private func libraryRow(_ id: String) -> some View {
        let item = snapshot?.items.first { $0.id == id }
        let active = selectedID == id
        return Button { selectedID = id } label: {
            HStack(spacing: 14) {
                Image(systemName: symbol(id)).font(.system(size: 21)).foregroundStyle(LauncherTheme.mint)
                    .frame(width: 48, height: 48)
                    .background(LauncherTheme.text.opacity(0.035), in: RoundedRectangle(cornerRadius: 12))
                VStack(alignment: .leading, spacing: 6) {
                    Text(title(id)).font(.system(size: 14, weight: .bold))
                    Text(summary(id)).font(.system(size: 10)).foregroundStyle(LauncherTheme.muted)
                }.frame(maxWidth: .infinity, alignment: .leading)
                Text(operationID == id && model.busy ? "WORKING" : item == nil && model.selectedBuild != nil && message == nil ? "CHECKING" : item?.installed == true ? "INSTALLED" : "OPTIONAL")
                    .font(.system(size: 8, weight: .heavy)).tracking(0.8)
                    .foregroundStyle(item?.installed == true ? LauncherTheme.mint : LauncherTheme.muted)
                if operationID == id && model.busy {
                    LauncherProgressRing(symbol: "", size: 16)
                } else {
                    Image(systemName: active ? "checkmark.circle.fill" : "chevron.right")
                        .font(.system(size: active ? 15 : 9, weight: .semibold))
                        .foregroundStyle(active ? LauncherTheme.mint : LauncherTheme.muted)
                }
            }.padding(14).frame(maxWidth: .infinity, alignment: .leading)
                .background(LauncherTheme.surface, in: RoundedRectangle(cornerRadius: 17))
                .overlay(RoundedRectangle(cornerRadius: 17).strokeBorder(active ? LauncherTheme.mint.opacity(0.4) : .clear))
                .contentShape(RoundedRectangle(cornerRadius: 17))
        }.buttonStyle(.plain)
            .accessibilityLabel(title(id) + ", " + (item?.installed == true ? "installed" : "optional"))
            .accessibilityAddTraits(active ? .isSelected : [])
    }
    private var management: some View {
        LauncherPanel(title: "MANAGE ENHANCEMENT", badge: selected?.installed == true ? "Installed" : nil) {
            Text(title(selectedID)).font(.system(size: 17, weight: .semibold))
            LauncherNote(selectedID == "levilamina" ? "Load compatible Bedrock client mods. Supports Minecraft 1.26.60 Release." :
                         selectedID == "betterrtx" ? "Install a .rtpack preset made for your Minecraft version." :
                         "Tune compatible resource packs with original files kept as backups.")
            if let build = model.selectedBuild {
                LauncherDetail(title: "Minecraft", value: build.version)
                LauncherDetail(title: "Profile", value: model.selectedProfileName)
            } else {
                LauncherNote("Select an installed Minecraft build in Play to get started.")
            }
            if let item = selected {
                if let reason = item.detail { LauncherNote(reason) }
                if operationID == item.id && model.busy {
                    LauncherLoadingButton(title: operationTitle.uppercased(), symbol: "puzzlepiece.extension")
                    Text(model.status).font(.system(size: 11)).foregroundStyle(LauncherTheme.muted)
                        .fixedSize(horizontal: false, vertical: true)
                } else if item.installed {
                    if item.id == "levilamina" {
                        LauncherAction(title: "Open mods folder", symbol: "folder") { openMods() }.disabled(!canChange)
                    }
                    LauncherAction(title: "Remove enhancement", symbol: "minus.circle", role: .destructive) { removing = item }
                        .disabled(!canChange)
                } else {
                    Button { change(item.id) } label: {
                        Label(item.id == "betterrtx" ? "INSTALL PRESET…" : "INSTALL", systemImage: "arrow.down.circle.fill")
                    }.buttonStyle(MintButtonStyle()).disabled(!canChange || !item.canInstall)
                }
            } else if model.selectedBuild != nil, message == nil {
                VStack(alignment: .leading, spacing: 12) {
                    LauncherLoadingButton(title: "CHECKING", symbol: "magnifyingglass")
                    Text("Checking this profile’s installation…").font(.system(size: 11))
                        .foregroundStyle(LauncherTheme.muted)
                    HStack(spacing: 8) {
                        Capsule().fill(LauncherTheme.text.opacity(0.06)).frame(width: 94, height: 8)
                        Capsule().fill(LauncherTheme.text.opacity(0.04)).frame(width: 52, height: 8)
                    }.accessibilityHidden(true)
                }.padding(.vertical, 3)
            }
            LauncherDivider()
            LauncherAction(title: selectedID == "betterrtx" ? "Browse presets" : "Project & help", symbol: "arrow.up.right") {
                NSWorkspace.shared.open(website(selectedID))
            }
            LauncherDetails(title: "About this enhancement") { LauncherNote(detail(selectedID)) }
        }
    }
    private func openMods() {
        Task {
            do {
                let reply = try await model.request(["enhancement-folder", "--game-dir", model.selectedPath], as: EnhancementFolder.self)
                model.reveal(reply.path)
            } catch { model.error = error.localizedDescription }
        }
    }

    private var tuner: some View {
        VStack(alignment: .leading, spacing: 14) {
            if let packs = snapshot?.packs, !packs.isEmpty {
                Picker("Resource pack", selection: $pack) {
                    ForEach(packs) { Text($0.name).tag($0.id) }
                }.font(.system(size: 12))
                tuningSlider("Fog distance", value: $fog)
                tuningSlider("Emissivity", value: $emissivity)
                tuningSlider("Roughness", value: $roughness)
                HStack {
                    if operationID == "vanillartx-tuner" && model.busy {
                        LauncherLoadingButton(title: "APPLYING", symbol: "slider.horizontal.3")
                    } else {
                        Button("APPLY TO PACK") {
                            operationID = "vanillartx-tuner"; operationTitle = "Applying"
                            model.run(["enhancement-tune", "--game-dir", model.selectedPath, "--pack", pack,
                                       "--fog", String(fog), "--emissivity", String(emissivity), "--roughness", String(roughness)], label: "Tuning RTX resource pack")
                        }.buttonStyle(MintButtonStyle()).disabled(!canChange || pack.isEmpty)
                    }
                    Button("Reset controls") { fog = 1; emissivity = 1; roughness = 1 }
                        .font(.system(size: 11))
                }
                LauncherNote("Activate the pack in Minecraft’s resource settings. Remove the tuner to restore all of its original pack files.")
            } else {
                LauncherNote("Import an RTX resource pack into this profile to begin tuning.")
            }
        }.disabled(!canChange)
    }
    private func tuningSlider(_ title: String, value: Binding<Double>) -> some View {
        HStack(spacing: 14) {
            Text(title).font(.system(size: 11)).frame(width: 96, alignment: .leading)
            Slider(value: value, in: 0...4, step: 0.05).tint(LauncherTheme.mint)
            Text(value.wrappedValue.formatted(.number.precision(.fractionLength(2))) + "×")
                .font(.system(size: 11, design: .monospaced)).frame(width: 48, alignment: .trailing)
        }.accessibilityElement(children: .combine)
    }
    private func change(_ id: String, remove: Bool = false) {
        guard canChange else { return }
        var args = [remove ? "enhancement-remove" : "enhancement-install", "--game-dir", model.selectedPath, "--id", id]
        if id == "betterrtx", !remove {
            let panel = NSOpenPanel()
            panel.allowedContentTypes = [UTType(filenameExtension: "rtpack") ?? .data]
            panel.allowsMultipleSelection = false
            panel.message = "Choose a BetterRTX .rtpack preset made for Minecraft \(model.selectedBuild?.version ?? "this build")."
            guard panel.runModal() == .OK, let url = panel.url else { return }
            args += ["--source", url.path]
        }
        operationID = id
        operationTitle = remove ? "Removing" : "Installing"
        model.run(args, label: operationTitle + " " + title(id))
    }
}
private struct EnhancementFolder: Decodable { let path: String }
