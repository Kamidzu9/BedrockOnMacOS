import Foundation

@main struct LogBufferProbe {
    static func main() {
        let buffer = LauncherLogBuffer()
        precondition(buffer.append(Data("start\n".utf8)))
        // Model an unresponsive main actor while the runtime floods its log.
        for _ in 0..<16_384 {
            precondition(!buffer.append(Data(repeating: 120, count: 4096)))
        }
        precondition(!buffer.append(Data("final diagnostic\n".utf8)))
        let tail = buffer.take()
        precondition(tail.utf8.count < 132_000)
        precondition(tail.contains("Activity output trimmed"))
        precondition(tail.hasSuffix("final diagnostic\n"))
        precondition(buffer.take().isEmpty)
        precondition(buffer.append(Data("café\n".utf8)))
        precondition(buffer.take() == "café\n")
        precondition(buffer.append(Data("Licensed main image staged on ".utf8)))
        precondition(!buffer.append(Data("verified RAM disk.\n".utf8)))
        precondition(!buffer.append(Data(repeating: 120, count: 262_144)))
        precondition(buffer.take().contains("Licensed main image staged on verified RAM disk."))
        let concurrent = LauncherLogBuffer()
        DispatchQueue.concurrentPerform(iterations: 1000) { _ in
            _ = concurrent.append(Data(repeating: 120, count: 4096))
        }
        precondition(concurrent.take().utf8.count < 132_000)
        print("PASS: 64 MiB flood, one delivery, bounded tail, relaunch, Unicode and concurrent writers")
    }
}
