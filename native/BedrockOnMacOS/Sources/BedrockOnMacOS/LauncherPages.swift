import SwiftUI

struct BuildsPage: View {
    @EnvironmentObject private var model: LauncherModel
    let navigate: (LauncherPage) -> Void
    var body: some View {
        LauncherPageShell(title: "Minecraft builds", subtitle: "\(model.installed.count) installed · shared by all profiles") {
            Button { model.refreshCatalogue() } label: { Label(model.loadingCatalogue ? "LOADING" : "LOAD VERSIONS", systemImage: "arrow.clockwise") }
                .buttonStyle(MintButtonStyle()).disabled(model.loadingCatalogue)
        } content: {
            LauncherColumns {
                DashboardSection(title: "YOUR LIBRARY") {
                    DashboardFrame {
                        if model.installed.isEmpty {
                            LauncherEmpty(title: "Your library starts here", message: "Choose an edition and install Minecraft with your Microsoft account and license.", symbol: "cube")
                        } else {
                            LazyVGrid(columns: [GridItem(.adaptive(minimum: 260), spacing: 10)], spacing: 10) {
                                ForEach(model.installed) { build in buildCard(build) }
                            }
                        }
                    }.fixedSize(horizontal: false, vertical: true)
                }
            } aside: {
                VStack(spacing: 22) {
                    LauncherPanel(title: "INSTALL A BUILD") {
                        HStack(spacing: 6) {
                            LauncherChoice(title: "RELEASE", selected: model.edition == "release") { setEdition("release") }
                            LauncherChoice(title: "PREVIEW", selected: model.edition == "preview") { setEdition("preview") }
                        }.disabled(!model.canOperate)
                        LauncherMenu(title: "Version", value: model.downloadVersion == "latest" ? "Latest from Microsoft" : model.downloadVersion) {
                            LauncherMenuOption("Latest from Microsoft Store", selected: model.downloadVersion == "latest") { model.downloadVersion = "latest" }
                            ForEach(model.catalogue) { build in LauncherMenuOption(build.version, selected: model.downloadVersion == build.version) { model.downloadVersion = build.version } }
                        }.disabled(!model.canOperate)
                        if let progress = model.buildDownload {
                            BuildDownloadIndicator(progress: progress)
                            ProgressView(value: progress.fraction).progressViewStyle(.linear).tint(LauncherTheme.mint)
                                .accessibilityLabel("Minecraft download progress")
                        } else {
                            Button(action: model.install) { Label("INSTALL BUILD", systemImage: "arrow.down.circle.fill") }
                                .buttonStyle(MintButtonStyle()).disabled(!model.canOperate)
                        }
                        LauncherNote("Downloads use your Microsoft Store account and Minecraft license. Installation also prepares the selected profile’s runtime.")
                    }
                    LauncherPanel(title: "READY TO LAUNCH") {
                        LauncherMetric(title: "Selected build", value: model.selectedBuild?.version ?? "No build selected")
                        LauncherMetric(title: "Profile", value: model.selectedProfile?.name ?? "Default", symbol: "square.stack.3d.up")
                        Button("GO TO PLAY") { navigate(.play) }.disabled(model.selectedBuild == nil)
                    }
                }
            }
        }
    }
    private func setEdition(_ value: String) {
        model.edition = value; model.catalogue = []; model.downloadVersion = "latest"
    }
    private func buildCard(_ build: InstalledBuild) -> some View {
        VStack(alignment: .leading, spacing: 0) {
            ZStack(alignment: .bottomLeading) {
                MinecraftArtwork(buildPath: build.path, violet: build.edition == "preview")
                LinearGradient(colors: [.clear, .black.opacity(0.45)], startPoint: .top, endPoint: .bottom)
                BuildWordmark(edition: build.edition).padding(.horizontal, 24).padding(.vertical, 24)
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
            }.frame(height: 132).clipped()
            VStack(alignment: .leading, spacing: 15) {
                HStack {
                    VStack(alignment: .leading, spacing: 4) {
                        Text("VERSION").font(.system(size: 7, weight: .heavy)).tracking(1).foregroundStyle(LauncherTheme.muted)
                        Text(build.version).font(.system(size: 12, weight: .bold))
                    }
                    Spacer()
                    if model.selectedPath == build.path { Image(systemName: "checkmark.circle.fill").foregroundStyle(LauncherTheme.mint) }
                }
                HStack {
                    Button("Reveal") { model.reveal(build.path) }
                    Spacer(minLength: 0)
                    Button(model.selectedPath == build.path ? "SELECTED" : "SELECT") { model.selectedPath = build.path }
                        .buttonStyle(MintButtonStyle()).disabled(!model.canOperate)
                }
            }.padding(15)
        }.background(LauncherTheme.surface).clipShape(RoundedRectangle(cornerRadius: 19))
            .overlay(RoundedRectangle(cornerRadius: 19).strokeBorder(model.selectedPath == build.path ? LauncherTheme.mint.opacity(0.4) : .clear))
    }
}

