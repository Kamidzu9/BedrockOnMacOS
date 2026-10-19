# Development runtime

The GPTK 4 beta 3 experiment has been promoted in 0.6.3-beta build 20.
As of 0.6.5-beta, both launchers use community mcSoda v0.1.1-blockintosh and GPTK 4 beta 3.
Run `python3 scripts/setup-mcsoda.py` before building. See [mcSoda](mcsoda.md)
for the pinned release, metadata adjustments and patch audit.
GPTK 4 remains the default D3DMetal graphics choice. Settings exposes a
per-profile Metal 3 fallback for Golden Gate’s purple/transparent Metal 4 UI.
It defaults on for macOS 27 and later, and needs no renderer download.
GPTK 3 remains available through Settings → Runtime → Advanced compatibility.
The old development overlay is ignored.

```sh
python3 scripts/build-native-app.py --development --output artifacts/Blockintosh-Development.app
python3 scripts/probe-graphics.py --backend d3dmetal --api d3d11 --api d3d12 --output artifacts/mcsoda-gptk4b3-probe
```

Development retains its unique bundle ID and the workspace backend. Runtime
inputs are pinned by `sources.lock.json`; see [beta preparation](beta-release.md).
