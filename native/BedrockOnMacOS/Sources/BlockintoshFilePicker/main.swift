import AppKit
import UniformTypeIdentifiers

struct PickerRequest: Decodable {
    let multiple: Bool
    let extensions: [String]
    let mode: String?
    let location: Int?
    let prompt: String?
    let suggestedName: String?
    let defaultExtension: String?

    var initialDirectory: URL? {
        let directory: FileManager.SearchPathDirectory
        switch location {
        case 0: directory = .documentDirectory
        case 2: directory = .desktopDirectory
        case 3: directory = .downloadsDirectory
        case 5: directory = .musicDirectory
        case 6, nil: directory = .picturesDirectory
        case 7: directory = .moviesDirectory
        default: return nil
        }
        return FileManager.default.urls(for: directory, in: .userDomainMask).first
    }

    // SuggestedSaveFile can contain a Wine path; resolve it to the same host
    // directory the game sees, while leaving a plain SuggestedFileName alone.
    var suggestedURL: URL? {
        guard let name = suggestedName, name.count > 2 else { return nil }
        if name.hasPrefix("/") { return URL(fileURLWithPath: name) }
        let path = name.replacingOccurrences(of: "\\", with: "/")
        guard path.count > 2, path.dropFirst().hasPrefix(":/") else { return nil }
        let drive = String(path.prefix(1)).lowercased()
        if drive == "z" { return URL(fileURLWithPath: String(path.dropFirst(2))) }
        guard let prefix = ProcessInfo.processInfo.environment["WINEPREFIX"] else { return nil }
        return URL(fileURLWithPath: prefix).appendingPathComponent("dosdevices/\(drive):")
            .appendingPathComponent(String(path.dropFirst(3))).resolvingSymlinksInPath()
    }
}

do {
    let request = try JSONDecoder().decode(PickerRequest.self, from: FileHandle.standardInput.readDataToEndOfFile())
    let app = NSApplication.shared
    app.setActivationPolicy(.accessory)
    app.finishLaunching()
    let save = request.mode == "save"
    let panel: NSSavePanel
    if save {
        panel = NSSavePanel()
        panel.title = "Save Minecraft content"
        panel.prompt = request.prompt.flatMap { $0.isEmpty ? nil : $0 } ?? "Save"
        panel.canCreateDirectories = true
        if let url = request.suggestedURL {
            panel.directoryURL = url.deletingLastPathComponent()
            panel.nameFieldStringValue = url.lastPathComponent
        } else {
            panel.directoryURL = request.initialDirectory
            panel.nameFieldStringValue = request.suggestedName ?? ""
        }
        if let ext = request.defaultExtension, !ext.isEmpty,
           (panel.nameFieldStringValue as NSString).pathExtension.isEmpty,
           !panel.nameFieldStringValue.isEmpty {
            panel.nameFieldStringValue += "." + ext
        }
    } else {
        let open = NSOpenPanel()
        open.title = "Choose Minecraft content"
        open.prompt = request.prompt.flatMap { $0.isEmpty ? nil : $0 } ?? "Choose"
        open.canChooseDirectories = false
        open.canChooseFiles = true
        open.allowsMultipleSelection = request.multiple
        open.directoryURL = request.initialDirectory
        panel = open
    }
    var extensions = request.extensions
    if save, let ext = request.defaultExtension, !ext.isEmpty, !extensions.isEmpty {
        extensions.removeAll { $0 == ext }
        extensions.insert(ext, at: 0)
    }
    // A dynamic UTType preserves unfamiliar Minecraft extensions too.
    let types = extensions.compactMap { UTType(filenameExtension: $0, conformingTo: .data) }
    if !types.isEmpty { panel.allowedContentTypes = types }
    panel.allowsOtherFileTypes = types.isEmpty
    app.activate(ignoringOtherApps: true)
    var paths: [String] = []
    if panel.runModal() == .OK {
        if let open = panel as? NSOpenPanel { paths = open.urls.map(\.path) }
        else if let url = panel.url { paths = [url.path] }
    }
    FileHandle.standardOutput.write(try JSONEncoder().encode(paths))
} catch {
    FileHandle.standardError.write(Data("macOS file picker: \(error.localizedDescription)\n".utf8))
    exit(1)
}
