import Foundation

private final class MemoryDefaults: UserDefaults {
    private var values: [String: Any] = [:]
    override func dictionary(forKey defaultName: String) -> [String: Any]? { values[defaultName] as? [String: Any] }
    override func set(_ value: Any?, forKey defaultName: String) { values[defaultName] = value }
}

@main struct LauncherPreferencesProbe {
    static func main() {
        let original: [String: Any] = [
            "profile": "existing-profile", "onboardingCompleted.v1": true,
            "engine": "gamehub-x64", "selectedBuildPath": "/fixture/existing-game",
            "metalHUD": false, "discordPresence": false,
            "workspace": "/old/development/checkout", "advancedFreezeDiagnostics": true,
            "credential": "must not copy"
        ]
        let copy = LauncherPreferences.diagnosticAdditions(existing: [:], normal: original)
        precondition(copy["profile"] as? String == "existing-profile")
        precondition(copy["onboardingCompleted.v1"] as? Bool == true)
        precondition(copy["metalHUD"] as? Bool == false)
        precondition(copy["workspace"] == nil && copy["credential"] == nil)
        precondition(copy["advancedFreezeDiagnostics"] == nil)
        let chosen: [String: Any] = ["profile": "debug-choice", "onboardingCompleted.v1": false]
        let missing = LauncherPreferences.diagnosticAdditions(existing: chosen, normal: original)
        precondition(missing["profile"] == nil && missing["onboardingCompleted.v1"] == nil)
        precondition(missing["selectedBuildPath"] as? String == "/fixture/existing-game")
        precondition(LauncherPreferences.diagnosticAdditions(existing: copy, normal: original).isEmpty)
        // Reset keeps this marker: an old normal preference must not undo reset.
        precondition(LauncherPreferences.diagnosticAdditions(
            existing: [LauncherPreferences.diagnosticMigration: true], normal: original).isEmpty)
        precondition(LauncherPreferences.diagnosticAdditions(existing: [:], normal: [:]).isEmpty)
        let defaults = MemoryDefaults()
        precondition(LauncherPreferences.buildPath(for: "default", fallback: "/legacy", defaults: defaults) == "/legacy")
        LauncherPreferences.saveBuildPath("/release-old", for: "default", defaults: defaults)
        LauncherPreferences.saveBuildPath("/release-new", for: "creative", defaults: defaults)
        precondition(LauncherPreferences.buildPath(for: "default", fallback: "/release-new", defaults: defaults) == "/release-old")
        precondition(LauncherPreferences.buildPath(for: "creative", fallback: "", defaults: defaults) == "/release-new")
        LauncherPreferences.forgetProfile("creative", defaults: defaults)
        precondition((defaults.dictionary(forKey: "profileBuildPaths") as? [String: String])?["creative"] == nil)
        precondition(LauncherPreferences.buildPath(for: "default", fallback: "", defaults: defaults) == "/release-old")
        // Fresh profiles inherit the current build without resetting existing profiles.
        precondition(LauncherPreferences.buildPath(for: "new", fallback: "/release-new", defaults: defaults) == "/release-new")
        let inherited = LauncherPreferences.diagnosticAdditions(existing: [:], normal: ["profileBuildPaths": ["default": "/release-old"]])
        precondition((inherited["profileBuildPaths"] as? [String: String])?["default"] == "/release-old")
        print("Existing profile/setup choices inherited; explicit choices, reset, and diagnostic opt-in preserved.")
    }
}
