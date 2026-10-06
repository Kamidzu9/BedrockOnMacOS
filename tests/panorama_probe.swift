import AppKit
import ImageIO

// Compile alongside LauncherPanorama.swift. Uses scratch fixtures only; no app
// preferences, Wine prefixes, or the user's panorama cache are touched.
@main struct PanoramaProbe {
    static func main() throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("bom-panorama-" + UUID().uuidString)
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: root) }
        let build = root.appendingPathComponent("build")
        let ui = build.appendingPathComponent("data/resource_packs/vanilla/textures/ui")
        let cache = root.appendingPathComponent("cache")
        try FileManager.default.createDirectory(at: ui, withIntermediateDirectories: true)
        precondition(LauncherPanorama.cachedPath(build.path, cacheDirectory: cache) == nil, "Missing sources must fall back")

        for face in 0..<6 { try png(ui.appendingPathComponent("panorama_\(face).png"), size: 4) }
        guard let first = LauncherPanorama.cachedPath(build.path, cacheDirectory: cache) else { fatalError("PNG cubemap did not assemble") }
        let originalDate = try URL(fileURLWithPath: first).resourceValues(forKeys: [.contentModificationDateKey]).contentModificationDate
        precondition(LauncherPanorama.cachedPath(build.path, cacheDirectory: cache) == first, "Same build must reuse its cache")
        let reusedDate = try URL(fileURLWithPath: first).resourceValues(forKeys: [.contentModificationDateKey]).contentModificationDate
        precondition(reusedDate == originalDate, "Cache hit must not rewrite")
        let pixel = try center(first)
        precondition(zip(pixel, [30, 70, 100]).allSatisfy { abs(Int($0.0) - $0.1) <= 1 }, "PNG colors must survive projection: \(pixel)")

        try Data("broken cache".utf8).write(to: URL(fileURLWithPath: first))
        precondition(LauncherPanorama.cachedPath(build.path, cacheDirectory: cache) == first, "Corrupt cache must regenerate")
        let repairedPixel = try center(first)
        precondition(repairedPixel == pixel, "Regenerated cache must be valid")
        try png(ui.appendingPathComponent("panorama_0.png"), size: 8)
        precondition(LauncherPanorama.cachedPath(build.path, cacheDirectory: cache) == nil, "Mismatched face sizes must fall back")
        try png(ui.appendingPathComponent("panorama_0.png"), size: 4)
        let changed = LauncherPanorama.cachedPath(build.path, cacheDirectory: cache)
        precondition(changed != nil && changed != first, "Source changes must invalidate per-build cache")
        try Data("not an image".utf8).write(to: ui.appendingPathComponent("panorama_3.png"))
        precondition(LauncherPanorama.cachedPath(build.path, cacheDirectory: cache) == nil, "Malformed source must fall back")

        // The cache must retain the whole sphere, not only the initial view.
        let colors: [[UInt8]] = [[220, 20, 20], [20, 220, 20], [20, 20, 220], [220, 220, 20], [220, 20, 220], [20, 220, 220]]
        for face in 0..<6 { try png(ui.appendingPathComponent("panorama_\(face).png"), size: 4, color: colors[face]) }
        let sphere = LauncherPanorama.cachedPath(build.path, cacheDirectory: cache)!
        for (face, x, y) in [(0, 1024, 512), (1, 1536, 512), (2, 0, 512), (3, 512, 512), (4, 1024, 16), (5, 1024, 1000)] {
            let actual = try sample(sphere, x: x, y: y)
            precondition(actual == colors[face], "Full sphere must include face \(face)")
        }
        let seamLeft = try sample(sphere, x: 0, y: 512), seamRight = try sample(sphere, x: 2047, y: 512)
        precondition(seamLeft == seamRight, "360-degree wrap must be continuous")

        // ImageIO Radiance decoding plus tone-mapping: 4x4 old-style RGBE.
        var hdr = Data("#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y 4 +X 4\n".utf8)
        for _ in 0..<16 { hdr.append(contentsOf: [128, 128, 128, 132]) }
        for face in 0..<6 { try hdr.write(to: ui.appendingPathComponent("panoramahdr_\(face).hdr")) }
        guard let high = LauncherPanorama.cachedPath(build.path, cacheDirectory: cache) else { fatalError("HDR cubemap did not assemble") }
        let hdrPixel = try center(high)
        precondition(hdrPixel[0] > 100 && hdrPixel[0] < 255 && Set(hdrPixel).count == 1, "HDR highlights must be tone-mapped without clipping")
        print("Panorama checks passed: full 360-degree sphere, six directions and wrap seam, PNG, HDR, missing/malformed/mismatched sources, cache reuse, invalidation, and repair")
        if CommandLine.arguments.count > 1 {
            guard let real = LauncherPanorama.cachedPath(CommandLine.arguments[1], cacheDirectory: cache) else { fatalError("Installed build panorama failed") }
            print("Installed build panorama decoded and assembled: \(real)")
        }
    }

    static func png(_ url: URL, size: Int, color: [UInt8] = [30, 70, 100]) throws {
        var pixels = [UInt8]()
        for _ in 0..<(size * size) { pixels += color + [255] }
        let provider = CGDataProvider(data: Data(pixels) as CFData)!
        let image = CGImage(width: size, height: size, bitsPerComponent: 8, bitsPerPixel: 32,
                            bytesPerRow: size * 4, space: CGColorSpace(name: CGColorSpace.sRGB)!,
                            bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.premultipliedLast.rawValue),
                            provider: provider, decode: nil, shouldInterpolate: false, intent: .defaultIntent)!
        let output = CGImageDestinationCreateWithURL(url as CFURL, "public.png" as CFString, 1, nil)!
        CGImageDestinationAddImage(output, image, nil)
        precondition(CGImageDestinationFinalize(output))
    }

    static func center(_ path: String) throws -> [UInt8] {
        try sample(path, x: 1024, y: 512)
    }

    static func sample(_ path: String, x: Int, y: Int) throws -> [UInt8] {
        let source = CGImageSourceCreateWithURL(URL(fileURLWithPath: path) as CFURL, nil)!
        let image = CGImageSourceCreateImageAtIndex(source, 0, nil)!
        precondition(image.width == 2048 && image.height == 1024)
        let cropped = image.cropping(to: CGRect(x: x, y: y, width: 1, height: 1))!
        var pixel = [UInt8](repeating: 0, count: 4)
        pixel.withUnsafeMutableBytes { buffer in
            let context = CGContext(data: buffer.baseAddress, width: 1, height: 1, bitsPerComponent: 8, bytesPerRow: 4,
                                    space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
            context.draw(cropped, in: CGRect(x: 0, y: 0, width: 1, height: 1))
        }
        return Array(pixel.prefix(3))
    }
}
