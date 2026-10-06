import SwiftUI

struct BedrockDashboard: View {
    @EnvironmentObject private var model: LauncherModel
    let navigate: (LauncherPage) -> Void
    private var runtimeName: String {
        model.engine == "gamehub-x64" ? "WINE 11 · ROSETTA" : model.engine == "gamehub-fex" ? "ARM64EC · FEX" : "WINE 10"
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
                Image(systemName: model.busy ? "ellipsis" : "cube.fill")
                    .font(.system(size: 17, weight: .semibold)).foregroundStyle(LauncherTheme.mint)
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
                        Image(systemName: "cube.fill").font(.system(size: 23, weight: .bold))
                        Text("Minecraft").font(.system(size: 21, weight: .heavy)).tracking(-0.6)
                    } else {
                        BedrockMark().frame(width: 29, height: 29)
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
            VStack(spacing: 8) {
                sessionRow(symbol: "speaker.wave.2.fill", title: model.selectedProfile?.name ?? "Default", subtitle: runtimeName) {
                    PlayerPortrait(name: model.selectedProfile?.name ?? "Default", imagePath: model.playerImagePath, skin: model.showingSkin, size: 30, online: model.running)
                }
                sessionRow(symbol: "person.fill", title: model.effectiveAccountName,
                           subtitle: model.xbox.linked ? "XBOX ACCOUNT" : "OFFLINE PLAY") {
                    Image(systemName: model.xbox.linked ? "checkmark.shield.fill" : "person.crop.circle")
                        .foregroundStyle(LauncherTheme.mint).font(.system(size: 22))
                }
                Spacer(minLength: 0)
                VStack(alignment: .leading, spacing: 8) {
                    Text("SELECTED PROFILE").font(.system(size: 7, weight: .heavy)).tracking(1).foregroundStyle(LauncherTheme.muted)
                    LauncherMenu(title: "", value: model.selectedProfile?.name ?? "Default") {
                        ForEach(model.profiles) { profile in Button(profile.name) { model.switchProfile(profile.id) } }
                    }.disabled(!model.canOperate)
                }.padding(12).frame(maxWidth: .infinity, alignment: .leading)
                    .background(LauncherTheme.surface, in: RoundedRectangle(cornerRadius: 15))
            }
        }
    }

    private func sessionRow<Icon: View>(symbol: String, title: String, subtitle: String, @ViewBuilder icon: () -> Icon) -> some View {
        Button { navigate(symbol == "person.fill" ? .accounts : .profiles) } label: {
            HStack(spacing: 10) {
                Image(systemName: symbol).font(.system(size: 10)).foregroundStyle(LauncherTheme.muted)
                icon().frame(width: 30, height: 30)
                Spacer(minLength: 0)
                VStack(alignment: .trailing, spacing: 5) {
                    Text(title.uppercased()).font(.system(size: 8, weight: .heavy)).foregroundStyle(.white).lineLimit(1)
                    Text(subtitle).font(.system(size: 7, weight: .bold)).foregroundStyle(LauncherTheme.muted).lineLimit(1)
                }
            }.padding(12).frame(height: 58).frame(maxWidth: .infinity)
                .background(LauncherTheme.surface, in: RoundedRectangle(cornerRadius: 17))
        }.buttonStyle(.plain).help(title)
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
                                    Image(systemName: "cube.fill").font(.system(size: 25, weight: .bold)).foregroundStyle(.white.opacity(0.8))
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
                    Button { navigate(.activity) } label: {
                        HStack(spacing: 10) {
                            Image(systemName: "terminal").foregroundStyle(LauncherTheme.mint)
                            VStack(alignment: .leading, spacing: 5) {
                                Text(model.status).font(.system(size: 10, weight: .semibold)).foregroundStyle(.white)
                                Text("Open launcher activity").font(.system(size: 8)).foregroundStyle(LauncherTheme.muted)
                            }
                        }.padding(14).frame(maxWidth: .infinity, alignment: .leading)
                            .background(LauncherTheme.surface, in: RoundedRectangle(cornerRadius: 17))
                    }.buttonStyle(.plain)
                    Button { navigate(.settings) } label: {
                        HStack(spacing: 10) {
                            Image(systemName: "chart.xyaxis.line").foregroundStyle(LauncherTheme.mint)
                            VStack(alignment: .leading, spacing: 5) {
                                Text(model.metalHUD ? "Metal HUD enabled" : "Metal HUD disabled")
                                    .font(.system(size: 10, weight: .semibold)).foregroundStyle(.white)
                                Text(runtimeName).font(.system(size: 8)).foregroundStyle(LauncherTheme.muted)
                            }
                        }.padding(14).frame(maxWidth: .infinity, alignment: .leading)
                            .background(LauncherTheme.surface, in: RoundedRectangle(cornerRadius: 17))
                    }.buttonStyle(.plain)
                }
                Spacer(minLength: 0)
            }
        }
    }
}
