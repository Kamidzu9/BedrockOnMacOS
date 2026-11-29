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
    private let wallpaperImage: NSImage?
    @StateObject private var onboarding = LauncherOnboardingModel()
    @ObservedObject private var updater = LauncherUpdater.shared
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @Namespace private var navigation
    // The theme (LauncherAccent): changing it redraws the window in the new accent, on the same page.
    @AppStorage(LauncherAccent.key) private var accentName = LauncherAccent.green.rawValue
    @AppStorage(LauncherGlass.key) private var glass = false
    private var accent: Color { LauncherAccent(rawValue: accentName)?.text ?? LauncherTheme.mint }

    init(initialPage: LauncherPage = .play, wallpaperImage: NSImage? = nil) {
        _page = State(initialValue: initialPage)
        self.wallpaperImage = wallpaperImage
    }

    var body: some View {
        layout
        .ignoresSafeArea()
        // the Minecraft Launcher's look is a dark one
        .preferredColorScheme(.dark)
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
                } else {
                    // Liquid Glass mode: the wallpaper (or the launcher's art) behind the glass
                    if glass {
                        if let wallpaperImage { LauncherWallpaperSurface(image: wallpaperImage) }
                        else { LauncherWallpaperBackdrop() }
                    }
                    // the Minecraft Launcher's layout: sidebar, then the game's header and tabs over the page
                    HStack(spacing: 0) {
                        LauncherSidebar(page: page, navigate: navigate)
                        VStack(spacing: 0) {
                            LauncherHeader(page: page, navigate: navigate)
                            ZStack {
                                pageContent
                                    .id(page)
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
        var transaction = Transaction()
        transaction.disablesAnimations = true
        withTransaction(transaction) { page = destination }
    }

    @ViewBuilder private var pageContent: some View {
        switch page {
        case .play: BedrockDashboard(navigate: navigate).environmentObject(model)
        case .builds: BuildsPage(navigate: navigate).environmentObject(model)
        case .mods: ModsPage().environmentObject(model)
        case .profiles: ProfilesPage().environmentObject(model)
        case .accounts: AccountsPage().environmentObject(model)
        case .worlds: WorldsPage().environmentObject(model)
        case .settings: SettingsPage().environmentObject(model)
        case .activity: ActivityPage().environmentObject(model)
        }
    }

}
