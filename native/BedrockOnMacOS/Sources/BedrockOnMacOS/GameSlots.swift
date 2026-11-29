import SwiftUI

/* The games in the sidebar. Blockintosh runs Minecraft: Bedrock Edition; Minecraft Dungeons and Minecraft Dungeons II
 * have their slots ready, with their key art and icons, before Blockintosh can run them. */

enum LauncherGame: String, CaseIterable, Identifiable {
    case bedrock, dungeons, dungeons2
    var id: String { rawValue }
    /// The sidebar's two lines, as the Minecraft Launcher names its games.
    var overline: String { self == .bedrock ? "MINECRAFT:" : "MINECRAFT" }
    var name: String {
        switch self {
        case .bedrock: "BEDROCK EDITION"
        case .dungeons: "DUNGEONS"
        case .dungeons2: "DUNGEONS II"
        }
    }
    /// The header's line above the tabs.
    var title: String { self == .bedrock ? "MINECRAFT: BEDROCK EDITION" : "MINECRAFT " + name }
    var accessibilityName: String {
        switch self {
        case .bedrock: "Minecraft: Bedrock Edition"
        case .dungeons: "Minecraft Dungeons"
        case .dungeons2: "Minecraft Dungeons II"
        }
    }
    var icon: LauncherAsset {
        switch self {
        case .bedrock: .bedrockSidebarBlock
        case .dungeons: .dungeonsBlock
        case .dungeons2: .dungeons2Block
        }
    }
    /// Key art for the Play tab's hero. It carries the game's own logo, so the page shows no wordmark over it.
    var keyArt: LauncherAsset? {
        switch self {
        case .bedrock: nil
        case .dungeons: .dungeonsKeyArt
        case .dungeons2: .dungeons2KeyArt
        }
    }
    /// Only Bedrock runs yet; the others show their Play tab alone.
    var isPlayable: Bool { self == .bedrock }
    var tabs: [LauncherPage] { isPlayable ? LauncherPage.gameTabs : [.play] }
}

/// A game Blockintosh can't run yet: its key art, and a Play bar that says so.
struct GameSlotPage: View {
    @EnvironmentObject private var model: LauncherModel
    let game: LauncherGame

    var body: some View {
        VStack(spacing: 0) {
            ZStack(alignment: .bottomLeading) {
                GeometryReader { geometry in
                    if let asset = game.keyArt, let image = LauncherImages.asset(asset) {
                        Image(nsImage: image).resizable().interpolation(.high).scaledToFill()
                            .frame(width: geometry.size.width, height: geometry.size.height).clipped()
                    } else {
                        LauncherTheme.header
                    }
                }
                LinearGradient(colors: [.clear, .clear, .black.opacity(0.45)], startPoint: .top, endPoint: .bottom)
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity).clipped()
            .accessibilityLabel(game.accessibilityName + " key art")
            playBar
        }
    }

    private var playBar: some View {
        HStack(spacing: 16) {
            VStack(alignment: .leading, spacing: 3) {
                Text(game.accessibilityName).font(.system(size: 13, weight: .semibold))
                Text("Blockintosh can’t run " + game.accessibilityName + " yet.").font(.system(size: 10))
                    .foregroundStyle(LauncherTheme.muted)
            }.frame(maxWidth: .infinity, alignment: .leading)
            Button {} label: { Text("COMING SOON").frame(width: 236, height: 52) }
                .buttonStyle(PlayButtonStyle()).disabled(true)
            HStack(spacing: 10) {
                VStack(alignment: .trailing, spacing: 2) {
                    Text(model.effectiveAccountName).font(.system(size: 12, weight: .semibold)).lineLimit(1)
                    Text(model.selectedProfileName).font(.system(size: 10)).foregroundStyle(LauncherTheme.muted).lineLimit(1)
                }
                PlayerPortrait(name: model.effectiveAccountName, imagePath: model.playerImagePath, skin: model.showingSkin, size: 34)
            }.frame(maxWidth: .infinity, alignment: .trailing)
                .accessibilityElement(children: .combine)
        }
        .padding(.horizontal, 20).frame(height: 80)
        .background(LauncherTheme.bar)
        .launcherGlass(cornerRadius: 0)
        .overlay(alignment: .top) { Rectangle().fill(Color.black.opacity(0.5)).frame(height: 1) }
    }
}