struct SettingsPage: View {
    @EnvironmentObject private var model: LauncherModel
    var body: some View {
        LauncherPageShell(title: "Make it yours", subtitle: "Settings for " + (model.selectedProfile?.name ?? "Default")) {
            Text("NEXT LAUNCH").font(.system(size: 8, weight: .heavy)).tracking(1.3)
                .foregroundStyle(.black).padding(.horizontal, 15).padding(.vertical, 10).background(LauncherTheme.mint, in: Capsule())
        } content: {
            LauncherColumns {
                VStack(spacing: 22) {
                    LauncherPanel(title: "RUNTIME") {
                        VStack(spacing: 8) {
                            engineRow("gamehub-x64", title: "McSoda Wine", subtitle: "11.0-4 · macOS · Rosetta", symbol: "cpu")
                        }.disabled(!model.canOperate)
                        if !model.supportedRuntime {
                            LauncherNote("Your saved runtime is no longer supported. Select McSoda Wine to use its separate data folder. Existing runtime files and saves are retained.")
                        }
                        Rectangle().fill(.white.opacity(0.08)).frame(height: 1).padding(.vertical, 4)
                        Text("GRAPHICS BACKEND").font(.system(size: 8, weight: .heavy)).tracking(1).foregroundStyle(LauncherTheme.muted)
                        VStack(spacing: 8) {
                            backendRow("d3dmetal", title: "D3DMetal", subtitle: "GPTK 4 beta 3 · D3D11/12")
                        }
                        LauncherNote("McSoda Wine and D3DMetal are included with the launcher. Existing profiles and saves keep their current locations.")
                        Rectangle().fill(.white.opacity(0.08)).frame(height: 1).padding(.vertical, 4)
                        Toggle("Gaming Services compatibility retry", isOn: Binding(get: { model.runtimeCompatibilityRetry }, set: model.setRuntimeCompatibility))
                            .toggleStyle(.switch).controlSize(.mini).disabled(!model.canOperate)
                        LauncherNote("Applies to Release and Preview in all profiles. Retry once when a build requests a newer Gaming Services revision. Experimental; an unsupported GDK interface still requires a runtime update.")
                    }
                    LauncherPanel(title: "APP & CONTENT") {
                        LauncherMetric(title: "Version", value: LauncherRelease.label, symbol: "app.badge")
                        Button("Set up sign-in & Rosetta") { model.onboardingPresented = true }
                            .disabled(!model.canOperate || model.directLaunch)
                        Button("Open content") { if let path = model.contentPath { model.reveal(path) } }.disabled(model.contentPath == nil)
                        if LauncherRelease.isPackaged {
                            LauncherNote("Wine and the launcher backend are included in the app. Downloads, profiles, worlds and backups are saved in Application Support.")
                        } else {
                            Button("Choose source folder", action: model.chooseWorkspace).disabled(!model.canOperate)
                            LauncherNote(model.workspace).textSelection(.enabled)
                        }
                    }
                }
            } aside: {
                VStack(spacing: 22) {
                    VideoSettingsView().id(model.selectedProfileID + model.engine)
                    DiscordSettingsView(presence: model.discordPresence)
                    LauncherPanel(title: "LAUNCH SHORTCUT") {
                        LauncherMetric(title: "Profile", value: model.selectedProfile?.name ?? "Default", symbol: "square.stack.3d.up")
                        Button("CREATE SHORTCUT", action: model.createShortcut).buttonStyle(MintButtonStyle())
                            .disabled(!model.canOperate || model.selectedBuild == nil)
                        LauncherNote("Open your selected build from Finder, or add the shortcut to Steam.")
                        Button("Prepare runtime", action: model.prepareProfile).disabled(!model.canOperate || model.selectedBuild == nil)
                    }
                }
            }
        }
    }
    private func engineRow(_ id: String, title: String, subtitle: String, symbol: String) -> some View {
        Button { model.switchRuntime(id) } label: {
            HStack(spacing: 13) {
                Image(systemName: symbol).font(.system(size: 20)).foregroundStyle(model.engine == id ? LauncherTheme.mint : LauncherTheme.muted)
                    .frame(width: 38, height: 38).background(.white.opacity(0.035), in: RoundedRectangle(cornerRadius: 12))
                VStack(alignment: .leading, spacing: 4) {
                    Text(title).font(.system(size: 13, weight: .bold)).foregroundStyle(.white)
                    Text(subtitle).font(.system(size: 9)).foregroundStyle(LauncherTheme.muted)
                }
                Spacer()
                Image(systemName: model.engine == id ? "checkmark.circle.fill" : "circle").foregroundStyle(model.engine == id ? LauncherTheme.mint : LauncherTheme.muted.opacity(0.4))
            }.padding(12).background(.black.opacity(0.35), in: RoundedRectangle(cornerRadius: 15))
                .overlay(RoundedRectangle(cornerRadius: 15).strokeBorder(model.engine == id ? LauncherTheme.mint.opacity(0.3) : .clear))
        }.buttonStyle(.plain).accessibilityAddTraits(model.engine == id ? .isSelected : [])
    }
    private func backendRow(_ id: String, title: String, subtitle: String) -> some View {
        let selected = model.graphicsBackend == id
        let available = model.graphicsBackends.first(where: { $0.id == id })?.available == true
        let detail = available ? subtitle : "Runtime components not installed"
        return Button { model.selectGraphicsBackend(id) } label: {
            HStack(spacing: 13) {
                Image(systemName: "display").font(.system(size: 18)).foregroundStyle(selected ? LauncherTheme.mint : LauncherTheme.muted)
                    .frame(width: 38, height: 38).background(.white.opacity(0.035), in: RoundedRectangle(cornerRadius: 12))
                VStack(alignment: .leading, spacing: 4) {
                    Text(title).font(.system(size: 13, weight: .bold)).foregroundStyle(.white)
                    Text(detail).font(.system(size: 9)).foregroundStyle(LauncherTheme.muted)
                }
                Spacer()
                Image(systemName: selected ? "checkmark.circle.fill" : available ? "circle" : "lock.circle")
                    .foregroundStyle(selected ? LauncherTheme.mint : LauncherTheme.muted.opacity(0.6))
            }.padding(12).background(.black.opacity(0.35), in: RoundedRectangle(cornerRadius: 15))
                .overlay(RoundedRectangle(cornerRadius: 15).strokeBorder(selected ? LauncherTheme.mint.opacity(0.3) : .clear))
        }.buttonStyle(LauncherCapabilityButtonStyle()).disabled(!available || !model.canOperate || !model.supportedRuntime)
            .accessibilityLabel(title + ". " + detail).accessibilityAddTraits(selected ? .isSelected : [])
    }
}

