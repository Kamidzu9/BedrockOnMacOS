import AppKit
import ScreenCaptureKit
import SwiftUI

enum WallpaperSnapshot {
    // Match the dedicated desktop-background layer, including third-party
    // wallpaper renderers. Finder icons and regular app windows use other layers.
    static func isWallpaper(bundleID: String?, layer: Int, frame: CGRect, displayFrame: CGRect) -> Bool {
        guard let bundleID, !bundleID.isEmpty, bundleID != "com.apple.finder",
              layer == Int(CGWindowLevelForKey(.desktopWindow)),
              displayFrame.width > 0, displayFrame.height > 0 else { return false }
        let overlap = frame.intersection(displayFrame)
        return !overlap.isNull && overlap.width >= displayFrame.width - 2 && overlap.height >= displayFrame.height - 2
    }

    static func capture(displayID: CGDirectDisplayID) async -> NSImage? {
        guard CGPreflightScreenCaptureAccess() else { return nil }
        do {
            // The on-screen-only query can omit desktop windows even when
            // SCWindow.isOnScreen is true. Query all, then select the active
            // Space's wallpaper explicitly; never select an off-Space window.
            let content = try await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: false)
            guard !Task.isCancelled,
                  let display = content.displays.first(where: { $0.displayID == displayID }),
                  let wallpaper = content.windows.first(where: {
                      $0.isOnScreen && isWallpaper(bundleID: $0.owningApplication?.bundleIdentifier, layer: $0.windowLayer,
                                  frame: $0.frame, displayFrame: display.frame)
                  }) else { return nil }
            #if compiler(>=5.9)
            let filter = SCContentFilter(desktopIndependentWindow: wallpaper)
            let config = SCStreamConfiguration()
            // A wallpaper renderer may span multiple displays in one window.
            // Crop that window to the launcher's display before downsampling.
            let visible = wallpaper.frame.intersection(display.frame)
            config.sourceRect = CGRect(x: visible.minX - wallpaper.frame.minX,
                                       y: visible.minY - wallpaper.frame.minY,
                                       width: visible.width, height: visible.height)
            let scale = min(1, 2048 / max(visible.width, visible.height))
            config.width = max(1, Int(visible.width * scale))
            config.height = max(1, Int(visible.height * scale))
            config.showsCursor = false
            config.ignoreShadowsSingleWindow = true
            config.includeChildWindows = false
            let image = try await SCScreenshotManager.captureImage(contentFilter: filter, configuration: config)
            guard !Task.isCancelled else { return nil }
            return NSImage(cgImage: image, size: NSSize(width: image.width, height: image.height))
            #else
            // Swift 5.8 builds (macOS 13 SDK) have no SCScreenshotManager: use the neutral surface.
            _ = wallpaper
            return nil
            #endif
        } catch {
            if ProcessInfo.processInfo.environment["BOM_WALLPAPER_DIAGNOSTICS"] == "1" {
                NSLog("Wallpaper snapshot failed: %@", String(describing: error))
            }
            // Permission can be revoked, or the wallpaper can disappear during
            // a Space/display change. Use the neutral surface and retry later.
            return nil
        }
    }
}

@MainActor enum WallpaperAccess {
    static let enabledKey = "launcherWallpaperSnapshotEnabled"
    private static let offeredKey = "launcherWallpaperSnapshotOffered"
    static var enabled: Bool { UserDefaults.standard.object(forKey: enabledKey) as? Bool ?? true }

    static func offerIfNeeded() {
        guard enabled, !CGPreflightScreenCaptureAccess(), !UserDefaults.standard.bool(forKey: offeredKey) else { return }
        UserDefaults.standard.set(true, forKey: offeredKey)
        let alert = NSAlert()
        alert.messageText = "Use your desktop wallpaper?"
        alert.informativeText = "Blockintosh uses a still snapshot of your wallpaper for its blurred background. macOS requires Screen Recording access for this. Only the wallpaper is captured, with no app windows, desktop icons or cursor. Snapshots stay in memory on your Mac. You can change this in Settings."
        alert.addButton(withTitle: "Use wallpaper")
        alert.addButton(withTitle: "Use plain background")
        if alert.runModal() == .alertFirstButtonReturn { requestAccess() }
        else { UserDefaults.standard.set(false, forKey: enabledKey) }
    }

