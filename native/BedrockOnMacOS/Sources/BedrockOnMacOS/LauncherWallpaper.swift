import AppKit
import ImageIO
import SwiftUI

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
                        .blur(radius: geometry.size.width * 0.028).opacity(0.78)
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

    init() {
        super.init(frame: .zero)
        for name in [NSWindow.didChangeScreenNotification, NSWindow.didChangeOcclusionStateNotification,
                     NSApplication.didChangeScreenParametersNotification, NSApplication.didBecomeActiveNotification] {
            observers.append(NotificationCenter.default.addObserver(forName: name, object: nil, queue: .main) { [weak self] _ in
                self?.refresh()
            })
        }
        workspaceObserver = NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.activeSpaceDidChangeNotification, object: nil, queue: .main) { [weak self] _ in self?.refresh() }
        appearanceObserver = DistributedNotificationCenter.default().addObserver(forName: Notification.Name("AppleInterfaceThemeChangedNotification"), object: nil, queue: .main) { [weak self] _ in self?.refresh() }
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
        // macOS has no public wallpaper-change notification. Recheck the URL
        // and file metadata while visible; decode only when they change.
        timer = Timer.scheduledTimer(withTimeInterval: 5, repeats: true) { [weak self] _ in self?.refresh() }
    }
    func refresh() {
        guard let window, window.isVisible, let screen = window.screen ?? NSScreen.main else { return }
        let url = imageURL(screen)
        let dark = systemIsDark()
        let metadata = url.flatMap { try? $0.resourceValues(forKeys: [.contentModificationDateKey, .fileSizeKey]) }
        let key = "\(screen.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] ?? "main"):\(url?.path ?? ""):\(metadata?.contentModificationDate?.timeIntervalSince1970 ?? 0):\(metadata?.fileSize ?? 0):\(dark)"
        guard key != fingerprint else { return }
        fingerprint = key
        loadTask?.cancel()
        loadTask = Task { @MainActor [weak self] in
            let decoded = await Task.detached(priority: .utility) { url.flatMap { Self.loadImage($0, dark: dark) } }.value
            guard !Task.isCancelled, let self, self.fingerprint == key else { return }
            self.onImage?(decoded)
        }
    }
    nonisolated static func appearanceIndex(in source: CGImageSource, dark: Bool) -> Int {
        let primary = CGImageSourceGetPrimaryImageIndex(source)
        // Apple wallpapers embed a base64 plist in XMP. Appearance-only HEICs
        // use apr {l,d}; solar/time wallpapers can include an ap {l,d} fallback.
        for index in Set([primary, 0]).sorted() {
            guard let metadata = CGImageSourceCopyMetadataAtIndex(source, index, nil) else { continue }
            for tag in ["apr", "appearance", "solar", "h24"] {
                guard let encoded = CGImageMetadataCopyStringValueWithPath(metadata, nil, "apple_desktop:\(tag)" as CFString) as String?,
                      encoded.utf8.count <= 1_048_576, let data = Data(base64Encoded: encoded),
                      let plist = (try? PropertyListSerialization.propertyList(from: data, format: nil)) as? [String: Any] else { continue }
                let appearances = plist["ap"] as? [String: Any] ?? plist
                if let value = appearances[dark ? "d" : "l"] as? Int,
                   value >= 0, value < CGImageSourceGetCount(source) { return value }
            }
        }
        return primary
    }
    nonisolated static func loadImage(_ url: URL, dark: Bool = false) -> NSImage? {
        guard url.isFileURL, let source = CGImageSourceCreateWithURL(url as CFURL, nil),
              let image = CGImageSourceCreateThumbnailAtIndex(source, appearanceIndex(in: source, dark: dark), [
                kCGImageSourceCreateThumbnailFromImageAlways: true,
                kCGImageSourceCreateThumbnailWithTransform: true,
                kCGImageSourceThumbnailMaxPixelSize: 2048,
                kCGImageSourceShouldCacheImmediately: true
              ] as CFDictionary) else { return nil }
        return NSImage(cgImage: image, size: NSSize(width: image.width, height: image.height))
    }
}
