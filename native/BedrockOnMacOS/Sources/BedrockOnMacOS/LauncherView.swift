import SwiftUI

private enum Page: String, CaseIterable, Identifiable {
    case play = "Play", builds = "Builds", profiles = "Profiles", accounts = "Accounts", worlds = "Worlds", settings = "Settings", activity = "Activity"
    var id: String { rawValue }
    var symbol: String { switch self { case .play: "play.square.fill"; case .builds: "square.stack.3d.up"; case .profiles: "person.crop.rectangle.stack"; case .accounts: "person.crop.circle"; case .worlds: "globe.americas.fill"; case .settings: "slider.horizontal.3"; case .activity: "terminal" } }
}

struct LauncherView: View {
    @EnvironmentObject private var model: LauncherModel
    @State private var page: Page = .play
    private let accent = Color(red: 0.40, green: 0.89, blue: 0.65)
    var body: some View {
        NavigationSplitView {
            VStack(alignment: .leading, spacing: 26) {
                HStack(spacing: 12) {
                    Image(systemName: "cube.fill").font(.system(size: 28)).foregroundStyle(accent)
                    VStack(alignment: .leading, spacing: 3) {
                        Text("Bedrock").font(.title3.bold())
                        Text("ON MACOS").font(.system(size: 9, weight: .semibold, design: .rounded)).tracking(2).foregroundStyle(.secondary)
                    }
                }.padding(.top, 30)
                VStack(spacing: 5) {
                    ForEach(Page.allCases) { item in
                        Button { page = item } label: {
                            Label(item.rawValue, systemImage: item.symbol)
                                .font(.system(size: 14, weight: .medium))
                                .frame(maxWidth: .infinity, alignment: .leading).padding(12)
                                .background(page == item ? accent.opacity(0.13) : .clear, in: RoundedRectangle(cornerRadius: 12))
                                .foregroundStyle(page == item ? accent : .secondary)
                        }.buttonStyle(.plain)
                    }
                }
                Spacer()
                VStack(alignment: .leading, spacing: 10) {
                    Label("Development preview", systemImage: "hammer").font(.caption)
                    Text("Native launcher.\nWindows Bedrock via Wine.").font(.caption).foregroundStyle(.secondary)
                    Picker("Xbox account", selection: Binding(get: { model.globalAccountID }, set: { model.selectAccount($0) })) {
                        Text("Offline").tag("offline")
                        ForEach(model.accounts) { Text($0.name).tag($0.id) }
                    }.disabled(!model.canOperate)
                    Button("Manage accounts") { page = .accounts }.buttonStyle(.bordered)
                }.padding(.bottom, 24)
            }.padding(.horizontal, 18)
                .navigationSplitViewColumnWidth(220)
        } detail: {
            VStack(spacing: 0) {
                HStack {
                    Text(page.rawValue).font(.system(size: 16, weight: .semibold))
                    Spacer()
                    Picker("Profile", selection: Binding(get: { model.selectedProfileID }, set: { model.switchProfile($0) })) {
                        ForEach(model.profiles) { Text($0.name).tag($0.id) }
                    }.labelsHidden().frame(width: 170).disabled(!model.canOperate)
                    if model.busy { ProgressView().controlSize(.small) }
                    Circle().fill(model.running || model.busy ? Color.orange : accent).frame(width: 6, height: 6)
                    Text(model.status).font(.caption).foregroundStyle(.secondary)
                }.padding(.horizontal, 30).padding(.top, 28).padding(.bottom, 22)
                switch page {
                case .play: playPage
                case .builds: buildsPage
                case .profiles: ProfilesPage().environmentObject(model)
                case .accounts: AccountsPage().environmentObject(model)
                case .worlds: WorldsPage().environmentObject(model)
                case .settings: settingsPage
                case .activity: activityPage
                }
            }
            .background(Color(red: 0.035, green: 0.065, blue: 0.075))
        }
        .onAppear { if model.directLaunch { page = .activity } }
        .tint(accent)
        .preferredColorScheme(.dark)
        .alert("Launcher", isPresented: Binding(get: { model.error != nil }, set: { if !$0 { model.error = nil } })) {
            Button("OK") { model.error = nil }
        } message: { Text(model.error ?? "") }
    }

