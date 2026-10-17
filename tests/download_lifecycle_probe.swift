import AppKit
import Combine
import SwiftUI

// Compile with all launcher sources except BedrockOnMacOSApp.swift.
// Uses a synthetic subprocess, with no accounts, preferences or downloads.
@main struct DownloadLifecycleProbe {
    @MainActor static func main() async throws {
        _ = NSApplication.shared
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: folder.appendingPathComponent("scripts"), withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        let model = LauncherModel(preview: true)
        model.workspace = folder.path
        var phases: [String] = []
        let subscription = model.$buildDownload.compactMap { $0?.phase }.sink { phases.append($0) }
        defer { subscription.cancel() }

        for (success, prepareRuntime) in [(true, true), (false, false), (false, true), (true, true)] {
            phases.removeAll()
            model.error = nil
            model.log = ""
            let script = """
            import json, sys, time
            if "runtime-check" in sys.argv:
                print(json.dumps({"ready": True})); sys.exit(0)
            line = json.dumps({'type': 'download-progress', 'phase': 'downloading', 'completedBytes': 42, 'totalBytes': 100}) + '\\n'
            sys.stdout.write(line[:17]); sys.stdout.flush(); time.sleep(0.02)
            sys.stdout.write(line[17:]); sys.stdout.flush(); time.sleep(0.02)
            print('Minecraft download: 42% (42 / 100 bytes)', flush=True)
            if \(prepareRuntime ? "True" : "False"):
                print(json.dumps({'type': 'download-progress', 'phase': 'runtime', 'completedBytes': 0, 'totalBytes': 0}), flush=True)
                time.sleep(0.1)
            if \(success ? "True" : "False"):
                print(json.dumps({'type': 'download-progress', 'phase': 'complete', 'completedBytes': 0, 'totalBytes': 0}), flush=True)
            sys.stdout.write('final diagnostic'); sys.stdout.flush()
            sys.exit(\(success ? 0 : 1))
            """
            try script.write(to: folder.appendingPathComponent("scripts/launcher_service.py"), atomically: true, encoding: .utf8)
            model.install()
            precondition(model.busy)
            let deadline = Date().addingTimeInterval(5)
            var observedRuntime = false
            while model.busy && Date() < deadline {
                if model.buildDownload?.phase == "runtime" {
                    observedRuntime = true
                    precondition(!model.canOperate, "Keep launch/profile actions disabled through setup")
                    precondition(model.buildDownload?.fraction == nil)
                }
                try await Task.sleep(for: .milliseconds(5))
            }
            precondition(!model.busy && model.buildDownload == nil, "Download state must reset on success and failure")
            precondition(phases.contains("downloading"))
            precondition(phases.contains("complete") == success)
            precondition(observedRuntime == prepareRuntime)
            if prepareRuntime && !success {
                precondition(model.status == "Runtime preparation failed")
                precondition(model.error?.contains("Minecraft was downloaded") == true)
            }
            precondition(model.log.contains("Minecraft download: 42% (42 / 100 bytes)"))
            precondition(model.log.contains("final diagnostic"), "Drain trailing output before resetting the UI")
            precondition((model.error == nil) == success)
        }
        let missingRosetta = "import sys; sys.exit('Rosetta 2 is required. Run softwareupdate --install-rosetta and retry.')"
        try missingRosetta.write(to: folder.appendingPathComponent("scripts/launcher_service.py"), atomically: true, encoding: .utf8)
        model.install()
        let requirementsDeadline = Date().addingTimeInterval(5)
        while model.busy && Date() < requirementsDeadline { try await Task.sleep(for: .milliseconds(5)) }
        precondition(!model.busy && model.buildDownload == nil)
        precondition(model.error?.contains("softwareupdate --install-rosetta") == true)
        model.workspace = folder.appendingPathComponent("missing").path
        model.install()
        let deadline = Date().addingTimeInterval(5)
        while model.busy && Date() < deadline { try await Task.sleep(for: .milliseconds(5)) }
        precondition(!model.busy && model.buildDownload == nil && model.error != nil)

        let states = [BuildDownloadProgress.preparing,
                      BuildDownloadProgress(type: "download-progress", phase: "downloading", completedBytes: 420_000_000, totalBytes: 1_000_000_000),
                      BuildDownloadProgress(type: "download-progress", phase: "verifying", completedBytes: 0, totalBytes: 0),
                      BuildDownloadProgress(type: "download-progress", phase: "runtime", completedBytes: 0, totalBytes: 0)]
        let preview = VStack(alignment: .leading, spacing: 24) {
            ForEach(Array(states.enumerated()), id: \.offset) { _, state in
                VStack(alignment: .leading, spacing: 12) {
                    BuildDownloadIndicator(progress: state)
                    ProgressView(value: state.fraction).progressViewStyle(.linear).tint(LauncherTheme.mint)
                }
            }
        }.padding(28).frame(width: 360).background(Color.black).foregroundStyle(.white)
            .environment(\.colorScheme, .dark)
        // Hosting-view capture includes AppKit's native linear progress control,
        // which ImageRenderer replaces with an unsupported-view placeholder.
        let host = NSHostingView(rootView: preview)
        host.frame = NSRect(origin: .zero, size: host.fittingSize)
        host.layoutSubtreeIfNeeded()
        let bitmap = host.bitmapImageRepForCachingDisplay(in: host.bounds)!
        host.cacheDisplay(in: host.bounds, to: bitmap)
        try bitmap.representation(using: NSBitmapImageRep.FileType.png, properties: [:])!.write(to: URL(fileURLWithPath: "artifacts/download-progress-preview.png"))
        print("Download lifecycle checks passed: success, failure, retry, launch failure, ordered output and final drain; UI preview rendered")
    }
}
