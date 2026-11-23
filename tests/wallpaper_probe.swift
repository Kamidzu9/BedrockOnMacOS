import AppKit
import SwiftUI

@main struct WallpaperProbe {
    @MainActor static func main() async throws {
        _ = NSApplication.shared
        NSApp.setActivationPolicy(.regular)
        NSApp.activate(ignoringOtherApps: true)
        if CommandLine.arguments.contains("--live") {
            let displayID = NSScreen.main!.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as! CGDirectDisplayID
            if let snapshot = await WallpaperSnapshot.capture(displayID: displayID) {
                print("Live wallpaper snapshot captured:", snapshot.size, "contrast dimming:", WallpaperContrast.dimming(for: snapshot))
                let bitmap = NSBitmapImageRep(cgImage: snapshot.cgImage(forProposedRect: nil, context: nil, hints: nil)!)
                var minimum = 1.0, maximum = 0.0, sum = 0.0, alpha = 0.0
                for y in stride(from: 0, to: bitmap.pixelsHigh, by: max(1, bitmap.pixelsHigh / 64)) {
                    for x in stride(from: 0, to: bitmap.pixelsWide, by: max(1, bitmap.pixelsWide / 64)) {
                        let color = bitmap.colorAt(x: x, y: y)!.usingColorSpace(.deviceRGB)!
                        let value = Double(max(color.redComponent, color.greenComponent, color.blueComponent))
                        minimum = min(minimum, value); maximum = max(maximum, value); sum += value; alpha += Double(color.alphaComponent)
                    }
                }
                print("Live wallpaper pixel range:", minimum, maximum, "sample brightness sum:", sum, "alpha sum:", alpha)
            } else { fatalError("Live wallpaper capture failed") }
            return
        }
        func image(_ color: NSColor, width: Int) -> NSImage {
            NSImage(size: NSSize(width: width, height: 100), flipped: false) { rect in
                color.setFill(); rect.fill(); return true
            }
        }
        let white = image(.white, width: 100), black = image(.black, width: 100)
        precondition(WallpaperContrast.dimming(for: white) > 0.60)
        precondition(WallpaperContrast.dimming(for: black) == 0)
        precondition(WallpaperContrast.lightening(for: black) >= 0.60)
        precondition(WallpaperContrast.lightening(for: white) == 0)

        let display = CGRect(x: 1920, y: 0, width: 1920, height: 1080)
        let desktopLayer = Int(CGWindowLevelForKey(.desktopWindow))
        func accepted(_ owner: String?, _ layer: Int, _ frame: CGRect) -> Bool {
            WallpaperSnapshot.isWallpaper(bundleID: owner, layer: layer, frame: frame, displayFrame: display)
        }
        let iconLayer = Int(CGWindowLevelForKey(.desktopIconWindow))
        precondition(accepted("com.apple.wallpaper.agent", desktopLayer, display))
        precondition(accepted("com.apple.dock", desktopLayer, display))
        precondition(accepted("com.apple.WindowManager", desktopLayer - 1, display), "macOS 27 draws the wallpaper below desktopWindow")
        precondition(!accepted("com.apple.finder", desktopLayer, display), "Never capture desktop icons")
        precondition(!accepted("com.apple.finder", iconLayer, display), "Never capture desktop icons")
        precondition(!accepted("com.apple.WindowManager", iconLayer, display), "Never capture the icon-layer event shield")
        precondition(!accepted("com.apple.loginwindow", desktopLayer - 2, .zero), "Ignore empty system windows")
        precondition(accepted("app.wallpapermachine", desktopLayer, display), "Support third-party wallpaper renderers")
        precondition(!accepted("app.wallpapermachine", desktopLayer + 1, CGRect(x: 1952, y: 62, width: 1856, height: 895)),
                     "Ignore partial helper windows in the wallpaper band")
        precondition(!accepted("com.example.app", 0, display), "Never capture an application window")
        precondition(!accepted("com.apple.dock", 0, display), "Never capture the Dock")
        precondition(!accepted(nil, desktopLayer, display))
        precondition(!accepted("com.apple.wallpaper.agent", desktopLayer, CGRect(x: 0, y: 0, width: 1920, height: 1080)), "Select the launcher's display")
        precondition(!accepted("com.apple.wallpaper.agent", desktopLayer, CGRect(x: 1920, y: 0, width: 100, height: 100)))

        let observer = WallpaperTrackingView()
        observer.offerAccess = {} // Tests never ask for system permissions.
        var allowed = true
        var dark = false
        var captures = 0
        var received: NSImage?
        var completed = 0
        observer.captureAllowed = { allowed }
        observer.imageURL = { _ in nil }
        observer.systemIsDark = { dark }
        observer.snapshot = { _ in captures += 1; return image(.blue, width: dark ? 200 : 300) }
        observer.onImage = { received = $0; completed += 1 }
        let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 800, height: 600), styleMask: [.titled], backing: .buffered, defer: false)
        window.isReleasedWhenClosed = false
        window.contentView = observer; window.makeKeyAndOrderFront(nil)
        defer { window.close() }
        func waitUntil(_ condition: () -> Bool) async throws {
            let deadline = Date().addingTimeInterval(5)
            while !condition() && Date() < deadline { try await Task.sleep(for: .milliseconds(25)) }
            precondition(condition(), "Wallpaper observer did not publish the expected snapshot: captures=\(captures), completed=\(completed), visible=\(window.isVisible)")
        }
        observer.refresh(force: true)
        try await waitUntil { received?.size.width == 300 }
        try await Task.sleep(for: .milliseconds(700))
        let count = captures
        observer.refresh()
        try await Task.sleep(for: .milliseconds(100))
        precondition(captures == count, "Do not capture on every polling tick")
        // Polling ticks must not republish a frame that looks the same, or the
        // crossfade makes the background pulse. A real change still lands.
        let shown = received
        observer.snapshot = { _ in captures += 1; return image(.blue, width: 300) }
        observer.refresh(force: true)
        try await waitUntil { captures == count + 1 }
        try await Task.sleep(for: .milliseconds(100))
        precondition(received === shown, "Unchanged wallpaper must not replace the image on screen")
        observer.snapshot = { _ in captures += 1; return image(.red, width: 300) }
        observer.refresh(force: true)
        try await waitUntil { received !== shown }
        observer.snapshot = { _ in captures += 1; return nil }
        let beforeBlip = received
        observer.refresh(force: true)
        try await waitUntil { captures == count + 3 }
        try await Task.sleep(for: .milliseconds(100))
        precondition(received === beforeBlip, "A transient capture failure keeps the current wallpaper")
        observer.snapshot = { _ in captures += 1; return image(.blue, width: dark ? 200 : 300) }
        let baseline = captures

        dark = true; observer.refresh()
        try await waitUntil { received?.size.width == 200 }
        allowed = false; observer.refresh()
        try await waitUntil { received == nil }
        precondition(captures == baseline + 1, "Denied permission must never start a capture")
        allowed = true
        observer.snapshot = { _ in nil }
        let beforeFailure = completed
        observer.refresh()
        try await waitUntil { completed > beforeFailure }
        precondition(received == nil, "Unavailable wallpaper uses a neutral background")

        // A slow snapshot from the previous Space/display must not replace the
        // newer one, even if the provider ignores task cancellation.
        var invocation = 0
        observer.snapshot = { _ in
            invocation += 1
            let current = invocation
            try? await Task.sleep(for: .milliseconds(current == 1 ? 250 : 10))
            return image(.red, width: current == 1 ? 400 : 500)
        }
        observer.refresh(force: true)
        try await Task.sleep(for: .milliseconds(30))
        observer.refresh(force: true)
        try await waitUntil { received?.size.width == 500 }
        try await Task.sleep(for: .milliseconds(300))
        precondition(received?.size.width == 500, "Discard cancelled wallpaper snapshots")
        print("Wallpaper checks passed: wallpaper-only filtering, display selection, contrast, permission denial, capture failure, appearance refresh, polling throttle, change gating and stale-snapshot cancellation")
    }
}
