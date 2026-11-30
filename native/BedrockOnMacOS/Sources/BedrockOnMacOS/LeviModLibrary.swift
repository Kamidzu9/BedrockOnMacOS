import AppKit
import SwiftUI

/// the LeviMC mod catalogue's Windows client mods for one build (enhancement-mod-library)
struct LeviModLibraryData: Decodable {
    struct Installed: Decodable {
        let folder: String
        var version: String? = nil
        var latest: String? = nil
        var updateAvailable: Bool? = nil
    }
    struct Mod: Decodable, Identifiable {
        let id: String
        let name: String
        let description: String
        var owner: String? = nil
        var logo: String? = nil
        var tags: [String] = []
        var stars: Int? = nil
        var downloads: Int? = nil
        var url: String? = nil
        /// the LeviLamina range of its newest version
        var leviLamina: String? = nil
        var gameVersions: [String]? = nil
        var requires: [String]? = nil
        /// fits: it works with the installed LeviLamina; switch: with another LeviLamina for this build
        /// (loaderVersions); older: an earlier version may fit; other: made for other builds
        let fits: String
        var loaderVersions: [String]? = nil
        var installed: Installed? = nil
    }
    var leviLamina: String? = nil
    let gameVersion: String
    let mods: [Mod]
    var url: String? = nil
    var error: String? = nil
}

/// Browse and install LeviLamina client mods from levimc.org's catalogue, on the LeviLamina enhancement's page
struct LeviModLibrary: View {
    @EnvironmentObject private var model: LauncherModel
    /// LeviLamina is installed on this build (the library installs into its mods folder)
    let loaderInstalled: Bool
    let canChange: Bool
    /// reloads the list (the page's Try again)
    let retry: Int
    let install: (LeviModLibraryData.Mod) -> Void
    /// switch LeviLamina to a release a mod needs (asks first)
    let switchLoader: (String) -> Void
    @State private var library: LeviModLibraryData?
    @State private var message: String?
    @State private var query = ""
    @State private var showAll = false
    @State private var limit = 12
    private var key: String { model.selectedProfileID + "|" + model.engine + "|" + model.selectedPath + "|\(model.busy)|\(loaderInstalled)|\(retry)" }

    private var shown: [LeviModLibraryData.Mod] {
        let words = query.lowercased().split(separator: " ").map(String.init)
        return (library?.mods ?? []).filter { mod in
            (showAll || mod.fits != "other" || mod.installed != nil) && words.allSatisfy { word in
                ([mod.name, mod.description, mod.owner ?? ""] + mod.tags).contains { $0.lowercased().contains(word) }
            }
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            if !loaderInstalled {
                LauncherNote("Install LeviLamina for this build to add mods from the LeviMC library.")
            } else {
                HStack(spacing: 10) {
                    HStack(spacing: 10) {
                        Image(systemName: "magnifyingglass").foregroundStyle(LauncherTheme.muted)
                        TextField("Search LeviMC mods", text: $query).textFieldStyle(.plain).font(.system(size: 12))
                            .accessibilityLabel("Search the mod library")
                        if !query.isEmpty {
                            Button { query = "" } label: { Image(systemName: "xmark.circle.fill") }
                                .buttonStyle(.plain).accessibilityLabel("Clear search")
                        }
                    }.padding(13).background(LauncherTheme.surface, in: RoundedRectangle(cornerRadius: LauncherLook.radius(13, 4)))
                    LauncherMenu(title: "", value: showAll ? "All client mods" : "For this build", compact: true) {
                        LauncherMenuOption("For this build", selected: !showAll) { showAll = false }
                        LauncherMenuOption("All client mods", selected: showAll) { showAll = true }
                    }.frame(width: 160).accessibilityLabel("Which mods to show")
                }
                if let message {
                    LauncherNote("Couldn’t load the mod library: " + message)
                } else if library == nil {
                    HStack(spacing: 8) { ProgressView().controlSize(.small); LauncherNote("Loading the LeviMC mod library…") }
                        .padding(.vertical, 12)
                } else if shown.isEmpty {
                    LauncherNote(query.isEmpty ? "No mods in the library are made for this build yet." : "No mods match “\(query)”.")
                } else {
                    VStack(spacing: 8) {
                        ForEach(shown.prefix(limit)) { row($0) }
                    }
                    if shown.count > limit {
                        Button { limit += 12 } label: {
                            Label("Show more (\(shown.count - limit))", systemImage: "chevron.down").font(.system(size: 11, weight: .semibold))
                        }.buttonStyle(.plain).foregroundStyle(LauncherTheme.mint)
                    }
                }
                if let error = library?.error {
                    LauncherNote("Couldn’t refresh the library (\(error)). Showing the copy from earlier.")
                }
                LauncherNote("From levimc.org. Mods download from their own GitHub releases and are checked against GitHub’s SHA-256; mods they need are installed with them. A mod runs with full access to the game: install mods you trust.")
            }
        }
        .task(id: key) {
            guard loaderInstalled, !model.busy, model.selectedBuild != nil else { return }
            let current = key
            do {
                let next = try await model.request(["enhancement-mod-library", "--game-dir", model.selectedPath], as: LeviModLibraryData.self)
                try Task.checkCancellation()
                guard current == key else { return }
                library = next; message = nil
            } catch {
                guard !Task.isCancelled, current == key else { return }
                if library == nil { message = error.localizedDescription }
            }
        }
        .onChange(of: model.selectedPath) { library = nil; message = nil; limit = 12 }
        .onChange(of: query) { limit = 12 }
    }

