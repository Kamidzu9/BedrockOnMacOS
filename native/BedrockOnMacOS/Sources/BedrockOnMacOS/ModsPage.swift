import SwiftUI

struct InstalledPack: Codable, Identifiable {
    let id: String
    let path: String
    let name: String
    let version: String
    let kind: String
    let edition: String
    let uuid: String
    let iconPath: String?
    var kindLabel: String {
        switch kind {
        case "behavior_packs", "development_behavior_packs": "Behavior pack"
        case "resource_packs", "development_resource_packs": "Resource pack"
        case "skin_packs": "Skin pack"
        case "world_templates": "World template"
        default: "Pack"
        }
    }
}
struct ContentSnapshot: Decodable {
    let worlds: [SavedWorld]
    let worldActivity: [WorldSaveDay]
    let packs: [InstalledPack]
    let gameSession: GameSessionStatus
}
struct WorldSaveDay: Codable, Identifiable {
    let day: String
    let count: Int
    var id: String { day }
}
struct ModProject: Decodable, Identifiable {
    let id: Int
    let name: String
    let slug: String
    let summary: String
    let author: String
    let thumbnailUrl: String?
}
struct ModSearchResult: Decodable {
    let results: [ModProject]
    let total: Int
}
struct ModFile: Decodable, Identifiable {
    let id: Int
    let displayName: String?
    let fileName: String?
    let fileLength: Int?
    let gameVersions: [String]?
    let isAvailable: Bool?
    var name: String { displayName ?? fileName ?? "File \(id)" }
    var canImport: Bool {
        let ext = ((fileName ?? "") as NSString).pathExtension.lowercased()
        return isAvailable != false && ["zip", "mcaddon", "mcpack", "mcworld", "mctemplate", "mcskin"].contains(ext)
    }
    var format: String { ((fileName ?? "") as NSString).pathExtension.uppercased() }
}
struct ModPagination: Decodable {
    let index: Int
    let resultCount: Int
    let totalCount: Int
}
struct ModFilesResult: Decodable {
    let data: [ModFile]
    let pagination: ModPagination?
    let distributionAllowed: Bool
    let websiteUrl: String?
}

struct ModsPage: View {
    @EnvironmentObject private var model: LauncherModel
    @State private var installedTab = false
    @State private var query = ""
    @State private var kind = "addons"
    @State private var sort = 2
    @State private var page = 0
    @State private var result: ModSearchResult?
    @State private var loading = false
    @State private var message: String?
    @State private var selected: ModProject?
    private var searchKey: String { "\(query)|\(kind)|\(sort)|\(page)|\(installedTab)" }

    var body: some View {
        LauncherPageShell(title: "Add-ons", subtitle: (model.selectedProfile?.name ?? "Default") + " · " + (model.selectedBuild?.edition == "preview" ? "Preview" : "Release")) {
            Button(action: model.importContent) { Label("IMPORT FILE", systemImage: "square.and.arrow.down") }
                .buttonStyle(MintButtonStyle()).disabled(!model.canOperate)
        } content: {
            VStack(alignment: .leading, spacing: 18) {
                HStack {
                    Picker("Library", selection: $installedTab) {
                        Text("CurseForge").tag(false)
                        Text("Installed (\(model.installedPacks.count))").tag(true)
                    }.pickerStyle(.segmented).frame(width: 280)
                    Spacer()
                    if model.busy { ProgressView().controlSize(.small); Text(model.status).font(.system(size: 11)).foregroundStyle(LauncherTheme.muted) }
                }
                if installedTab { installedLibrary }
                else { discover }
            }
        }
        .task(id: searchKey) {
            guard !installedTab else { await model.refreshContent(); return }
            result = nil; message = nil; loading = true
            do {
                try await Task.sleep(for: .milliseconds(350))
                let response = try await model.searchMods(query: query, kind: kind, sort: sort, page: page)
                guard !Task.isCancelled else { return }
                result = response; loading = false
            } catch {
                guard !Task.isCancelled else { return }
                message = error.localizedDescription; loading = false
            }
        }
        .onChange(of: query) { page = 0 }
        .onChange(of: kind) { page = 0 }
        .onChange(of: sort) { page = 0 }
        .sheet(item: $selected) { project in ModFilesSheet(project: project).environmentObject(model) }
    }

