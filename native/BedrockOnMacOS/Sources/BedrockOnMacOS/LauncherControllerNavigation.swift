import AppKit
import GameController
import SwiftUI

extension Notification.Name {
    /// LB / RB: the previous (-1) or next (+1) sidebar page
    static let launcherControllerPage = Notification.Name("BlockintoshControllerPage")
}

/// The launcher with a controller, on every page, sheet and menu.
///
/// The launcher's controls already describe themselves to accessibility (role, frame, press), so this walks the key
/// window's accessibility tree, through the accessibility API on the launcher's own process (as VoiceOver would; it needs
/// no permission for its own process, and it is what makes SwiftUI build that tree), instead of each page knowing about
/// controllers: the D-pad or left stick moves a focus
/// ring to the nearest control in that direction, A (Cross) presses it, B (Circle) goes back (Escape: closes sheets,
/// alerts and menus), LB / RB change page and the right stick scrolls. While a menu is open the controller sends it
/// arrow keys, Return and Escape. Controllers only reach the frontmost app, so a running game keeps its own input.
@MainActor
final class LauncherControllerNavigation {
    static let shared = LauncherControllerNavigation()

    private enum Direction { case up, down, left, right }
    private struct Target { let element: AXUIElement; let frame: NSRect; let role: String }
    private struct Buttons: Equatable { var a = false, b = false, lb = false, rb = false }

    private static let roles: Set<String> = [kAXButtonRole, kAXCheckBoxRole, kAXRadioButtonRole, kAXPopUpButtonRole,
                                              kAXMenuButtonRole, kAXSliderRole, kAXTextFieldRole, kAXTextAreaRole, "AXLink",
                                              kAXDisclosureTriangleRole, kAXComboBoxRole]
    private static let windowControls: Set<String> = [kAXCloseButtonSubrole, kAXMinimizeButtonSubrole, kAXZoomButtonSubrole,
                                                      kAXFullScreenButtonSubrole]
    private var started = false
    private var focused: AXUIElement?
    private var focusedFrame = NSRect.zero
    private let ring = ControllerFocusRing()
    private var held: Direction?
    private var repeatTimer: Timer?
    private var buttons = Buttons()
    private var scrollSpeed: CGFloat = 0
    private var scrollTimer: Timer?
    private var followTimer: Timer?
    private var menuOpen = false

    func start() {
        guard !started else { return }
        started = true
        let center = NotificationCenter.default
        center.addObserver(forName: .GCControllerDidConnect, object: nil, queue: .main) { note in
            MainActor.assumeIsolated { if let controller = note.object as? GCController { self.attach(controller) } }
        }
        center.addObserver(forName: NSMenu.didBeginTrackingNotification, object: nil, queue: .main) { _ in
            MainActor.assumeIsolated { self.menuOpen = true }
        }
        center.addObserver(forName: NSMenu.didEndTrackingNotification, object: nil, queue: .main) { _ in
            MainActor.assumeIsolated { self.menuOpen = false }
        }
        center.addObserver(forName: NSApplication.didResignActiveNotification, object: nil, queue: .main) { _ in
            MainActor.assumeIsolated { self.release() }
        }
        GCController.controllers().forEach(attach)
        // the mouse or keyboard takes over: hide the ring until the controller is used again
        NSEvent.addLocalMonitorForEvents(matching: [.mouseMoved, .leftMouseDown, .rightMouseDown, .keyDown, .scrollWheel]) { event in
            if event.cgEvent?.getIntegerValueField(.eventSourceUserData) != Self.marker { self.ring.hide() }
            return event
        }
    }

    private func attach(_ controller: GCController) {
        controller.extendedGamepad?.valueChangedHandler = { pad, _ in
            MainActor.assumeIsolated { LauncherControllerNavigation.shared.update(pad) }
        }
    }

    /// stop repeating and scrolling (the launcher left the front)
    private func release() {
        held = nil
        repeatTimer?.invalidate(); repeatTimer = nil
        scrollSpeed = 0
        scrollTimer?.invalidate(); scrollTimer = nil
    }