    private var playPage: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 24) {
                ZStack(alignment: .bottomLeading) {
                    TerrainArt().frame(height: 310)
                    LinearGradient(colors: [.clear, Color.black.opacity(0.75)], startPoint: .top, endPoint: .bottom)
                    VStack(alignment: .leading, spacing: 10) {
                        Text("YOUR NEXT WORLD").font(.system(size: 10, weight: .bold)).tracking(3).foregroundStyle(accent)
                        Text("Minecraft\nBedrock Edition").font(.system(size: 42, weight: .bold, design: .rounded)).tracking(-1)
                        Text("The worlds you love. Now on your Mac.").font(.subheadline).foregroundStyle(.white.opacity(0.75))
                    }.padding(28)
                }.clipShape(RoundedRectangle(cornerRadius: 22))
                HStack(spacing: 14) {
                    infoCard("RUNTIME", value: model.engine == "gamehub-x64" ? "Wine 11 · Rosetta" : model.engine == "gamehub-fex" ? "ARM64EC · FEX" : "Wine 10", icon: "cpu")
                    infoCard("GRAPHICS", value: model.engine == "gamehub-fex" ? "Built-in renderer" : "D3DMetal", icon: "sparkles")
                    infoCard("METAL HUD", value: model.metalHUD ? "Enabled" : "Disabled", icon: "chart.xyaxis.line")
                }
                VStack(alignment: .leading, spacing: 14) {
                    HStack {
                        Text("Installed build").font(.headline)
                        Spacer()
                        Label(model.effectiveAccountName, systemImage: "person.crop.circle")
                            .font(.caption).foregroundStyle(.secondary)
                    }
                    HStack(spacing: 20) {
                        Picker("Version", selection: $model.selectedPath) {
                            if model.installed.isEmpty { Text("No installed build").tag("") }
                            ForEach(model.installed) { build in Text("\(build.edition == "preview" ? "Preview" : "Minecraft") · \(build.version)").tag(build.path) }
                        }.labelsHidden().frame(maxWidth: .infinity)
                        playButton
                    }
                    Text("Your Microsoft license and existing worlds stay with the backend. Close Minecraft normally to release its RAM disk.")
                        .font(.caption).foregroundStyle(.secondary)
                }.padding(22).background(.white.opacity(0.045), in: RoundedRectangle(cornerRadius: 18))
                if model.installed.isEmpty {
                    Button("Browse Minecraft builds") { page = .builds }.buttonStyle(.bordered)
                }
                Text("FEX remains experimental. The verified singleplayer route uses x64 Wine, D3DMetal, WinRT and Microsoft GameInput.")
                    .font(.caption).foregroundStyle(.secondary)
            }.padding(.horizontal, 30).padding(.bottom, 30)
        }
    }

    @ViewBuilder private var playButton: some View {
        if #available(macOS 26.0, *) {
            Button(action: model.play) { Label(model.running ? "Running" : "Play", systemImage: "play.fill").font(.headline).padding(.horizontal, 25).padding(.vertical, 7) }
                .buttonStyle(.glassProminent).tint(accent).disabled(!model.canOperate || model.selectedBuild == nil)
        } else {
            Button(action: model.play) { Label("Play", systemImage: "play.fill").font(.headline).padding(7) }
                .buttonStyle(.borderedProminent).disabled(!model.canOperate || model.selectedBuild == nil)
        }
    }

    private func infoCard(_ title: String, value: String, icon: String) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack { Text(title).font(.system(size: 9, weight: .semibold)).tracking(1.5); Spacer(); Image(systemName: icon) }.foregroundStyle(.secondary)
            Text(value).font(.system(size: 13, weight: .semibold))
        }.padding(18).frame(maxWidth: .infinity, alignment: .leading)
            .background(.white.opacity(0.045), in: RoundedRectangle(cornerRadius: 16))
    }

    private var buildsPage: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 25) {
                Text("Choose your adventure.").font(.system(size: 30, weight: .bold, design: .rounded))
                Text("Minecraft is acquired through Xodus using your own Microsoft account and license.").foregroundStyle(.secondary)
                GroupBox("Install a build") {
                    VStack(alignment: .leading, spacing: 18) {
                        Picker("Edition", selection: $model.edition) {
                            Text("Minecraft").tag("release"); Text("Minecraft Preview").tag("preview")
                        }.pickerStyle(.segmented).onChange(of: model.edition) {
                            model.catalogue = []; model.downloadVersion = "latest"
                        }
                        HStack {
                            Picker("Build", selection: $model.downloadVersion) {
                                Text("Latest from Microsoft Store").tag("latest")
                                ForEach(model.catalogue) { Text($0.version).tag($0.version) }
                            }
                            Button { model.refreshCatalogue() } label: { Label("Load versions", systemImage: "arrow.clockwise") }.disabled(model.loadingCatalogue)
                        }
                        Button(action: model.install) { Label("Install selected build", systemImage: "arrow.down.circle") }
                            .buttonStyle(.borderedProminent).disabled(!model.canOperate)
                    }.padding(14)
                }
                Text("Installed").font(.headline)
                ForEach(model.installed) { build in
                    HStack {
                        Image(systemName: "cube.fill").foregroundStyle(.mint).font(.title2)
                        VStack(alignment: .leading, spacing: 4) {
                            Text(build.edition == "preview" ? "Minecraft Preview" : "Minecraft").font(.headline)
                            Text(build.version).font(.caption).foregroundStyle(.secondary)
                        }
                        Spacer()
                        Button("Reveal") { model.reveal(build.path) }
                        Button("Select") { model.selectedPath = build.path; page = .play }.disabled(!model.canOperate)
                    }.padding(17).background(.white.opacity(0.045), in: RoundedRectangle(cornerRadius: 14))
                }
            }.padding(30)
        }
    }

    private var settingsPage: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 25) {
                Text("Make it yours.").font(.system(size: 30, weight: .bold, design: .rounded))
                GroupBox("Runtime") {
                    VStack(alignment: .leading, spacing: 16) {
                        Picker("Wine engine", selection: $model.engine) {
                            Text("GameHub x64 · verified").tag("gamehub-x64")
                            Text("GameHub FEX · experimental").tag("gamehub-fex")
                            Text("GameHub Wine 10 · unverified").tag("gamehub-10")
                        }.disabled(!model.canOperate)
                        Toggle("Show Metal Performance HUD", isOn: $model.metalHUD).disabled(!model.canOperate)
                        Text("Settings apply to the next launch. FEX uses its own prefix and built-in graphics; install Microsoft GameInput there before testing it.").font(.caption).foregroundStyle(.secondary)
                    }.padding(14)
                }
                VideoSettingsView().environmentObject(model).id(model.selectedProfileID + model.engine)
                GroupBox("Direct launch") {
                    VStack(alignment: .leading, spacing: 12) {
                        Text("Create a small app for the selected profile, build and runtime. Open it from Finder, or add it to Steam as a non-Steam game.").font(.caption).foregroundStyle(.secondary)
                        Button("Create launch shortcut", action: model.createShortcut).disabled(!model.canOperate || model.selectedBuild == nil)
                    }.padding(14)
                }
                GroupBox("Development workspace") {
                    VStack(alignment: .leading, spacing: 12) {
                        Text(model.workspace).font(.caption).textSelection(.enabled)
                        HStack {
                            Button("Choose source folder", action: model.chooseWorkspace).disabled(!model.canOperate)
                            Button("Open content folder") { if let path = model.contentPath { model.reveal(path) } }.disabled(model.contentPath == nil)
                            Button("Prepare runtime", action: model.prepareProfile).disabled(!model.canOperate || model.selectedBuild == nil)
                        }
                        Text("This preview uses the local source checkout and installed runtimes. Profiles use Application Support; the Default profile keeps the existing setup. Standalone backend packaging is still in progress.").font(.caption).foregroundStyle(.secondary)
                    }.padding(14)
                }
            }.padding(30)
        }
    }

    private var activityPage: some View {
        VStack(alignment: .leading, spacing: 18) {
            HStack { Text("Live activity").font(.title2.bold()); Spacer(); Button("Copy", action: model.copyLog); Button("Clear") { model.log = "" } }
            ScrollView {
                Text(model.log.isEmpty ? "Launcher output appears here when you sign in, install or play." : model.log)
                    .font(.system(size: 11, design: .monospaced)).foregroundStyle(.white.opacity(0.78))
                    .textSelection(.enabled).frame(maxWidth: .infinity, alignment: .leading).padding(18)
            }.background(.black.opacity(0.3), in: RoundedRectangle(cornerRadius: 16))
            Text("Close the game from its own window. Keep this launcher open until the backend releases its RAM disk.").font(.caption).foregroundStyle(.secondary)
        }.padding(30)
    }
}

