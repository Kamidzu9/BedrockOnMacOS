import SwiftUI

struct ProfilesPage: View {
    @EnvironmentObject var model: LauncherModel
    @State private var newName = ""
    @State private var renamedName = ""
    private var accountChoiceName: String {
        model.profileAccountChoice == "inherit" ? "Use global selection" : model.profileAccountChoice == "offline" ? "Offline" : model.accounts.first { $0.id == model.profileAccountChoice }?.name ?? "Account unavailable"
    }
    var body: some View {
        LauncherPageShell(title: "Your profiles", subtitle: "Separate worlds and settings · shared builds") {
            Button("RESTORE ARCHIVE", action: model.restoreProfile).buttonStyle(MintButtonStyle()).disabled(!model.canOperate)
        } content: {
            LauncherColumns {
                VStack(spacing: 22) {
                    DashboardSection(title: "PLAYER SPACES") {
                        DashboardFrame {
                            LazyVGrid(columns: [GridItem(.adaptive(minimum: 260), spacing: 10)], spacing: 10) {
                                ForEach(model.profiles) { profile in
                                    Button { model.switchProfile(profile.id) } label: {
                                        LauncherTile(selected: profile.id == model.selectedProfileID) {
                                            HStack {
                                                PlayerPortrait(name: profile.name, imagePath: profile.id == model.selectedProfileID ? model.playerImagePath : nil, skin: profile.id == model.selectedProfileID && model.showingSkin, size: 48, online: profile.id == model.selectedProfileID)
                                                Spacer()
                                                if profile.id == model.selectedProfileID { Image(systemName: "checkmark.circle.fill").foregroundStyle(LauncherTheme.mint) }
                                            }
                                            Text(profile.name).font(.system(size: 17, weight: .bold)).foregroundStyle(.white)
                                            Text(profile.managed ? "SEPARATE GAME DATA" : "EXISTING GAME DATA")
                                                .font(.system(size: 7, weight: .heavy)).tracking(1).foregroundStyle(LauncherTheme.muted)
                                            Text(profile.id == model.selectedProfileID ? "CURRENT PROFILE" : "SWITCH PROFILE")
                                                .font(.system(size: 8, weight: .heavy)).foregroundStyle(LauncherTheme.mint).padding(.top, 12)
                                        }
                                    }.buttonStyle(.plain).disabled(!model.canOperate)
                                }
                            }
                        }.fixedSize(horizontal: false, vertical: true)
                    }
                    LauncherPanel(title: "CREATE A PROFILE") {
                        HStack(spacing: 10) {
                            LauncherField(placeholder: "Profile name", text: $newName).onSubmit(create)
                            Button("CREATE", action: create).buttonStyle(MintButtonStyle()).disabled(!canCreate)
                        }
                        LauncherNote("A fresh space for worlds, packs, and game settings. Installed builds and saved accounts stay available.")
                    }
                    if !model.removedProfiles.isEmpty {
                        LauncherPanel(title: "REMOVED PROFILES") {
                            ForEach(model.removedProfiles) { profile in
                                HStack { Text(profile.name); Spacer(); Button("Recover") { model.recoverProfile(profile) }.disabled(!model.canOperate) }
                            }
                            LauncherNote("Removed profile data stays on this Mac until recovered.")
                        }
                    }
                }
            } aside: {
                VStack(spacing: 22) {
                    LauncherPanel(title: "PROFILE ACCOUNT") {
                        HStack(spacing: 10) {
                            PlayerPortrait(name: model.effectiveAccountName, imagePath: model.playerImagePath, skin: model.showingSkin, size: 42, online: model.xbox.linked)
                            VStack(alignment: .leading, spacing: 5) {
                                Text(model.effectiveAccountName).font(.system(size: 13, weight: .bold)).lineLimit(1)
                                Text(model.xbox.linked ? "XBOX ACCOUNT" : "OFFLINE PLAY").font(.system(size: 7, weight: .heavy)).foregroundStyle(LauncherTheme.muted)
                            }
                        }
                        LauncherMenu(title: "Xbox account", value: accountChoiceName) {
                            LauncherMenuOption("Use global selection", selected: model.profileAccountChoice == "inherit") { model.assignAccount("inherit") }
                            LauncherMenuOption("Offline", selected: model.profileAccountChoice == "offline") { model.assignAccount("offline") }
                            ForEach(model.accounts) { account in LauncherMenuOption(account.name, selected: model.profileAccountChoice == account.id) { model.assignAccount(account.id) } }
                        }.disabled(!model.canOperate)
                        LauncherNote(model.store.label)
                        Button("Microsoft Store sign-in") { model.run(["login"], label: "Signing in for " + (model.selectedProfile?.name ?? "profile")) }.disabled(!model.canOperate)
                    }
                    LauncherPanel(title: "MANAGE PROFILE") {
                        LauncherMetric(title: "Selected", value: model.selectedProfile?.name ?? "Default", symbol: "square.stack.3d.up")
                        HStack(spacing: 8) {
                            Button("Prepare", action: model.prepareProfile)
                            Button("Repair", action: model.repairProfile)
                        }.disabled(!model.canOperate || model.selectedBuild == nil)
                        Button("Archive profile", action: model.archiveProfile).disabled(!model.canOperate)
                        if model.selectedProfileID != "default" {
                            LauncherField(placeholder: "New profile name", text: $renamedName)
                            HStack {
                                Button("Rename") { model.renameProfile(name: renamedName); renamedName = "" }
                                    .disabled(!model.canOperate || renamedName.trimmingCharacters(in: .whitespaces).isEmpty)
                                Button("Remove", role: .destructive, action: model.removeProfile).disabled(!model.canOperate)
                            }
                        }
                        DisclosureGroup("About profile tools") {
                            LauncherNote("Prepare installs GameInput. Repair backs up Minecraft data and verifies runtime files. Archives include every runtime; restoring creates a new Offline profile.").padding(.top, 8)
                        }.font(.system(size: 10)).foregroundStyle(LauncherTheme.muted)
                    }
                }
            }
        }
    }
    private var canCreate: Bool { model.canOperate && !newName.trimmingCharacters(in: .whitespaces).isEmpty }
    private func create() { guard canCreate else { return }; model.createProfile(name: newName); newName = "" }
}

