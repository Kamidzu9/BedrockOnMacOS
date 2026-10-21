import Foundation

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
        print("Existing profile/setup choices inherited; explicit choices, reset, and diagnostic opt-in preserved.")
    }
}
