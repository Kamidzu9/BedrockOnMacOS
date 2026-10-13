import Foundation
import Darwin
import SwiftUI

/// Owns one local IPC worker for the lifetime of the launcher, including play.
/// Settings are launcher-wide and apply immediately, independently of Xbox.
@MainActor
final class DiscordPresence: ObservableObject {
    static let applicationID = "1558843816000360539"
    @Published var enabled = UserDefaults.standard.object(forKey: "discordPresence") as? Bool ?? true {
        didSet { changed("discordPresence", enabled) }
    }
    @Published var showLauncher = UserDefaults.standard.object(forKey: "discordShowLauncher") as? Bool ?? true {
        didSet { changed("discordShowLauncher", showLauncher) }
    }
    @Published var shareActivity = UserDefaults.standard.object(forKey: "discordShareActivity") as? Bool ?? true {
        didSet { changed("discordShareActivity", shareActivity) }
    }
    @Published private(set) var status = "Waiting for Discord desktop"
    var onChange: (() -> Void)?
    private var worker: Process?
    private var input: Pipe?
    private var output: Pipe?
    private var received = Data()
    private var retryAfter = Date.distantPast
    private let writer = DispatchQueue(label: "dev.blockintosh.discord-input", qos: .utility)

    private func changed(_ key: String, _ value: Any) {
        UserDefaults.standard.set(value, forKey: key)
        retryAfter = .distantPast
        onChange?()
    }

    func update(_ snapshot: [String: Any], makeWorker: () throws -> Process) {
        guard enabled else { stop(); status = "Discord presence off"; return }
        if worker == nil {
            guard Date() >= retryAfter else { return }
            do {
                let task = try makeWorker()
                let incoming = Pipe(), outgoing = Pipe()
                // A worker exit must produce a write error, never SIGPIPE in
                // the launcher. This flag is local to this pipe descriptor.
                _ = fcntl(incoming.fileHandleForWriting.fileDescriptor, F_SETNOSIGPIPE, 1)
                input = incoming; output = outgoing; received = Data()
                task.standardInput = incoming
                task.standardOutput = outgoing
                task.standardError = FileHandle.nullDevice
                outgoing.fileHandleForReading.readabilityHandler = { [weak self] handle in
                    let data = handle.availableData
                    if data.isEmpty { handle.readabilityHandler = nil; return }
                    Task { @MainActor in self?.receive(data) }
                }
                task.terminationHandler = { [weak self] completed in
                    Task { @MainActor in
                        guard let self, self.worker === completed else { return }
                        self.stop()
                        self.retryAfter = Date().addingTimeInterval(30)
                        self.status = "Discord unavailable; retrying automatically"
                    }
                }
                worker = task
                try task.run()
            } catch {
                stop()
                retryAfter = Date().addingTimeInterval(30)
                status = "Discord unavailable; retrying automatically"
                return
            }
        }
        let value = snapshot.merging(["enabled": enabled, "applicationID": Self.applicationID,
                                      "showLauncher": showLauncher, "shareActivity": shareActivity]) { _, new in new }
        guard let data = try? JSONSerialization.data(withJSONObject: value), data.count < 16_384,
              let handle = input?.fileHandleForWriting else { return }
        writer.async { try? handle.write(contentsOf: data + Data([10])) }
    }

    private func receive(_ data: Data) {
        guard enabled, worker != nil else { return }
        received.append(data)
        guard received.count < 16_384 else { received.removeAll(); return }
        while let newline = received.firstIndex(of: 10) {
            let line = received[..<newline]
            received.removeSubrange(...newline)
            if let value = try? JSONDecoder().decode(WorkerStatus.self, from: Data(line)) { status = value.status }
        }
    }

    func stop() {
        // EOF lets the worker clear SET_ACTIVITY before closing its IPC socket.
        // Also works when the launcher exits unexpectedly and its pipe closes.
        if let handle = input?.fileHandleForWriting { writer.async { try? handle.close() } }
        input = nil
        output?.fileHandleForReading.readabilityHandler = nil
        output = nil
        worker = nil
    }

    private struct WorkerStatus: Decodable { let status: String }
}

struct DiscordSettingsView: View {
    @ObservedObject var presence: DiscordPresence
    var body: some View {
        LauncherPanel(title: "DISCORD RICH PRESENCE") {
            Toggle("Share activity on Discord", isOn: $presence.enabled)
                .toggleStyle(.switch).controlSize(.mini)
            Text(presence.status).font(.system(size: 10)).foregroundStyle(LauncherTheme.muted)
                .accessibilityLabel("Discord status: " + presence.status)
            Toggle("Show launcher activity", isOn: $presence.showLauncher)
                .toggleStyle(.switch).controlSize(.mini).disabled(!presence.enabled)
            Toggle("Share detected game activity", isOn: $presence.shareActivity)
                .toggleStyle(.switch).controlSize(.mini).disabled(!presence.enabled)
            LauncherNote("Shows Minecraft edition, version and elapsed time while playing. Detected activity can include Singleplayer, LAN, servers and Realms. Applies immediately to all profiles, including Offline play.")
            LauncherNote("Discord desktop must be running with activity sharing enabled.")
        }
    }
}
