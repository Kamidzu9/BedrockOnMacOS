import SwiftUI

struct AccountsPage: View {
    @EnvironmentObject var model: LauncherModel
    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 24) {
                Text("Your accounts. Every profile.").font(.system(size: 30, weight: .bold, design: .rounded))
                Text("Add Xbox accounts once, choose the account to play with, and use it across your profiles.")
                    .foregroundStyle(.secondary)
                HStack {
                    Button { model.signInXbox() } label: { Label("Add Xbox account", systemImage: "person.crop.circle.badge.plus") }
                        .buttonStyle(.borderedProminent).disabled(!model.canOperate)
                    Button("Play offline") { model.selectAccount("offline") }.disabled(!model.canOperate)
                    Spacer()
                    Text(model.globalAccount.map { "Selected: " + $0.name } ?? "Global selection: Offline")
                        .font(.caption).foregroundStyle(.secondary)
                }
                if model.xboxSigningIn {
                    GroupBox("Microsoft sign-in") {
                        VStack(alignment: .leading, spacing: 14) {
                            Text(model.xboxMessage)
                            if let code = model.xboxCode {
                                Text(code).font(.system(size: 26, weight: .bold, design: .monospaced)).textSelection(.enabled)
                                HStack {
                                    Button("Copy code", action: model.copyXboxCode)
                                    Button("Open Microsoft sign-in", action: model.openXboxSignIn).buttonStyle(.borderedProminent)
                                }
                                if let deadline = model.xboxExpires {
                                    Text("Code expires at " + deadline.formatted(date: .omitted, time: .shortened)).font(.caption).foregroundStyle(.secondary)
                                }
                            } else { ProgressView().controlSize(.small) }
                            Button("Cancel sign-in", action: model.cancelXboxSignIn)
                        }.padding(14).frame(maxWidth: .infinity, alignment: .leading)
                    }
                } else if !model.xboxMessage.isEmpty {
                    Text(model.xboxMessage).font(.caption).foregroundStyle(.secondary)
                }
                if model.accounts.isEmpty {
                    ContentUnavailableView("Add your first Xbox account", systemImage: "person.crop.circle", description: Text("Your gamertag stays visible after restarting the launcher. Credentials are kept in macOS Keychain."))
                }
                ForEach(model.accounts) { account in
                    GroupBox {
                        VStack(alignment: .leading, spacing: 14) {
                            HStack(spacing: 14) {
                                Image(systemName: "person.crop.circle.fill").font(.system(size: 36)).foregroundStyle(.mint)
                                VStack(alignment: .leading, spacing: 4) {
                                    Text(account.name).font(.headline)
                                    Text(account.linked ? "Xbox account saved" : "Xbox sign-in needed").font(.caption).foregroundStyle(.secondary)
                                }
                                Spacer()
                                if account.id == model.globalAccountID {
                                    Label("Selected globally", systemImage: "checkmark.circle.fill").font(.caption).foregroundStyle(.mint)
                                } else {
                                    Button("Select") { model.selectAccount(account.id) }.disabled(!model.canOperate)
                                }
                            }
                            HStack {
                                Button("Prepare Xbox sign-in") { model.signInXbox(account: account.id) }.disabled(!model.canOperate)
                                Button("Remove Xbox account") { model.removeXboxAccount(account.id) }.disabled(!model.canOperate)
                            }
                            Divider()
                            HStack {
                                Text(account.store.label).font(.caption).foregroundStyle(.secondary)
                                Spacer()
                                Button("Microsoft Store sign-in") { model.signInStore(account: account.id) }.disabled(!model.canOperate)
                            }
                        }.padding(14).frame(maxWidth: .infinity, alignment: .leading)
                    }
                }
                Text("Xbox handles online play. Microsoft Store sign-in handles Minecraft licensing separately; use the same Microsoft account for both. Saved Store credentials do not guarantee a current Minecraft license. Removing Xbox accounts leaves Store credentials and worlds in place.")
                    .font(.caption).foregroundStyle(.secondary)
            }.padding(30)
        }
    }
}
