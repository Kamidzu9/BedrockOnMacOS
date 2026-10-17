# Development runtime

The GPTK 4 beta 3 experiment has been promoted in 0.6.3-beta build 20.
Beta and development launchers both use McSoda 11.0-4 and GPTK 4 beta 3.
There is one D3DMetal graphics choice. Retired graphics preferences and old
shortcut arguments migrate to that choice; the old development overlay is ignored.

```sh
python3 scripts/build-native-app.py --development --output artifacts/Blockintosh-Development.app
python3 scripts/probe-graphics.py --backend d3dmetal --api d3d11 --api d3d12 --output artifacts/mcsoda-gptk4b3-probe
```

Development retains its unique bundle ID and the workspace backend. Runtime
inputs are pinned by `sources.lock.json`; see [beta preparation](beta-release.md).
