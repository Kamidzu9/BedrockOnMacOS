import SwiftUI

struct BedrockDashboard: View {
    @EnvironmentObject private var model: LauncherModel
    let navigate: (LauncherPage) -> Void
    @Environment(\.scenePhase) private var scenePhase
    @State private var minecraftFriends = true
    private var runtimeName: String {
        model.supportedRuntime ? "WINE 11 · ROSETTA" : "RUNTIME SELECTION NEEDED"
    }
    private var recentWorlds: [SavedWorld] { model.worlds.sorted { $0.modified > $1.modified } }

    var body: some View {
        GeometryReader { geometry in
            let gap: CGFloat = 20
            let available = geometry.size.width - 80
            let libraryWidth = (available - gap) * 0.65
            ScrollView {
                VStack(alignment: .leading, spacing: 0) {
                    statusHeader.padding(.top, 26)
                    hero.padding(.top, 30).launcherEntrance()
                    HStack(alignment: .top, spacing: gap) {
                        DashboardSection(title: "YOUR LIBRARY") {
                            library.frame(height: 286)
                        }.frame(width: libraryWidth)
                        DashboardSection(title: "CURRENT SESSION") {
                            session.frame(height: 286)
                        }.frame(maxWidth: .infinity)
                    }.padding(.top, 40).launcherEntrance(delay: 0.07)
                    HStack(alignment: .top, spacing: gap) {
                        DashboardSection(title: "WORLD ACTIVITY") {
                            worldActivity.frame(height: 164)
                        }.frame(width: (available - 2 * gap) * 0.265)
                        DashboardSection(title: "INSTALLED BUILDS") {
                            builds.frame(height: 164)
                        }.frame(width: (available - 2 * gap) * 0.25)
                        DashboardSection(title: "RECENT ACTIVITY") {
                            recentActivity.frame(height: 164)
                        }.frame(maxWidth: .infinity)
                    }.padding(.top, 20).launcherEntrance(delay: 0.12)
                    HStack {
                        Text("BEDROCK ON MACOS").tracking(1.8)
                        Spacer()
                        Button("DEVELOPMENT PREVIEW · 0.5.0") { navigate(.settings) }.buttonStyle(.plain)
                    }.font(.system(size: 7, weight: .bold)).foregroundStyle(LauncherTheme.muted.opacity(0.65))
                        .padding(.top, 23)
                }.padding(.horizontal, 40).padding(.bottom, 24)
            }.scrollIndicators(.hidden)
        }
    }

    private var statusHeader: some View {
        HStack(spacing: 10) {
            Spacer()
            VStack(alignment: .trailing, spacing: 4) {
                Text(model.running ? "MINECRAFT · IN GAME" : model.busy ? "LAUNCHER · WORKING" : model.selectedBuild == nil ? "MINECRAFT · NOT INSTALLED" : "MINECRAFT · READY")
                    .font(.system(size: 9, weight: .heavy))
                Text(model.status.uppercased()).font(.system(size: 8, weight: .bold))
                    .foregroundStyle(LauncherTheme.muted)
            }
            Button { navigate(model.busy || model.running ? .activity : .builds) } label: {
                Group {
                    if model.busy { Image(systemName: "ellipsis").foregroundStyle(LauncherTheme.mint) }
                    else { LauncherAssetImage(.minecraftBlock).padding(3) }
                }.font(.system(size: 17, weight: .semibold))
                    .frame(width: 28, height: 28).background(LauncherTheme.surface, in: RoundedRectangle(cornerRadius: 9))
                    .padding(5).background(.black, in: RoundedRectangle(cornerRadius: 13))
            }.buttonStyle(RailButtonStyle()).accessibilityLabel("Installation status")
        }.frame(height: 38)
    }

