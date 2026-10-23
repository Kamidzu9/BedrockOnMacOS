import Foundation

@main struct LauncherInstallationProbe {
    static func main() throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("blockintosh-installation-" + UUID().uuidString)
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: root) }
        func fixture(_ folder: String, name: String = "Blockintosh-0.6.5-build52.app", identifier: String = "dev.bedrockonmacos.launcher") throws -> Bundle {
            let url = root.appendingPathComponent(folder).appendingPathComponent(name)
            try FileManager.default.createDirectory(at: url.appendingPathComponent("Contents"), withIntermediateDirectories: true)
            let info = ["CFBundleIdentifier": identifier, "CFBundleName": "Blockintosh", "CFBundleVersion": "55", "CFBundlePackageType": "APPL", "BlockintoshCanonicalAppName": "Blockintosh.app"]
            try PropertyListSerialization.data(fromPropertyList: info, format: .xml, options: 0).write(to: url.appendingPathComponent("Contents/Info.plist"))
            return Bundle(url: url)!
        }
        let app = try fixture("success")
        let original = app.bundleURL
        let bookmark = try original.bookmarkData(options: .suitableForBookmarkFile, includingResourceValuesForKeys: nil, relativeTo: nil)
        var launched: URL?
        let result = LauncherInstallation.migrateIfNeeded(bundle: app) { url in
            launched = url
            precondition(FileManager.default.fileExists(atPath: url.appendingPathComponent("Contents/Info.plist").path))
        }
        guard case .relaunched = result else { fatalError("Expected migration") }
        precondition(launched?.lastPathComponent == "Blockintosh.app")
        precondition(!FileManager.default.fileExists(atPath: original.path))
        var stale = false
        let resolved = try URL(resolvingBookmarkData: bookmark, options: [.withoutUI, .withoutMounting], relativeTo: nil, bookmarkDataIsStale: &stale)
        precondition(resolved.standardizedFileURL == launched!.standardizedFileURL, "Finder/Dock file bookmarks must follow the renamed bundle")

        // Sparkle's replacement can invalidate the old file identity. Dock
        // records also contain the old URL, which must be repointed explicitly.
        final class DockDefaults: UserDefaults {
            var values: [Any] = []
            var writes = 0
            override func array(forKey key: String) -> [Any]? { values }
            override func set(_ value: Any?, forKey key: String) {
                precondition(key == "persistent-apps")
                values = value as! [Any]; writes += 1
            }
            override func synchronize() -> Bool { true }
        }
        let dock = DockDefaults(suiteName: "installation-probe")!
        let unrelated: [String: Any] = ["GUID": 8, "tile-data": ["file-data": ["_CFURLString": "file:///Applications/Other.app/"]]]
        dock.values = [["GUID": 7, "tile-type": "file-tile", "tile-data": ["file-data": ["_CFURLString": original.absoluteString], "book": Data("obsolete identity".utf8)]], unrelated]
        LauncherInstallation.retargetDockItems(from: original, to: launched!, defaults: dock)
        precondition(dock.writes == 1 && dock.values.count == 2)
        let first = dock.values[0] as! [String: Any]
        let tile = first["tile-data"] as! [String: Any]
        let file = tile["file-data"] as! [String: Any]
        precondition(first["GUID"] as? Int == 7 && file["_CFURLString"] as? String == launched!.absoluteString)
        let repaired = try URL(resolvingBookmarkData: tile["book"] as! Data, options: [.withoutUI, .withoutMounting], relativeTo: nil, bookmarkDataIsStale: &stale)
        precondition(repaired.standardizedFileURL == launched!.standardizedFileURL)
        precondition(NSDictionary(dictionary: dock.values[1] as! [String: Any]).isEqual(to: unrelated))
        LauncherInstallation.retargetDockItems(from: original, to: launched!, defaults: dock)
        precondition(dock.writes == 1, "No writes when no Dock URL matches")

        let collision = try fixture("collision")
        let existing = collision.bundleURL.deletingLastPathComponent().appendingPathComponent("Blockintosh.app")
        try FileManager.default.createDirectory(at: existing, withIntermediateDirectories: true)
        let keep = existing.appendingPathComponent("keep")
        try Data("existing app".utf8).write(to: keep)
        guard case .failed = LauncherInstallation.migrateIfNeeded(bundle: collision, relaunch: { _ in fatalError("Must not launch on collision") }) else { fatalError("Expected collision") }
        let existingContents = try String(contentsOf: keep, encoding: .utf8)
        precondition(existingContents == "existing app")
        precondition(FileManager.default.fileExists(atPath: collision.bundleURL.path))

        let rollback = try fixture("rollback")
        guard case .failed = LauncherInstallation.migrateIfNeeded(bundle: rollback, relaunch: { _ in throw CocoaError(.executableNotLoadable) }) else { fatalError("Expected rollback") }
        precondition(FileManager.default.fileExists(atPath: rollback.bundleURL.path))
        for (folder, name, identifier) in [("canonical", "Blockintosh.app", "dev.bedrockonmacos.launcher"),
                                            ("custom", "My Launcher.app", "dev.bedrockonmacos.launcher"),
                                            ("debug", "Blockintosh-0.6.5-build52.app", "dev.bedrockonmacos.launcher.debug")] {
            let app = try fixture(folder, name: name, identifier: identifier)
            guard case .unchanged = LauncherInstallation.migrateIfNeeded(bundle: app, relaunch: { _ in fatalError("Unexpected relaunch") }) else { fatalError("Expected unchanged") }
        }
        let shortcut = try fixture("shortcut")
        let resources = shortcut.bundleURL.appendingPathComponent("Contents/Resources")
        try FileManager.default.createDirectory(at: resources, withIntermediateDirectories: true)
        try Data().write(to: resources.appendingPathComponent("DirectLaunch.plist"))
        guard case .unchanged = LauncherInstallation.migrateIfNeeded(bundle: shortcut, relaunch: { _ in fatalError("Unexpected shortcut relaunch") }) else { fatalError("Expected shortcut unchanged") }
        print("Installation migration checks passed: build-52 filename, Dock URL/bookmark repair, unrelated tiles retained, collision, rollback, canonical/custom/debug names and direct shortcuts")
    }
}
