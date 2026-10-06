import AppKit
import CryptoKit
import ImageIO

// Assemble only assets belonging to this installed build. Resource-pack caches
// in a Wine prefix have no reliable build provenance and may contain overrides.
// All discovery, decoding, projection, and cache writes run off the UI thread.
enum LauncherPanorama {
    // v1 cached a single camera angle. v2 retains the entire sphere so the
    // renderer can rotate through every face without reprojecting each frame.
    private static let revision = "panorama-v2-spherical"
    private struct Face {
        let size: Int
        let pixels: [UInt8]
    }

    static func sourceFaces(_ buildPath: String) -> [URL]? {
        let root = URL(fileURLWithPath: buildPath).appendingPathComponent("data/resource_packs")
        // Prefer the base game's active vanilla panorama, not alternate or
        // installed Marketplace artwork. Older builds ship the PNG equivalent.
        for pack in ["vanilla", "vanilla_base"] {
            for (stem, ext) in [("panoramahdr", "hdr"), ("panorama", "png")] {
                let paths = (0..<6).map { root.appendingPathComponent("\(pack)/textures/ui/\(stem)_\($0).\(ext)") }
                if paths.allSatisfy({ FileManager.default.fileExists(atPath: $0.path) }) { return paths }
            }
        }
        return nil
    }

    static func cachedPath(_ buildPath: String, cacheDirectory: URL? = nil) -> String? {
        guard let sources = sourceFaces(buildPath) else { return nil }
        var fingerprint = revision + buildPath
        for source in sources {
            guard let values = try? source.resourceValues(forKeys: [.isRegularFileKey, .isSymbolicLinkKey, .fileSizeKey, .contentModificationDateKey]),
                  values.isRegularFile == true, values.isSymbolicLink != true,
                  let size = values.fileSize, size > 0, size <= 16 * 1024 * 1024 else { return nil }
            fingerprint += "\(source.path):\(size):\(values.contentModificationDate?.timeIntervalSince1970 ?? 0)"
        }
        let key = SHA256.hash(data: Data(fingerprint.utf8)).map { String(format: "%02x", $0) }.joined()
        let folder = cacheDirectory ?? FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("BedrockOnMacOS/panoramas")
        let target = folder.appendingPathComponent(key + ".png")
        if validCache(target) { return target.path }
        guard !Task.isCancelled else { return nil }
        let faces = sources.compactMap(decode)
        guard faces.count == 6, Set(faces.map(\.size)).count == 1,
              let image = project(faces), !Task.isCancelled else { return nil }
        do {
            try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
            let staged = folder.appendingPathComponent(UUID().uuidString + ".png")
            defer { try? FileManager.default.removeItem(at: staged) }
            guard let output = CGImageDestinationCreateWithURL(staged as CFURL, "public.png" as CFString, 1, nil) else { return nil }
            CGImageDestinationAddImage(output, image, nil)
            guard CGImageDestinationFinalize(output) else { return nil }
            // Atomic publication also repairs a corrupt cache; two windows
            // producing the same fingerprint can safely publish identical data.
            try Data(contentsOf: staged).write(to: target, options: .atomic)
            guard validCache(target) else { return nil }
            return target.path
        } catch { return validCache(target) ? target.path : nil }
    }