private struct VideoSettingsView: View {
    @EnvironmentObject var model: LauncherModel
    @State private var proposedVSync = true
    @State private var proposedFPS = 0
    private let limits = [0, 30, 60, 90, 120, 144, 165, 240]
    var body: some View {
        LauncherPanel(title: "PERFORMANCE") {
            Toggle("HiDPI (Retina resolution)", isOn: Binding(get: { model.highDPI }, set: model.setHighDPI))
                .toggleStyle(.switch).controlSize(.mini).disabled(!model.supportedRuntime)
            LauncherNote("Applies to this profile on the next launch. Uses higher display resolution on Retina screens and may reduce performance.")
            Toggle("Metal performance HUD", isOn: $model.metalHUD).toggleStyle(.switch).controlSize(.mini)
            Toggle("Minecraft VSync", isOn: $proposedVSync).toggleStyle(.switch).controlSize(.mini)
            LauncherMenu(title: "Frame limit", value: proposedFPS == 0 ? "Unlimited" : "\(proposedFPS) FPS") {
                ForEach(limits, id: \.self) { value in LauncherMenuOption(value == 0 ? "Unlimited" : "\(value) FPS", selected: proposedFPS == value) { proposedFPS = value } }
                if !limits.contains(proposedFPS) { Text("\(proposedFPS) FPS") }
            }.disabled(!model.videoAvailable)
            Button("APPLY FRAME PACING") { model.applyVideo(vsync: proposedVSync, fps: proposedFPS) }
                .buttonStyle(MintButtonStyle()).disabled(!model.canOperate || !model.videoAvailable)
            LauncherNote(model.videoAvailable ? "Applies to the selected \(model.selectedBuild?.edition == "preview" ? "Preview" : "Release") build. Changes back up the game's saved options." : "Launch the selected Minecraft edition once to create its video settings.")
            DisclosureGroup("About frame pacing") {
                LauncherNote("Close Minecraft before applying. Wine or macOS may still cap presentation; check the HUD after launching.").padding(.top, 8)
            }.foregroundStyle(LauncherTheme.muted).font(.system(size: 10))
        }.disabled(!model.canOperate)
            .onAppear { proposedVSync = model.vsync; proposedFPS = model.fps }
            .onChange(of: model.videoAvailable) {
                if model.videoAvailable { proposedVSync = model.vsync; proposedFPS = model.fps }
            }
            .onChange(of: model.vsync) { proposedVSync = model.vsync }
            .onChange(of: model.fps) { proposedFPS = model.fps }
    }
}