    /// a mod's card: its logo, name, description and stats, how it fits this build, then its action and its page,
    /// all centred on the card's middle line
    private func row(_ mod: LeviModLibraryData.Mod) -> some View {
        HStack(alignment: .center, spacing: 14) {
            ModLibraryLogo(url: mod.logo).frame(width: 52, height: 52)
                .clipShape(RoundedRectangle(cornerRadius: LauncherLook.radius(12, 4)))
            VStack(alignment: .leading, spacing: 5) {
                HStack(alignment: .firstTextBaseline, spacing: 6) {
                    Text(mod.name).font(.system(size: 13, weight: .bold)).lineLimit(1)
                    if let owner = mod.owner {
                        Text(owner).font(.system(size: 10)).foregroundStyle(LauncherTheme.muted).lineLimit(1)
                    }
                }
                Text(mod.description).font(.system(size: 11)).foregroundStyle(LauncherTheme.muted)
                    .lineLimit(2).fixedSize(horizontal: false, vertical: true)
                HStack(spacing: 12) {
                    if let stars = mod.stars, stars > 0 { meta("star.fill", "\(stars)") }
                    if let downloads = mod.downloads, downloads > 0 { meta("arrow.down.circle.fill", Self.count(downloads)) }
                    if !mod.tags.isEmpty { meta("tag.fill", mod.tags.prefix(2).joined(separator: ", ")) }
                }
                HStack(spacing: 5) {
                    Circle().fill(mod.fits == "fits" ? LauncherTheme.mint : LauncherTheme.muted.opacity(0.7)).frame(width: 6, height: 6)
                    Text(stateNote(mod)).font(.system(size: 10, weight: .medium))
                        .foregroundStyle(mod.fits == "fits" ? LauncherTheme.mint : LauncherTheme.muted).lineLimit(1)
                }.help(mod.leviLamina.map { "Its newest version needs LeviLamina " + $0 } ?? "")
            }.frame(maxWidth: .infinity, alignment: .leading)
            HStack(spacing: 8) {
                action(mod)
                if let page = mod.url.flatMap(URL.init(string:)), page.scheme == "https", page.host == "levimc.org" {
                    Button { NSWorkspace.shared.open(page) } label: { Image(systemName: "arrow.up.forward.square") }
                        .buttonStyle(LauncherIconButtonStyle())
                        .help("Open " + mod.name + " on levimc.org").accessibilityLabel("Open " + mod.name + " on levimc.org")
                }
            }.fixedSize()
        }.padding(14).frame(maxWidth: .infinity, alignment: .leading)
            .background(LauncherTheme.surface, in: RoundedRectangle(cornerRadius: LauncherLook.radius(15, 4)))
            .overlay(RoundedRectangle(cornerRadius: LauncherLook.radius(15, 4)).strokeBorder(LauncherTheme.text.opacity(0.04)))
            .accessibilityElement(children: .contain)
    }

