import Foundation

struct MetalFXLaunchOptions {
    static let testBuildKey = "BlockintoshMetalFXNvidiaTest"
    let nvidiaTestBuild: Bool
    let enabled: Bool
    let nvidiaIdentity: Bool
    let gptk3: Bool

    init(arguments: [String], nvidiaTestBuild: Bool) {
        self.nvidiaTestBuild = nvidiaTestBuild
        nvidiaIdentity = nvidiaTestBuild || arguments.contains("--metalfx-nvidia")
        enabled = nvidiaIdentity || arguments.contains("--metalfx")
        gptk3 = nvidiaTestBuild || arguments.contains("--metalfx-gptk3")
    }

    static var current: Self {
        Self(arguments: ProcessInfo.processInfo.arguments,
             nvidiaTestBuild: Bundle.main.object(forInfoDictionaryKey: testBuildKey) as? Bool == true)
    }

    var launchArguments: [String] {
        (enabled ? ["--metalfx"] : []) + (nvidiaIdentity ? ["--metalfx-nvidia"] : [])
    }

    func developmentWorkspace(saved: String?, bundled: String?) -> String? {
        // A dedicated test bundle must not silently run an older saved checkout.
        nvidiaTestBuild ? (bundled ?? saved) : (saved ?? bundled)
    }
}