    private var hero: some View {
        VStack(alignment: .leading, spacing: 9) {
            Text("Bedrock on macOS").font(.system(size: 42, weight: .bold)).tracking(-0.9)
                .foregroundStyle(.white).lineLimit(1).minimumScaleFactor(0.75)
            HStack(spacing: 18) {
                Button(action: model.play) {
                    HStack(spacing: 10) {
                        Image(systemName: model.running ? "pause.circle.fill" : "play.circle.fill").font(.system(size: 13))
                        Text(model.running ? "RUNNING" : model.busy ? "WORKING" : "PLAY")
                    }.padding(.vertical, 3)
                }.buttonStyle(MintButtonStyle()).disabled(!model.canOperate || model.selectedBuild == nil)
                    .help(model.selectedBuild == nil ? "Install a Minecraft build to play" : "Launch the selected Minecraft build")
                stat("SELECTED BUILD", value: model.selectedBuild?.version ?? "NOT INSTALLED", symbol: "clock.arrow.circlepath")
                stat("SAVED WORLDS", value: "\(model.worlds.count) WORLDS", symbol: "hourglass")
                stat("ACCOUNT", value: model.effectiveAccountName.uppercased(), symbol: "person.crop.circle")
                Spacer(minLength: 0)
            }
        }
    }

    private func stat(_ title: String, value: String, symbol: String) -> some View {
        HStack(spacing: 7) {
            Image(systemName: symbol).font(.system(size: 15, weight: .semibold))
            VStack(alignment: .leading, spacing: 3) {
                Text(title).font(.system(size: 8, weight: .heavy)).foregroundStyle(.white.opacity(0.90))
                Text(value).font(.system(size: 8, weight: .bold)).foregroundStyle(LauncherTheme.muted)
                    .lineLimit(1).truncationMode(.tail)
            }
        }.accessibilityElement(children: .combine)
    }

    private var library: some View {
        DashboardFrame {
            HStack(spacing: 10) {
                featureCard(violet: true, tag: "MINECRAFT", title: model.installed.isEmpty ? "Install Minecraft to start your adventure." : "Your next adventure is ready.",
                            action: "VIEW BUILDS", destination: .builds)
                featureCard(violet: false, tag: "YOUR WORLDS", title: model.worlds.isEmpty ? "Make room for your next world." : "\(model.worlds.count) saved worlds. Pick up where you left off.",
                            action: "VIEW WORLDS", destination: .worlds)
            }
        }
    }

