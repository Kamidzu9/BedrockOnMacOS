import Foundation

@main struct LauncherMetalFXProbe {
    static func main() {
        let normal = MetalFXLaunchOptions(arguments: [], nvidiaTestBuild: false)
        precondition(!normal.enabled && !normal.gptk3 && normal.launchArguments.isEmpty)
        precondition(normal.developmentWorkspace(saved: "/old", bundled: "/built") == "/old")
        let test = MetalFXLaunchOptions(arguments: [], nvidiaTestBuild: true)
        precondition(test.gptk3 && test.nvidiaIdentity && test.enabled)
        precondition(test.launchArguments == ["--metalfx", "--metalfx-nvidia"])
        precondition(test.developmentWorkspace(saved: "/old", bundled: "/built") == "/old")
        precondition(test.developmentWorkspace(saved: nil, bundled: "/built") == "/built")
        precondition(test.developmentWorkspace(saved: nil, bundled: nil) == nil)
        let suite = "dev.blockintosh.workspace-test." + UUID().uuidString
        let chosen = "/Users/example/Developer/BedrockOnMacOS"
        let settings = UserDefaults(suiteName: suite)!
        defer { settings.removePersistentDomain(forName: suite) }
        settings.set(chosen, forKey: "workspace")
        settings.synchronize()
        let relaunched = UserDefaults(suiteName: suite)!
        precondition(test.developmentWorkspace(saved: relaunched.string(forKey: "workspace"),
                                              bundled: "/Users/example/build") == chosen)
        precondition(test.unsupportedArguments(in: "usage: play [--metalfx]") == ["--metalfx-nvidia"])
        precondition(test.unsupportedArguments(in: "usage: play [--metalfx-nvidia]") == ["--metalfx"])
        precondition(test.unsupportedArguments(in: "usage: play [--metalfx-nvidia-extra]") == test.launchArguments)
        precondition(test.unsupportedArguments(in: "usage: play [--metalfx] [--metalfx-nvidia]").isEmpty)
        let explicit = MetalFXLaunchOptions(arguments: ["--metalfx-nvidia", "--metalfx-gptk3"], nvidiaTestBuild: false)
        precondition(explicit.launchArguments == test.launchArguments && explicit.gptk3)
        let bridgeOnly = MetalFXLaunchOptions(arguments: ["--metalfx"], nvidiaTestBuild: false)
        precondition(bridgeOnly.enabled && !bridgeOnly.nvidiaIdentity && !bridgeOnly.gptk3)
        precondition(bridgeOnly.launchArguments == ["--metalfx"])
        let backendOnly = MetalFXLaunchOptions(arguments: ["--metalfx-gptk3"], nvidiaTestBuild: false)
        precondition(backendOnly.gptk3 && !backendOnly.enabled)
        if CommandLine.arguments.count >= 2 {
            let bundle = Bundle(path: CommandLine.arguments[1])!
            precondition(bundle.object(forInfoDictionaryKey: MetalFXLaunchOptions.testBuildKey) as? Bool == true)
            let workspace = NSDictionary(contentsOf: bundle.url(forResource: "Workspace", withExtension: "plist")!)!["Path"] as! String
            let configured = MetalFXLaunchOptions(arguments: [], nvidiaTestBuild: true)
            precondition(configured.developmentWorkspace(saved: chosen, bundled: workspace) == chosen)
            precondition(FileManager.default.fileExists(atPath: workspace + "/scripts/launcher_metalfx.py"))
        }
        if CommandLine.arguments.count > 2 {
            let task = Process(), output = Pipe()
            task.executableURL = URL(fileURLWithPath: CommandLine.arguments[2])
            task.arguments = ["-B", FileManager.default.currentDirectoryPath + "/scripts/launcher_service.py", "play", "--help"]
            task.standardOutput = output
            try! task.run()
            let help = output.fileHandleForReading.readDataToEndOfFile()
            task.waitUntilExit()
            precondition(task.terminationStatus == 0)
            precondition(test.unsupportedArguments(in: String(decoding: help, as: UTF8.self)).isEmpty)
        }
        print("Double-click test mode enables GPTK 3 + MetalFX + NVIDIA; normal launches and explicit modes remain distinct.")
    }
}
