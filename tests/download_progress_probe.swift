import Foundation

// Compile with LauncherDownloadProgress.swift to exercise the production parser.
@main struct DownloadProgressProbe {
    static func main() {
        let json = "{\"type\":\"download-progress\",\"phase\":\"downloading\",\"completedBytes\":50,\"totalBytes\":100}\n"
        let stream = Data(("Preparing…\n" + json + "Minecraft download: 50%\n" + json + "final diagnostic").utf8)
        // Every possible split includes splits within JSON and a Unicode scalar.
        for split in 0...stream.count {
            var parser = BuildDownloadOutput()
            let records = parser.append(Data(stream.prefix(split))) + parser.append(Data(stream.dropFirst(split)), final: true)
            let events = records.compactMap { $0.0 }
            precondition(events.count == 2 && events.allSatisfy { $0.fraction == 0.5 })
            precondition(records.map { $0.1 }.joined() == "Preparing…\nMinecraft download: 50%\nfinal diagnostic")
            precondition(parser.append(Data(), final: true).isEmpty)
        }
        var byteParser = BuildDownloadOutput()
        var count = 0
        for byte in stream { count += byteParser.append(Data([byte])).compactMap { $0.0 }.count }
        precondition(count == 2)
        var parser = BuildDownloadOutput()
        let invalid = json.replacingOccurrences(of: "\"completedBytes\":50", with: "\"completedBytes\":-1")
        precondition(parser.append(Data(invalid.utf8)).first?.0 == nil)
        precondition(BuildDownloadProgress.preparing.fraction == nil)
        let unknown = BuildDownloadProgress(type: "download-progress", phase: "downloading", completedBytes: 0, totalBytes: 0)
        precondition(unknown.fraction == nil)
        let full = BuildDownloadProgress(type: "download-progress", phase: "downloading", completedBytes: 200, totalBytes: 100)
        precondition(full.fraction == 1 && full.title == "DOWNLOADING 100%")
        let verifying = BuildDownloadProgress(type: "download-progress", phase: "verifying", completedBytes: 0, totalBytes: 0)
        precondition(verifying.fraction == 1 && verifying.title == "VERIFYING BUILD")
        let runtime = BuildDownloadProgress(type: "download-progress", phase: "runtime", completedBytes: 0, totalBytes: 0)
        precondition(runtime.fraction == nil && runtime.title == "PREPARING RUNTIME")
        let runtimeJSON = "{\"type\":\"download-progress\",\"phase\":\"runtime\",\"completedBytes\":0,\"totalBytes\":0}\n"
        precondition(parser.append(Data(runtimeJSON.utf8)).first?.0?.phase == "runtime")
        let complete = BuildDownloadProgress(type: "download-progress", phase: "complete", completedBytes: 0, totalBytes: 0)
        precondition(complete.title == "INSTALLED")
        print("Download progress checks passed: all byte splits, Unicode, coalesced records, EOF, invalid data, unknown totals and verification states")
    }
}
