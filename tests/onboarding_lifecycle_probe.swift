import AppKit
import SwiftUI

// Compile with launcher sources except BedrockOnMacOSApp.swift. All backend
// responses are fixtures; this never signs in or installs system software.
@main struct OnboardingLifecycleProbe {
    @MainActor static func main() async throws {
        _ = NSApplication.shared
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: folder.appendingPathComponent("scripts"), withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        let suite = "dev.blockintosh.onboarding-probe." + UUID().uuidString
        let defaults = UserDefaults(suiteName: suite)!
        defer { defaults.removePersistentDomain(forName: suite) }
        let model = LauncherModel(preview: true)
        model.workspace = folder.path
        model.engine = LauncherModel.engineID
        model.onboardingPresented = true
        let setup = LauncherOnboardingModel(defaults: defaults)
        let output = URL(fileURLWithPath: "artifacts/onboarding-preview", isDirectory: true)
        try FileManager.default.createDirectory(at: output, withIntermediateDirectories: true)

        func fixture(saved: Bool, rosetta: Bool, fail: Bool = false) throws {
            let script = """
            import json, sys
            if \(fail ? "True" : "False"):
                sys.exit('Sign-in is not complete yet. Open Microsoft sign-in and finish every prompt before closing the window.')
            print(json.dumps({'store': {'available': True, 'saved': \(saved ? "True" : "False")},
                'storeScope': 'default', 'xodusAvailable': True,
                'rosetta': {'ready': \(rosetta ? "True" : "False"), 'message': None}}))
            """
            try script.write(to: folder.appendingPathComponent("scripts/launcher_service.py"), atomically: true, encoding: .utf8)
        }
        func render(_ name: String, width: CGFloat = 1280, height: CGFloat = 760) async throws {
            // cacheDisplay omits Core Animation's blur filters. Rasterize the
            // production backdrop through SwiftUI first, then capture native
            // controls through the hosting view.
            let background = ImageRenderer(content: LauncherBackdrop(imagePath: LauncherImages.defaultBackgroundPath)
                .frame(width: width, height: height)).nsImage!
            let view = ZStack {
                Image(nsImage: background)
                LauncherOnboardingView(setup: setup, finish: {})
            }.environmentObject(model)
                .environment(\.colorScheme, .dark).foregroundStyle(.white)
                .tint(LauncherTheme.mint).buttonStyle(LauncherButtonStyle())
                .frame(width: width, height: height)
            let host = NSHostingView(rootView: view)
            host.frame = NSRect(x: 0, y: 0, width: width, height: height)
            let window = NSWindow(contentRect: host.frame, styleMask: [.borderless], backing: .buffered, defer: false)
            window.isReleasedWhenClosed = false
            window.contentView = host
            window.orderBack(nil)
            defer { window.close() }
            try await Task.sleep(for: .milliseconds(700))
            host.layoutSubtreeIfNeeded()
            let bitmap = host.bitmapImageRepForCachingDisplay(in: host.bounds)!
            host.cacheDisplay(in: host.bounds, to: bitmap)
            try bitmap.representation(using: .png, properties: [:])!.write(to: output.appendingPathComponent(name + ".png"))
        }

        try fixture(saved: false, rosetta: false)
        await setup.check(model)
        precondition(!model.busy && !setup.working && setup.snapshot?.signedIn == false)
        setup.finish(model)
        precondition(model.onboardingPresented && !defaults.bool(forKey: "onboardingCompleted.v1"))
        try await render("sign-in")
        try await render("sign-in-minimum", width: 960, height: 660)
        try fixture(saved: false, rosetta: false, fail: true)
        await setup.signIn(model)
        precondition(setup.message?.contains("not complete") == true && !model.busy)
        precondition(setup.snapshot?.signedIn == false)
        try await render("sign-in-retry", width: 960, height: 660)

        try fixture(saved: true, rosetta: false)
        await setup.signIn(model)
        precondition(setup.snapshot?.signedIn == true && setup.message == nil)
        setup.step = .compatibility
        try await render("rosetta-needed")
        await setup.installRosetta(model)
        precondition(setup.snapshot?.rosetta.ready == false, "Installation must require explicit agreement")
        setup.finish(model)
        precondition(model.onboardingPresented, "A saved sign-in alone cannot finish setup")

        try fixture(saved: true, rosetta: true)
        setup.agreedToRosetta = true
        await setup.installRosetta(model)
        precondition(setup.snapshot?.ready == true && !model.busy)
        try await render("mac-ready")
        setup.step = .ready
        try await render("ready")
        try await render("ready-minimum", width: 960, height: 660)
        setup.finish(model)
        precondition(!model.onboardingPresented && defaults.bool(forKey: "onboardingCompleted.v1"))

        try fixture(saved: false, rosetta: true)
        await setup.check(model)
        precondition(setup.step == .signIn, "Reopening setup must detect missing credentials")
        print("Onboarding lifecycle passed: incomplete sign-in, retry, agreement gate, verified readiness, completion persistence and seven rendered previews.")
    }
}
