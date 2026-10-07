import SwiftUI

enum LauncherPage: String, CaseIterable, Identifiable {
    case play = "Play", builds = "Builds", mods = "Mods", profiles = "Profiles", accounts = "Accounts", worlds = "Worlds", settings = "Settings", activity = "Activity"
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
    @State private var panoramaPath: String?
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @Namespace private var navigation
    private let accent = LauncherTheme.mint

    init(initialPage: LauncherPage = .play) {
        _page = State(initialValue: initialPage)
    }

    var body: some View {
        GeometryReader { geometry in
            ZStack {
                LauncherBackdrop(imagePath: panoramaPath ?? LauncherImages.defaultBackgroundPath, isPanorama: panoramaPath != nil)
                HStack(spacing: 0) {
                    navigationRail
                    VStack(spacing: 0) {
                        pageContent
                            .id(page)
                            .transition(.opacity.combined(with: .offset(y: reduceMotion ? 0 : 8)))
                            .frame(maxWidth: .infinity, maxHeight: .infinity)
                    }
                    .clipped()
                    accountRail
                }
            }
            .clipShape(RoundedRectangle(cornerRadius: 22, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: 22).strokeBorder(.white.opacity(0.09), lineWidth: 1))
            .frame(width: geometry.size.width, height: geometry.size.height)
        }
        .ignoresSafeArea()
        .tint(accent)
        .buttonStyle(LauncherButtonStyle())
        .preferredColorScheme(.dark)
        .focusedSceneValue(\.launcherNavigation, navigate)
        .onAppear { if model.directLaunch { page = .activity } }
        .task { await model.refresh(); await model.refreshAccountPictures() }
        .task(id: model.selectedPath) {
            let build = model.selectedPath
            guard !build.isEmpty else { panoramaPath = nil; return }
            // Keep the previous scene while resolving the next one. Retry so
            // a just-installed build can acquire its panorama without restart.
            while !Task.isCancelled {
                let work = Task.detached(priority: .utility) { LauncherPanorama.cachedPath(build) }
                let path = await withTaskCancellationHandler(operation: { await work.value }, onCancel: { work.cancel() })
                guard !Task.isCancelled, model.selectedPath == build else { return }
                panoramaPath = path
                do { try await Task.sleep(for: .seconds(15)) } catch { return }
            }
        }
        .alert("Launcher", isPresented: Binding(get: { model.error != nil }, set: { if !$0 { model.error = nil } })) {
            Button("OK") { model.error = nil }
        } message: { Text(model.error ?? "") }
        .alert("Microsoft Store sign-in required", isPresented: Binding(get: { model.storeLaunchPrompt != nil }, set: { if !$0 { model.storeLaunchPrompt = nil } }), presenting: model.storeLaunchPrompt) { prompt in
            Button("Sign in to Microsoft Store") { model.signInForLaunch(prompt) }
            Button("Cancel", role: .cancel) {}
        } message: { prompt in Text(prompt.message) }
    }

    private func navigate(_ destination: LauncherPage) {
        withAnimation(reduceMotion ? nil : .spring(response: 0.42, dampingFraction: 0.88)) { page = destination }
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

    private var navigationRail: some View {
        VStack(spacing: 0) {
            Button { navigate(.play) } label: {
                BedrockMark().frame(width: 34, height: 34)
            }.buttonStyle(.plain).help("Bedrock on macOS · Home").accessibilityLabel("Home")
                .padding(.top, 52)
            Spacer(minLength: 40)
            VStack(spacing: 10) {
                railButton(.play)
                VStack(spacing: 5) {
                    ForEach(LauncherPage.allCases.filter { $0 != .play }) { item in railButton(item) }
                }.padding(6).background(.black, in: Capsule())
            }
            Spacer(minLength: 80)
            Text("B / M").font(.system(size: 8, weight: .black)).tracking(2)
                .foregroundStyle(.white.opacity(0.35)).padding(.bottom, 26)
        }
        .frame(width: 100)
        .frame(maxHeight: .infinity)
        .background(.black.opacity(0.08))
        .overlay(alignment: .trailing) { Rectangle().fill(.white.opacity(0.075)).frame(width: 1) }
    }

    private func railButton(_ item: LauncherPage) -> some View {
        Button { navigate(item) } label: {
            ZStack {
                Circle().fill(LauncherTheme.surface)
                if page == item {
                    Circle().fill(accent).matchedGeometryEffect(id: "navigation", in: navigation)
                }
                Image(systemName: item.symbol).font(.system(size: 17, weight: .medium))
                    .foregroundStyle(page == item ? Color.black : LauncherTheme.muted)
            }.frame(width: 38, height: 38)
                .padding(item == .play ? 6 : 0)
                .background(item == .play ? Color.black : .clear, in: Circle())
        }.buttonStyle(RailButtonStyle()).help(item.rawValue).accessibilityLabel(item.rawValue)
            .accessibilityAddTraits(page == item ? .isSelected : [])
    }

    private var accountRail: some View {
        VStack(spacing: 0) {
            Button { navigate(.accounts) } label: {
                PlayerPortrait(name: model.effectiveAccountName, imagePath: model.playerImagePath, skin: model.showingSkin, size: 44, online: model.xbox.linked)
            }.buttonStyle(RailButtonStyle()).help("Account: " + model.effectiveAccountName)
                .accessibilityLabel("Manage accounts").padding(.top, 38)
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
            }.padding(6).background(.black, in: Capsule())
            Spacer(minLength: 60)
            Text("PREVIEW").font(.system(size: 6, weight: .bold)).tracking(1)
                .foregroundStyle(LauncherTheme.muted).padding(.bottom, 26)
        }.frame(width: 100).frame(maxHeight: .infinity)
            .background(.black.opacity(0.08))
            .overlay(alignment: .leading) { Rectangle().fill(.white.opacity(0.075)).frame(width: 1) }
    }

}
