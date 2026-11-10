import SwiftUI

/// The same mint ring used by the build downloader, shared by launch and setup.
struct LauncherProgressRing: View {
    var fraction: Double? = nil
    var symbol = "arrow.down"
    var tint = LauncherTheme.mint
    var size: CGFloat = 30
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        TimelineView(.animation(minimumInterval: 1 / 30, paused: reduceMotion || fraction != nil)) { context in
            let rotation = reduceMotion || fraction != nil ? 0 : context.date.timeIntervalSinceReferenceDate.truncatingRemainder(dividingBy: 1.4) / 1.4 * 360
            ZStack {
                Circle().stroke(tint.opacity(0.18), lineWidth: size < 24 ? 2 : 3)
                Circle().trim(from: 0, to: fraction ?? 0.23)
                    .stroke(tint, style: StrokeStyle(lineWidth: size < 24 ? 2 : 3, lineCap: .round))
                    .rotationEffect(.degrees(-90 + rotation))
                    .animation(reduceMotion ? nil : .easeOut(duration: 0.25), value: fraction)
                if !symbol.isEmpty {
                    Image(systemName: symbol).font(.system(size: size * 0.4, weight: .bold)).foregroundStyle(tint)
                }
            }.frame(width: size, height: size)
        }.accessibilityHidden(true)
    }
}

struct LauncherLoadingButton: View {
    let title: String
    var symbol = "gearshape"
    var body: some View {
        Button {} label: {
            HStack(spacing: 9) {
                LauncherProgressRing(symbol: symbol, tint: LauncherTheme.onAccent, size: 18)
                Text(title)
            }
        }.buttonStyle(MintButtonStyle()).disabled(true)
            .accessibilityLabel(title).accessibilityValue("In progress")
    }
}