    private func update(_ pad: GCExtendedGamepad) {
        guard NSApp.isActive else { release(); return }
        // D-pad, else the left stick's stronger axis
        var direction: Direction?
        if pad.dpad.up.isPressed { direction = .up } else if pad.dpad.down.isPressed { direction = .down }
        else if pad.dpad.left.isPressed { direction = .left } else if pad.dpad.right.isPressed { direction = .right }
        else {
            let x = pad.leftThumbstick.xAxis.value, y = pad.leftThumbstick.yAxis.value
            if max(abs(x), abs(y)) > 0.55 { direction = abs(x) > abs(y) ? (x > 0 ? .right : .left) : (y > 0 ? .up : .down) }
        }
        if direction != held {
            held = direction
            repeatTimer?.invalidate(); repeatTimer = nil
            if let direction {
                move(direction)
                repeatTimer = Timer.scheduledTimer(withTimeInterval: 0.38, repeats: false) { _ in
                    MainActor.assumeIsolated { self.startRepeat() }
                }
            }
        }
        let now = Buttons(a: pad.buttonA.isPressed, b: pad.buttonB.isPressed,
                          lb: pad.leftShoulder.isPressed, rb: pad.rightShoulder.isPressed)
        if now.a && !buttons.a { press() }
        if now.b && !buttons.b { back() }
        if now.lb && !buttons.lb { page(-1) }
        if now.rb && !buttons.rb { page(1) }
        buttons = now
        let speed = CGFloat(pad.rightThumbstick.yAxis.value)
        scrollSpeed = abs(speed) > 0.2 ? speed : 0
        if scrollSpeed != 0, scrollTimer == nil {
            scrollTimer = Timer.scheduledTimer(withTimeInterval: 1 / 60, repeats: true) { _ in
                MainActor.assumeIsolated { self.scrollTick() }
            }
        } else if scrollSpeed == 0 {
            scrollTimer?.invalidate(); scrollTimer = nil
        }
    }

    private func startRepeat() {
        guard held != nil else { return }
        repeatTimer = Timer.scheduledTimer(withTimeInterval: 0.11, repeats: true) { _ in
            MainActor.assumeIsolated { if let held = self.held { self.move(held) } }
        }
    }

    // MARK: focus

    /// The window the controller works in: an open sheet or alert, else the key (or main) window.
    private var window: NSWindow? {
        guard let window = NSApp.keyWindow ?? NSApp.mainWindow else { return nil }
        return window.attachedSheet ?? window
    }

    private func attribute(_ element: AXUIElement, _ name: String) -> CFTypeRef? {
        var value: CFTypeRef?
        return AXUIElementCopyAttributeValue(element, name as CFString, &value) == .success ? value : nil
    }

    /// An element's frame in AppKit screen coordinates (the accessibility API's have their origin at the top left).
    private func frame(of element: AXUIElement) -> NSRect? {
        guard let position = attribute(element, kAXPositionAttribute), let size = attribute(element, kAXSizeAttribute),
              CFGetTypeID(position) == AXValueGetTypeID(), CFGetTypeID(size) == AXValueGetTypeID() else { return nil }
        var point = CGPoint.zero, extent = CGSize.zero
        AXValueGetValue(position as! AXValue, .cgPoint, &point)
        AXValueGetValue(size as! AXValue, .cgSize, &extent)
        let top = NSScreen.screens.first?.frame.maxY ?? 0
        return NSRect(x: point.x, y: top - point.y - extent.height, width: extent.width, height: extent.height)
    }

    private func same(_ a: AXUIElement?, _ b: AXUIElement) -> Bool { a.map { CFEqual($0, b) } ?? false }

