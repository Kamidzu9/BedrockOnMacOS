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
                            Button("Latest from Microsoft Store") { model.downloadVersion = "latest" }
                            ForEach(model.catalogue) { build in Button(build.version) { model.downloadVersion = build.version } }
                        }.disabled(!model.canOperate)
                        Button(action: model.install) { Label("INSTALL BUILD", systemImage: "arrow.down.circle.fill") }
                            .buttonStyle(MintButtonStyle()).disabled(!model.canOperate)
                        LauncherNote("Downloads use your Microsoft Store account and Minecraft license.")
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
                VStack(alignment: .leading, spacing: 5) {
                    Image(systemName: "cube.fill").font(.system(size: 27, weight: .bold))
                    Text(build.edition == "preview" ? "Minecraft Preview" : "Minecraft").font(.system(size: 18, weight: .heavy))
                }.padding(16)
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
                            engineRow("gamehub-x64", title: "GameHub x64", subtitle: "Verified · Rosetta", symbol: "cpu")
                            engineRow("gamehub-fex", title: "GameHub FEX", subtitle: "Experimental · ARM64EC", symbol: "bolt")
                            engineRow("gamehub-10", title: "GameHub Wine 10", subtitle: "Unverified", symbol: "flask")
                        }.disabled(!model.canOperate)
                        LauncherNote("Each runtime keeps its own game data. Prepare a runtime before its first launch.")
                    }
                    LauncherPanel(title: "WORKSPACE & CONTENT") {
                        LauncherMetric(title: "Source folder", value: URL(fileURLWithPath: model.workspace).lastPathComponent, symbol: "folder")
                            .help(model.workspace)
                        HStack {
                            Button("Choose folder", action: model.chooseWorkspace).disabled(!model.canOperate)
                            Button("Open content") { if let path = model.contentPath { model.reveal(path) } }.disabled(model.contentPath == nil)
                        }
                        DisclosureGroup("Development details") {
                            LauncherNote(model.workspace).textSelection(.enabled).padding(.top, 8)
                            LauncherNote("This preview uses the source checkout and installed runtimes. Standalone backend packaging is in progress.").padding(.top, 8)
                        }.font(.system(size: 10)).foregroundStyle(LauncherTheme.muted)
                    }
                }
            } aside: {
                VStack(spacing: 22) {
                    VideoSettingsView().id(model.selectedProfileID + model.engine)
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
}

private struct VideoSettingsView: View {
    @EnvironmentObject var model: LauncherModel
    @State private var proposedVSync = true
    @State private var proposedFPS = 0
    private let limits = [0, 30, 60, 90, 120, 144, 165, 240]
    var body: some View {
        LauncherPanel(title: "PERFORMANCE") {
            Toggle("Metal performance HUD", isOn: $model.metalHUD).toggleStyle(.switch).controlSize(.mini)
            Toggle("Minecraft VSync", isOn: $proposedVSync).toggleStyle(.switch).controlSize(.mini)
            LauncherMenu(title: "Frame limit", value: proposedFPS == 0 ? "Unlimited" : "\(proposedFPS) FPS") {
                ForEach(limits, id: \.self) { value in Button(value == 0 ? "Unlimited" : "\(value) FPS") { proposedFPS = value } }
                if !limits.contains(proposedFPS) { Text("\(proposedFPS) FPS") }
            }.disabled(!model.videoAvailable)
            Button("APPLY FRAME PACING") { model.applyVideo(vsync: proposedVSync, fps: proposedFPS) }
                .buttonStyle(MintButtonStyle()).disabled(!model.canOperate || !model.videoAvailable)
            LauncherNote(model.videoAvailable ? "Frame pacing is experimental. Changes back up the game's saved options." : "Launch Minecraft once to create its video settings.")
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
