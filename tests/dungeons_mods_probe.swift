import AppKit
import SwiftUI

// Renders the Minecraft Dungeons and Dungeons II Mods tabs with a fixture backend. Compile with the launcher sources
// except BedrockOnMacOSApp.swift (docs/dungeons.md, Mods). Nothing is downloaded or installed; remote artwork loads
// from the catalog's image hosts. Previews go to artifacts/dungeons-mods-preview.
@main struct DungeonsModsProbe {
    @MainActor static func main() async throws {
        _ = NSApplication.shared
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: folder.appendingPathComponent("scripts"), withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        let script = #"""
        import json, sys
        args = sys.argv[1:]
        command = next(a for a in args if a.startswith(('dungeons-', 'nexus-')))
        game = args[args.index('--game') + 1] if '--game' in args else None
        art = 'https://staticdelivery.nexusmods.com/mods/10391/images/thumbnails/2/2-1791690869-1832305338.png'
        if command == 'dungeons-mods-search':
            if game == 'dungeons':
                sys.exit("Blockintosh's CurseForge proxy can't search Minecraft Dungeons mods yet. Its update is waiting to be deployed.")
            print(json.dumps({'total': 140, 'pageSize': 20, 'results': [
                {'id': i, 'name': n, 'summary': s, 'author': 'ewanhowell5195', 'thumbnailUrl': art, 'downloads': d}
                for i, n, s, d in ((2, 'Blueprint Loader', 'Install blueprint mods for Minecraft Dungeons II.', 52349),
                                   (9, 'Custom Skin Loader', 'Replace the skins and capes with your own PNGs!', 24145),
                                   (11, 'WASD Controls', 'Move with WASD instead of clicking.', 18000),
                                   (3, 'Uncapped Cutscenes', 'Cutscenes at your frame rate.', 9000))]}))
        elif command == 'dungeons-mods-installed':
            mods = [{'id': 'nexus-2-189', 'path': '/tmp/x', 'provider': 'nexus', 'project': 2, 'file': 189,
                     'name': 'Blueprint Loader', 'version': '2.7', 'thumbnailUrl': art,
                     'files': ['BlueprintLoader/BlueprintLoader_P.pak'], 'size': 48213, 'complete': True}] if game == 'dungeons2' else []
            folder = [{'id': 'game-' + n, 'path': '/tmp/' + n, 'provider': 'game', 'name': label, 'files': [n + '/' + n + '_P.pak'],
                       'size': size, 'complete': True}
                      for n, label, size in (('CustomSkinLoader', 'Custom Skin Loader', 10576455),
                                             ('ThirdPersonCam', 'Third Person Cam', 1031236),
                                             ('WASDControls', 'WASD Controls', 75137))] if game == 'dungeons2' else []
            print(json.dumps({'mods': mods, 'gameFolder': folder, 'running': False}))
        elif command == 'nexus-account':
            print(json.dumps({'configured': True, 'name': 'Player', 'premium': False}))
        elif command == 'dungeons-mods-detail':
            print(json.dumps({'id': 9, 'name': 'Custom Skin Loader', 'summary': 'Replace the skins and capes with your own PNGs!',
                'authors': ['ewanhowell5195'], 'description': 'Custom Skin Loader\n\nReplace Minecraft Dungeons II skins and capes with your own PNGs. Drop a PNG in the skins folder and it shows up in game.',
                'descriptionError': None, 'logoUrl': art, 'screenshots': [{'id': 0, 'url': art.replace('thumbnails/', ''), 'title': ''}],
                'categories': ['Skins'], 'downloadCount': 24145, 'endorsements': 122, 'dateModified': '2026-10-12T02:50:05Z',
                'version': '1.4', 'distributionAllowed': True, 'websiteUrl': 'https://www.nexusmods.com/minecraftdungeons2/mods/9',
                'requirements': [{'name': 'Blueprint Loader', 'notes': '', 'project': 2}]}))
        elif command == 'dungeons-mods-files':
            print(json.dumps({'files': [
                {'id': 456, 'name': 'Custom Skin Loader', 'version': '1.4', 'format': 'ZIP', 'size': 2139462,
                 'date': '2026-10-12T02:50:05+00:00', 'label': 'Main', 'description': 'Fixed glowing skin pixels.',
                 'installable': True, 'websiteUrl': 'https://www.nexusmods.com/minecraftdungeons2/mods/9?tab=files&file_id=456&nmm=1'},
                {'id': 457, 'name': 'Example skins', 'version': '1.0', 'format': 'EXE', 'size': 1000, 'label': 'Optional',
                 'description': '', 'installable': False, 'note': "Installers (exe) aren't mods Blockintosh can add"}],
                'websiteUrl': 'https://www.nexusmods.com/minecraftdungeons2/mods/9', 'distributionAllowed': True,
                'hasNext': False, 'download': 'website', 'account': {'configured': True, 'name': 'Player', 'premium': False}}))
        else:
            print('{}')
        """#
        try script.write(to: folder.appendingPathComponent("scripts/launcher_service.py"), atomically: true, encoding: .utf8)
        let model = LauncherModel(preview: true)
        model.workspace = folder.path
        model.engine = LauncherModel.engineID
        let output = URL(fileURLWithPath: "artifacts/dungeons-mods-preview", isDirectory: true)
        try FileManager.default.createDirectory(at: output, withIntermediateDirectories: true)

        func render<Page: View>(_ name: String, _ page: Page, width: CGFloat = 1100, height: CGFloat = 760) async throws {
            let view = page.environmentObject(model)
                .environment(\.colorScheme, .dark).foregroundStyle(LauncherTheme.text)
                .tint(LauncherTheme.mint).buttonStyle(LauncherButtonStyle())
                .frame(width: width, height: height).background(LauncherTheme.content)
            let host = NSHostingView(rootView: view)
            host.frame = NSRect(x: 0, y: 0, width: width, height: height)
            let window = NSWindow(contentRect: host.frame, styleMask: [.borderless], backing: .buffered, defer: false)
            window.isReleasedWhenClosed = false
            window.contentView = host
            window.orderBack(nil)
            defer { window.close() }
            try await Task.sleep(for: .seconds(4))   // the fixture backend, then remote artwork
            host.layoutSubtreeIfNeeded()
            let bitmap = host.bitmapImageRepForCachingDisplay(in: host.bounds)!
            host.cacheDisplay(in: host.bounds, to: bitmap)
            try bitmap.representation(using: .png, properties: [:])!.write(to: output.appendingPathComponent(name + ".png"))
        }

        let project = DungeonsModProject(id: 9, name: "Custom Skin Loader", summary: "Replace the skins and capes with your own PNGs!",
                                         author: "ewanhowell5195")
        try await render("dungeons2-discover", DungeonsModsPage(game: .dungeons2))
        try await render("dungeons2-installed", DungeonsModsPage(game: .dungeons2, installedTab: true))
        try await render("dungeons2-detail", DungeonsModsPage(game: .dungeons2, selected: project))
        try await render("dungeons-discover", DungeonsModsPage(game: .dungeons), width: 960, height: 660)
        precondition(model.dungeonsMods["dungeons2"]?.first?.name == "Blueprint Loader")
        precondition(model.nexusAccount?.name == "Player")
        precondition(model.dungeonsGameFolderMods["dungeons2"]?.count == 3)
        print("Rendered to " + output.path)
    }
}
