import AppKit
import SceneKit

// A spherical skybox and a slowly rotating camera, rather than a moving crop
// of one still image. SceneKit renders the sphere on the GPU at a capped rate.
enum LauncherPanoramaScene {
    static let secondsPerTurn: TimeInterval = 240

    static func make(image: NSImage) -> SCNScene {
        let scene = SCNScene()
        scene.background.contents = image
        let camera = SCNNode()
        camera.name = "panorama-camera"
        camera.camera = SCNCamera()
        camera.camera?.projectionDirection = .horizontal
        camera.camera?.fieldOfView = 110
        camera.camera?.wantsHDR = false // The cached HDR source is already tone-mapped.
        camera.eulerAngles = SCNVector3(-0.04, Float.pi / 4, 0)
        scene.rootNode.addChildNode(camera)
        let turn = SCNAction.rotateBy(x: 0, y: .pi * 2, z: 0, duration: secondsPerTurn)
        turn.timingMode = .linear
        camera.runAction(.repeatForever(turn), forKey: "panorama-turn")
        return scene
    }
}

