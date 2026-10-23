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
        let original = InstalledBuild(path: "/fixture/original", version: "1.26.5000.0", edition: "release")
        let updated = InstalledBuild(path: "/fixture/updated", version: "1.26.6000.0", edition: "release")
        let previewBuild = InstalledBuild(path: "/fixture/preview", version: "1.26.6100.0", edition: "preview")
        model.profiles = [GameProfile(id: "default", name: "Default", prefixes: [:], managed: false)]
        model.selectedProfileID = "default"
        model.installed = [original, updated, previewBuild]
        model.selectedPath = original.path
        model.changeVersion(to: previewBuild)
        precondition(model.selectedPath == original.path, "Keep Release and Preview storage distinct")
        model.running = true
        model.changeVersion(to: updated)
        model.installProfileVersion("latest", edition: "release")
        precondition(!model.busy && model.selectedPath == original.path, "Never update while Minecraft is running")
        model.running = false
        model.changeVersion(to: updated)
        precondition(model.selectedPath == updated.path)

        for success in [false, true] {
            model.error = nil
            model.installed = [original, previewBuild]
            model.selectedPath = original.path
            let result = String(decoding: try JSONEncoder().encode(updated), as: UTF8.self)
            let script = """
            import json, sys
            if "runtime-check" in sys.argv:
                print(json.dumps({"ready": True})); sys.exit(0)
            assert '--side-by-side' in sys.argv
            assert sys.argv[sys.argv.index('--profile') + 1] == 'default'
            assert sys.argv[sys.argv.index('--edition') + 1] == 'release'
            print(json.dumps({'type': 'installed-build', 'build': json.loads('\(result)')}), flush=True)
            sys.exit(\(success ? 0 : 1))
            """
            try script.write(to: folder.appendingPathComponent("scripts/launcher_service.py"), atomically: true, encoding: .utf8)
            model.installProfileVersion("latest", edition: "release")
            let deadline = Date().addingTimeInterval(5)
            while model.busy && Date() < deadline { try await Task.sleep(for: .milliseconds(5)) }
            precondition(!model.busy)
            precondition(model.selectedPath == (success ? updated.path : original.path), "Select the exact result only after successful setup")
            precondition(model.selectedProfileID == "default")
            precondition((model.error == nil) == success)
        }
        // A fresh profile can install its first build without a polling fallback.
        model.selectedPath = ""
        model.installed = []
        model.error = nil
        model.installProfileVersion("latest", edition: "release")
        let firstBuildDeadline = Date().addingTimeInterval(5)
        while model.busy && Date() < firstBuildDeadline { try await Task.sleep(for: .milliseconds(5)) }
        precondition(!model.busy && model.error == nil && model.selectedPath == updated.path)
        precondition(model.installed == [updated])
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
        model.workspace = folder.path
        try "import json; print(json.dumps([{'version': '1.26.60.1'}]))".write(
            to: folder.appendingPathComponent("scripts/launcher_service.py"), atomically: true, encoding: .utf8)
        model.selectedPath = original.path
        model.installed = [original, updated, previewBuild]
        model.log = "Ready to play."
        model.status = "Ready to play"
        let output = URL(fileURLWithPath: "artifacts/instance-version-preview", isDirectory: true)
        try FileManager.default.createDirectory(at: output, withIntermediateDirectories: true)
        func render<V: View>(_ name: String, _ page: V, width: CGFloat, height: CGFloat) async throws {
            let view = page.environmentObject(model).environment(\.colorScheme, .dark)
                .foregroundStyle(.white).tint(LauncherTheme.mint).buttonStyle(LauncherButtonStyle())
                .frame(width: width, height: height).background(LauncherTheme.surface)
            let host = NSHostingView(rootView: view)
            host.frame = NSRect(x: 0, y: 0, width: width, height: height)
            let window = NSWindow(contentRect: host.frame, styleMask: [.borderless], backing: .buffered, defer: false)
            window.isReleasedWhenClosed = false; window.contentView = host; window.orderBack(nil)
            defer { window.close() }
            try await Task.sleep(for: .milliseconds(700))
            host.layoutSubtreeIfNeeded()
            let bitmap = host.bitmapImageRepForCachingDisplay(in: host.bounds)!
            host.cacheDisplay(in: host.bounds, to: bitmap)
            try bitmap.representation(using: .png, properties: [:])!.write(to: output.appendingPathComponent(name + ".png"))
        }
        model.advancedFreezeDiagnostics = false
        try await render("activity-normal", ActivityPage(), width: 1080, height: 850)
        model.advancedFreezeDiagnostics = true
        try await render("activity-diagnostics", ActivityPage(), width: 1080, height: 850)
        try await render("profile-version", ProfileVersionSheet(edition: "release"), width: 560, height: 580)
        try await render("profiles", ProfilesPage(), width: 840, height: 780)
        print("Download lifecycle checks passed: success, failure, retry, launch failure, exact profile version selection, running/edition guards, ordered output and final drain; UI previews rendered")
    }
}
