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
                VStack(spacing: 20) {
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
                        LauncherDetails(title: "About installation") {
                            LauncherNote("Downloads require your Microsoft Store account and Minecraft license. The selected profile’s runtime is prepared automatically.")
                        }
                    }
                    LauncherPanel(title: "READY TO LAUNCH") {
                        Text(model.selectedBuild?.version ?? "No build selected").font(.system(size: 17, weight: .semibold))
                        LauncherNote(model.selectedProfileName)
                        LauncherAction(title: "Go to Play", symbol: "play") { navigate(.play) }.disabled(model.selectedBuild == nil)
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
        LauncherPageShell(title: "Settings", subtitle: "Preferences for " + (model.selectedProfileName)) {
            EmptyView()
        } content: {
            LauncherColumns {
                VStack(spacing: 20) {
                    VideoSettingsView().id(model.selectedProfileID + model.engine)
                        .disabled(model.engine == LauncherModel.fexEngineID)
                    LauncherPanel(title: "RUNTIME") {
                        LauncherDetail(title: "Wine", value: model.engine == LauncherModel.fexEngineID ? "MetalSharp 3.0 · FEX · Experimental" : "mcSoda · Rosetta")
                        if !model.graphicsBackends.contains(where: { $0.id == "fex-vkd3d" && $0.available }) {
                            LauncherAction(title: "Install MetalSharp 3.0 (937 MiB)", symbol: "arrow.down.circle") { model.installMetalSharp() }
                                .disabled(!model.canOperate)
                        }
                        LauncherToggle(title: "Use FEX (Experimental)", detail: "Experimental CPU translation with VKD3D-Proton/MoltenVK for DirectX 12. Turn off to use mcSoda through Rosetta, with D3DMetal or its DXMT fallback. Each runtime retains its own prefix.",
                            isOn: Binding(get: { model.engine == LauncherModel.fexEngineID },
                                          set: { model.switchRuntime($0 ? LauncherModel.fexEngineID : LauncherModel.engineID) }))
                            .disabled(!model.canOperate)
                        LauncherDetail(title: "Graphics", value: model.engine == LauncherModel.fexEngineID ? "VKD3D-Proton · MoltenVK · Experimental" : (model.graphicsBackend == "dxmt" ? "DXMT · Rosetta · DirectX 11" : (model.graphicsBackend == "d3dmetal-gptk3" ? "D3DMetal · GPTK 3 · D3D12 enabled" : "D3DMetal · GPTK 4 · D3D12 enabled")))
                        if !model.supportedRuntime {
                            LauncherAction(title: "Use community mcSoda", symbol: "cpu") { model.switchRuntime(LauncherModel.engineID) }
                                .disabled(!model.canOperate)
                            LauncherNote("Existing runtime files and saves are retained.")
                        }
                        LauncherDivider()
                        LauncherDetails(title: "Advanced compatibility") {
                            LauncherToggle(title: "Use DXMT fallback (Rosetta only)", detail: "Use mcSoda’s DirectX 11 renderer through Rosetta. Disables D3D12 and AMD AGS. Turn off to return to D3DMetal with DirectX 12. DXMT is unavailable with FEX.",
                                isOn: Binding(get: { model.graphicsBackend == "dxmt" },
                                              set: { model.selectGraphicsBackend($0 ? "dxmt" : "d3dmetal") }))
                                .disabled(!model.canOperate || model.engine != LauncherModel.engineID || !model.graphicsBackends.contains { $0.id == "dxmt" && $0.available })
                            LauncherDivider()
                            GPTKCompatibilityView().disabled(model.engine != LauncherModel.engineID)
                            LauncherNote("FEX is experimental and uses VKD3D/MoltenVK. Game Mode and launcher frame pacing are unavailable on that path.")
                            LauncherDivider()
                            LauncherToggle(title: "Gaming Services retry", detail: "Retries once if a build requests newer Gaming Services. Applies to all profiles; unsupported GDK interfaces still need a runtime update.",
                                           isOn: Binding(get: { model.runtimeCompatibilityRetry }, set: model.setRuntimeCompatibility))
                                .disabled(!model.canOperate || !model.supportedRuntime)
                            LauncherToggle(title: "Metal performance HUD", detail: "Show Apple’s performance overlay while playing.", isOn: $model.metalHUD)
                            LauncherDivider()
                            LauncherToggle(title: "Detailed launch logging", detail: "Record module loading and exception traces in the launch log, which helps identify a missing or rejected component. Applies to all profiles, from the next launch. Leave off for normal play; detailed logs are larger.",
                                           isOn: $model.verboseLogging)
                                .disabled(model.engine == LauncherModel.fexEngineID)
                            LauncherToggle(title: "Advanced Freeze Diagnostics", detail: "Captures detailed information about rendering stalls, Wine synchronization waits, and GPU activity. Intended for beta troubleshooting.", isOn: $model.advancedFreezeDiagnostics)
                                .disabled(!LauncherRelease.isDiagnostic || model.engine == LauncherModel.fexEngineID)
                            LauncherNote("Applies on the next launch. While loading a world, arm an observation from Launcher activity. No graphics or compatibility settings are changed.")
                            LauncherNote("Every launch already writes a log. Open them from Launcher activity → OPEN LAUNCH LOGS.")
                        }
                    }
                    LauncherPanel(title: "MINECRAFT STARTUP") {
                        LauncherDetail(title: "Applies to", value: model.selectedProfileName + " · " + model.treatmentCacheEditionName)
                        LauncherToggle(title: "Treatment cache workaround", detail: "For a menu freeze after the first successful launch. Backs up and clears Minecraft’s Flighting and treatments folders before every launch of this profile and edition. Minecraft downloads these caches again.",
                                       isOn: Binding(get: { model.treatmentCacheWorkaroundEnabled }, set: model.setTreatmentCacheWorkaround))
                            .disabled(!model.canOperate || !model.supportedRuntime || model.selectedProfile == nil)
                        LauncherAction(title: "Back up & clear caches now", symbol: "arrow.clockwise") { model.clearTreatmentCache() }
                            .disabled(!model.canOperate || !model.supportedRuntime || model.selectedProfile == nil)
                        if let path = model.treatmentCacheBackupsPath {
                            LauncherAction(title: "Open cache backups", symbol: "folder") { model.reveal(path) }
                        }
                        LauncherNote("Close Minecraft first. Worlds, game options and sign-ins are kept. Switch the selected build to configure its Release or Preview edition.")
                    }
                    LauncherPanel(title: "APP & STORAGE") {
                        LauncherDetail(title: "Version", value: LauncherRelease.label)
                        LauncherAction(title: "Sign-in & Rosetta setup", symbol: "person.badge.key") { model.onboardingPresented = true }
                            .disabled(!model.canOperate || model.directLaunch)
                        LauncherAction(title: "Open content folder", symbol: "folder") { if let path = model.contentPath { model.reveal(path) } }
                            .disabled(model.contentPath == nil)
                        LauncherDivider()
                        LauncherDetails(title: "Reset launcher") {
                            LauncherAction(title: "Reset settings & sign-out", symbol: "arrow.counterclockwise", role: .destructive) { model.resetLauncher() }
                                .disabled(!model.canOperate)
                            LauncherNote("Restores every launcher preference to its default, erases saved Xbox accounts and Microsoft Store sign-in, and clears the prepared Wine runtime so first-run setup starts again. Your worlds, add-ons and world backups are kept. Close Minecraft first.")
                        }
                        if LauncherRelease.isPackaged {
                            LauncherNote("Your profiles, worlds and backups are stored in Application Support.")
                        } else {
                            LauncherDetails(title: "Development workspace") {
                                LauncherAction(title: "Choose source folder", symbol: "folder.badge.gearshape", action: model.chooseWorkspace)
                                    .disabled(!model.canOperate)
                                LauncherNote(model.workspace).textSelection(.enabled)
                            }
                        }
                    }
                }
            } aside: {
                VStack(spacing: 20) {
                    DiscordSettingsView(presence: model.discordPresence)
                    LauncherPanel(title: "QUICK LAUNCH") {
                        Text(model.selectedBuild?.version ?? "Choose a Minecraft build")
                            .font(.system(size: 17, weight: .semibold))
                        LauncherNote(model.selectedProfileName)
                        Button(action: model.createShortcut) {
                            Label("Create shortcut", systemImage: "arrow.up.forward.app").frame(maxWidth: .infinity)
                        }.buttonStyle(MintButtonStyle()).disabled(!model.canOperate || model.selectedBuild == nil)
                        LauncherNote("Launch from Finder or add the shortcut to Steam.")
                    }
                }
            }
        }
    }
}

