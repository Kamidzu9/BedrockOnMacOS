import Foundation

@main struct LauncherMetalFXProbe {
    static func main() {
        let normal = MetalFXLaunchOptions(arguments: [], nvidiaTestBuild: false)
        precondition(!normal.enabled && !normal.gptk3 && normal.launchArguments.isEmpty)
        precondition(normal.developmentWorkspace(saved: "/old", bundled: "/built") == "/old")
        let test = MetalFXLaunchOptions(arguments: [], nvidiaTestBuild: true)
        precondition(test.gptk3 && test.nvidiaIdentity && test.enabled)
        precondition(test.launchArguments == ["--metalfx", "--metalfx-nvidia"])
        precondition(test.developmentWorkspace(saved: "/old", bundled: "/built") == "/built")
        let explicit = MetalFXLaunchOptions(arguments: ["--metalfx-nvidia", "--metalfx-gptk3"], nvidiaTestBuild: false)
        precondition(explicit.launchArguments == test.launchArguments && explicit.gptk3)
        let bridgeOnly = MetalFXLaunchOptions(arguments: ["--metalfx"], nvidiaTestBuild: false)
        precondition(bridgeOnly.enabled && !bridgeOnly.nvidiaIdentity && !bridgeOnly.gptk3)
        precondition(bridgeOnly.launchArguments == ["--metalfx"])
        let backendOnly = MetalFXLaunchOptions(arguments: ["--metalfx-gptk3"], nvidiaTestBuild: false)
        precondition(backendOnly.gptk3 && !backendOnly.enabled)
        if CommandLine.arguments.count == 2 {
            let bundle = Bundle(path: CommandLine.arguments[1])!
            precondition(bundle.object(forInfoDictionaryKey: MetalFXLaunchOptions.testBuildKey) as? Bool == true)
            let workspace = NSDictionary(contentsOf: bundle.url(forResource: "Workspace", withExtension: "plist")!)!["Path"] as! String
            let configured = MetalFXLaunchOptions(arguments: [], nvidiaTestBuild: true)
            precondition(configured.developmentWorkspace(saved: "/stale/checkout", bundled: workspace) == workspace)
            precondition(FileManager.default.fileExists(atPath: workspace + "/scripts/launcher_metalfx.py"))
        }
        print("Double-click test mode enables GPTK 3 + MetalFX + NVIDIA; normal launches and explicit modes remain distinct.")
    }
}
