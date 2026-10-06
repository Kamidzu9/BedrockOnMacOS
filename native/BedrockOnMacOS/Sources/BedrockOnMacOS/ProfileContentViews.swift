import SwiftUI

struct ProfilesPage: View {
    @EnvironmentObject var model: LauncherModel
    @State private var newName = ""
    @State private var renamedName = ""
    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 24) {
                Text("A space for every player.").font(.system(size: 30, weight: .bold, design: .rounded))
                Text("Profiles separate worlds, game settings and Microsoft Store sign-in. Downloaded builds are shared. Changing runtime uses its own game data.").foregroundStyle(.secondary)
                GroupBox("Create profile") {
                    HStack {
                        TextField("Profile name", text: $newName).textFieldStyle(.roundedBorder)
                        Button("Create") { model.createProfile(name: newName); newName = "" }
                            .buttonStyle(.borderedProminent).disabled(!model.canOperate || newName.trimmingCharacters(in: .whitespaces).isEmpty)
                    }.padding(14)
                }
                HStack {
                    Button("Archive selected profile", action: model.archiveProfile).disabled(!model.canOperate)
                    Button("Restore profile archive", action: model.restoreProfile).disabled(!model.canOperate)
                }
                Text("Archives include worlds, packs and settings for every runtime. Restoring creates a new Offline profile; prepare its runtime and choose an account before playing.")
                    .font(.caption).foregroundStyle(.secondary)
                ForEach(model.profiles) { profile in
                    HStack(spacing: 16) {
                        Image(systemName: profile.managed ? "person.crop.square" : "house.fill").font(.title2).foregroundStyle(.mint)
                        VStack(alignment: .leading, spacing: 5) {
                            Text(profile.name).font(.headline)
                            Text(profile.managed ? "Separate game data · shared saved accounts" : "Your existing game and worlds").font(.caption).foregroundStyle(.secondary)
                        }
                        Spacer()
                        if profile.id == model.selectedProfileID {
                            Label("Selected", systemImage: "checkmark.circle.fill").font(.caption).foregroundStyle(.mint)
                        } else {
                            Button("Select") { model.switchProfile(profile.id) }.disabled(!model.canOperate)
                        }
                    }.padding(18).background(.white.opacity(0.045), in: RoundedRectangle(cornerRadius: 16))
                }
                GroupBox("Account for this profile") {
                    VStack(alignment: .leading, spacing: 14) {
                        Picker("Xbox account", selection: Binding(get: { model.profileAccountChoice }, set: { model.assignAccount($0) })) {
                            Text("Use global selection").tag("inherit")
                            Text("Offline").tag("offline")
                            ForEach(model.accounts) { Text($0.name).tag($0.id) }
                        }.disabled(!model.canOperate)
                        Label(model.effectiveAccountName, systemImage: model.xbox.linked ? "person.crop.circle.badge.checkmark" : "person.crop.circle")
                        Text("Profiles use the global account unless you choose a saved account here. Offline disables Xbox online sign-in and keeps Store sign-in available for licensing.")
                            .font(.caption).foregroundStyle(.secondary)
                        Text(model.store.label).font(.caption).foregroundStyle(.secondary)
                    }.padding(14).frame(maxWidth: .infinity, alignment: .leading)
                }
                GroupBox("Selected profile") {
                    VStack(alignment: .leading, spacing: 14) {
                        HStack {
                            Button("Prepare runtime", action: model.prepareProfile).disabled(!model.canOperate || model.selectedBuild == nil)
                            Button("Repair runtime", action: model.repairProfile).disabled(!model.canOperate || model.selectedBuild == nil)
                            Button("Microsoft Store sign-in") { model.run(["login"], label: "Signing in for " + (model.selectedProfile?.name ?? "profile")) }.disabled(!model.canOperate)
                        }
                        Text("Profiles share the selected account’s saved Xbox and Store credentials. Prepare runtime installs Microsoft GameInput into this profile. Store licensing is checked when launching or downloading.").font(.caption).foregroundStyle(.secondary)
                        Text("Repair backs up all Minecraft data, verifies DLLs and registrations, and reinstalls the bundled GameInput runtime. Backups are available in Worlds → Open backups.").font(.caption).foregroundStyle(.secondary)
                        if model.selectedProfileID != "default" {
                            HStack {
                                TextField("New name", text: $renamedName).textFieldStyle(.roundedBorder)
                                Button("Rename") { model.renameProfile(name: renamedName); renamedName = "" }
                                    .disabled(!model.canOperate || renamedName.trimmingCharacters(in: .whitespaces).isEmpty)
                            }
                            Button("Remove profile", role: .destructive, action: model.removeProfile).disabled(!model.canOperate)
                        }
                    }.padding(14)
                }
                if !model.removedProfiles.isEmpty {
                    GroupBox("Removed profiles") {
                        VStack(alignment: .leading, spacing: 12) {
                            Text("Removed data is kept on this Mac until recovered. Accounts and world backups remain available.")
                                .font(.caption).foregroundStyle(.secondary)
                            ForEach(model.removedProfiles) { profile in
                                HStack {
                                    Text(profile.name)
                                    Spacer()
                                    Button("Recover") { model.recoverProfile(profile) }.disabled(!model.canOperate)
                                }
                            }
                        }.padding(14)
                    }
                }
            }.padding(30)
        }
    }
}

struct WorldsPage: View {
    @EnvironmentObject var model: LauncherModel
    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 24) {
                Text("Keep your worlds close.").font(.system(size: 30, weight: .bold, design: .rounded))
                Text("Worlds for " + (model.selectedProfile?.name ?? "the selected profile")).foregroundStyle(.secondary)
                HStack {
                    Button(action: model.importContent) { Label("Import world or pack", systemImage: "square.and.arrow.down") }
                        .buttonStyle(.borderedProminent).disabled(!model.canOperate || model.contentPath == nil)
                    Button("Open backups", action: model.openBackups)
                    Spacer()
                    Button { Task { await model.refresh() } } label: { Image(systemName: "arrow.clockwise") }.disabled(model.busy)
                }
                if model.worlds.isEmpty {
                    ContentUnavailableView("No worlds in this profile", systemImage: "globe.americas", description: Text("Create a world in Minecraft, or prepare this profile and import a .mcworld file."))
                        .frame(minHeight: 220)
                }
                ForEach(model.worlds) { world in
                    VStack(alignment: .leading, spacing: 16) {
                        HStack(spacing: 14) {
                            Image(systemName: "square.stack.3d.up.fill").font(.title2).foregroundStyle(.mint)
                            VStack(alignment: .leading, spacing: 4) {
                                Text(world.name).font(.headline)
                                Text(Date(timeIntervalSince1970: world.modified), style: .date).font(.caption).foregroundStyle(.secondary)
                            }
                            Spacer()
                        }
                        HStack {
                            Button("Back up") { model.backupWorld(world) }.disabled(!model.canOperate)
                            Button("Export .mcworld") { model.exportWorld(world) }.disabled(!model.canOperate)
                            Button("Reveal") { model.reveal(world.path) }
                        }
                    }.padding(20).background(.white.opacity(0.045), in: RoundedRectangle(cornerRadius: 16))
                }
                Text("Close Minecraft before importing, exporting or backing up. Backups are separate .mcworld archives; importing one creates a new world and keeps the current save.")
                    .font(.caption).foregroundStyle(.secondary)
                if let path = model.contentPath {
                    Button("Open active content folder") { model.reveal(path) }
                }
            }.padding(30)
        }
    }
}