    static func requestAccess() {
        guard !CGPreflightScreenCaptureAccess() else { return }
        if !CGRequestScreenCaptureAccess(),
           let url = URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture") {
            NSWorkspace.shared.open(url)
        }
    }
}


struct LauncherWallpaperBackdrop: View {
    @State private var image: NSImage?
    var body: some View {
        ZStack {
            LauncherWallpaperSurface(image: image)
            WallpaperObserver(image: $image).frame(width: 0, height: 0)
        }.accessibilityHidden(true).allowsHitTesting(false)
    }
}

struct LauncherWallpaperSurface: View {
    let image: NSImage?
    @Environment(\.colorScheme) private var colorScheme
    private var wash: Color { colorScheme == .dark ? .black : .white }
    var body: some View {
        GeometryReader { geometry in
            ZStack {
                colorScheme == .dark ? Color(red: 0.09, green: 0.09, blue: 0.11) : Color.white
                if let image {
                    Image(nsImage: image).resizable().scaledToFill()
                        .frame(width: geometry.size.width, height: geometry.size.height).clipped()
                        .blur(radius: min(18, geometry.size.width * 0.012)).opacity(0.78)
                    wash.opacity(colorScheme == .dark ? WallpaperContrast.dimming(for: image) : WallpaperContrast.lightening(for: image))
                }
                LinearGradient(stops: [.init(color: wash.opacity(0.12), location: 0),
                                       .init(color: wash.opacity(0.35), location: 0.24),
                                       .init(color: wash.opacity(0.69), location: 0.70),
                                       .init(color: wash.opacity(0.96), location: 1)],
                               startPoint: .top, endPoint: .bottom)
            }
        }.accessibilityHidden(true).allowsHitTesting(false)
    }
}

enum WallpaperContrast {
    /// Sample the image rather than the system theme: a dark desktop can use a
    /// bright photo, and a light desktop can use an almost-black wallpaper.
    private static func luminances(for image: NSImage) -> [Double] {
        guard let source = image.cgImage(forProposedRect: nil, context: nil, hints: nil),
              let context = CGContext(data: nil, width: 32, height: 32, bitsPerComponent: 8, bytesPerRow: 128,
                                      space: CGColorSpace(name: CGColorSpace.sRGB)!,
                                      bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue),
              let data = context.data?.assumingMemoryBound(to: UInt8.self) else { return [] }
        context.interpolationQuality = .high
        context.draw(source, in: CGRect(x: 0, y: 0, width: 32, height: 32))
        func linear(_ byte: UInt8) -> Double {
            let value = Double(byte) / 255
            return value <= 0.04045 ? value / 12.92 : pow((value + 0.055) / 1.055, 2.4)
        }
        var luminances: [Double] = []
        for pixel in 0..<1024 {
            let offset = pixel * 4
            luminances.append(0.2126 * linear(data[offset]) + 0.7152 * linear(data[offset + 1]) + 0.0722 * linear(data[offset + 2]))
        }
        // Ignore isolated highlights. Protect exposed copy over broad bright
        // areas while leaving already-dark wallpapers at their normal level.
        return luminances.sorted()
    }
    static func dimming(for image: NSImage) -> Double {
        let values = luminances(for: image)
        guard !values.isEmpty else { return 0 }
        let bright = values[values.count * 9 / 10]
        return bright > 0.10 ? min(0.70, 1 - pow(0.10 / bright, 1 / 2.2)) : 0
    }
    static func lightening(for image: NSImage) -> Double {
        let values = luminances(for: image)
        guard !values.isEmpty else { return 0 }
        let dark = pow(values[values.count / 10], 1 / 2.2)
        return dark < 0.70 ? min(0.62, (0.70 - dark) / (1 - dark)) : 0
    }
}

private struct WallpaperObserver: NSViewRepresentable {
    @Binding var image: NSImage?
    func makeNSView(context: Context) -> WallpaperTrackingView {
        let view = WallpaperTrackingView()
        view.onImage = { image = $0 }
        return view
    }
    func updateNSView(_ view: WallpaperTrackingView, context: Context) {}
}