    private func targets() -> [Target] {
        guard let window else { return [] }
        let application = AXUIElementCreateApplication(getpid())
        guard var root = attribute(application, kAXFocusedWindowAttribute).map({ $0 as! AXUIElement }) else { return [] }
        // an open sheet takes the controller, as it takes the mouse
        let children = attribute(root, kAXChildrenAttribute) as? [AXUIElement] ?? []
        if let sheet = children.first(where: { attribute($0, kAXRoleAttribute) as? String == kAXSheetRole }) { root = sheet }
        let bounds = window.frame
        var found: [Target] = []
        var queue = attribute(root, kAXChildrenAttribute) as? [AXUIElement] ?? []
        var visited = 0
        while !queue.isEmpty, visited < 6000 {
            let element = queue.removeFirst()
            visited += 1
            let role = attribute(element, kAXRoleAttribute) as? String ?? ""
            if Self.roles.contains(role), !Self.windowControls.contains(attribute(element, kAXSubroleAttribute) as? String ?? ""),
               (attribute(element, kAXEnabledAttribute) as? Bool) != false, let frame = frame(of: element),
               frame.width > 2, frame.height > 2, bounds.intersection(frame).height >= min(frame.height, 12) {
                found.append(Target(element: element, frame: frame, role: role))
            }
            queue.append(contentsOf: attribute(element, kAXChildrenAttribute) as? [AXUIElement] ?? [])
        }
        return found
    }

