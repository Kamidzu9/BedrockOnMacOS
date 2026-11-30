import SwiftUI

enum LauncherPage: String, CaseIterable, Identifiable {
    case play = "Play", builds = "Builds", mods = "Add-ons", profiles = "Profiles", accounts = "Accounts", worlds = "Worlds", settings = "Settings", activity = "Activity"
    var id: String { rawValue }
    var symbol: String { switch self { case .play: "gamecontroller"; case .builds: "doc.text"; case .mods: "shippingbox"; case .profiles: "square.stack.3d.up"; case .accounts: "person.2"; case .worlds: "globe.americas"; case .settings: "gearshape"; case .activity: "terminal" } }
}

private struct LauncherNavigationKey: FocusedValueKey {
    typealias Value = (LauncherPage) -> Void
}
extension FocusedValues {
    var launcherNavigation: ((LauncherPage) -> Void)? {
        get { self[LauncherNavigationKey.self] }
        set { self[LauncherNavigationKey.self] = newValue }
    }
}

struct LauncherView: View {
    @EnvironmentObject private var model: LauncherModel
    @State private var page: LauncherPage = .play
    // The sidebar's game: Bedrock, or the Dungeons slots (LauncherGame)
    @State private var game: LauncherGame = .bedrock
    private let wallpaperImage: NSImage?
    @StateObject private var onboarding = LauncherOnboardingModel()
    @ObservedObject private var updater = LauncherUpdater.shared
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @Namespace private var navigation
    // The theme (LauncherAccent): changing it redraws the window in the new accent, on the same page.
    @AppStorage(LauncherAccent.key) private var accentName = LauncherAccent.green.rawValue
    @AppStorage(LauncherGlass.key) private var glass = false
    // The classic Blockintosh look (Settings, App & Storage) instead of the Minecraft Launcher layout.
    @AppStorage(LauncherLook.key) private var classic = false
    private var accent: Color { classic ? LauncherTheme.mint : LauncherAccent(rawValue: accentName)?.text ?? LauncherTheme.mint }

    init(initialPage: LauncherPage = .play, wallpaperImage: NSImage? = nil) {
        _page = State(initialValue: initialPage)
        self.wallpaperImage = wallpaperImage
    }

    var body: some View {
        layout
        .ignoresSafeArea()
        // the Minecraft Launcher's look is a dark one; the classic look follows the system's appearance
        .preferredColorScheme(classic ? nil : .dark)
        .tint(accent)
        .foregroundStyle(LauncherTheme.text)
        .buttonStyle(LauncherButtonStyle())

        .focusedSceneValue(\.launcherNavigation, model.onboardingPresented ? nil : navigate)
        .onAppear { if model.directLaunch { page = .activity }; model.discordPage = page.rawValue }
        .onChange(of: page) { model.discordPage = page.rawValue }
        .onAppear { LauncherControllerNavigation.shared.start() }
        // LB / RB on a controller: the previous or next page
        .onReceive(NotificationCenter.default.publisher(for: .launcherControllerPage)) { note in
            guard !model.onboardingPresented, let delta = note.object as? Int,
                  let index = LauncherPage.allCases.firstIndex(of: page) else { return }
            let pages = LauncherPage.allCases
            navigate(pages[(index + delta + pages.count) % pages.count])
        }
        .task { await model.refresh(); await model.refreshAccountPictures() }
        .task(id: notificationContext) { await model.watchNotifications() }
        .alert("Launcher", isPresented: Binding(get: { model.error != nil }, set: { if !$0 { model.error = nil } })) {
            Button("OK") { model.error = nil }
        } message: { Text(model.error ?? "") }
        .alert("Microsoft Store sign-in required", isPresented: Binding(get: { model.storeLaunchPrompt != nil }, set: { if !$0 { model.storeLaunchPrompt = nil } }), presenting: model.storeLaunchPrompt) { prompt in
            Button("Sign in to Microsoft Store") { model.signInForLaunch(prompt) }
            Button("Cancel", role: .cancel) {}
        } message: { prompt in Text(prompt.message) }
        .sheet(isPresented: $model.arkeSettingsWarningPresented) {
            ArkeSettingsWarningSheet(profileName: model.selectedProfileName,
                                     finish: model.completeArkeSettingsChange)
        }
        .sheet(isPresented: $model.versionPickerPresented) {
            ProfileVersionSheet(edition: model.selectedBuild?.edition ?? model.edition).environmentObject(model)
        }
        .sheet(item: $model.arkeSettingsNotice) { presentation in
            ArkeSettingsSheet(presentation: presentation, saving: model.busy,
                              message: model.arkeSettingsMessage, finish: model.completeArkeSetup)
        }
        .sheet(isPresented: Binding(get: { updater.isPresented }, set: { _ in }),
               onDismiss: { updater.updateSheetDidDismiss() }) {
            UpdateSheet(updater: updater)
                .interactiveDismissDisabled()
        }
    }

