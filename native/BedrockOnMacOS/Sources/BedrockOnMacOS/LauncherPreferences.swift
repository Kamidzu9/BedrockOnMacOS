import Foundation

enum LauncherPreferences {
    static let diagnosticMigration = "normalLauncherPreferencesImported.v1"
    static let inheritedKeys = [
        "onboardingCompleted.v1", "profile", "engine", "selectedBuildPath",
        "metalHUD", "verboseLogging", "discordPresence", "discordShowLauncher", "discordShareActivity"
    ]

    // Copy only missing launcher choices. Accounts, secrets, graphics settings
    // and profiles already use shared storage and must not be copied or reset.
    static func diagnosticAdditions(existing: [String: Any], normal: [String: Any]) -> [String: Any] {
        guard existing[diagnosticMigration] as? Bool != true, !normal.isEmpty else { return [:] }
        var additions: [String: Any] = [diagnosticMigration: true]
        for key in inheritedKeys where existing[key] == nil {
            if let value = normal[key] { additions[key] = value }
        }
        return additions
    }

    static func importNormalChoices(bundle: Bundle = .main, defaults: UserDefaults = .standard) {
        guard bundle.object(forInfoDictionaryKey: "BlockintoshDiagnosticBuild") as? Bool == true,
              let domain = bundle.bundleIdentifier else { return }
        let additions = diagnosticAdditions(
            existing: defaults.persistentDomain(forName: domain) ?? [:],
            normal: defaults.persistentDomain(forName: "dev.bedrockonmacos.launcher") ?? [:])
        for (key, value) in additions { defaults.set(value, forKey: key) }
    }
}