struct WorldsPage: View {
    @EnvironmentObject var model: LauncherModel
    var body: some View {
        LauncherPageShell(title: "Your worlds", subtitle: "\(model.worlds.count) saves in " + (model.selectedProfile?.name ?? "Default")) {
            Button(action: model.importContent) { Label("IMPORT CONTENT", systemImage: "square.and.arrow.down") }
                .buttonStyle(MintButtonStyle()).disabled(!model.canOperate || model.contentPath == nil)
            Button { Task { await model.refresh() } } label: { Image(systemName: "arrow.clockwise") }.disabled(model.busy).help("Refresh worlds").accessibilityLabel("Refresh worlds")
        } content: {
            LauncherColumns {
                DashboardSection(title: "SAVED WORLDS") {
                    DashboardFrame {
                        if model.worlds.isEmpty {
                            LauncherEmpty(title: "No saved worlds", message: "Create a world in Minecraft, or import a .mcworld file into this profile.", symbol: "globe.americas")
                        } else {
                            LazyVGrid(columns: [GridItem(.adaptive(minimum: 260), spacing: 10)], spacing: 10) {
                                ForEach(model.worlds.sorted { $0.modified > $1.modified }) { world in worldCard(world) }
                            }
                        }
                    }.fixedSize(horizontal: false, vertical: true)
                }
            } aside: {
                VStack(spacing: 22) {
                    LauncherPanel(title: "WORLD TOOLS") {
                        LauncherMetric(title: "Active profile", value: model.selectedProfile?.name ?? "Default", symbol: "square.stack.3d.up")
                        LauncherMetric(title: "Saved worlds", value: "\(model.worlds.count)", symbol: "globe.americas")
                        Button("OPEN BACKUPS", action: model.openBackups).buttonStyle(MintButtonStyle())
                        if let path = model.contentPath { Button("Open content folder") { model.reveal(path) } }
                    }
                    LauncherPanel(title: "IMPORT & EXPORT") {
                        Image(systemName: "shippingbox").font(.system(size: 28, weight: .light)).foregroundStyle(LauncherTheme.mint)
                        LauncherNote("Bring in worlds, packs, addons, templates, and skins.")
                        LauncherNote("Backups and exports create .mcworld archives. Importing an archive creates a new world and keeps the existing save.")
                        Text("CLOSE MINECRAFT BEFORE CHANGING SAVES").font(.system(size: 7, weight: .heavy)).tracking(0.7).foregroundStyle(LauncherTheme.sand)
                    }
                }
            }
        }
    }
    private func worldCard(_ world: SavedWorld) -> some View {
        VStack(alignment: .leading, spacing: 0) {
            WorldArtwork(path: world.path).frame(height: 132).clipped()
            VStack(alignment: .leading, spacing: 12) {
                Text(world.name).font(.system(size: 16, weight: .bold)).lineLimit(1)
                Text(world.edition == "preview" ? "PREVIEW" : "RELEASE").font(.system(size: 8, weight: .bold)).foregroundStyle(LauncherTheme.mint)
                Text("Saved " + Date(timeIntervalSince1970: world.modified).formatted(date: .abbreviated, time: .shortened))
                    .font(.system(size: 8)).foregroundStyle(LauncherTheme.muted)
                HStack(spacing: 6) {
                    Button("BACK UP") { model.backupWorld(world) }.buttonStyle(MintButtonStyle()).disabled(!model.canOperate)
                    Spacer(minLength: 0)
                    Menu {
                        Button("Export .mcworld") { model.exportWorld(world) }.disabled(!model.canOperate)
                        Button("Reveal in Finder") { model.reveal(world.path) }
                    } label: { Image(systemName: "ellipsis").frame(width: 24, height: 24) }
                    .menuStyle(.borderlessButton).menuIndicator(.hidden).accessibilityLabel("Actions for " + world.name)
                }
            }.padding(15)
        }.background(LauncherTheme.surface).clipShape(RoundedRectangle(cornerRadius: 19))
    }
}

struct WorldArtwork: View {
    let path: String
    var body: some View {
        GeometryReader { geometry in
            if let image = LauncherImages.load(path + "/world_icon.jpeg") {
                Image(nsImage: image).resizable().scaledToFill().frame(width: geometry.size.width, height: geometry.size.height).clipped()
            } else {
                ZStack {
                    BlockLandscape()
                    LauncherAssetImage(.worldsBlock).frame(width: 42, height: 42)
                }
            }
        }.accessibilityHidden(true)
    }
}
