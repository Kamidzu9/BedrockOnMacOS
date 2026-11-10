import Carbon
import Foundation

/// Cmd+Opt+Q as a system-wide hotkey while Minecraft runs, so a hung or zombie game, one with no window left to
/// take the keys, can still be quit. The game's own process handles the same keys when the launcher is closed
/// (native/game_overlay.m); while this hotkey is registered, it takes them first.
@MainActor
final class LauncherQuitHotKey {
    static let shared = LauncherQuitHotKey()

    private var hotKey: EventHotKeyRef?
    private var handler: EventHandlerRef?
    private var action: (() -> Void)?

    func setActive(_ active: Bool, action: @escaping () -> Void) {
        self.action = action
        active ? register() : unregister()
    }

    private func register() {
        guard hotKey == nil else { return }
        if handler == nil {
            var type = EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed))
            InstallEventHandler(GetApplicationEventTarget(), { _, _, _ in
                Task { @MainActor in LauncherQuitHotKey.shared.action?() }
                return noErr
            }, 1, &type, nil, &handler)
        }
        let identifier = EventHotKeyID(signature: OSType(0x424F_4D51) /* BOMQ */, id: 1)
        RegisterEventHotKey(UInt32(kVK_ANSI_Q), UInt32(cmdKey | optionKey), identifier, GetApplicationEventTarget(), 0, &hotKey)
    }

    private func unregister() {
        if let hotKey { UnregisterEventHotKey(hotKey) }
        hotKey = nil
    }
}