    private static func validCache(_ url: URL) -> Bool {
        guard let values = try? url.resourceValues(forKeys: [.isRegularFileKey, .isSymbolicLinkKey, .fileSizeKey]),
              values.isRegularFile == true, values.isSymbolicLink != true,
              let bytes = values.fileSize, bytes > 0, bytes <= 8 * 1024 * 1024,
              let source = CGImageSourceCreateWithURL(url as CFURL, nil),
              let info = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any],
              info[kCGImagePropertyPixelWidth] as? Int == 2048,
              info[kCGImagePropertyPixelHeight] as? Int == 1024 else { return false }
        return CGImageSourceCreateImageAtIndex(source, 0, nil) != nil
    }

    private static func decode(_ url: URL) -> Face? {
        guard let source = CGImageSourceCreateWithURL(url as CFURL, nil),
              let info = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any],
              let width = info[kCGImagePropertyPixelWidth] as? Int,
              let height = info[kCGImagePropertyPixelHeight] as? Int,
              width == height, width > 0, width <= 2048,
              let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else { return nil }
        let count = width * height * 4
        var pixels = [UInt8](repeating: 255, count: count)
        if url.pathExtension == "hdr" {
            // Radiance is linear HDR. ImageIO's default 8-bit conversion clips
            // bright sky/foliage; tone-map float samples before sRGB conversion.
            var linear = [Float](repeating: 0, count: count)
            let drawn = linear.withUnsafeMutableBytes { buffer -> Bool in
                guard let space = CGColorSpace(name: CGColorSpace.extendedLinearSRGB),
                      let context = CGContext(data: buffer.baseAddress, width: width, height: height, bitsPerComponent: 32,
                                              bytesPerRow: width * 16, space: space,
                                              bitmapInfo: CGBitmapInfo.floatComponents.rawValue | CGBitmapInfo.byteOrder32Little.rawValue | CGImageAlphaInfo.premultipliedLast.rawValue) else { return false }
                context.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
                return true
            }
            guard drawn else { return nil }
            for index in 0..<count where index % 4 != 3 {
                let value = linear[index].isFinite ? max(0, linear[index]) * 0.7 : 0
                let mapped = value / (1 + value)
                let srgb = mapped <= 0.0031308 ? mapped * 12.92 : 1.055 * pow(mapped, 1 / 2.4) - 0.055
                pixels[index] = UInt8(clamping: Int(srgb * 255))
            }
        } else {
            let drawn = pixels.withUnsafeMutableBytes { buffer -> Bool in
                guard let space = CGColorSpace(name: CGColorSpace.sRGB),
                      let context = CGContext(data: buffer.baseAddress, width: width, height: height, bitsPerComponent: 8,
                                              bytesPerRow: width * 4, space: space,
                                              bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { return false }
                context.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
                return true
            }
            guard drawn else { return nil }
        }
        return Face(size: width, pixels: pixels)
    }

    private static func project(_ faces: [Face]) -> CGImage? {
        let width = 2048, height = 1024
        var pixels = [UInt8](repeating: 255, count: width * height * 4)
        for row in 0..<height {
            if Task.isCancelled { return nil }
            let latitude = .pi / 2 - (Double(row) + 0.5) / Double(height) * .pi
            let y = sin(latitude), horizon = cos(latitude)
            for column in 0..<width {
                let longitude = ((Double(column) + 0.5) / Double(width) * 2 - 1) * .pi
                let x = horizon * sin(longitude), z = horizon * cos(longitude)
                let ax = abs(x), ay = abs(y), az = abs(z)
                let face: Int, u: Double, v: Double
                if ay >= ax && ay >= az {
                    face = y > 0 ? 4 : 5; u = x / ay; v = y > 0 ? z / ay : -z / ay
                } else if ax >= az {
                    face = x > 0 ? 1 : 3; u = x > 0 ? -z / ax : z / ax; v = -y / ax
                } else {
                    face = z > 0 ? 0 : 2; u = z > 0 ? x / az : -x / az; v = -y / az
                }
                let source = faces[face], limit = source.size - 1
                let sx = min(Double(limit), max(0, (u + 1) * 0.5 * Double(limit)))
                let sy = min(Double(limit), max(0, (v + 1) * 0.5 * Double(limit)))
                let left = Int(sx), top = Int(sy), right = min(limit, left + 1), bottom = min(limit, top + 1)
                let fx = sx - Double(left), fy = sy - Double(top)
                for channel in 0..<3 {
                    let a = Double(source.pixels[(top * source.size + left) * 4 + channel])
                    let b = Double(source.pixels[(top * source.size + right) * 4 + channel])
                    let c = Double(source.pixels[(bottom * source.size + left) * 4 + channel])
                    let d = Double(source.pixels[(bottom * source.size + right) * 4 + channel])
                    pixels[(row * width + column) * 4 + channel] = UInt8(clamping: Int((a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy))
                }
            }
        }
        guard let provider = CGDataProvider(data: Data(pixels) as CFData), let space = CGColorSpace(name: CGColorSpace.sRGB) else { return nil }
        return CGImage(width: width, height: height, bitsPerComponent: 8, bitsPerPixel: 32, bytesPerRow: width * 4,
                       space: space, bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.premultipliedLast.rawValue),
                       provider: provider, decode: nil, shouldInterpolate: true, intent: .defaultIntent)
    }
}