    private func move(_ direction: Direction) {
        if menuOpen {
            let keys: [Direction: (UInt16, Int)] = [.up: (126, NSUpArrowFunctionKey), .down: (125, NSDownArrowFunctionKey),
                                                    .left: (123, NSLeftArrowFunctionKey), .right: (124, NSRightArrowFunctionKey)]
            if let (code, character) = keys[direction] { key(code, String(UnicodeScalar(UInt16(character))!)) }
            return
        }
        let all = targets()
        guard !all.isEmpty else { return }
        let current = all.first { same(focused, $0.element) }
        if let current, current.role == kAXSliderRole, direction == .left || direction == .right {
            AXUIElementPerformAction(current.element, (direction == .right ? kAXIncrementAction : kAXDecrementAction) as CFString)
            show(current)
            return
        }
        guard let current else {
            // first use, or the focused control went away: the control nearest the last focus (else the window's top)
            let anchor = focused == nil ? NSPoint(x: window?.frame.midX ?? 0, y: window?.frame.maxY ?? 0) : center(focusedFrame)
            if let nearest = all.min(by: { distance(center($0.frame), anchor) < distance(center($1.frame), anchor) }) { focus(nearest) }
            return
        }
        if let next = best(from: current.frame, direction, in: all.filter { !CFEqual($0.element, current.element) }) {
            focus(next)
        } else if direction == .up || direction == .down {
            // past the visible controls: scroll on, then look again
            scroll(near: current.frame, by: direction == .down ? 220 : -220)
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.12) {
                let again = self.targets().filter { !CFEqual($0.element, current.element) }
                if let next = self.best(from: current.frame, direction, in: again) { self.focus(next) }
            }
        }
    }

    /// The nearest control in the direction, preferring ones in line with the focus. Controls within about 65° of the
    /// direction come first: down from a page's tabs reaches the content below them, not the sidebar just beside them
    /// (one press of left away); anything off to the side counts only when nothing lies ahead.
    private func best(from origin: NSRect, _ direction: Direction, in candidates: [Target]) -> Target? {
        let from = center(origin)
        let scored = candidates.compactMap { target -> (target: Target, score: CGFloat, ahead: Bool)? in
            let to = center(target.frame)
            let dx = to.x - from.x, dy = to.y - from.y  // screen points, y up
            let (along, across): (CGFloat, CGFloat)
            switch direction {
            case .up: (along, across) = (dy, dx)
            case .down: (along, across) = (-dy, dx)
            case .right: (along, across) = (dx, dy)
            case .left: (along, across) = (-dx, dy)
            }
            guard along > 4 else { return nil }
            // in line with the focus: no sideways penalty for controls overlapping it across the movement
            let overlap = direction == .up || direction == .down
                ? target.frame.maxX > origin.minX && target.frame.minX < origin.maxX
                : target.frame.maxY > origin.minY && target.frame.minY < origin.maxY
            return (target, along + (overlap ? 0 : abs(across) * 2.5), overlap || abs(across) <= along * 2.2)
        }
        let ahead = scored.filter(\.ahead)
        return (ahead.isEmpty ? scored : ahead).min { $0.score < $1.score }?.target
    }

    private func focus(_ target: Target) {
        focused = target.element
        focusedFrame = target.frame
        ensureVisible(target.frame)
        show(target)
    }

    private func show(_ target: Target) {
        guard let window else { return }
        focusedFrame = frame(of: target.element) ?? target.frame
        ring.show(around: focusedFrame, in: window)
        if followTimer == nil {
            // keep the ring on its control as the page animates, scrolls or resizes
            followTimer = Timer.scheduledTimer(withTimeInterval: 0.2, repeats: true) { _ in
                MainActor.assumeIsolated { self.follow() }
            }
        }
    }

    private func follow() {
        guard ring.visible, let focused, let window else {
            followTimer?.invalidate(); followTimer = nil
            return
        }
        if let frame = frame(of: focused), frame.width > 0, frame != focusedFrame {
            focusedFrame = frame
            ring.show(around: frame, in: window)
        }
    }

    // MARK: actions

    private func press() {
        if menuOpen { key(36, "\r"); return }
        let all = targets()
        guard let current = all.first(where: { same(focused, $0.element) }) else {
            if let first = all.min(by: { distance(center($0.frame), NSPoint(x: window?.frame.midX ?? 0, y: window?.frame.maxY ?? 0)) <
                                         distance(center($1.frame), NSPoint(x: window?.frame.midX ?? 0, y: window?.frame.maxY ?? 0)) }) {
                focus(first)
            }
            return
        }
        if [kAXTextFieldRole, kAXTextAreaRole, kAXComboBoxRole].contains(current.role) {
            AXUIElementSetAttributeValue(current.element, kAXFocusedAttribute as CFString, kCFBooleanTrue)
        } else {
            AXUIElementPerformAction(current.element, kAXPressAction as CFString)
        }
        // the press may open a sheet or change the page: find the focus again once it settles
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.35) { self.refocus() }
    }

    private func back() {
        key(53, "\u{1b}")
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.35) { self.refocus() }
    }

    private func page(_ delta: Int) {
        guard !menuOpen, window?.attachedSheet == nil else { return }
        NotificationCenter.default.post(name: .launcherControllerPage, object: delta)
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.35) { self.refocus() }
    }

    /// After a press, back or page change: the same control if it is still there, else the nearest one.
    private func refocus() {
        guard ring.visible else { return }
        let all = targets()
        if let current = all.first(where: { same(focused, $0.element) }) { show(current); return }
        let anchor = center(focusedFrame)
        if let nearest = all.min(by: { distance(center($0.frame), anchor) < distance(center($1.frame), anchor) }) { focus(nearest) }
        else { ring.hide() }
    }

    // MARK: scrolling

    private func scrollTick() {
        guard scrollSpeed != 0 else { return }
        scroll(near: focusedFrame.width > 0 ? focusedFrame : (window?.frame ?? .zero), by: -scrollSpeed * 22)
    }

    /// The scroll view under a screen rect: the innermost one whose visible area holds its centre.
    private func scrollView(near frame: NSRect) -> NSScrollView? {
        guard let content = window?.contentView else { return nil }
        let point = center(frame)
        var best: NSScrollView?
        var stack: [NSView] = [content]
        while let view = stack.popLast() {
            if let scroll = view as? NSScrollView, let window = scroll.window {
                let visible = window.convertToScreen(scroll.convert(scroll.bounds, to: nil))
                if visible.minX <= point.x, point.x <= visible.maxX, scroll.hasVerticalScroller || scroll.documentView != nil,
                   best == nil || scroll.isDescendant(of: best!) {
                    best = scroll
                }
            }
            stack.append(contentsOf: view.subviews)
        }
        return best
    }

    /// Scroll by points down the page (negative: up).
    private func scroll(near frame: NSRect, by amount: CGFloat) {
        guard let scroll = scrollView(near: frame), let document = scroll.documentView else { return }
        let clip = scroll.contentView
        var origin = clip.bounds.origin
        origin.y += document.isFlipped ? amount : -amount
        origin.y = min(max(origin.y, 0), max(0, document.frame.height - clip.bounds.height))
        clip.scroll(to: origin)
        scroll.reflectScrolledClipView(clip)
    }

    /// Bring a control fully into its scroll view's visible area.
    private func ensureVisible(_ frame: NSRect) {
        guard let view = scrollView(near: frame), let window = view.window else { return }
        let visible = window.convertToScreen(view.convert(view.bounds, to: nil)).insetBy(dx: 0, dy: 24)
        if frame.minY < visible.minY { scroll(near: frame, by: visible.minY - frame.minY) }
        else if frame.maxY > visible.maxY { scroll(near: frame, by: -(frame.maxY - visible.maxY)) }
    }

    // MARK: helpers

    /// events this class posts, told apart from the player's own
    private static let marker: Int64 = 0x424F_4D43

    private func key(_ code: UInt16, _ characters: String) {
        for type in [NSEvent.EventType.keyDown, .keyUp] {
            guard let event = NSEvent.keyEvent(with: type, location: .zero, modifierFlags: [],
                                               timestamp: ProcessInfo.processInfo.systemUptime,
                                               windowNumber: (NSApp.keyWindow ?? NSApp.mainWindow)?.windowNumber ?? 0,
                                               context: nil, characters: characters, charactersIgnoringModifiers: characters,
                                               isARepeat: false, keyCode: code) else { continue }
            event.cgEvent?.setIntegerValueField(.eventSourceUserData, value: Self.marker)
            NSApp.postEvent(NSEvent(cgEvent: event.cgEvent!) ?? event, atStart: false)
        }
    }

    private func center(_ rect: NSRect) -> NSPoint { NSPoint(x: rect.midX, y: rect.midY) }
    private func distance(_ a: NSPoint, _ b: NSPoint) -> CGFloat { hypot(a.x - b.x, a.y - b.y) }
}

