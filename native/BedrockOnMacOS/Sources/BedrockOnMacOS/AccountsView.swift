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
                            LauncherEmpty(title: "Meet your next adventure", message: LauncherRelease.isUnifiedAuth
                                ? "Add your Microsoft account once for Xbox online play and your Minecraft Store license. Your credentials are kept in macOS Keychain."
                                : "Add an Xbox account to play online. Your credentials are kept in macOS Keychain.", symbol: "person.crop.circle")
                        } else {
                            LazyVGrid(columns: [GridItem(.adaptive(minimum: 260), spacing: 10)], spacing: 10) {
                                ForEach(model.accounts) { account in accountCard(account) }
                            }
                        }
                    }.fixedSize(horizontal: false, vertical: true)
                }
            } aside: {
                VStack(spacing: 20) {
                    if model.xboxSigningIn { signInPanel }
                    else {
                        LauncherPanel(title: "PLAYING AS") {
                            HStack(spacing: 12) {
                                PlayerPortrait(name: model.effectiveAccountName, imagePath: model.playerImagePath, skin: model.showingSkin, size: 46, online: model.xbox.linked)
                                VStack(alignment: .leading, spacing: 5) {
                                    Text(model.effectiveAccountName).font(.system(size: 16, weight: .semibold)).lineLimit(1)
                                    LauncherNote(model.selectedProfileName)
                                }
                            }
                            LauncherDivider()
                            LauncherToggle(title: "Show me online", detail: "Share Minecraft presence on the next launch. Offline play keeps presence off.",
                                           isOn: Binding(get: { model.xboxPresence }, set: model.setXboxPresence)).disabled(!model.canOperate)
                            LauncherToggle(title: "Xbox achievements (experimental)",
                                           detail: "Sends the game's own Xbox Live events for this account, as Minecraft for Windows does, so Xbox can grant achievements. Blockintosh never creates or changes events. Third-party clients are a gray area under Xbox's terms; off by default.",
                                           isOn: Binding(get: { model.xboxAchievements }, set: model.setXboxAchievements)).disabled(!model.canOperate || !LauncherRelease.isUnifiedAuth)
                            if !model.xboxMessage.isEmpty { LauncherNote(model.xboxMessage) }
                            LauncherDetails(title: "Account details") {
                                LauncherDetail(title: "Global selection", value: model.globalAccount?.name ?? "Offline")
                                LauncherNote(LauncherRelease.isUnifiedAuth
                                    ? "Your Microsoft account connects Xbox and the Store. The Store checks your Minecraft license for downloads and play."
                                    : "Use the same Microsoft account for Xbox and Store sign-in. The Store checks your Minecraft license for downloads and play.")
                                LauncherNote("Profiles can follow the global account, select another saved account or play offline.")
                                LauncherNote(model.showingSkin ? "Showing this profile’s selected classic skin." : "Xbox pictures are cached after sign-in. A selected classic skin appears when its texture is available locally.")
                            }
                        }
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
                    Button(LauncherRelease.isUnifiedAuth ? "Refresh Microsoft sign-in" : "Refresh Xbox sign-in") { model.signInXbox(account: account.id) }.disabled(!model.canOperate)
                    Button("Refresh gamerpic") { Task { await model.refreshAccountPictures(force: true, accountID: account.id) } }
                    Button(LauncherRelease.isUnifiedAuth ? "Remove Microsoft account" : "Remove Xbox account", role: .destructive) { model.removeXboxAccount(account.id) }.disabled(!model.canOperate)
                } label: { Image(systemName: "ellipsis").frame(width: 20, height: 24) }
                .menuStyle(.borderlessButton).menuIndicator(.hidden).accessibilityLabel("Actions for " + account.name)
            }
            Text(account.name).font(.system(size: 18, weight: .bold)).lineLimit(1)
            Text(account.needsSignIn == true ? "SIGN IN AGAIN FOR 0.7.0"
                 : account.linked ? (account.prepared ? "READY FOR ONLINE PLAY" : "SAVED · REFRESHES ON PLAY") : "SIGN-IN NEEDED").font(.system(size: 7, weight: .heavy)).tracking(1).foregroundStyle(LauncherTheme.muted)
            if account.needsSignIn == true {
                LauncherNote("Blockintosh now uses one Microsoft sign-in for Xbox and the Store. Sign in once more; your profiles and worlds stay as they are.")
            }
            HStack {
                if account.needsSignIn == true {
                    Button("SIGN IN AGAIN") { model.signInXbox(account: account.id) }
                        .buttonStyle(MintButtonStyle()).disabled(!model.canOperate)
                } else {
                    Button(account.id == model.globalAccountID ? "SELECTED" : "SELECT ACCOUNT") { model.selectAccount(account.id) }
                        .buttonStyle(MintButtonStyle()).disabled(!model.canOperate)
                }
                Spacer(minLength: 0)
            }.padding(.top, 8)
            Rectangle().fill(LauncherTheme.text.opacity(0.07)).frame(height: 1).padding(.vertical, 3)
            HStack(spacing: 5) {
                Image(systemName: account.store.saved ? "checkmark.shield" : "bag").foregroundStyle(LauncherTheme.mint)
                Text(account.store.label).font(.system(size: 9)).foregroundStyle(LauncherTheme.muted)
            }
            if !LauncherRelease.isUnifiedAuth {
                Button("Microsoft Store sign-in") { model.signInStore(account: account.id) }.disabled(!model.canOperate)
            }
        }
    }
    private var signInPanel: some View {
        LauncherPanel(title: "MICROSOFT SIGN-IN") {
            LauncherNote(model.xboxMessage)
            if let code = model.xboxCode {
                Text(code).font(.system(size: 27, weight: .bold, design: .monospaced)).tracking(2).textSelection(.enabled)
                    .frame(maxWidth: .infinity).padding(.vertical, 16).background(LauncherTheme.frame.opacity(0.4), in: RoundedRectangle(cornerRadius: LauncherLook.radius(13, 4)))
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
