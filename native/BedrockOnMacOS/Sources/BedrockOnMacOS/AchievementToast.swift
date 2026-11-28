import AppKit
import SwiftUI

/// One unlock the backend announced (scripts/launcher_xbox_events.py UnlockWatcher).
struct AchievementUnlock: Decodable {
    let id: String
    let name: String
    let description: String?
    let gamerscore: Int?
    let icon: String?
}

/// Shows "Achievement unlocked" over the game, as Windows' Xbox Game Bar does.
///
/// Under Wine nothing draws Xbox's own toast, and the game's process can't run
/// delayed UI work reliably on FEX, so the launcher (a normal app with a free
/// main thread) shows a click-through panel above the game, fullscreen too.
@MainActor
final class AchievementToaster {
    static let shared = AchievementToaster()
    static let marker = "BOM_ACHIEVEMENT_UNLOCKED "
    private var queue: [AchievementUnlock] = []
    private var panel: NSPanel?

    /// A trailing partial line that may still become a marker (output arrives in chunks).
    private var pending = ""

    /// Returns the text without marker lines, after queueing their unlocks.
    func consume(_ chunk: String) -> String {
        var text = pending + chunk
        pending = ""
        if let last = text.split(separator: "\n", omittingEmptySubsequences: false).last, !last.isEmpty,
           last.hasPrefix(Self.marker) || Self.marker.hasPrefix(last) {
            pending = String(last)
            text.removeLast(last.count)
        }
        guard text.contains(Self.marker) else { return text }
        var kept: [Substring] = []
        for line in text.split(separator: "\n", omittingEmptySubsequences: false) {
            if line.hasPrefix(Self.marker) {
                let json = line.dropFirst(Self.marker.count)
                if let data = json.data(using: .utf8),
                   let unlock = try? JSONDecoder().decode(AchievementUnlock.self, from: data) {
                    queue.append(unlock)
                }
            } else {
                kept.append(line)
            }
        }
        showNext()
        return kept.joined(separator: "\n")
    }

    private func showNext() {
        guard panel == nil, !queue.isEmpty else { return }
        let unlock = queue.removeFirst()
        let size = NSSize(width: 440, height: 86)
        let mouse = NSEvent.mouseLocation
        guard let screen = NSScreen.screens.first(where: { NSMouseInRect(mouse, $0.frame, false) }) ?? NSScreen.main
        else { return }
        let area = screen.frame
        let shown = NSRect(x: round(area.midX - size.width / 2), y: area.maxY - size.height - 56,
                           width: size.width, height: size.height)
        let panel = NSPanel(contentRect: shown, styleMask: [.borderless, .nonactivatingPanel],
                            backing: .buffered, defer: false)
        panel.level = .screenSaver
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = true
        panel.ignoresMouseEvents = true
        panel.hidesOnDeactivate = false
        panel.isReleasedWhenClosed = false
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
        panel.contentView = NSHostingView(rootView: AchievementCard(unlock: unlock))
        panel.alphaValue = 0
        panel.orderFrontRegardless()
        // macOS's own Glass sound, loaded from the system rather than bundled (nothing to license).
        NSSound(named: "Glass")?.play()
        self.panel = panel
        NSAnimationContext.runAnimationGroup { context in
            context.duration = 0.3
            panel.animator().alphaValue = 1
        }
        Task { @MainActor [weak self] in
            try? await Task.sleep(for: .seconds(6))
            NSAnimationContext.runAnimationGroup({ context in
                context.duration = 0.4
                panel.animator().alphaValue = 0
            }, completionHandler: {
                Task { @MainActor in
                    panel.orderOut(nil)
                    self?.panel = nil
                    self?.showNext()
                }
            })
        }
    }
}

private struct AchievementCard: View {
    let unlock: AchievementUnlock

    var body: some View {
        HStack(spacing: 14) {
            icon
                .frame(width: 54, height: 54)
                .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
            VStack(alignment: .leading, spacing: 3) {
                Text("ACHIEVEMENT UNLOCKED")
                    .font(.system(size: 10, weight: .heavy)).tracking(1.2)
                    .foregroundStyle(.white.opacity(0.7))
                Text(unlock.name)
                    .font(.system(size: 17, weight: .semibold))
                    .foregroundStyle(.white)
                    .lineLimit(1)
                if let description = unlock.description, !description.isEmpty {
                    Text(description)
                        .font(.system(size: 12))
                        .foregroundStyle(.white.opacity(0.75))
                        .lineLimit(1)
                }
            }
            Spacer(minLength: 8)
            if let score = unlock.gamerscore {
                HStack(spacing: 3) {
                    Image(systemName: "trophy.fill").font(.system(size: 12, weight: .semibold))
                    Text("\(score)").font(.system(size: 15, weight: .bold, design: .rounded))
                }
                .foregroundStyle(.white)
                .padding(.horizontal, 10).padding(.vertical, 6)
                .background(Capsule().fill(Color(red: 0.06, green: 0.49, blue: 0.06)))
            }
        }
        .padding(.horizontal, 16)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(RoundedRectangle(cornerRadius: 18, style: .continuous).fill(.ultraThinMaterial))
        .background(RoundedRectangle(cornerRadius: 18, style: .continuous).fill(Color.black.opacity(0.35)))
        .environment(\.colorScheme, .dark)
    }

    @ViewBuilder private var icon: some View {
        if let path = unlock.icon, let image = NSImage(contentsOfFile: path) {
            Image(nsImage: image).resizable().scaledToFill()
        } else {
            ZStack {
                Color(red: 0.06, green: 0.49, blue: 0.06)
                Image(systemName: "trophy.fill").font(.system(size: 24)).foregroundStyle(.white)
            }
        }
    }
}