/// The controller's focus: a mint ring drawn just outside the focused control, in a click-through window above it.
@MainActor
final class ControllerFocusRing {
    private var panel: NSPanel?
    private(set) var visible = false

    func show(around frame: NSRect, in window: NSWindow) {
        let target = frame.insetBy(dx: -5, dy: -5)
        let panel = self.panel ?? make()
        if panel.parent !== window {
            panel.parent?.removeChildWindow(panel)
            window.addChildWindow(panel, ordered: .above)
        }
        if visible {
            NSAnimationContext.runAnimationGroup { context in
                context.duration = 0.12
                context.timingFunction = CAMediaTimingFunction(name: .easeOut)
                panel.animator().setFrame(target, display: true)
            }
        } else {
            panel.setFrame(target, display: true)
            panel.orderFront(nil)
        }
        visible = true
    }

    func hide() {
        guard visible else { return }
        visible = false
        panel?.orderOut(nil)
    }

    private func make() -> NSPanel {
        let panel = NSPanel(contentRect: .zero, styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: true)
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = false
        panel.ignoresMouseEvents = true
        panel.level = .floating
        panel.isReleasedWhenClosed = false
        panel.contentView = RingView()
        self.panel = panel
        return panel
    }

    private final class RingView: NSView {
        override func draw(_ dirtyRect: NSRect) {
            let path = NSBezierPath(roundedRect: bounds.insetBy(dx: 2.5, dy: 2.5), xRadius: 10, yRadius: 10)
            path.lineWidth = 3
            let shadow = NSShadow()
            shadow.shadowColor = NSColor(LauncherTheme.mint).withAlphaComponent(0.8)
            shadow.shadowBlurRadius = 6
            shadow.set()
            NSColor(LauncherTheme.mint).setStroke()
            path.stroke()
        }
    }
}
