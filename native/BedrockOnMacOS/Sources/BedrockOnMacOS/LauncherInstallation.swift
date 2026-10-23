import Foundation
import Darwin

/// Sparkle preserves the old bundle filename. Normalize it on the first
/// updated launch, before the model opens resources or starts backend work.
enum LauncherInstallation {
    enum Outcome {
        case unchanged
        case relaunched
        case failed(String)
    }

    static func migrateIfNeeded(bundle: Bundle = .main,
                                relaunch: (URL) throws -> Void = relaunchApplication) -> Outcome {
        guard bundle.bundleIdentifier == "dev.bedrockonmacos.launcher",
              bundle.object(forInfoDictionaryKey: "BlockintoshCanonicalAppName") as? String == "Blockintosh.app",
              bundle.object(forInfoDictionaryKey: "DirectLaunch") == nil,
              bundle.url(forResource: "DirectLaunch", withExtension: "plist") == nil else { return .unchanged }
        let original = bundle.bundleURL.standardizedFileURL
        let name = original.lastPathComponent
        guard name == "Blockintosh-Beta.app" || name.range(of: #"^Blockintosh-\d+(?:\.\d+){1,3}(?:-beta)?-build\d+(?:\.\d+)*\.app$"#, options: .regularExpression) != nil,
              !original.pathComponents.contains("AppTranslocation") else { return .unchanged }
        let destination = original.deletingLastPathComponent().appendingPathComponent("Blockintosh.app", isDirectory: true)
        do {
            try moveExclusively(original, to: destination)
        } catch {
            return .failed("Blockintosh was updated, but its app filename could not be changed to Blockintosh.app. An existing app is never replaced. You can rename this copy in Finder after quitting. " + error.localizedDescription)
        }
        do {
            try relaunch(destination)
            retargetDockItems(from: original, to: destination)
            return .relaunched
        } catch {
            // Keep this launch usable at its original resource path if Launch
            // Services refuses the new launch. Never replace a racing file.
            do { try moveExclusively(destination, to: original) }
            catch { return .failed("The updated app is at \(destination.path). Open it from Finder to continue.") }
            return .failed("Blockintosh was updated, but automatic renaming could not finish. Its original filename was restored. " + error.localizedDescription)
        }
    }

    /// Sparkle replaces the old bundle, so a Dock bookmark can already be stale
    /// before our rename. Match its recorded URL and renew both representations.
    /// Keep the tile's GUID, position, and every unrelated Dock item unchanged.
    static func retargetDockItems(from original: URL, to destination: URL,
                                  defaults: UserDefaults? = UserDefaults(suiteName: "com.apple.dock")) {
        guard let defaults, var items = defaults.array(forKey: "persistent-apps") as? [[String: Any]] else { return }
        var changed = false
        for index in items.indices {
            guard var tile = items[index]["tile-data"] as? [String: Any],
                  var file = tile["file-data"] as? [String: Any],
                  let path = file["_CFURLString"] as? String,
                  let url = URL(string: path), url.isFileURL,
                  url.standardizedFileURL.path == original.standardizedFileURL.path else { continue }
            file["_CFURLString"] = destination.absoluteString
            file["_CFURLStringType"] = 15
            tile["file-data"] = file
            tile["file-label"] = "Blockintosh"
            // A missing bookmark is preferable to retaining one for a deleted
            // bundle. The recorded file URL remains a valid launch target.
            tile["book"] = try? destination.bookmarkData(options: .suitableForBookmarkFile,
                                                       includingResourceValuesForKeys: nil, relativeTo: nil)
            items[index]["tile-data"] = tile
            changed = true
        }
        guard changed else { return }
        defaults.set(items, forKey: "persistent-apps")
        defaults.synchronize()
    }

    static func moveExclusively(_ source: URL, to destination: URL) throws {
        let result = source.withUnsafeFileSystemRepresentation { sourcePath in
            destination.withUnsafeFileSystemRepresentation { destinationPath in
                renameatx_np(AT_FDCWD, sourcePath!, AT_FDCWD, destinationPath!, UInt32(RENAME_EXCL))
            }
        }
        if result != 0 { throw POSIXError(POSIXErrorCode(rawValue: errno) ?? .EIO) }
    }

    private static func relaunchApplication(_ destination: URL) throws {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/open")
        var arguments = ["-n", destination.path]
        // Retain an explicitly isolated data directory across the extra launch
        // (used by packaged-app verification and portable test installations).
        if let data = ProcessInfo.processInfo.environment["BOM_DATA_DIR"] { arguments += ["--env", "BOM_DATA_DIR=" + data] }
        process.arguments = arguments + ["--args"] + ProcessInfo.processInfo.arguments.dropFirst().filter { !$0.hasPrefix("-psn_") }
        try process.run()
        process.waitUntilExit()
        guard process.terminationStatus == 0 else { throw POSIXError(.EIO) }
    }
}