private struct VideoSettingsView: View {
    @EnvironmentObject var model: LauncherModel
    @State private var proposedVSync = true
    @State private var proposedFPS = 0
    private let limits = [0, 30, 60, 90, 120, 144, 165, 240]
    var body: some View {
        LauncherPanel(title: "DISPLAY & PERFORMANCE") {
            LauncherToggle(title: "HiDPI resolution", detail: "Render at Retina resolution. Higher resolution may reduce performance.",
                           isOn: Binding(get: { model.highDPI }, set: model.setHighDPI))
                .disabled(!model.supportedRuntime)
            LauncherDivider()
            LauncherToggle(title: "Use Metal 3 fallback", detail: "Recommended on macOS Golden Gate: Metal 4 can cause a purple or transparent Minecraft UI in Simple and Fancy graphics. Applies on the next launch.",
                           isOn: Binding(get: { model.metal3Fallback }, set: model.setMetal3Fallback))
                .disabled(!model.supportedRuntime || model.graphicsBackend != "d3dmetal")
            LauncherDivider()
            LauncherToggle(title: "VSync", detail: "Match presentation to your display’s refresh rate.", isOn: $proposedVSync).disabled(!model.videoAvailable)
            HStack(alignment: .center, spacing: 20) {
                Text("Frame limit").font(.system(size: 12, weight: .semibold))
                Spacer(minLength: 0)
                LauncherMenu(title: "", value: proposedFPS == 0 ? "Unlimited" : "\(proposedFPS) FPS") {
                    ForEach(limits, id: \.self) { value in LauncherMenuOption(value == 0 ? "Unlimited" : "\(value) FPS", selected: proposedFPS == value) { proposedFPS = value } }
                    if !limits.contains(proposedFPS) { Text("\(proposedFPS) FPS") }
                }.fixedSize().frame(width: 150, alignment: .trailing)
                    .accessibilityLabel("Frame limit")
            }.disabled(!model.videoAvailable)
            HStack(spacing: 12) {
                Button("Apply frame pacing") { model.applyVideo(vsync: proposedVSync, fps: proposedFPS) }
                    .buttonStyle(MintButtonStyle()).disabled(!model.videoAvailable)
                Text(model.selectedBuild?.edition == "preview" ? "Preview" : "Release")
                    .font(.system(size: 10)).foregroundStyle(LauncherTheme.muted)
            }
            if !model.videoAvailable {
                LauncherNote("Launch this Minecraft edition once to create its video settings.")
            }
            LauncherDetails(title: "About these settings") {
                LauncherNote("Settings stay with this profile. HiDPI and Metal 3 apply on the next launch; frame pacing is saved separately for Release and Preview.")
                LauncherNote("Close Minecraft before applying. Original options are backed up. A frame limit is a ceiling; performance depends on the scene and graphics settings.")
            }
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
            Button { if let path = model.launchLogsPath { model.reveal(path) } } label: {
                Label("OPEN LAUNCH LOGS", systemImage: "folder")
            }.buttonStyle(MintButtonStyle()).disabled(model.launchLogsPath == nil)
            Button { model.exportDiagnostics() } label: { Label("EXPORT DIAGNOSTICS", systemImage: "square.and.arrow.up") }.buttonStyle(MintButtonStyle())
            Button("Clear") { model.log = "" }
        } content: {
            LauncherColumns {
                DashboardSection(title: "LIVE OUTPUT") {
                    DashboardFrame {
                        ScrollView {
                            Text(model.log.isEmpty ? "Ready when you are.\nLauncher output will appear here." : model.log)
                                .font(.system(size: 11, design: .monospaced)).foregroundStyle(LauncherTheme.text.opacity(0.75)).lineSpacing(5)
                                .textSelection(.enabled).frame(maxWidth: .infinity, alignment: .leading).padding(18)
                        }.frame(height: 360).background(LauncherTheme.surface, in: RoundedRectangle(cornerRadius: 19))
                    }.fixedSize(horizontal: false, vertical: true)
                }
            } aside: {
                VStack(spacing: 20) {
                    if model.advancedFreezeDiagnostics {
                        LauncherPanel(title: "WORLD-LOADING DIAGNOSTICS") {
                            TextField("Nonpersonal test ID", text: $model.diagnosticTestID)
                            TextField("Render distance (chunks, recorded only)", text: $model.diagnosticRenderDistance)
                            LauncherAction(title: "Begin world-loading test", symbol: "record.circle") { model.diagnosticControl("observe") }
                            LauncherAction(title: "Confirm game is frozen", symbol: "pause.circle") { model.diagnosticControl("frozen") }
                            LauncherAction(title: "World loaded / recovered", symbol: "checkmark.circle") { model.diagnosticControl("recovered") }
                            LauncherAction(title: "Capture now (10 seconds)", symbol: "waveform.path") { model.diagnosticControl("capture") }
                            LauncherNote("Enable Advanced Freeze Diagnostics before launch. Begin immediately before loading the test world; observation lasts five minutes. Record the distance selected in Minecraft. This does not edit the world or video settings.")
                        }
                    }
                    LauncherPanel(title: "CURRENT SESSION") {
                        Text(model.status).font(.system(size: 16, weight: .semibold))
                        LauncherDivider()
                        LauncherDetail(title: "Profile", value: model.selectedProfileName)
                        LauncherDetail(title: "Build", value: model.selectedBuild?.version ?? "Not installed")
                        LauncherDetail(title: "Account", value: model.effectiveAccountName)
                        LauncherDetails(title: "Session details") {
                            LauncherNote("Complete launch output is saved to disk. Open launch logs to share the .log and matching .events.jsonl files when reporting a crash. Clear only clears this view.")
                            LauncherNote("mcSoda · Rosetta")
                            LauncherNote("Close Minecraft from its game window. Keep Blockintosh open until the RAM disk is released.")
                        }
                    }
                }
            }
        }
    }
}
