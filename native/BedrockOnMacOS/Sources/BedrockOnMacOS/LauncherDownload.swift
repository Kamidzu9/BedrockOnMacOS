import SwiftUI

struct BuildDownloadOptions: View {
    @EnvironmentObject private var model: LauncherModel
    let edition: String
    let latest: Bool

    var body: some View {
        LauncherDetails(title: "Download options") {
            LauncherMenu(title: "Connections", value: String(model.downloadConnections)) {
                ForEach([1, 4, 8, 16], id: \.self) { count in
                    LauncherMenuOption(String(count), selected: model.downloadConnections == count) { model.downloadConnections = count }
                }
            }
            LauncherNote("Downloads several files at once. Fewer connections may help on an unstable connection.")
            if latest {
                LauncherMenu(title: "Store product", value: productLabel) {
                    LauncherMenuOption("Minecraft " + (edition == "preview" ? "Preview" : "for Windows"), selected: model.downloadProduct == "standard") { model.downloadProduct = "standard" }
                    if edition == "release" {
                        LauncherMenuOption("Java & Bedrock bundle", selected: model.downloadProduct == "bundle") { model.downloadProduct = "bundle" }
                    }
                    LauncherMenuOption("Other product ID", selected: model.downloadProduct == "custom") { model.downloadProduct = "custom" }
                }
                if model.downloadProduct == "custom" {
                    LauncherField(placeholder: "12-character Store product ID", text: $model.customDownloadProductID)
                }
                LauncherNote("Choose the Minecraft product you own. Bundles install their Bedrock component; a valid Microsoft license is required.")
            }
        }.disabled(!model.canOperate)
    }

    private var productLabel: String {
        if model.downloadProduct == "custom" { return "Other product ID" }
        if model.downloadProduct == "bundle", edition == "release" { return "Java & Bedrock bundle" }
        return edition == "preview" ? "Minecraft Preview" : "Minecraft for Windows"
    }
}

struct BuildDownloadIndicator: View {
    let progress: BuildDownloadProgress
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        HStack(spacing: 10) {
            LauncherProgressRing(fraction: progress.fraction,
                                 symbol: progress.phase == "complete" ? "checkmark" : progress.phase == "runtime" ? "gearshape" : "arrow.down")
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
