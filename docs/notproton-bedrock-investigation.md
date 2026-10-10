# (Not)Proton + D3DMetal — 2026-10-10

The isolated (Not)Proton 1.1.4 patched CrossOver 26.3 Rosetta runner starts
licensed Minecraft Release and loads a world with working input, confirmed
by the owner. With its paired D3DMetal 3.0, the owner reports 49–50 FPS using
Vibrant Visuals on Performance, compared with 60–80 FPS on the existing
Wine/D3DMetal 4.0b2 baseline. These are observations, not a controlled benchmark.
A second runner with D3DMetal 4.0b2 passes device and rendering probes and
also functions correctly in-game, confirmed by the owner. Its FPS was reported
as about the same as the first run. VSync was enabled and our Game Mode
patches were absent, so these results do not establish relative runtime
performance. The working launcher default remains unchanged.

## What was tested

[(Not)Proton](https://github.com/NotProtonNot/NotProton/tree/v1.1.4) integrates
native macOS Steam with a patched copy of an installed CrossOver runtime.
It is not an independent Wine engine. This experiment uses its runner patches
directly through our existing licensed RAM-disk handoff. It does not install
NotProton into Steam or validate the Steam shim, overlay, or Steam Input.

| Component | Tested input |
| --- | --- |
| NotProton | [v1.1.4](https://github.com/NotProtonNot/NotProton/releases/tag/v1.1.4), source commit `b12f382dd7ed51069898bd021179501be77606ba` |
| CrossOver | Installed clean 26.3 / 26.3.0.39832; independent workspace APFS clone |
| CPU route | x86_64 Wine through Rosetta; FEX was not tested |
| Original renderer | CrossOver's paired D3DMetal **3.0**, source version `32047000000000` |
| Second renderer | Complete baseline GPTK **4.0b2** wine/external pair cloned into another isolated runner; source version `33024000000000` |
| Game | Existing licensed Release installation in the user's Blockintosh data directory |
| Prefixes | Separate `probe-prefix` and `game-prefix` under `artifacts/notproton-investigation` |

The established GameHub/Wine baseline uses D3DMetal **4.0b2**. Performance
differences in the original comparison cannot be attributed solely to
NotProton: renderer versions differ and the initial 3.0 run had diagnostic
Wine tracing enabled. Both experimental launches also used VSync and lacked
the baseline's Game Mode host. No speedup or controlled runtime regression
is established.

## Evidence and remaining checks

- Both architectures' patched `ntdll.dll` hashes match upstream's
  [supported runner pins](https://github.com/NotProtonNot/NotProton/blob/v1.1.4/app/Sources/NotProtonApp/Model/SupportedRunner.swift).
- D3D11 devices were created at feature levels 12_1, 12_0, 11_1 and 11_0.
- D3D12 devices were created at the same levels; the Bedrock 12_1 check passed.
- Root-CBV command signature creation succeeded. Direct and indirect draws
  both read back the expected red and green pixels from the GPU.
- The existing GDK, pinned Xbox threading delegate, WinRT modules and bundled
  Microsoft GameInput redistributable were installed into the isolated prefix.
- The owner confirmed world loading and normal input with D3DMetal 3.0,
  reporting 49–50 FPS with Vibrant Visuals on Performance.
- The first game launch logs an unimplemented
  `ntdll.dll.NtQueryWnfStateData` call from the Microsoft GameInput service.
  Minecraft continues and input works in the owner's test; broader device
  and controller coverage remain unverified.
- Both D3DMetal versions log unsupported timestamp `EndQuery`/`ResolveQueryData`
  calls. Successful world input does not establish full game compatibility.
- The original 3.0 game session exited 0 and Xodus unmounted/ejected its RAM disk.
- The 4.0b2 runner also passes D3D11/D3D12 12_1 creation and the direct/indirect
  GPU pixel readback test. Its game prefix was cloned from the closed 3.0 test
  session to preserve the disposable world and settings. It launches with
  `WINEDEBUG=-all`. The owner confirms it functions as intended in-game,
  with FPS about the same as before (approximately 49–50).
- The owner reports VSync enabled and points out the absence of our Game Mode
  patches. A valid performance comparison still needs matched VSync/frame caps,
  the same Game Mode host, resolution, world/view and graphics settings, plus
  sustained samples after warm-up. Do not label this a proven regression.

Local diagnostic evidence is in `artifacts/notproton-investigation`:
`runner.json` records runner/bridge/renderer hashes, `summary.json` records
the graphics probes, and `play.log` records the first game launch. These
artifacts and the licensed runtime are ignored by Git and are not shipped.
The second run's corresponding evidence is under
`artifacts/notproton-gptk4-investigation`.
All 25 files in its replacement GPTK wine/external stack were compared against
the baseline source and matched byte for byte. The patched x64 `ntdll.dll`
inside both game prefixes also matches the upstream expected result.
The first launch used Wine diagnostic tracing, so its timing is unsuitable
for benchmarking. Future launches default to `WINEDEBUG=-all`.

## Repeat the experiment

Use an existing licensed CrossOver 26.3 installation. Download the official
`NotProton.zip` from the release above to
`artifacts/runtimes/downloads/NotProton-1.1.4.zip`.
The helper requires exactly 72,987,759 bytes and SHA256
`dabd725e5409b9dbc8fa8ab4e39b54d28ea6a2fabf647ae9801e2a52dc2f64f4`.
It verifies the original CrossOver DLLs and the final patched results.

```sh
git clone --depth 1 --branch v1.1.4 https://github.com/NotProtonNot/NotProton.git upstream/NotProton
python3 -m pip install --target artifacts/notproton-python capstone==5.0.9
python3 scripts/notproton-experiment.py prepare
python3 scripts/notproton-experiment.py probe --execute-indirect
python3 scripts/notproton-experiment.py setup --game-dir "/path/to/licensed/Minecraft"
python3 scripts/notproton-experiment.py play --game-dir "/path/to/licensed/Minecraft"
```

To prepare another runner with an existing complete GPTK 4.0b2 stack:

```sh
python3 scripts/notproton-experiment.py prepare \
  --output artifacts/notproton-gptk4-investigation \
  --gptk-root "/path/to/gptk-4.0-2"
python3 scripts/notproton-experiment.py probe --execute-indirect \
  --output artifacts/notproton-gptk4-investigation
python3 scripts/notproton-experiment.py setup \
  --output artifacts/notproton-gptk4-investigation --game-dir "/path/to/licensed/Minecraft"
python3 scripts/notproton-experiment.py play \
  --output artifacts/notproton-gptk4-investigation --game-dir "/path/to/licensed/Minecraft"
```

The GPTK source must contain both `wine` and `external`. The helper clones
both together, retains the original CrossOver renderer inside that test runner,
and records the replacement's actual version and hashes. A compatible binary
interface is established only by running the probes and game, not by the copy.

`prepare` requires a fresh runner destination and never patches the installed
CrossOver. Subsequent commands verify the prepared files. `--output` selects
another experiment directory. The graphics wrapper supplies CrossOver's
`CX_GRAPHICS=d3dmetal`, paired `CX_APPLEGPTK_LIBD3DSHARED_PATH` and
`WINE_GPTK_LIBD3DSHARED_PATH`, Wine paths
and native graphics overrides. The general launcher's `builtin` label in
its diagnostic log means it did not inject the baseline GameHub renderer;
the experiment wrapper selects D3DMetal explicitly.

Wine requires local wineserver sockets and macOS graphics access; an agent
sandbox may need approval to run these commands. For diagnostic launch
tracing, add `--debug-channels=-all,+loaddll,+seh`. Leave tracing disabled
when comparing FPS. Close the game normally to let Xodus detach its verified
RAM disk. If it is stuck, the helper can stop only this experiment's game prefix:

```sh
python3 scripts/notproton-experiment.py stop
```
