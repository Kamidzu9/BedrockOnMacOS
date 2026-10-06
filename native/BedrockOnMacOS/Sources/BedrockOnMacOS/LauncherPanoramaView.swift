import AppKit
import SceneKit
import SwiftUI

struct LauncherPanoramaView: NSViewRepresentable {
    let imagePath: String
    let motionEnabled: Bool

    func makeNSView(context: Context) -> PanoramaSceneView {
        let view = PanoramaSceneView(frame: .zero)
        view.configure(imagePath: imagePath, motionEnabled: motionEnabled)
        return view
    }

    func updateNSView(_ view: PanoramaSceneView, context: Context) {
        view.configure(imagePath: imagePath, motionEnabled: motionEnabled)
    }

    static func dismantleNSView(_ view: PanoramaSceneView, coordinator: ()) {
        view.isPlaying = false
        view.rendersContinuously = false
    }
}

final class PanoramaSceneView: SCNView {
    private var imagePath: String?
    private var motionEnabled = true
    private var observers: [NSObjectProtocol] = []

    override init(frame: NSRect, options: [String: Any]? = nil) {
        super.init(frame: frame, options: options)
        preferredFramesPerSecond = 30
        antialiasingMode = .none // The launcher applies its own scene blur.
        allowsCameraControl = false
        backgroundColor = .black
        for name in [NSWindow.didChangeOcclusionStateNotification,
                     NSWindow.didMiniaturizeNotification, NSWindow.didDeminiaturizeNotification,
                     NSApplication.didBecomeActiveNotification, NSApplication.didResignActiveNotification] {
            observers.append(NotificationCenter.default.addObserver(forName: name, object: nil, queue: .main) { [weak self] _ in
                self?.updatePlayback()
            })
        }
    }

    required init?(coder: NSCoder) { fatalError("Use init(frame:options:)") }
    deinit { observers.forEach(NotificationCenter.default.removeObserver) }
    override var acceptsFirstResponder: Bool { false }
    override func hitTest(_ point: NSPoint) -> NSView? { nil }
    override func viewDidMoveToWindow() { super.viewDidMoveToWindow(); updatePlayback() }

    func configure(imagePath: String, motionEnabled: Bool) {
        if self.imagePath != imagePath, let image = LauncherImages.load(imagePath) {
            self.imagePath = imagePath
            scene = LauncherPanoramaScene.make(image: image, motionEnabled: motionEnabled)
            pointOfView = scene?.rootNode.childNode(withName: "panorama-camera", recursively: false)
        }
        self.motionEnabled = motionEnabled
        if let scene { LauncherPanoramaScene.setMotionEnabled(motionEnabled, in: scene) }
        updatePlayback()
    }

    private func updatePlayback() {
        let visible = window?.isVisible == true && window?.occlusionState.contains(.visible) == true
        let playing = motionEnabled && visible && NSApp.isActive
        isPlaying = playing
        rendersContinuously = playing
        needsDisplay = true
    }
}