struct ActivityPage: View {
    @EnvironmentObject private var model: LauncherModel
    var body: some View {
        LauncherPageShell(title: "Launcher activity", subtitle: "Output from sign-in, installation, and play") {
            Button { model.copyLog() } label: { Label("COPY LOG", systemImage: "doc.on.doc") }.buttonStyle(MintButtonStyle())
            Button("Clear") { model.log = "" }
        } content: {
            LauncherColumns {
                DashboardSection(title: "LIVE OUTPUT") {
                    DashboardFrame {
                        ScrollView {
                            Text(model.log.isEmpty ? "Ready when you are.\nLauncher output will appear here." : model.log)
                                .font(.system(size: 11, design: .monospaced)).foregroundStyle(.white.opacity(0.75)).lineSpacing(5)
                                .textSelection(.enabled).frame(maxWidth: .infinity, alignment: .leading).padding(18)
                        }.frame(height: 360).background(LauncherTheme.surface, in: RoundedRectangle(cornerRadius: 19))
                    }.fixedSize(horizontal: false, vertical: true)
                }
            } aside: {
                VStack(spacing: 22) {
                    LauncherPanel(title: "CURRENT SESSION") {
                        LauncherMetric(title: "Status", value: model.status, symbol: model.running ? "play.fill" : "checkmark.circle")
                        LauncherMetric(title: "Profile", value: model.selectedProfile?.name ?? "Default", symbol: "square.stack.3d.up")
                        LauncherMetric(title: "Build", value: model.selectedBuild?.version ?? "Not installed")
                        LauncherMetric(title: "Account", value: model.effectiveAccountName, symbol: "person.crop.circle")
                    }
                    LauncherPanel(title: "SESSION DETAILS") {
                        LauncherNote("Close Minecraft from its game window. Keep the launcher open until it finishes releasing the RAM disk.")
                        Text(model.engine).font(.system(size: 9, design: .monospaced)).foregroundStyle(LauncherTheme.muted)
                    }
                }
            }
        }
    }
}
