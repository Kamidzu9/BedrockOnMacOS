import SwiftUI

struct BuildDownloadIndicator: View {
    let progress: BuildDownloadProgress
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        HStack(spacing: 10) {
            TimelineView(.animation(minimumInterval: 1 / 30, paused: reduceMotion || progress.fraction != nil)) { context in
                let rotation = reduceMotion || progress.fraction != nil ? 0 : context.date.timeIntervalSinceReferenceDate.truncatingRemainder(dividingBy: 1.4) / 1.4 * 360
                ZStack {
                    Circle().stroke(LauncherTheme.mint.opacity(0.18), lineWidth: 3)
                    Circle().trim(from: 0, to: progress.fraction ?? 0.23)
                        .stroke(LauncherTheme.mint, style: StrokeStyle(lineWidth: 3, lineCap: .round))
                        .rotationEffect(.degrees(-90 + rotation))
                        .animation(reduceMotion ? nil : .easeOut(duration: 0.25), value: progress.fraction)
                    Image(systemName: progress.phase == "complete" ? "checkmark" : progress.phase == "runtime" ? "gearshape" : "arrow.down")
                        .font(.system(size: 12, weight: .bold)).foregroundStyle(LauncherTheme.mint)
                }.frame(width: 30, height: 30)
            }
            VStack(alignment: .leading, spacing: 4) {
                Text(progress.title).font(.system(size: 9, weight: .heavy)).monospacedDigit()
                Text(progress.detail).font(.system(size: 8)).monospacedDigit().foregroundStyle(LauncherTheme.muted)
            }.lineLimit(1)
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("Minecraft build download")
        .accessibilityValue(progress.title + ". " + progress.detail)
    }
}