    private var notificationContext: String {
        [model.workspace, model.selectedProfileID, model.effectiveAccountID ?? "offline",
         model.selectedBuild?.edition ?? "release", model.engine].joined(separator: ":")
    }

    private var layout: some View {
        GeometryReader { geometry in
            ZStack {
                if model.onboardingPresented && !model.directLaunch {
                    if let wallpaperImage { LauncherWallpaperSurface(image: wallpaperImage) }
                    else { LauncherWallpaperBackdrop() }
                    LauncherOnboardingView(setup: onboarding) {
                        navigate(model.installed.isEmpty ? .builds : .play)
                    }.launcherTransition()
                } else if classic {
                    // the classic look: the wallpaper behind icon rails at either side of the page
                    if let wallpaperImage { LauncherWallpaperSurface(image: wallpaperImage) }
                    else { LauncherWallpaperBackdrop() }
                    HStack(spacing: 0) {
                        navigationRail
                        ZStack {
                            pageContent
                                .id(page)
                                .launcherTransition()
                                .frame(maxWidth: .infinity, maxHeight: .infinity)
                        }
                        .clipped()
                        accountRail
                    }
                    .id("classic")
                    .launcherTransition()
                } else {
                    // Liquid Glass mode: the wallpaper (or the launcher's art) behind the glass
                    if glass {
                        if let wallpaperImage { LauncherWallpaperSurface(image: wallpaperImage) }
                        else { LauncherWallpaperBackdrop() }
                    }
                    // the Minecraft Launcher's layout: sidebar, then the game's header and tabs over the page
                    HStack(spacing: 0) {
                        LauncherSidebar(page: page, game: game, select: selectGame, navigate: navigate)
                        VStack(spacing: 0) {
                            LauncherHeader(page: page, game: game, navigate: navigate)
                            ZStack {
                                pageContent
                                    .id(page.rawValue + ":" + game.rawValue)
                                    .launcherTransition()
                                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                            }
                            .clipped()
                        }
                        .background(LauncherTheme.content)
                    }
                    .id(accentName + (glass ? ":glass" : ""))
                    .launcherTransition()
                }
            }
            .frame(width: geometry.size.width, height: geometry.size.height)
            .animation(LauncherMotion.animation(reduceMotion: reduceMotion), value: model.onboardingPresented)
        }
    }

    // Tabs switch at once, as the Minecraft Launcher's do; the header's underline slides and the page fades in briefly.
    private func navigate(_ destination: LauncherPage) {
        if classic {
            withAnimation(LauncherMotion.animation(reduceMotion: reduceMotion)) { page = destination }
            return
        }
        var transaction = Transaction()
        transaction.disablesAnimations = true
        withTransaction(transaction) { page = destination }
    }

    /// A game in the sidebar: its Play tab (Bedrock keeps the tab it was on).
    private func selectGame(_ selected: LauncherGame) {
        let destination: LauncherPage = selected == game && page.isGameTab ? page : .play
        game = selected
        navigate(selected.isPlayable ? destination : .play)
    }

    @ViewBuilder private var pageContent: some View {
        if !classic && game.hasMods && page == .mods {
            DungeonsModsPage(game: game).environmentObject(model)
        } else if !classic && game != .bedrock && page.isGameTab {
            GameSlotPage(game: game).environmentObject(model)
        } else {
            pageSwitch
        }
    }

