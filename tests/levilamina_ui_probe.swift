import AppKit
import SwiftUI

// Renders the LeviLamina mod library and the classic look's game pages with a fixture backend, in both looks.
// Compile with the launcher sources except BedrockOnMacOSApp.swift (as tests/dungeons_mods_probe.swift), and copy
// Sources/BedrockOnMacOS/Resources beside the binary for the game art. Nothing is installed; mod logos load from
// GitHub. Previews go to artifacts/levilamina-ui-preview. The look is set in the probe's own defaults domain.
@main struct LeviLaminaUIProbe {
    @MainActor static func main() async throws {
        _ = NSApplication.shared
        let defaults = UserDefaults.standard
        defaults.set(false, forKey: WallpaperAccess.enabledKey)   // the art, not a desktop snapshot
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: folder.appendingPathComponent("scripts"), withIntermediateDirectories: true)
        let script = #"""
        import json, sys
        args = sys.argv[1:]
        command = next((a for a in args if a in ('enhancement-mod-library', 'dungeons-status', 'dungeons-stats')), '')
        def mod(name, owner, description, fits, ll, stars, downloads, tags, installed=None, loaders=()):
            return {'id': 'github.com/%s/%s' % (owner, name), 'name': name, 'description': description, 'owner': owner,
                    'logo': 'https://raw.githubusercontent.com/LiteLDev/Arke/refs/heads/main/assets/ARKE_logo.png' if name == 'Arke' else None,
                    'tags': tags, 'stars': stars, 'downloads': downloads, 'url': 'https://levimc.org/mods/github.com/%s/%s/' % (owner, name),
                    'leviLamina': ll, 'gameVersions': ['1.26.60'], 'requires': [], 'fits': fits, 'loaderVersions': list(loaders),
                    'installed': installed}
        if command == 'enhancement-mod-library':
            print(json.dumps({'leviLamina': '26.60.5', 'gameVersion': '1.26.60.5', 'error': None, 'mods': [
                mod('Arke', 'LiteLDev', "Runs Java Edition shader packs written for Iris and OptiFine on Bedrock's Direct3D 12 renderer",
                    'switch', '>26.60.8 <26.61.0', 113, 13285, ['visual', 'shader'], loaders=['26.60.12']),
                mod('SplitScreenMod', 'SnakyWarrior', 'Local split-screen for Minecraft Bedrock on Windows: up to 4 players, one controller each.',
                    'fits', '>=26.60.5 <26.61.0', 41, 2210, ['game-mechanics', 'utility']),
                mod('LeviOptimize', 'LiteLDev', 'A performance optimization plugin for Minecraft Bedrock.', 'fits', '26.60.*', 88, 5400, [],
                    installed={'folder': 'LeviOptimize', 'version': '0.17.0', 'latest': '0.18.0', 'updateAvailable': True}),
                mod('JavaChat', 'sh-ayu', 'Java Edition style chat for Bedrock.', 'fits', '26.60.*', 12, 800, ['hud'],
                    installed={'folder': 'JavaChat', 'version': '1.2.2', 'latest': '1.2.2', 'updateAvailable': False}),
                mod('OptiPiston', 'someone', 'Faster pistons.', 'other', '26.10.*', 3, 90, ['optimization'])]}))
        elif command == 'dungeons-stats':
            game = args[args.index('--game') + 1]
            if game == 'legends':
                print(json.dumps({'source': 'steam', 'steam': {'minutes': 312, 'lastPlayed': '2026-10-02T18:00:00+00:00'},
                    'xbox': {'state': 'ready', 'lastPlayed': '2026-11-28T20:15:00Z', 'minutes': 1475,
                             'achievements': {'current': 14, 'total': 50, 'gamerscore': 260, 'totalGamerscore': 1000, 'percent': 28.0},
                             'recent': [{'name': 'Hold the Line', 'description': 'Defend a village from three piglin attacks', 'unlocked': '2026-11-28T20:01:00Z'},
                                        {'name': 'Bridge Builder', 'description': 'Build 25 bridges', 'unlocked': '2026-11-27T19:30:00Z'},
                                        {'name': 'First Light', 'description': 'Finish the prologue', 'unlocked': '2026-11-20T10:00:00Z'},
                                        {'name': 'Allay Ally', 'description': 'Command 50 allays', 'unlocked': '2026-11-18T10:00:00Z'}]}}))
            else:
                print(json.dumps({'source': None, 'steam': None, 'xbox': {'state': 'none', 'message': 'This Xbox account hasn’t played it yet.'}}))
        elif command == 'dungeons-status':
            print(json.dumps({'legends': {'game': 'legends', 'name': 'Minecraft Legends', 'path': '/Applications/Minecraft Legends',
                                          'store': 'store'}, 'dungeons': None, 'dungeons2': None}))
        else:
            print('{}')
        """#
        try script.write(to: folder.appendingPathComponent("scripts/launcher_service.py"), atomically: true, encoding: .utf8)
        let model = LauncherModel(preview: true)
        model.workspace = folder.path
        model.engine = LauncherModel.engineID
        model.installed = [InstalledBuild(path: "/fixture/1.26.60.5", version: "1.26.60.5", edition: "release")]
        model.selectedPath = "/fixture/1.26.60.5"
        let output = URL(fileURLWithPath: "artifacts/levilamina-ui-preview", isDirectory: true)
        try FileManager.default.createDirectory(at: output, withIntermediateDirectories: true)

        func render<Page: View>(_ name: String, classic: Bool, _ page: Page, width: CGFloat, height: CGFloat) async throws {
            defaults.set(classic, forKey: LauncherLook.key)
            let view = page.environmentObject(model)
                .environment(\.colorScheme, .dark).foregroundStyle(LauncherTheme.text)
                .tint(LauncherTheme.mint).buttonStyle(LauncherButtonStyle())
                .frame(width: width, height: height).background(LauncherTheme.content)
            let host = NSHostingView(rootView: view)
            host.appearance = NSAppearance(named: .darkAqua)
            host.frame = NSRect(x: 0, y: 0, width: width, height: height)
            let window = NSWindow(contentRect: host.frame, styleMask: [.borderless], backing: .buffered, defer: false)
            window.isReleasedWhenClosed = false
            window.contentView = host
            window.orderBack(nil)
            defer { window.close() }
            try await Task.sleep(for: .seconds(4))   // the fixture backend, then remote logos
            host.layoutSubtreeIfNeeded()
            let bitmap = host.bitmapImageRepForCachingDisplay(in: host.bounds)!
            host.cacheDisplay(in: host.bounds, to: bitmap)
            try bitmap.representation(using: .png, properties: [:])!.write(to: output.appendingPathComponent(name + ".png"))
        }

        let library = ScrollView {
            LeviModLibrary(loaderInstalled: true, canChange: true, retry: 0, install: { _ in }, switchLoader: { _ in }).padding(24)
        }
        try await render("library-new", classic: false, library, width: 720, height: 700)
        try await render("library-classic", classic: true, library, width: 720, height: 700)
        try await render("classic-legends", classic: true, LauncherView(initialGame: .legends), width: 1280, height: 760)
        try await render("classic-bedrock", classic: true, LauncherView(), width: 1280, height: 760)
        try await render("classic-dungeons2", classic: true, LauncherView(initialGame: .dungeons2), width: 1280, height: 760)
        try await render("new-legends", classic: false, LauncherView(initialGame: .legends), width: 1280, height: 760)
        try await render("new-dungeons2", classic: false, LauncherView(initialGame: .dungeons2), width: 1280, height: 760)
        precondition(model.dungeonsInstalls["legends"]?.store == "store")
        print("Rendered to " + output.path)
    }
}
