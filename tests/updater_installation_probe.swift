// Disposable app for a real Sparkle replacement/relaunch test. Compile with
// launcher sources except BedrockOnMacOSApp.swift. Package two copies with
// build numbers 1 and 2, a separate bundle ID and a signed local update feed.
// The build-2 app writes result.txt beside itself and exits. No backend is started.
import AppKit
import Sparkle
import SwiftUI

@main struct UpdateEndToEndProbe {
    @MainActor static func main() {
        let app = NSApplication.shared
        let delegate = ProbeDelegate()
        app.delegate = delegate
        app.setActivationPolicy(.regular)
        app.run()
        withExtendedLifetime(delegate) {}
    }
}
@MainActor final class ProbeDelegate: NSObject, NSApplicationDelegate {
    var window: NSWindow!
    var timer: Timer?
    var checked = false
    var installing = false
    let root = Bundle.main.bundleURL.deletingLastPathComponent()
    func record(_ name: String, _ value: String) { try! value.write(to: root.appendingPathComponent(name), atomically: true, encoding: .utf8) }
    func applicationDidFinishLaunching(_ notification: Notification) {
        record("pid.txt", String(ProcessInfo.processInfo.processIdentifier))
        if LauncherRelease.build == "2" {
            record("result.txt", "PASS: Sparkle replaced build 1 with build 2 and relaunched the app")
            DispatchQueue.main.async { NSApp.terminate(nil) }
            return
        }
        let updater = LauncherUpdater.shared
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 800, height: 600), styleMask: [.titled, .closable], backing: .buffered, defer: false)
        window.contentView = NSHostingView(rootView: Host(updater: updater))
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        timer = Timer.scheduledTimer(withTimeInterval: 0.1, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated { self?.tick(updater) }
        }
    }
    func tick(_ updater: LauncherUpdater) {
        if !checked && updater.canCheck { checked = true; updater.check() }
        switch updater.stage {
        case let .found(_, _, reply): reply(.install)
        case let .readyToInstall(reply):
            if !installing { installing = true; updater.installAndRelaunch(reply: reply) }
        case let .message(title, detail, _):
            record("result.txt", "FAIL: " + title + ": " + detail)
            NSApp.terminate(nil)
        default: break
        }
    }
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        record("termination.txt", "Sparkle requested termination; isInstalling=" + String(LauncherUpdater.shared.isInstalling))
        return .terminateNow
    }
}
private struct Host: View {
    @ObservedObject var updater: LauncherUpdater
    var body: some View {
        Text("Disposable Sparkle installation test")
            .sheet(isPresented: Binding(get: { updater.isPresented }, set: { _ in }), onDismiss: { updater.updateSheetDidDismiss() }) {
                UpdateSheet(updater: updater).interactiveDismissDisabled()
            }
    }
}
