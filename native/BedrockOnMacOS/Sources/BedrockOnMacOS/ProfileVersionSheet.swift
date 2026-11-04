import SwiftUI

/// Builds are shared; changing this choice keeps the profile and its data.
struct ProfileVersionSheet: View {
    @EnvironmentObject private var model: LauncherModel
    @Environment(\.dismiss) private var dismiss
    @State private var choice = "latest"
    @State private var catalogue: [CatalogueBuild] = []
    @State private var loading = true
    @State private var catalogueError: String?
    let edition: String

    private var editionName: String { edition == "preview" ? "Preview" : "Release" }
    private var builds: [InstalledBuild] { model.installed.filter { $0.edition == edition } }
    private var chosenBuild: InstalledBuild? { builds.first { "installed:" + $0.path == choice } }
    private var choiceLabel: String {
        if let chosenBuild { return chosenBuild.version + " · Installed" }
        if choice.hasPrefix("catalogue:") { return String(choice.dropFirst("catalogue:".count)) }
        return "Latest from Microsoft Store"
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 22) {
            HStack(spacing: 14) {
                LauncherAssetImage(.minecraftBlock).frame(width: 42, height: 42)
                VStack(alignment: .leading, spacing: 6) {
                    Text("Update or change version").font(.system(size: 21, weight: .bold)).tracking(-0.3)
                    LauncherNote(model.selectedProfileName + " · Minecraft " + editionName)
                }
            }
            LauncherPanel(title: "MINECRAFT VERSION") {
                LauncherDetail(title: "Current version", value: model.selectedBuild?.version ?? "No build selected")
                LauncherMenu(title: "Use version", value: choiceLabel) {
                    LauncherMenuOption("Latest from Microsoft Store", selected: choice == "latest") { choice = "latest" }
                    if !builds.isEmpty {
                        Divider()
                        ForEach(builds) { build in
                            LauncherMenuOption(build.version + " · Installed", selected: choice == "installed:" + build.path) {
                                choice = "installed:" + build.path
                            }
                        }
                    }
                    if !catalogue.isEmpty {
                        Divider()
                        ForEach(catalogue) { build in
                            LauncherMenuOption(build.version + " · Download", selected: choice == "catalogue:" + build.version) {
                                choice = "catalogue:" + build.version
                            }
                        }
                    }
                }
                if chosenBuild == nil {
                    BuildDownloadOptions(edition: edition, latest: choice == "latest")
                }
                if loading {
                    HStack(spacing: 8) { ProgressView().controlSize(.mini); LauncherNote("Loading other versions…") }
                } else if let catalogueError {
                    LauncherNote(catalogueError)
                    Button("RETRY LOADING VERSIONS") { Task { await loadVersions() } }.buttonStyle(LauncherButtonStyle())
                }
            }
            VStack(alignment: .leading, spacing: 12) {
                Label("Your profile stays with you", systemImage: "checkmark.shield")
                    .font(.system(size: 13, weight: .semibold)).foregroundStyle(LauncherTheme.mint)
                LauncherNote("Keeps this profile’s worlds, settings, skins, packs, and account. The version choice is saved for this profile; existing builds remain available.")
                LauncherNote("Back up before changing versions. Worlds opened in a newer Minecraft version may not work in an older one. Release and Preview keep separate game data.")
                LauncherAction(title: "Back up profile first", symbol: "archivebox") {
                    dismiss()
                    model.archiveProfile()
                }
            }
            LauncherDivider()
            HStack(spacing: 12) {
                Button("CANCEL") { dismiss() }.buttonStyle(LauncherButtonStyle()).keyboardShortcut(.cancelAction)
                Spacer()
                Button(chosenBuild == nil ? "INSTALL & USE VERSION" : "USE VERSION") {
                    if let chosenBuild { model.changeVersion(to: chosenBuild) }
                    else {
                        let version = choice.hasPrefix("catalogue:") ? String(choice.dropFirst("catalogue:".count)) : "latest"
                        model.installProfileVersion(version, edition: edition)
                    }
                    dismiss()
                }.buttonStyle(MintButtonStyle()).keyboardShortcut(.defaultAction)
                    .disabled(!model.canOperate || chosenBuild?.path == model.selectedPath)
            }
        }.padding(26).frame(width: 560)
            .background(LauncherTheme.surface)
            .foregroundStyle(LauncherTheme.text).tint(LauncherTheme.mint)
            .task { await loadVersions() }
    }

    private func loadVersions() async {
        loading = true; catalogueError = nil
        defer { loading = false }
        do { catalogue = try await model.versions(for: edition) }
        catch { catalogueError = "Other versions couldn’t be loaded. You can still install the latest or use an installed build." }
    }
}
