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

    func unsupportedArguments(in help: String) -> [String] {
        let separators = CharacterSet.alphanumerics.union(CharacterSet(charactersIn: "-_" )).inverted
        let supported = Set(help.components(separatedBy: separators))
        return launchArguments.filter { !supported.contains($0) }
    }

    func developmentWorkspace(saved: String?, bundled: String?) -> String? {
        // A folder chosen in Settings belongs to this Mac and survives relaunches.
        saved ?? bundled
    }
}