    private var discover: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack(spacing: 12) {
                HStack {
                    Image(systemName: "magnifyingglass").foregroundStyle(LauncherTheme.muted)
                    TextField("Search Bedrock content", text: $query).textFieldStyle(.plain)
                }.padding(11).background(LauncherTheme.surface, in: RoundedRectangle(cornerRadius: 12))
                Picker("Content", selection: $kind) {
                    Text("Addons").tag("addons"); Text("Maps").tag("maps")
                    Text("Textures").tag("texturepacks"); Text("Scripts").tag("scripts"); Text("Skins").tag("skins")
                }.frame(width: 125)
                Picker("Sort", selection: $sort) {
                    Text("Popular").tag(2); Text("Updated").tag(3)
                    Text("Downloads").tag(6); Text("Featured").tag(1)
                }.frame(width: 130)
            }
            if loading { ProgressView("Loading CurseForge…").frame(maxWidth: .infinity).padding(40) }
            if let message {
                LauncherNote(message)
                Button("TRY AGAIN") { Task { await retrySearch() } }.disabled(loading)
            }
            if let result {
                if result.results.isEmpty { LauncherEmpty(title: "No results", message: "Try another search or content type.", symbol: "magnifyingglass") }
                LazyVGrid(columns: [GridItem(.adaptive(minimum: 230), spacing: 12)], spacing: 12) {
                    ForEach(result.results) { project in projectCard(project) }
                }
                HStack {
                    Button("PREVIOUS") { page -= 1 }.disabled(page == 0 || loading)
                    Spacer()
                    Text("Page \(page + 1)").font(.system(size: 11)).foregroundStyle(LauncherTheme.muted)
                    Spacer()
                    Button("NEXT") { page += 1 }.disabled((page + 1) * 20 >= result.total || result.results.count < 20 || loading)
                }.padding(.top, 5)
            }
            Text("Packs are enabled in Minecraft’s world settings.").font(.system(size: 11)).foregroundStyle(LauncherTheme.muted)
        }
    }

    private func retrySearch() async {
        message = nil; loading = true
        let key = searchKey
        do {
            let response = try await model.searchMods(query: query, kind: kind, sort: sort, page: page)
            guard key == searchKey else { return }
            result = response; loading = false
        } catch {
            guard key == searchKey else { return }
            message = error.localizedDescription; loading = false
        }
    }

    private func projectCard(_ project: ModProject) -> some View {
        Button { selected = project } label: {
            VStack(alignment: .leading, spacing: 0) {
                ModThumbnail(url: project.thumbnailUrl).frame(height: 124).clipped()
                VStack(alignment: .leading, spacing: 8) {
                    Text(project.name).font(.system(size: 15, weight: .bold)).lineLimit(2).frame(height: 38, alignment: .topLeading)
                    Text(project.author).font(.system(size: 10)).foregroundStyle(LauncherTheme.mint).lineLimit(1)
                    Text(project.summary).font(.system(size: 11)).foregroundStyle(LauncherTheme.muted).lineLimit(2).frame(height: 30, alignment: .topLeading)
                    HStack { Text("VIEW FILES").font(.system(size: 9, weight: .heavy)); Spacer(); Image(systemName: "arrow.up.right") }
                        .foregroundStyle(LauncherTheme.mint).padding(.top, 5)
                }.padding(14).frame(maxWidth: .infinity, alignment: .leading)
            }.background(LauncherTheme.surface).clipShape(RoundedRectangle(cornerRadius: 18))
                .overlay(RoundedRectangle(cornerRadius: 18).strokeBorder(.white.opacity(0.07)))
        }.buttonStyle(.plain)
    }

    private var installedLibrary: some View {
        VStack(alignment: .leading, spacing: 14) {
            if model.installedPacks.isEmpty {
                LauncherEmpty(title: "No installed packs", message: "Import a Bedrock archive or choose a CurseForge file.", symbol: "shippingbox")
            }
            ForEach(model.installedPacks) { pack in
                HStack(spacing: 14) {
                    Group {
                        if let path = pack.iconPath, let image = LauncherImages.load(path) { Image(nsImage: image).resizable().scaledToFit() }
                        else { Image(systemName: "shippingbox").font(.system(size: 24)).foregroundStyle(LauncherTheme.mint) }
                    }.frame(width: 48, height: 48).clipShape(RoundedRectangle(cornerRadius: 10))
                    VStack(alignment: .leading, spacing: 5) {
                        Text(pack.name).font(.system(size: 14, weight: .bold)).lineLimit(1)
                        Text(pack.kindLabel + " · " + pack.version + " · " + (pack.edition == "preview" ? "Preview" : "Release"))
                            .font(.system(size: 11)).foregroundStyle(LauncherTheme.muted)
                    }
                    Spacer()
                    Button("REVEAL") { model.reveal(pack.path) }
                }.padding(14).background(LauncherTheme.surface, in: RoundedRectangle(cornerRadius: 15))
            }
            Text("Detected from pack manifests across this profile’s save folders.").font(.system(size: 11)).foregroundStyle(LauncherTheme.muted)
        }
    }
}

