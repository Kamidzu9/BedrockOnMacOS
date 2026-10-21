import Foundation

enum LauncherRelease {
    static var isDiagnostic: Bool { Bundle.main.object(forInfoDictionaryKey: "BlockintoshDiagnosticBuild") as? Bool ?? false }
    static var version: String { Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "0.6.5" }
    static var build: String { Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "0" }
    static var channel: String { Bundle.main.object(forInfoDictionaryKey: "BlockintoshReleaseChannel") as? String ?? "development" }
    static var label: String { version + "-" + channel + (isDiagnostic ? " · Freeze2 build " + (Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "") : "") }
    static var backend: URL? { Bundle.main.resourceURL?.appendingPathComponent("backend").standardizedFileURL }
    static var isPackaged: Bool {
        if channel == "beta" || channel == "release" { return true }
        guard let backend else { return false }
        return FileManager.default.fileExists(atPath: backend.appendingPathComponent("bundle.json").path)
    }
}