    /// one of a card's stats: a small icon centred on its text
    private func meta(_ symbol: String, _ text: String) -> some View {
        HStack(alignment: .center, spacing: 4) {
            Image(systemName: symbol).font(.system(size: 8, weight: .semibold)).frame(width: 10)
            Text(text).lineLimit(1)
        }.font(.system(size: 10, weight: .semibold)).foregroundStyle(LauncherTheme.muted)
    }

    @ViewBuilder private func action(_ mod: LeviModLibraryData.Mod) -> some View {
        if let installed = mod.installed {
            if installed.updateAvailable == true, let latest = installed.latest {
                Button { install(mod) } label: { Label("UPDATE TO \(latest)", systemImage: "arrow.down.circle.fill").frame(height: Self.labelHeight) }
                    .buttonStyle(MintButtonStyle()).disabled(!canChange)
            } else {
                Label("INSTALLED", systemImage: "checkmark.circle.fill").font(.system(size: 10, weight: .heavy)).tracking(0.6)
                    .foregroundStyle(LauncherTheme.mint).padding(.horizontal, 6).frame(height: 38)
                    .help(installed.version.map { mod.name + " " + $0 + " is installed" } ?? "")
            }
        } else if mod.fits == "switch", let loader = mod.loaderVersions?.first {
            Button { switchLoader(loader) } label: { Label("USE \(loader)", systemImage: "arrow.triangle.2.circlepath").frame(height: Self.labelHeight) }
                .buttonStyle(MintButtonStyle()).disabled(!canChange)
                .help("Switch LeviLamina to \(loader), which \(mod.name) needs. Your other mods stay installed; check they support it too.")
        } else if mod.fits == "fits" || mod.fits == "older" {
            Button { install(mod) } label: { Label("INSTALL", systemImage: "arrow.down.circle.fill").frame(height: Self.labelHeight) }
                .buttonStyle(MintButtonStyle()).disabled(!canChange)
        } else {
            Text("NOT FOR THIS BUILD").font(.system(size: 9, weight: .heavy)).tracking(0.8)
                .foregroundStyle(LauncherTheme.muted).padding(.horizontal, 6).frame(height: 38)
        }
    }
    /// a mint button's label height: with its 9-point padding the button is 38 points, as tall as the icon buttons
    private static let labelHeight: CGFloat = 20

    private func stateNote(_ mod: LeviModLibraryData.Mod) -> String {
        let loader = library?.leviLamina ?? "the installed version"
        switch mod.fits {
        case "fits": return "Works with LeviLamina \(loader)" + (mod.requires?.isEmpty == false ? " · installs what it needs" : "")
        case "switch": return "Needs LeviLamina \(mod.loaderVersions?.first ?? "") · you have \(loader)"
        case "older": return "Its newest version needs another LeviLamina; Blockintosh installs the newest one that works with \(loader)"
        default: return "Made for Minecraft " + (mod.gameVersions?.first ?? "another version")
        }
    }

    private static func count(_ value: Int) -> String {
        value >= 1_000_000 ? String(format: "%.1fM", Double(value) / 1_000_000) :
            value >= 1000 ? String(format: "%.1fk", Double(value) / 1000) : String(value)
    }
}

/// a catalogue mod's logo, only from levimc.org or a GitHub repository's files
private struct ModLibraryLogo: View {
    let url: String?
    private var imageURL: URL? {
        guard let url, let parsed = URL(string: url), parsed.scheme == "https", parsed.user == nil, parsed.password == nil,
              let host = parsed.host, ["levimc.org", "raw.githubusercontent.com"].contains(host) else { return nil }
        return parsed
    }
    var body: some View {
        AsyncImage(url: imageURL) { phase in
            if let image = phase.image {
                image.resizable().scaledToFill()
            } else {
                ZStack {
                    LauncherTheme.text.opacity(0.035)
                    Image(systemName: "puzzlepiece.extension").font(.system(size: 17)).foregroundStyle(LauncherTheme.mint)
                }
            }
        }.accessibilityHidden(true).allowsHitTesting(false)
    }
}