private struct ModThumbnail: View {
    let url: String?
    private var imageURL: URL? {
        guard let url, let parsed = URL(string: url), parsed.scheme == "https",
              let host = parsed.host, host == "forgecdn.net" || host.hasSuffix(".forgecdn.net") else { return nil }
        return parsed
    }
    var body: some View {
        AsyncImage(url: imageURL) { phase in
            if let image = phase.image { image.resizable().scaledToFill() }
            else { ZStack { LauncherTheme.surface; Image(systemName: "shippingbox").font(.system(size: 32)).foregroundStyle(LauncherTheme.mint) } }
        }.accessibilityHidden(true)
    }
}

private struct ModFilesSheet: View {
    @EnvironmentObject private var model: LauncherModel
    @Environment(\.dismiss) private var dismiss
    let project: ModProject
    @State private var result: ModFilesResult?
    @State private var page = 0
    @State private var loading = true
    @State private var message: String?
    @State private var retry = 0
    private var key: String { "\(page):\(retry)" }
    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack(alignment: .top) {
                VStack(alignment: .leading, spacing: 5) {
                    Text(project.name).font(.system(size: 23, weight: .bold))
                    Text(project.author).foregroundStyle(LauncherTheme.muted)
                }
                Spacer()
                Button("DONE") { dismiss() }
            }
            Text("Import into " + (model.selectedProfile?.name ?? "Default") + " · " + (model.selectedBuild?.edition == "preview" ? "Preview" : "Release"))
                .font(.system(size: 12)).foregroundStyle(LauncherTheme.mint)
            ScrollView {
                VStack(alignment: .leading, spacing: 12) {
                    if loading { ProgressView("Loading files…").frame(maxWidth: .infinity).padding(30) }
                    if let message { LauncherNote(message); Button("TRY AGAIN") { retry += 1 } }
                    if let result {
                        if result.data.isEmpty { Text("No files are available.").foregroundStyle(LauncherTheme.muted) }
                        ForEach(result.data) { file in fileRow(file) }
                    }
                }
            }.frame(minHeight: 250)
            HStack {
                Button("PREVIOUS") { page -= 1 }.disabled(page == 0 || loading)
                Text("Page \(page + 1)").font(.system(size: 11)).foregroundStyle(LauncherTheme.muted)
                Button("NEXT") { page += 1 }.disabled(!hasNext || loading)
                Spacer()
                if let website = result?.websiteUrl, let url = URL(string: website) {
                    Link("CURSEFORGE ↗", destination: url).font(.system(size: 10, weight: .bold))
                }
            }
            Text(result?.distributionAllowed == false
                 ? "The author requires downloading from CurseForge. Download the file there, then use Import File."
                 : "Archive contents determine the pack type. Enable imported packs and any required dependencies in Minecraft.")
                .font(.system(size: 11)).foregroundStyle(LauncherTheme.muted)
        }.padding(24).frame(width: 650, height: 570).background(LauncherTheme.surface)
            .task(id: key) {
                loading = true; message = nil; result = nil
                do {
                    let response = try await model.modFiles(project: project.id, page: page)
                    guard !Task.isCancelled else { return }
                    result = response; loading = false
                } catch {
                    guard !Task.isCancelled else { return }
                    message = error.localizedDescription; loading = false
                }
            }
    }
    private var hasNext: Bool {
        guard let result else { return false }
        if let pagination = result.pagination { return pagination.index + pagination.resultCount < pagination.totalCount }
        return result.data.count == 50
    }
    private func fileRow(_ file: ModFile) -> some View {
        HStack(spacing: 14) {
            VStack(alignment: .leading, spacing: 6) {
                Text(file.name).font(.system(size: 13, weight: .semibold)).lineLimit(2)
                Text(file.format + (file.fileLength.map { " · " + ByteCountFormatter.string(fromByteCount: Int64($0), countStyle: .file) } ?? ""))
                    .font(.system(size: 10)).foregroundStyle(LauncherTheme.mint)
                if let versions = file.gameVersions, !versions.isEmpty {
                    Text("Minecraft " + versions.joined(separator: ", ")).font(.system(size: 10)).foregroundStyle(LauncherTheme.muted).lineLimit(2)
                }
            }
            Spacer()
            if result?.distributionAllowed == false, let website = result?.websiteUrl,
               let url = URL(string: website + "/files/\(file.id)") {
                Link("OPEN CURSEFORGE ↗", destination: url).font(.system(size: 10, weight: .bold)).foregroundStyle(LauncherTheme.mint)
            } else {
                Button("INSTALL") { model.installMod(project: project.id, file: file.id, page: page); dismiss() }
                    .buttonStyle(MintButtonStyle()).disabled(!model.canOperate || !file.canImport)
            }
        }.padding(14).background(.black.opacity(0.35), in: RoundedRectangle(cornerRadius: 13))
    }
}