    @ViewBuilder private var pageSwitch: some View {
        switch page {
        case .play:
            if classic { ClassicDashboard(navigate: navigate).environmentObject(model) }
            else { BedrockDashboard(navigate: navigate).environmentObject(model) }
        case .builds: BuildsPage(navigate: navigate).environmentObject(model)
        case .mods: ModsPage().environmentObject(model)
        case .profiles: ProfilesPage().environmentObject(model)
        case .accounts: AccountsPage().environmentObject(model)
        case .worlds: WorldsPage().environmentObject(model)
        case .settings: SettingsPage().environmentObject(model).environment(\.launcherGame, game)
        case .activity: ActivityPage().environmentObject(model)
        }
    }

    // The classic look's rails: pages on the left, profiles on the right.
    private var navigationRail: some View {
        VStack(spacing: 0) {
            Button { navigate(.play) } label: {
                BedrockMark().frame(width: 34, height: 34)
            }.buttonStyle(.plain).help("Blockintosh · Home").accessibilityLabel("Home")
                .padding(.top, 52)
            Spacer(minLength: 40)
            VStack(spacing: 10) {
                railButton(.play)
                VStack(spacing: 5) {
                    ForEach(LauncherPage.allCases.filter { $0 != .play }) { item in railButton(item) }
                }.padding(6).background(LauncherTheme.frame, in: Capsule())
            }
            Spacer(minLength: 80)
        }
        .frame(width: 100)
        .frame(maxHeight: .infinity)
        .background(LauncherTheme.rail)
        .overlay(alignment: .trailing) { Rectangle().fill(LauncherTheme.text.opacity(0.075)).frame(width: 1) }
    }

    private func railButton(_ item: LauncherPage) -> some View {
        Button { navigate(item) } label: {
            ZStack {
                Circle().fill(LauncherTheme.surface)
                if page == item {
                    Circle().fill(accent).matchedGeometryEffect(id: "navigation", in: navigation)
                }
                Image(systemName: item.symbol).font(.system(size: 17, weight: .medium))
                    .foregroundStyle(page == item ? LauncherTheme.onAccent : LauncherTheme.muted)
            }.frame(width: 38, height: 38)
                .padding(item == .play ? 6 : 0)
                .background(item == .play ? LauncherTheme.frame : .clear, in: Circle())
        }.buttonStyle(RailButtonStyle()).help(item.rawValue).accessibilityLabel(item.rawValue)
            .accessibilityAddTraits(page == item ? .isSelected : [])
    }

    private var accountRail: some View {
        VStack(spacing: 0) {
            AccountNotificationButton(inbox: model.notificationInbox) { navigate(.accounts) }
                .padding(.top, 38)
            Spacer(minLength: 60)
            VStack(spacing: 5) {
                ForEach(model.profiles.prefix(5)) { profile in
                    Button { model.switchProfile(profile.id) } label: {
                        PlayerPortrait(name: profile.name, imagePath: profile.id == model.selectedProfileID ? model.playerImagePath : nil, skin: profile.id == model.selectedProfileID && model.showingSkin, size: 32, online: profile.id == model.selectedProfileID)
                    }.buttonStyle(RailButtonStyle()).disabled(!model.canOperate)
                        .help("Switch to " + profile.name).accessibilityLabel("Profile: " + profile.name)
                }
                Button { navigate(.profiles) } label: {
                    Image(systemName: "plus").font(.system(size: 13, weight: .semibold))
                        .foregroundStyle(LauncherTheme.muted).frame(width: 32, height: 32)
                        .background(LauncherTheme.surface, in: Circle())
                }.buttonStyle(RailButtonStyle()).help("Manage profiles").accessibilityLabel("Manage profiles")
            }.padding(6).background(LauncherTheme.frame, in: Capsule())
            Spacer(minLength: 60)
            Text(LauncherRelease.label).font(.system(size: 8, weight: .medium, design: .monospaced))
                .foregroundStyle(LauncherTheme.muted).padding(.bottom, 26)
                .lineLimit(1).minimumScaleFactor(0.7).padding(.horizontal, 6)
        }.frame(width: 100).frame(maxHeight: .infinity)
            .background(LauncherTheme.rail)
            .overlay(alignment: .leading) { Rectangle().fill(LauncherTheme.text.opacity(0.075)).frame(width: 1) }
    }
}
