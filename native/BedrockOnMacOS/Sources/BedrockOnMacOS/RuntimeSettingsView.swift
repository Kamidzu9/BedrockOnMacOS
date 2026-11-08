import SwiftUI

struct RuntimeSettingsView: View {
    @EnvironmentObject private var model: LauncherModel
    private var fex: Bool { model.engine == LauncherModel.fexEngineID }
    private var vkd3d: Bool { model.graphicsBackend == "fex-vkd3d" }
    private let vkd3dRTXReason = "Experimental on VKD3D: ray-traced worlds through MoltenVK's ray tracing. Use an RTX resource pack and turn on ray tracing in Minecraft's video settings. Applies on the next launch."
    private let vkd3dDLSSReason = "Experimental on VKD3D: DLSS runs on MetalFX's temporal scaler, rendering at half resolution (Performance) for ray tracing's sake. Select DLSS in-game. Applies on the next launch."
    private var fexInstalled: Bool { model.graphicsBackends.contains { $0.id == "fex-vkd3d" && $0.available } }
    private var graphicsName: String {
        if fex { return model.graphicsBackend == "fex-mullion" ? "Mullion · Experimental" : "VKD3D-Proton" }
        return model.graphicsBackend == "dxmt" ? "DXMT · Experimental" : model.graphicsBackend == "d3dmetal-gptk3" ? "GPTK 3" : "GPTK 4"
    }
    private var graphicsNote: String {
        switch model.graphicsBackend {
        case "d3dmetal-gptk3":
            return "GPTK 3 offers performance close to GPTK 4 and supports experimental RTX features. Requires macOS 15.0 or later."
        case "dxmt":
            return "DXMT is an experimental DirectX 11 fallback for macOS 15.0 or later. DirectX 12 and Vibrant Visuals are unavailable."
        case "fex-vkd3d":
            return "VKD3D-Proton is the default graphics pipeline for FEX and offers the best performance."
        case "fex-mullion":
            return "Mullion is an experimental DXMT-based renderer with DirectX 12 support. Memory usage can be high; VKD3D-Proton remains the recommended FEX pipeline."
        default:
            return "GPTK 4 is the default graphics pipeline for Rosetta and offers the best performance. Requires macOS 27.0 or later."
        }
    }

    var body: some View {
        LauncherPanel(title: "RUNTIME") {
            HStack(spacing: 8) {
                runtimeButton("Rosetta", detail: "Blockintosh Wine 2.0", symbol: "cpu", selected: !fex, engine: LauncherModel.engineID)
                runtimeButton("FEX", detail: "Blockintosh Wine 2.0", symbol: "bolt", selected: fex, engine: LauncherModel.fexEngineID)
            }
            .padding(.bottom, 6)
            LauncherDetail(title: "Wine", value: fex ? "Blockintosh Wine 2.0 · Wine 11.20 · FEX" : "Blockintosh Wine 2.0 · Wine 11.17 · Rosetta")
            LauncherDetail(title: "Graphics", value: graphicsName)
            if fex {
                if !fexInstalled {
                    LauncherNote("The bundled FEX runtime is unavailable. Reinstall Blockintosh to restore it.")
                }
            }
            LauncherDivider()
            if fex {
                HStack(spacing: 8) {
                    rendererButton("VKD3D-Proton", identifier: "fex-vkd3d")
                    rendererButton("Mullion", identifier: "fex-mullion")
                }
            } else {
                HStack(spacing: 8) {
                    rendererButton("GPTK 4", identifier: "d3dmetal")
                    rendererButton("GPTK 3", identifier: "d3dmetal-gptk3")
                    rendererButton("DXMT", identifier: "dxmt")
                }
            }
            LauncherNote(graphicsNote)
            if !fex && !model.gptk3Installed { GPTKCompatibilityView() }
            LauncherDivider()
            LauncherDetails(title: "Advanced compatibility") {
                if fex {
                    LauncherToggle(title: "RTX ray tracing · Experimental", detail: vkd3d ? vkd3dRTXReason : "Expose Mullion’s DXR support for ray-traced worlds. Enable ray tracing in Minecraft with a compatible resource pack. Applies on the next launch.",
                        isOn: Binding(get: { model.fexRayTracing }, set: model.setFEXRayTracing))
                        .disabled(!model.canOperate)
                        .help(vkd3d ? vkd3dRTXReason : "Enable experimental RTX for Mullion on the next launch.")
                    LauncherDivider()
                    LauncherToggle(title: "DLSS via MetalFX · Experimental", detail: vkd3d ? vkd3dDLSSReason : "Use Mullion’s MetalFX bridge when this game version includes DLSS. Select DLSS in-game. Ray Reconstruction requires macOS 26; Frame Generation requires macOS 27 and game support. Applies on the next launch.",
                        isOn: Binding(get: { model.fexDLSS }, set: model.setFEXDLSS))
                        .disabled(!model.canOperate)
                        .help(vkd3d ? vkd3dDLSSReason : "Enable experimental DLSS via MetalFX for Mullion on the next launch.")
                    LauncherNote("Enabling DLSS turns spatial upscaling Off. Choosing a spatial factor turns DLSS off. Spatial upscaling works without game-side DLSS support.")
                    LauncherDivider()
                    HStack {
                        Text("MetalFX spatial upscaling").font(.system(size: 12, weight: .semibold))
                        Spacer()
                        Picker("MetalFX scale", selection: Binding(get: { model.fexMetalFXScale }, set: model.setFEXMetalFXScale)) {
                            Text("Off").tag("off")
                            Text("1.5× · Quality").tag("1.5")
                            Text("1.75× · Balanced").tag("1.75")
                            Text("2× · Performance").tag("2")
                        }
                        .labelsHidden().frame(width: 190)
                        .disabled(!model.canOperate)
                    }
                    LauncherNote("Automatically renders at output resolution ÷ the selected factor, then upscales with MetalFX. No in-game resolution changes needed. Applies on the next launch.")
                    LauncherDivider()
                }
                if !fex {
                    LauncherToggle(title: "Use Metal 3 fallback", detail: "Recommended on macOS Golden Gate to avoid purple or transparent UI with GPTK 4. Applies on the next launch.",
                        isOn: Binding(get: { model.metal3Fallback }, set: model.setMetal3Fallback))
                        .disabled(!model.canOperate || model.graphicsBackend != "d3dmetal")
                    LauncherDivider()
                }
                LauncherToggle(title: "Gaming Services retry", detail: "Retries once if a build requests newer Gaming Services. Applies to all profiles; unsupported GDK interfaces still need a runtime update.",
                    isOn: Binding(get: { model.runtimeCompatibilityRetry }, set: model.setRuntimeCompatibility))
                    .disabled(!model.canOperate || !model.supportedRuntime)
                LauncherToggle(title: "Metal performance HUD", detail: "Show Apple’s performance overlay while playing.", isOn: $model.metalHUD)
                LauncherDivider()
                LauncherToggle(title: "Detailed launch logging", detail: "Record module loading in the launch log to diagnose missing or rejected components. Leave off for normal play.", isOn: $model.verboseLogging)
                    .disabled(fex)
                LauncherDivider()
                LauncherToggle(title: "Input latency tracing", detail: "Record input age and frame timing in the launch log. No keys, text or click positions are saved. Applies on the next launch.", isOn: $model.latencyTrace)
                LauncherDivider()
                LauncherToggle(title: "Use three frame buffers", detail: "Restore the previous buffering. Can raise uncapped FPS but adds a queued frame of delay. Applies on the next launch.", isOn: $model.tripleBuffering)
                LauncherNote("Every launch writes a log. Open them from Launcher activity → OPEN LAUNCH LOGS.")
            }
        }
    }

