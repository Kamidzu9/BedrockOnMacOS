import AppKit
import UniformTypeIdentifiers

struct PickerRequest: Decodable {
    let multiple: Bool
    let extensions: [String]
}

do {
    let request = try JSONDecoder().decode(PickerRequest.self, from: FileHandle.standardInput.readDataToEndOfFile())
    let app = NSApplication.shared
    app.setActivationPolicy(.accessory)
    app.finishLaunching()
    let panel = NSOpenPanel()
    panel.title = "Choose Minecraft content"
    panel.prompt = "Choose"
    panel.canChooseDirectories = false
    panel.canChooseFiles = true
    panel.allowsMultipleSelection = request.multiple
    panel.directoryURL = FileManager.default.urls(for: .picturesDirectory, in: .userDomainMask).first
    let types = request.extensions.compactMap { UTType(filenameExtension: $0) }
    if !types.isEmpty { panel.allowedContentTypes = types }
    app.activate(ignoringOtherApps: true)
    let paths = panel.runModal() == .OK ? panel.urls.map(\.path) : []
    FileHandle.standardOutput.write(try JSONEncoder().encode(paths))
} catch {
    FileHandle.standardError.write(Data("macOS file picker: \(error.localizedDescription)\n".utf8))
    exit(1)
}