    private func featureCard(violet: Bool, tag: String, title: String, action: String, destination: LauncherPage) -> some View {
        VStack(alignment: .leading, spacing: 0) {
            ZStack {
                MinecraftArtwork(buildPath: model.selectedBuild?.path, violet: violet)
                if !violet { Color.black.opacity(0.28) }
                HStack(spacing: 10) {
                    if violet {
                        LauncherAssetImage(.minecraftBlock).frame(width: 30, height: 30)
                        Text("Minecraft").font(.system(size: 21, weight: .heavy)).tracking(-0.6)
                    } else {
                        LauncherAssetImage(.worldsBlock).frame(width: 30, height: 30)
                        Text("W O R L D S").font(.system(size: 10, weight: .heavy)).tracking(3)
                    }
                }.foregroundStyle(.white).shadow(color: .black.opacity(0.2), radius: 5, y: 2)
            }.frame(height: 146).clipped().accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 5) {
                Text(tag).font(.system(size: 6, weight: .heavy)).tracking(2.5)
                    .foregroundStyle(.black).padding(.horizontal, 11).padding(.vertical, 3)
                    .background(LauncherTheme.sand, in: Capsule())
                Text(title).font(.system(size: 15, weight: .bold)).lineLimit(2)
                    .frame(maxWidth: .infinity, alignment: .leading).frame(height: 38, alignment: .top)
                HStack {
                    Spacer()
                    Button(action) { navigate(destination) }.buttonStyle(MintButtonStyle())
                }.padding(.top, 2)
            }.padding(10)
        }.frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .top)
            .background(LauncherTheme.surface, in: RoundedRectangle(cornerRadius: 18))
            .clipShape(RoundedRectangle(cornerRadius: 18))
    }

    private var session: some View {
        DashboardFrame {
            VStack(spacing: 9) {
                HStack(spacing: 6) {
                    friendsTab("MINECRAFT", selected: minecraftFriends) { minecraftFriends = true }
                    friendsTab("ONLINE", selected: !minecraftFriends) { minecraftFriends = false }
                    Spacer(minLength: 0)
                    Button { Task { await model.refreshFriends(force: true) } } label: {
                        Image(systemName: "arrow.clockwise").font(.system(size: 10, weight: .semibold))
                    }.buttonStyle(.plain).disabled(model.friendsState == "loading")
                        .accessibilityLabel("Refresh Xbox friends")
                }
                let visible = model.friends.filter { !minecraftFriends || $0.bedrock }
                if model.friendsState == "ready" && !visible.isEmpty {
                    ScrollView {
                        LazyVStack(spacing: 6) {
                            ForEach(visible) { friend in
                                HStack(spacing: 8) {
                                    Image(systemName: friend.bedrock ? "gamecontroller.fill" : "person.fill")
                                        .font(.system(size: 12)).foregroundStyle(friend.bedrock ? LauncherTheme.mint : LauncherTheme.muted)
                                        .frame(width: 25, height: 25).background(.white.opacity(0.04), in: RoundedRectangle(cornerRadius: 8))
                                    VStack(alignment: .leading, spacing: 3) {
                                        Text(friend.name).font(.system(size: 10, weight: .bold)).lineLimit(1)
                                        Text(friend.presence).font(.system(size: 8)).foregroundStyle(LauncherTheme.muted).lineLimit(1)
                                    }
                                    Spacer(minLength: 0)
                                    Circle().fill(friend.away ? LauncherTheme.sand : LauncherTheme.mint).frame(width: 5, height: 5)
                                }.padding(8).background(LauncherTheme.surface, in: RoundedRectangle(cornerRadius: 11))
                                    .accessibilityElement(children: .combine)
                                    .accessibilityLabel(friend.name + ". " + friend.presence + (friend.away ? ". Away" : ". Online"))
                            }
                        }
                    }.scrollIndicators(.hidden)
                    Text("Join from Minecraft’s Friends tab").font(.system(size: 7)).foregroundStyle(LauncherTheme.muted)
                } else {
                    VStack(spacing: 8) {
                        if model.friendsState == "loading" { ProgressView().controlSize(.small) }
                        else { Image(systemName: "person.2").foregroundStyle(LauncherTheme.muted) }
                        Text(model.friendsState == "ready" ? (minecraftFriends ? "No friends playing Minecraft" : "No friends online") : model.friendsMessage)
                            .font(.system(size: 10)).foregroundStyle(LauncherTheme.muted).multilineTextAlignment(.center)
                        if model.friendsState == "ready" {
                            Text("\(model.totalFriends) Xbox friends · \(model.friends.count) online")
                                .font(.system(size: 8)).foregroundStyle(LauncherTheme.muted)
                        }
                        if model.friendsState == "offline" {
                            Button("SELECT ACCOUNT") { navigate(.accounts) }.font(.system(size: 8, weight: .bold)).buttonStyle(.plain)
                        }
                    }.frame(maxWidth: .infinity, maxHeight: .infinity)
                }
                if let presence = model.xboxPresenceState {
                    Text("YOUR XBOX PRESENCE · " + presence.uppercased())
                        .font(.system(size: 7, weight: .semibold)).foregroundStyle(LauncherTheme.muted)
                }
                VStack(alignment: .leading, spacing: 5) {
                    Text("SELECTED PROFILE").font(.system(size: 7, weight: .heavy)).tracking(1).foregroundStyle(LauncherTheme.muted)
                    LauncherMenu(title: "", value: model.selectedProfile?.name ?? "Default", compact: true) {
                        ForEach(model.profiles) { profile in LauncherMenuOption(profile.name, selected: model.selectedProfileID == profile.id) { model.switchProfile(profile.id) } }
                    }.disabled(!model.canOperate)
                }.padding(9).frame(maxWidth: .infinity, alignment: .leading)
                    .background(LauncherTheme.surface, in: RoundedRectangle(cornerRadius: 13))
            }
        }.task(id: model.selectedProfileID + ":" + (model.effectiveAccountID ?? "offline")) {
            while !Task.isCancelled {
                if scenePhase == .active { await model.refreshFriends() }
                do { try await Task.sleep(for: .seconds(60)) } catch { return }
            }
        }.onChange(of: scenePhase) {
            if scenePhase == .active { Task { await model.refreshFriends() } }
        }
    }

    private func friendsTab(_ title: String, selected: Bool, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Text(title).font(.system(size: 8, weight: .heavy)).tracking(0.5)
                .foregroundStyle(selected ? LauncherTheme.mint : LauncherTheme.muted)
                .padding(.horizontal, 9).padding(.vertical, 7)
                .background(selected ? LauncherTheme.mint.opacity(0.1) : .clear, in: RoundedRectangle(cornerRadius: 9))
        }.buttonStyle(.plain).accessibilityAddTraits(selected ? .isSelected : [])
    }

    private var worldActivity: some View {
        DashboardFrame {
            VStack(spacing: 8) {
                HStack(spacing: 10) {
                    PlayerPortrait(name: model.effectiveAccountName, imagePath: model.playerImagePath, skin: model.showingSkin, size: 44)
                    GeometryReader { geometry in
                        HStack(alignment: .bottom, spacing: 5) {
                            ForEach(0..<7, id: \.self) { index in
                                let date = Calendar.current.date(byAdding: .day, value: index - 6, to: Date()) ?? Date()
                                let count = model.worlds.filter { Calendar.current.isDate(Date(timeIntervalSince1970: $0.modified), inSameDayAs: date) }.count
                                VStack(spacing: 5) {
                                    ZStack(alignment: .bottom) {
                                        RoundedRectangle(cornerRadius: 3).fill(.white.opacity(0.025))
                                        RoundedRectangle(cornerRadius: 3).fill(Color(red: 0.43, green: 0.68, blue: 0.73))
                                            .frame(height: count == 0 ? 0 : min(48, CGFloat(count) * 12 + 5))
                                    }.frame(height: 48)
                                    Text(date.formatted(.dateTime.weekday(.narrow))).font(.system(size: 6, weight: .bold)).foregroundStyle(LauncherTheme.muted)
                                }.frame(width: max(5, (geometry.size.width - 30) / 7))
                                    .accessibilityLabel("\(date.formatted(date: .abbreviated, time: .omitted)): \(count) worlds last saved")
                            }
                        }
                    }.frame(height: 60)
                }.padding(10).frame(maxWidth: .infinity).frame(height: 86)
                    .background(LauncherTheme.surface, in: RoundedRectangle(cornerRadius: 16))
                Button { navigate(.worlds) } label: {
                    VStack(spacing: 4) {
                        Text("VIEW ALL WORLDS").font(.system(size: 7, weight: .bold)).tracking(0.7)
                        Text("Last saved · past 7 days").font(.system(size: 7))
                    }.foregroundStyle(LauncherTheme.muted).frame(maxWidth: .infinity).frame(height: 47)
                        .background(LauncherTheme.surface, in: RoundedRectangle(cornerRadius: 12))
                }.buttonStyle(.plain)
            }
        }
    }

    private var builds: some View {
        DashboardFrame {
            VStack(spacing: 8) {
                HStack(spacing: 6) {
                    ForEach(Array(model.installed.prefix(3))) { build in
                        Button { model.selectedPath = build.path } label: {
                            VStack(spacing: 0) {
                                ZStack {
                                    LinearGradient(colors: build.edition == "preview" ? [.purple, .indigo] :
                                                    [Color(red: 0.29, green: 0.44, blue: 0.26), Color(red: 0.15, green: 0.23, blue: 0.17)], startPoint: .topLeading, endPoint: .bottomTrailing)
                                    BuildWordmark(edition: build.edition).padding(10)
                                }.frame(height: 58)
                                Text(build.version).font(.system(size: 7, weight: .bold)).foregroundStyle(LauncherTheme.muted)
                                    .lineLimit(1).minimumScaleFactor(0.5).frame(height: 23)
                            }.frame(maxWidth: .infinity).background(LauncherTheme.surface)
                                .clipShape(RoundedRectangle(cornerRadius: 10))
                                .overlay(RoundedRectangle(cornerRadius: 10).strokeBorder(model.selectedPath == build.path ? LauncherTheme.mint.opacity(0.35) : .clear))
                        }.buttonStyle(.plain).disabled(!model.canOperate)
                            .help("Select " + build.version).accessibilityLabel("Select build " + build.version)
                    }
                    if model.installed.isEmpty {
                        VStack(spacing: 8) {
                            Image(systemName: "arrow.down.circle").font(.system(size: 22))
                            Text("No installed builds").font(.system(size: 9))
                        }.foregroundStyle(LauncherTheme.muted).frame(maxWidth: .infinity).frame(height: 81)
                    }
                }
                Button { navigate(.builds) } label: {
                    Text("VIEW BUILDS").font(.system(size: 7, weight: .bold)).tracking(0.7)
                        .foregroundStyle(LauncherTheme.muted).frame(maxWidth: .infinity).frame(height: 47)
                        .background(LauncherTheme.surface, in: RoundedRectangle(cornerRadius: 12))
                }.buttonStyle(.plain)
            }
        }
    }

    private var recentActivity: some View {
        DashboardFrame {
            VStack(spacing: 8) {
                ForEach(recentWorlds.prefix(2)) { world in
                    Button { navigate(.worlds) } label: {
                        HStack(spacing: 10) {
                            WorldArtwork(path: world.path).frame(width: 36, height: 36).clipShape(RoundedRectangle(cornerRadius: 10))
                            VStack(alignment: .leading, spacing: 4) {
                                Text(world.name).font(.system(size: 9, weight: .semibold)).foregroundStyle(.white.opacity(0.8)).lineLimit(1)
                                Text("World saved").font(.system(size: 7)).foregroundStyle(LauncherTheme.muted)
                            }
                            Spacer(minLength: 0)
                            Text(Date(timeIntervalSince1970: world.modified), style: .relative)
                                .font(.system(size: 7)).foregroundStyle(LauncherTheme.muted).lineLimit(1)
                        }.padding(9).frame(height: 59).background(LauncherTheme.surface, in: RoundedRectangle(cornerRadius: 17))
                    }.buttonStyle(.plain)
                }
                if recentWorlds.isEmpty {
                    VStack(alignment: .leading, spacing: 10) {
                        Text("Your next adventure starts here").font(.system(size: 13, weight: .bold)).foregroundStyle(.white)
                        Text("Launch Minecraft to see your recent activity.").font(.system(size: 10)).foregroundStyle(LauncherTheme.muted)
                        Button(model.selectedBuild == nil ? "VIEW BUILDS" : "PLAY MINECRAFT") {
                            if model.selectedBuild == nil { navigate(.builds) } else { model.play() }
                        }.buttonStyle(MintButtonStyle()).disabled(!model.canOperate)
                    }.padding(15).frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .leading)
                        .background(LauncherTheme.surface, in: RoundedRectangle(cornerRadius: 17))
                }
                Spacer(minLength: 0)
            }
        }
    }
}
