// swift-tools-version: 6.2
import PackageDescription

let package = Package(
    name: "BedrockOnMacOS",
    platforms: [.macOS(.v15)],
    products: [.executable(name: "BedrockOnMacOS", targets: ["BedrockOnMacOS"])],
    targets: [.executableTarget(name: "BedrockOnMacOS", exclude: ["Resources"]), .executableTarget(name: "BedrockCredentials"), .executableTarget(name: "BlockintoshFilePicker")],
    swiftLanguageModes: [.v5]
)
