import Foundation

// The process reader must keep draining even when SwiftUI is busy. Bound the
// pending Activity tail as well as the displayed log, with one scheduled delivery.
final class LauncherLogBuffer: @unchecked Sendable {
    private let lock = NSLock()
    private let capacity = 128 * 1024
    private var pending = Data()
    private var scheduled = false
    private var truncated = false
    private var staged = false
    private var scanTail = Data()

    func append(_ data: Data) -> Bool {
        lock.lock()
        defer { lock.unlock() }
        let scan = scanTail + data
        if String(decoding: scan, as: UTF8.self).contains("Licensed main image staged on verified RAM disk.") {
            staged = true
        }
        scanTail = Data(scan.suffix(64))
        if data.count >= capacity {
            pending = Data(data.suffix(capacity))
            truncated = true
        } else {
            let overflow = pending.count + data.count - capacity
            if overflow > 0 {
                pending.removeFirst(overflow)
                truncated = true
            }
            pending.append(data)
        }
        guard !scheduled else { return false }
        scheduled = true
        return true
    }

    func take() -> String {
        lock.lock()
        defer { lock.unlock() }
        let text = (truncated ? "\n[Activity output trimmed; saved runtime output is in the persistent launch log (up to 16 MiB).]\n" : "")
            + (truncated && staged ? "Licensed main image staged on verified RAM disk.\n" : "")
            + String(decoding: pending, as: UTF8.self)
        pending.removeAll(keepingCapacity: true)
        truncated = false
        staged = false
        scheduled = false
        return text
    }
}