final class WallpaperTrackingView: NSView {
    var onImage: ((NSImage?) -> Void)?
    var imageURL: (NSScreen) -> URL? = { NSWorkspace.shared.desktopImageURL(for: $0) }
    // Follow the desktop's appearance even if an individual preview or window
    // has an appearance override.
    var systemIsDark: () -> Bool = {
        UserDefaults.standard.persistentDomain(forName: UserDefaults.globalDomain)?["AppleInterfaceStyle"] as? String == "Dark"
    }
    private var observers: [NSObjectProtocol] = []
    private var workspaceObserver: NSObjectProtocol?
    private var appearanceObserver: NSObjectProtocol?
    private var timer: Timer?
    private var loadTask: Task<Void, Never>?
    private var fingerprint: String?
    private var lastSnapshot = Date.distantPast
    var captureAllowed: () -> Bool = { WallpaperAccess.enabled && CGPreflightScreenCaptureAccess() }
    var snapshot: (CGDirectDisplayID) async -> NSImage? = { await WallpaperSnapshot.capture(displayID: $0) }
    var offerAccess: () -> Void = { WallpaperAccess.offerIfNeeded() }

    init() {
        super.init(frame: .zero)
        for name in [NSWindow.didChangeScreenNotification, NSWindow.didChangeOcclusionStateNotification,
                     NSApplication.didChangeScreenParametersNotification, NSApplication.didBecomeActiveNotification] {
            observers.append(NotificationCenter.default.addObserver(forName: name, object: nil, queue: .main) { [weak self] _ in
                self?.refresh(force: true)
            })
        }
        workspaceObserver = NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.activeSpaceDidChangeNotification, object: nil, queue: .main) { [weak self] _ in self?.refresh(force: true) }
        appearanceObserver = DistributedNotificationCenter.default().addObserver(forName: Notification.Name("AppleInterfaceThemeChangedNotification"), object: nil, queue: .main) { [weak self] _ in self?.refresh(force: true) }
    }
    required init?(coder: NSCoder) { fatalError("Use init()") }
    deinit {
        observers.forEach(NotificationCenter.default.removeObserver)
        if let workspaceObserver { NSWorkspace.shared.notificationCenter.removeObserver(workspaceObserver) }
        if let appearanceObserver { DistributedNotificationCenter.default().removeObserver(appearanceObserver) }
        timer?.invalidate(); loadTask?.cancel()
    }
    override var acceptsFirstResponder: Bool { false }
    override func hitTest(_ point: NSPoint) -> NSView? { nil }
    override func viewDidMoveToWindow() {
        super.viewDidMoveToWindow()
        timer?.invalidate(); timer = nil
        guard window != nil else { loadTask?.cancel(); return }
        refresh()
        Task { @MainActor [weak self] in
            try? await Task.sleep(for: .milliseconds(500))
            guard let self, self.window?.isVisible == true else { return }
            self.offerAccess()
            self.refresh(force: true)
        }
        // Metadata catches photo changes; occasional snapshots also catch the
        // current frame of dynamic/video wallpapers without recording a stream.
        timer = Timer.scheduledTimer(withTimeInterval: 5, repeats: true) { [weak self] _ in self?.refresh() }
    }
    func refresh(force: Bool = false) {
        guard let window, window.isVisible, !window.isMiniaturized,
              let screen = window.screen ?? NSScreen.main,
              let displayID = screen.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? CGDirectDisplayID else { return }
        let url = imageURL(screen)
        let dark = systemIsDark()
        let allowed = captureAllowed()
        let metadata = url.flatMap { try? $0.resourceValues(forKeys: [.contentModificationDateKey, .fileSizeKey]) }
        let key = "\(displayID):\(url?.path ?? ""):\(metadata?.contentModificationDate?.timeIntervalSince1970 ?? 0):\(metadata?.fileSize ?? 0):\(dark):\(allowed)"
        guard force || key != fingerprint || (allowed && Date().timeIntervalSince(lastSnapshot) >= 30) else { return }
        fingerprint = key
        lastSnapshot = Date()
        loadTask?.cancel()
        let snapshot = self.snapshot
        loadTask = Task { @MainActor [weak self] in
            let decoded = allowed ? await snapshot(displayID) : nil
            guard !Task.isCancelled, let self, self.fingerprint == key else { return }
            self.onImage?(decoded)
        }
    }
}
