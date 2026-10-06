import AppKit
import SceneKit

// Compile with LauncherPanoramaScene.swift. This renders the production scene
// at controlled timestamps, without touching a launcher preference or game.
@main struct PanoramaMotionProbe {
    static func main() {
        _ = NSApplication.shared
        let image = fixture()
        let scene = LauncherPanoramaScene.make(image: image)
        let renderer = makeRenderer(scene)
        let first = pixels(renderer.snapshot(atTime: 0, with: CGSize(width: 320, height: 180), antialiasingMode: .none))
        let later = pixels(renderer.snapshot(atTime: 20, with: CGSize(width: 320, height: 180), antialiasingMode: .none))
        let continued = pixels(renderer.snapshot(atTime: 60, with: CGSize(width: 320, height: 180), antialiasingMode: .none))
        let wrapped = pixels(renderer.snapshot(atTime: LauncherPanoramaScene.secondsPerTurn, with: CGSize(width: 320, height: 180), antialiasingMode: .none))
        precondition(difference(first, later) > 2, "Panorama must visibly move while the selected build stays unchanged")
        precondition(difference(later, continued) > 2, "Panorama must keep moving after the initial transition")
        precondition(difference(first, wrapped) < 1, "A full turn must wrap without a jump")

        let stillScene = LauncherPanoramaScene.make(image: image, motionEnabled: false)
        let still = makeRenderer(stillScene)
        let a = pixels(still.snapshot(atTime: 0, with: CGSize(width: 320, height: 180), antialiasingMode: .none))
        let b = pixels(still.snapshot(atTime: 60, with: CGSize(width: 320, height: 180), antialiasingMode: .none))
        precondition(difference(a, b) == 0, "Reduce Motion must leave a stable panorama")
        let camera = stillScene.rootNode.childNode(withName: "panorama-camera", recursively: false)!
        LauncherPanoramaScene.setMotionEnabled(true, in: stillScene)
        precondition(camera.action(forKey: "panorama-turn") != nil, "Motion can resume after Reduce Motion is disabled")
        LauncherPanoramaScene.setMotionEnabled(false, in: stillScene)
        precondition(camera.action(forKey: "panorama-turn") == nil, "Enabling Reduce Motion stops the turn")
        print("Rendered panorama checks passed: ongoing movement, complete-turn continuity, Reduce Motion, and motion re-enable")
    }

    static func makeRenderer(_ scene: SCNScene) -> SCNRenderer {
        let value = SCNRenderer(device: nil, options: nil)
        value.scene = scene
        value.pointOfView = scene.rootNode.childNode(withName: "panorama-camera", recursively: false)
        value.isPlaying = true
        return value
    }

    static func fixture() -> NSImage {
        let width = 512, height = 256
        var bytes = [UInt8]()
        for y in 0..<height {
            for x in 0..<width {
                let angle = Double(x) / Double(width) * 2 * .pi
                bytes += [UInt8((sin(angle) + 1) * 100 + 20), UInt8((cos(angle) + 1) * 100 + 20), UInt8(y / 2 + 20), 255]
            }
        }
        let image = CGImage(width: width, height: height, bitsPerComponent: 8, bitsPerPixel: 32, bytesPerRow: width * 4,
                            space: CGColorSpace(name: CGColorSpace.sRGB)!,
                            bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.premultipliedLast.rawValue),
                            provider: CGDataProvider(data: Data(bytes) as CFData)!, decode: nil, shouldInterpolate: true, intent: .defaultIntent)!
        return NSImage(cgImage: image, size: NSSize(width: width, height: height))
    }

    static func pixels(_ image: NSImage) -> [UInt8] {
        let rep = NSBitmapImageRep(data: image.tiffRepresentation!)!
        return Array(UnsafeBufferPointer(start: rep.bitmapData!, count: rep.bytesPerRow * rep.pixelsHigh))
    }

    static func difference(_ a: [UInt8], _ b: [UInt8]) -> Double {
        precondition(a.count == b.count)
        return Double(zip(a, b).reduce(0) { $0 + abs(Int($1.0) - Int($1.1)) }) / Double(a.count)
    }
}
