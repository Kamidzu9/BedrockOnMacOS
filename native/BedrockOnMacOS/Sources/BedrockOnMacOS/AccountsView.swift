import SwiftUI

struct AccountsPage: View {
    @EnvironmentObject var model: LauncherModel
    var body: some View {
        LauncherPageShell(title: "Your accounts", subtitle: "Xbox online play · Microsoft Store licensing") {
            Button { model.signInXbox() } label: { Label("ADD ACCOUNT", systemImage: "plus.circle.fill") }
                .buttonStyle(MintButtonStyle()).disabled(!model.canOperate)
            Button("Play offline") { model.selectAccount("offline") }.disabled(!model.canOperate)
        } content: {
            LauncherColumns {
                DashboardSection(title: "SAVED ACCOUNTS") {
                    DashboardFrame {
                        if model.accounts.isEmpty {
                            LauncherEmpty(title: "Meet your next adventure", message: "Add an Xbox account to play online. Your credentials are kept in macOS Keychain.", symbol: "person.crop.circle")
                        } else {
                            LazyVGrid(columns: [GridItem(.adaptive(minimum: 260), spacing: 10)], spacing: 10) {
                                ForEach(model.accounts) { account in accountCard(account) }
                            }
                        }
                    }.fixedSize(horizontal: false, vertical: true)
                }
            } aside: {
                VStack(spacing: 22) {
                    if model.xboxSigningIn { signInPanel }
                    else {
                        LauncherPanel(title: "PLAYING AS") {
                            PlayerPortrait(name: model.effectiveAccountName, imagePath: model.playerImagePath, skin: model.showingSkin, size: 62, online: model.xbox.linked)
                            Text(model.effectiveAccountName).font(.system(size: 20, weight: .bold))
                            LauncherNote("Profile: " + (model.selectedProfile?.name ?? "Default"))
                            LauncherMetric(title: "Global selection", value: model.globalAccount?.name ?? "Offline", symbol: "person.2")
                            Toggle("Show me online while playing", isOn: Binding(get: { model.xboxPresence }, set: model.setXboxPresence))
                                .toggleStyle(.switch).controlSize(.mini).disabled(!model.canOperate)
                            LauncherNote("Saved for this profile’s next launch. Xbox shows Minecraft while playing; Offline account selection keeps presence off.")
                            if !model.xboxMessage.isEmpty { LauncherNote(model.xboxMessage) }
                        }
                    }
                    LauncherPanel(title: "ACCOUNT DETAILS") {
                        LauncherNote("Use the same Microsoft account for Xbox and Store sign-in. The Store verifies your Minecraft license when downloading or launching.")
                        LauncherNote("Profiles can follow the global selection, use a saved account, or play offline.")
                        DisclosureGroup("About account pictures") {
                            LauncherNote(model.showingSkin ? "Showing the selected classic skin from this profile's local Minecraft files." : "Xbox gamerpics are cached after sign-in. Bedrock skins appear when the selected classic skin texture is available locally.").padding(.top, 8)
                        }.font(.system(size: 10)).foregroundStyle(LauncherTheme.muted)
                    }
                }
            }
        }.task { await model.refreshAccountPictures() }
    }
    private func accountCard(_ account: SavedXboxAccount) -> some View {
        LauncherTile(selected: account.id == model.globalAccountID) {
            HStack {
                PlayerPortrait(name: account.name, imagePath: account.avatarPath, size: 54, online: account.linked)
                Spacer()
                Menu {
                    Button("Refresh Xbox sign-in") { model.signInXbox(account: account.id) }.disabled(!model.canOperate)
                    Button("Refresh gamerpic") { Task { await model.refreshAccountPictures(force: true, accountID: account.id) } }
                    Button("Remove Xbox account", role: .destructive) { model.removeXboxAccount(account.id) }.disabled(!model.canOperate)
                } label: { Image(systemName: "ellipsis").frame(width: 20, height: 24) }
                .menuStyle(.borderlessButton).menuIndicator(.hidden).accessibilityLabel("Actions for " + account.name)
            }
            Text(account.name).font(.system(size: 18, weight: .bold)).lineLimit(1)
            Text(account.linked ? (account.prepared ? "READY FOR ONLINE PLAY" : "SAVED · REFRESHES ON PLAY") : "SIGN-IN NEEDED").font(.system(size: 7, weight: .heavy)).tracking(1).foregroundStyle(LauncherTheme.muted)
            HStack {
                Button(account.id == model.globalAccountID ? "SELECTED" : "SELECT ACCOUNT") { model.selectAccount(account.id) }
                    .buttonStyle(MintButtonStyle()).disabled(!model.canOperate)
                Spacer(minLength: 0)
            }.padding(.top, 8)
            Rectangle().fill(.white.opacity(0.07)).frame(height: 1).padding(.vertical, 3)
            HStack(spacing: 5) {
                Image(systemName: account.store.saved ? "checkmark.shield" : "bag").foregroundStyle(LauncherTheme.mint)
                Text(account.store.label).font(.system(size: 9)).foregroundStyle(LauncherTheme.muted)
            }
            Button("Microsoft Store sign-in") { model.signInStore(account: account.id) }.disabled(!model.canOperate)
        }
    }
    private var signInPanel: some View {
        LauncherPanel(title: "MICROSOFT SIGN-IN") {
            LauncherNote(model.xboxMessage)
            if let code = model.xboxCode {
                Text(code).font(.system(size: 27, weight: .bold, design: .monospaced)).tracking(2).textSelection(.enabled)
                    .frame(maxWidth: .infinity).padding(.vertical, 16).background(.black.opacity(0.4), in: RoundedRectangle(cornerRadius: 13))
                Button("OPEN MICROSOFT", action: model.openXboxSignIn).buttonStyle(MintButtonStyle())
                HStack { Button("Copy code", action: model.copyXboxCode); Button("Cancel", action: model.cancelXboxSignIn) }
                if let deadline = model.xboxExpires { LauncherNote("Expires at " + deadline.formatted(date: .omitted, time: .shortened)) }
            } else {
                ProgressView().controlSize(.small)
                Button("Cancel sign-in", action: model.cancelXboxSignIn)
            }
        }
    }
}
