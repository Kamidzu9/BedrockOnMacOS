import AppKit
import Sparkle
import SwiftUI

// Compile with launcher sources except BedrockOnMacOSApp.swift. This exercises
// actual SwiftUI sheet dismissal; it never downloads or installs an update.
@main struct UpdaterLifecycleProbe {
    @MainActor static func main() async throws {
        _ = NSApplication.shared
        let updater = LauncherUpdater.shared
        let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 800, height: 600),
                              styleMask: [.titled, .closable], backing: .buffered, defer: false)
        window.isReleasedWhenClosed = false
        window.contentView = NSHostingView(rootView: ProbeHost(updater: updater))
        window.orderFront(nil)
        defer { window.close() }
        try await Task.sleep(for: .milliseconds(250))

        var replies = 0
        let reply: (SPUUserUpdateChoice) -> Void = { choice in
            precondition(choice == .install)
            precondition(window.attachedSheet == nil, "Do not ask Sparkle to quit while the update sheet is attached")
            precondition(updater.isInstalling, "Allow Sparkle's quit through the app delegate")
            replies += 1
        }
        updater.showReady(toInstallAndRelaunch: reply)
        try await Task.sleep(for: .milliseconds(500))
        precondition(window.attachedSheet != nil, "The production update sheet must be presented")
        updater.installAndRelaunch(reply: reply)
        precondition(replies == 0, "Changing the binding is not a completed sheet dismissal")
        try await Task.sleep(for: .milliseconds(700))
        precondition(replies == 1, "Resume installation after the actual dismissal")
        updater.updateSheetDidDismiss()
        precondition(replies == 1, "Never send an install reply twice")
        updater.dismissUpdateInstallation()

        // Reproduce the old install callback arriving while a sheet is open.
        var retries = 0
        updater.showReady(toInstallAndRelaunch: { _ in })
        try await Task.sleep(for: .milliseconds(500))
        precondition(window.attachedSheet != nil)
        updater.showInstallingUpdate(withApplicationTerminated: false) {
            precondition(window.attachedSheet == nil)
            retries += 1
        }
        precondition(retries == 0)
        try await Task.sleep(for: .milliseconds(700))
        precondition(retries == 1, "Retry the previously rejected termination after dismissal")
        updater.dismissUpdateInstallation()

        updater.showInstallingUpdate(withApplicationTerminated: false) { retries += 1 }
        try await Task.sleep(for: .milliseconds(100))
        precondition(retries == 2, "Recover termination when the sheet is already closed")
        updater.dismissUpdateInstallation()
        updater.showInstallingUpdate(withApplicationTerminated: true) { retries += 1 }
        try await Task.sleep(for: .milliseconds(100))
        precondition(retries == 2, "Never retry termination of an already terminated app")
        updater.dismissUpdateInstallation()

        // Aborting clears any deferred install action.
        updater.showReady(toInstallAndRelaunch: reply)
        updater.installAndRelaunch(reply: reply)
        updater.dismissUpdateInstallation()
        updater.updateSheetDidDismiss()
        precondition(replies == 1 && !updater.isInstalling)
        print("Updater lifecycle passed: real sheet dismissal before install, exactly-once reply, termination retry, terminated-host guard and abort cleanup")
    }
}

private struct ProbeHost: View {
    @ObservedObject var updater: LauncherUpdater
    var body: some View {
        Text("Updater lifecycle test")
            .sheet(isPresented: Binding(get: { updater.isPresented }, set: { _ in }),
                   onDismiss: { updater.updateSheetDidDismiss() }) {
                UpdateSheet(updater: updater).interactiveDismissDisabled()
            }
    }
}