    private func runtimeButton(_ title: String, detail: String, symbol: String, selected: Bool, engine: String) -> some View {
        Button { model.switchRuntime(engine) } label: {
            HStack(spacing: 10) {
                Image(systemName: symbol).font(.system(size: 16, weight: .semibold))
                VStack(alignment: .leading, spacing: 3) {
                    Text(title).font(.system(size: 13, weight: .bold))
                    Text(detail).font(.system(size: 10)).foregroundStyle(selected ? LauncherTheme.mint.opacity(0.8) : LauncherTheme.muted)
                }
                Spacer(minLength: 0)
                if selected { Image(systemName: "checkmark.circle.fill") }
            }
            .foregroundStyle(selected ? LauncherTheme.mint : LauncherTheme.muted)
            .padding(14).frame(maxWidth: .infinity)
            .background(selected ? LauncherTheme.mint.opacity(0.1) : Color.white.opacity(0.025))
            .clipShape(RoundedRectangle(cornerRadius: 14))
            .overlay(RoundedRectangle(cornerRadius: 14).strokeBorder(selected ? LauncherTheme.mint.opacity(0.45) : Color.white.opacity(0.08)))
        }.buttonStyle(.plain).disabled(!model.canOperate).accessibilityLabel("Use " + title)
    }

    private func rendererButton(_ title: String, identifier: String) -> some View {
        let selected = model.graphicsBackend == identifier
        return Button { model.selectGraphicsBackend(identifier) } label: {
            HStack(spacing: 7) {
                if selected { Image(systemName: "checkmark") }
                Text(title).font(.system(size: 12, weight: .semibold))
            }.frame(maxWidth: .infinity).padding(.vertical, 11)
                .foregroundStyle(selected ? LauncherTheme.mint : LauncherTheme.muted)
                .background(selected ? LauncherTheme.mint.opacity(0.1) : Color.white.opacity(0.025))
                .clipShape(RoundedRectangle(cornerRadius: 11))
                .overlay(RoundedRectangle(cornerRadius: 11).strokeBorder(selected ? LauncherTheme.mint.opacity(0.4) : Color.white.opacity(0.08)))
        }.buttonStyle(.plain)
            .disabled(!model.canOperate || !model.graphicsBackends.contains { $0.id == identifier && $0.available })
            .accessibilityValue(selected ? "Selected" : "Not selected")
    }
}
