import Foundation

struct BuildDownloadProgress: Decodable {
    let type: String
    let phase: String
    let completedBytes: UInt64
    let totalBytes: UInt64

    static let preparing = BuildDownloadProgress(type: "download-progress", phase: "preparing", completedBytes: 0, totalBytes: 0)
    var fraction: Double? {
        if phase == "complete" || phase == "verifying" { return 1 }
        guard phase == "downloading", totalBytes > 0 else { return nil }
        return min(1, Double(completedBytes) / Double(totalBytes))
    }
    var title: String {
        switch phase {
        case "downloading": return fraction.map { "DOWNLOADING \(Int($0 * 100))%" } ?? "DOWNLOADING"
        case "verifying": return "VERIFYING BUILD"
        case "runtime": return "PREPARING RUNTIME"
        case "complete": return "INSTALLED"
        default: return "PREPARING DOWNLOAD"
        }
    }
    var detail: String {
        guard phase == "downloading", totalBytes > 0 else {
            if phase == "runtime" { return "Setting up your profile for Minecraft…" }
            return phase == "verifying" ? "Checking Minecraft files…" : phase == "complete" ? "Ready to play" : "Contacting Microsoft Store…"
        }
        let formatter = ByteCountFormatter()
        formatter.countStyle = .file
        let completed = formatter.string(fromByteCount: Int64(clamping: completedBytes))
        let total = formatter.string(fromByteCount: Int64(clamping: totalBytes))
        return "\(completed) of \(total)"
    }
}

// Pipe reads can split a JSON record or UTF-8 character at any byte. Decode
// complete lines and flush the final fragment before finishing the operation.
struct BuildDownloadOutput {
    private var buffer = Data()

    mutating func append(_ data: Data, final: Bool = false) -> [(BuildDownloadProgress?, String)] {
        buffer.append(data)
        var lines: [Data] = []
        while let newline = buffer.firstIndex(of: 10) {
            lines.append(Data(buffer[...newline]))
            buffer.removeSubrange(...newline)
        }
        if final || buffer.count > 65_536 {
            if !buffer.isEmpty { lines.append(buffer) }
            buffer.removeAll(keepingCapacity: true)
        }
        return lines.map { line in
            if let event = try? JSONDecoder().decode(BuildDownloadProgress.self, from: line),
               event.type == "download-progress",
               ["preparing", "downloading", "verifying", "runtime", "complete"].contains(event.phase) {
                return (event, "")
            }
            return (nil, String(decoding: line, as: UTF8.self))
        }
    }
}

