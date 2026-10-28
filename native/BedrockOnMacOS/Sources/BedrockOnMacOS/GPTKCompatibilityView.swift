import SwiftUI
import PDFKit
import UniformTypeIdentifiers

struct GPTKCompatibilityView: View {
    @EnvironmentObject private var model: LauncherModel
    @State private var showingLicense = false
    @State private var agreed = false
    @State private var choosingImage = false

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            if !model.gptk3Installed {
                LauncherNote("Install GPTK 3 to enable its renderer button and experimental RTX features. Requires Apple Silicon and macOS 15.4 or later.")
                LauncherAction(title: "Install & use GPTK 3", symbol: "arrow.down.circle") {
                    agreed = false
                    showingLicense = true
                }.disabled(!model.canOperate || !model.supportedRuntime)
                LauncherDetails(title: "Install from a downloaded image") {
                    LauncherNote("Use this when the automatic download cannot reach the mirror. Download Apple's Evaluation environment for Windows games 3.0 image yourself, then select the .dmg or its mounted volume. The same license applies.")
                    LauncherAction(title: "Choose GPTK 3 image…", symbol: "folder.badge.plus") {
                        agreed = false
                        choosingImage = true
                        showingLicense = true
                    }.disabled(!model.canOperate || !model.supportedRuntime)
                }
            }
            if let progress = model.gptk3Download {
                ProgressView(value: progress.fraction).tint(LauncherTheme.mint)
                Text(progress.phase == "downloading" ? progress.detail : "Verifying and preparing the compatibility renderer…")
                    .font(.system(size: 10)).foregroundStyle(LauncherTheme.muted)
            }
        }
        .sheet(isPresented: $showingLicense) {
            VStack(alignment: .leading, spacing: 14) {
                Text("Install GPTK 3").font(.title2.bold())
                Text("Read Apple’s license before downloading. GPTK is licensed for non-commercial game development, testing and evaluation on Apple-branded systems.")
                    .font(.callout)
                GPTKLicensePDF(url: licenseURL).frame(maxWidth: .infinity, maxHeight: .infinity)
                Toggle("I have read and agree to Apple’s GPTK license", isOn: $agreed).toggleStyle(.checkbox)
                HStack {
                    Button("Cancel") { showingLicense = false; choosingImage = false }.keyboardShortcut(.cancelAction)
                    Spacer()
                    Button(choosingImage ? "Agree & choose image" : "Agree & install GPTK 3") {
                        showingLicense = false
                        if choosingImage { model.installGPTK3FromImage() } else { model.installGPTK3() }
                        choosingImage = false
                    }.buttonStyle(MintButtonStyle())
                        .disabled(!agreed || !model.canOperate || !FileManager.default.fileExists(atPath: licenseURL.path))
                }
            }.padding(24).frame(width: 760, height: 640)
        }
    }

    private var licenseURL: URL {
        URL(fileURLWithPath: model.workspace).appendingPathComponent("licenses/GPTK3-License.pdf")
    }
}

private struct GPTKLicensePDF: NSViewRepresentable {
    let url: URL
    func makeNSView(context: Context) -> PDFView {
        let view = PDFView()
        view.autoScales = true
        view.displayMode = .singlePageContinuous
        view.document = PDFDocument(url: url)
        return view
    }
    func updateNSView(_ view: PDFView, context: Context) {}
}