private struct VideoSettingsView: View {
    @EnvironmentObject var model: LauncherModel
    @State private var proposedVSync = true
    @State private var proposedFPS = 0
    var body: some View {
        GroupBox("Frame pacing · experimental") {
            VStack(alignment: .leading, spacing: 16) {
                Toggle("VSync in Minecraft", isOn: $proposedVSync)
                Picker("Frame limit", selection: $proposedFPS) {
                    ForEach([0, 30, 60, 90, 120, 144, 165, 240], id: \.self) { value in Text(value == 0 ? "Unlimited" : "\(value) FPS").tag(value) }
                    if ![0,30,60,90,120,144,165,240].contains(proposedFPS) { Text("\(proposedFPS) FPS").tag(proposedFPS) }
                }
                Text("Edits the game's saved options with a backup. Minecraft must be closed. Disabling its VSync may still leave a Wine or macOS presentation cap; verify the result in the HUD.").font(.caption).foregroundStyle(.secondary)
                Button("Apply for next launch") { model.applyVideo(vsync: proposedVSync, fps: proposedFPS) }
                    .disabled(!model.canOperate || !model.videoAvailable)
            }.padding(14).disabled(!model.canOperate)
        }
        .onAppear { proposedVSync = model.vsync; proposedFPS = model.fps }
    }
}

