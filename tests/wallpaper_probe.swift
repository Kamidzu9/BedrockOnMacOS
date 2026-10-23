import AppKit
import SwiftUI
import ImageIO

@main struct WallpaperProbe {
    @MainActor static func main() async throws {
        _ = NSApplication.shared
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent("wallpaper-probe-" + UUID().uuidString)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        func fixture(_ name: String, width: Int, height: Int, red: CGFloat) throws -> URL {
            let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: width, pixelsHigh: height, bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
            NSGraphicsContext.saveGraphicsState()
            NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: bitmap)
            NSColor(red: red, green: 0.4, blue: 1 - red, alpha: 1).setFill()
            NSRect(x: 0, y: 0, width: width, height: height).fill()
            NSGraphicsContext.restoreGraphicsState()
            let url = folder.appendingPathComponent(name)
            try bitmap.representation(using: .png, properties: [:])!.write(to: url)
            return url
        }
        let wide = try fixture("wide.png", width: 6400, height: 3200, red: 0.8)
        let portrait = try fixture("portrait.png", width: 900, height: 1200, red: 0.2)
        let decoded = WallpaperTrackingView.loadImage(wide)!
        let white = NSImage(size: NSSize(width: 32, height: 32), flipped: false) { rect in NSColor.white.setFill(); rect.fill(); return true }
        let black = NSImage(size: NSSize(width: 32, height: 32), flipped: false) { rect in NSColor.black.setFill(); rect.fill(); return true }
        precondition(WallpaperContrast.dimming(for: white) > 0.60, "Bright wallpaper needs enough protection for small text")
        precondition(WallpaperContrast.dimming(for: black) == 0, "Leave dark wallpaper visible")
        precondition(WallpaperContrast.lightening(for: black) >= 0.60, "Keep dark text readable over a dark photo in light mode")
        precondition(WallpaperContrast.lightening(for: white) == 0)
        precondition(decoded.size == NSSize(width: 2048, height: 1024), "Bound large wallpaper decoding without rejecting high-resolution desktops")
        precondition(WallpaperTrackingView.loadImage(folder.appendingPathComponent("missing")) == nil)
        precondition(WallpaperTrackingView.loadImage(URL(string: "https://example.com/wallpaper.png")!) == nil)
        let frameZero = try fixture("zero.png", width: 240, height: 160, red: 0.1)
        let frameOne = try fixture("one.png", width: 160, height: 240, red: 0.9)
        func appearanceFixture(_ name: String, mapping: [String: Int]) throws -> URL {
            let url = folder.appendingPathComponent(name)
            let destination = CGImageDestinationCreateWithURL(url as CFURL, "public.heic" as CFString, 2, nil)!
            let metadata = CGImageMetadataCreateMutable()
            let namespace = "http://ns.apple.com/namespace/1.0/" as CFString
            CGImageMetadataRegisterNamespaceForPrefix(metadata, namespace, "apple_desktop" as CFString, nil)
            let data = try PropertyListSerialization.data(fromPropertyList: mapping, format: .binary, options: 0)
            let tag = CGImageMetadataTagCreate(namespace, "apple_desktop" as CFString, "apr" as CFString, .string, data.base64EncodedString() as CFString)!
            CGImageMetadataSetTagWithPath(metadata, nil, "apple_desktop:apr" as CFString, tag)
            for (index, frame) in [frameZero, frameOne].enumerated() {
                let image = CGImageSourceCreateImageAtIndex(CGImageSourceCreateWithURL(frame as CFURL, nil)!, 0, nil)!
                if index == 0 { CGImageDestinationAddImageAndMetadata(destination, image, metadata, nil) }
                else { CGImageDestinationAddImage(destination, image, nil) }
            }
            precondition(CGImageDestinationFinalize(destination))
            return url
        }
        // Reverse the usual indices so the test catches any assumed 0/1 order.
        let appearance = try appearanceFixture("appearance.heic", mapping: ["l": 1, "d": 0])
        precondition(WallpaperTrackingView.loadImage(appearance, dark: false)?.size == NSSize(width: 160, height: 240))
        precondition(WallpaperTrackingView.loadImage(appearance, dark: true)?.size == NSSize(width: 240, height: 160))
        let invalid = try appearanceFixture("invalid.heic", mapping: ["l": 999, "d": -1])
        precondition(WallpaperTrackingView.loadImage(invalid, dark: true)?.size == NSSize(width: 240, height: 160))
        let observer = WallpaperTrackingView()
        var selected = wide
        var dark = false
        var received: NSImage?
        observer.imageURL = { _ in selected }
        observer.systemIsDark = { dark }
        observer.onImage = { received = $0 }
        let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 800, height: 600), styleMask: [.borderless], backing: .buffered, defer: false)
        window.isReleasedWhenClosed = false; window.contentView = observer; window.orderBack(nil)
        defer { window.close() }
        func waitForImage(_ size: NSSize?) async throws {
            let deadline = Date().addingTimeInterval(5)
            while received?.size != size && Date() < deadline { try await Task.sleep(for: .milliseconds(25)) }
            precondition(received?.size == size, "Wallpaper observer must publish the latest image or a neutral fallback")
        }
        observer.refresh()
        try await waitForImage(NSSize(width: 2048, height: 1024))
        selected = portrait; observer.refresh()
        try await waitForImage(NSSize(width: 900, height: 1200))
        selected = folder.appendingPathComponent("missing"); observer.refresh()
        try await waitForImage(nil)
        selected = appearance; observer.refresh()
        try await waitForImage(NSSize(width: 160, height: 240))
        dark = true; observer.refresh()
        try await waitForImage(NSSize(width: 240, height: 160))
        let output = URL(fileURLWithPath: "artifacts/build55-wallpaper-preview.png")
        let host = NSHostingView(rootView: LauncherWallpaperBackdrop().frame(width: 1000, height: 700))
        host.frame = NSRect(x: 0, y: 0, width: 1000, height: 700)
        window.contentView = host
        try await Task.sleep(for: .seconds(1))
        host.layoutSubtreeIfNeeded()
        let bitmap = host.bitmapImageRepForCachingDisplay(in: host.bounds)!
        host.cacheDisplay(in: host.bounds, to: bitmap)
        try bitmap.representation(using: .png, properties: [:])!.write(to: output)
        if let screen = NSScreen.main, let url = NSWorkspace.shared.desktopImageURL(for: screen),
           let source = CGImageSourceCreateWithURL(url as CFURL, nil) {
            let isDark = UserDefaults.standard.persistentDomain(forName: UserDefaults.globalDomain)?["AppleInterfaceStyle"] as? String == "Dark"
            print("Actual desktop appearance: \(isDark ? "dark" : "light"); selected HEIC frame: \(WallpaperTrackingView.appearanceIndex(in: source, dark: isDark))")
        }
        print("Wallpaper checks passed: 6K downsampling, live source and appearance changes, reversed HEIC indices, invalid metadata fallback, missing/local-file bounds and desktop backdrop render")
    }
}
