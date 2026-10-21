// swift-tools-version: 6.2
import PackageDescription

let package = Package(
    name: "BedrockOnMacOS",
    platforms: [.macOS(.v15)],
    products: [.executable(name: "BedrockOnMacOS", targets: ["BedrockOnMacOS"])],
    dependencies: [.package(url: "https://github.com/sparkle-project/Sparkle", exact: "2.9.6")],
    targets: [.executableTarget(name: "BedrockOnMacOS", dependencies: [.product(name: "Sparkle", package: "Sparkle")], exclude: ["Resources"],
                                // Sparkle.framework is embedded at Contents/Frameworks by build-native-app.py.
                                linkerSettings: [.unsafeFlags(["-Xlinker", "-rpath", "-Xlinker", "@executable_path/../Frameworks"])]),
              .executableTarget(name: "BedrockCredentials"), .executableTarget(name: "BlockintoshFilePicker")],
    swiftLanguageModes: [.v5]
)