private struct TerrainArt: View {
    var body: some View {
        Canvas { context, size in drawScene(context: &context, size: size) }
            .accessibilityHidden(true)
    }
    private func polygon(_ points: [CGPoint]) -> Path {
        var path = Path()
        path.addLines(points)
        path.closeSubpath()
        return path
    }
    private func drawScene(context: inout GraphicsContext, size: CGSize) {
        let background = Path(CGRect(origin: .zero, size: size))
        let gradient = Gradient(colors: [Color(red: 0.08, green: 0.23, blue: 0.28), Color(red: 0.025, green: 0.07, blue: 0.10)])
        context.fill(background, with: .linearGradient(gradient, startPoint: .zero, endPoint: CGPoint(x: size.width, y: size.height)))
        let scale: CGFloat = size.width / 780
        let halfWidth: CGFloat = 32 * scale
        let halfDepth: CGFloat = 15 * scale
        for row in 0..<9 {
            for column in 0..<14 {
                let offset: CGFloat = CGFloat(column - row) * halfWidth
                let x: CGFloat = offset + size.width * 0.83
                let y: CGFloat = CGFloat(column + row) * halfDepth + 12
                let elevation: CGFloat = CGFloat(22 + ((column * 17 + row * 11) % 5) * 14) * scale
                let top = CGPoint(x: x, y: y - elevation)
                let east = CGPoint(x: x + halfWidth, y: top.y + halfDepth)
                let south = CGPoint(x: x, y: top.y + 2 * halfDepth)
                let west = CGPoint(x: x - halfWidth, y: top.y + halfDepth)
                let bottom = CGPoint(x: x, y: y + 2 * halfDepth)
                let roof = polygon([top, east, south, west])
                let left = polygon([west, south, bottom, CGPoint(x: x - halfWidth, y: y + halfDepth)])
                let right = polygon([east, south, bottom, CGPoint(x: x + halfWidth, y: y + halfDepth)])
                context.fill(left, with: .color(Color(red: 0.08, green: 0.21, blue: 0.18)))
                context.fill(right, with: .color(Color(red: 0.05, green: 0.14, blue: 0.14)))
                let roofRed: Double = 0.16 + Double(row % 3) * 0.025
                context.fill(roof, with: .color(Color(red: roofRed, green: 0.43, blue: 0.31)))
                context.stroke(roof, with: .color(.white.opacity(0.06)), lineWidth: 1)
            }
        }
    }
}
