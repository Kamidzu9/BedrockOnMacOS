# Local project storage

The 28 October 2026 cleanup removed 69 obsolete generated directories selected
in `artifacts/cleanup-20261028/cleanup-manifest.json`: old launcher bundles,
abandoned `.native-app-*` staging folders, retired MetalSharp generations, and
disposable Wine prefixes. Source, Git history, signing files, licensed game
files and existing profile backups were retained. The user's Application
Support directory was outside the cleanup scope.

Before removing prefixes, nine Minecraft `com.mojang` content trees and their
prefix registries were archived and verified. The content archives, original
locations and hashes are recorded under
`artifacts/cleanup-20261028/preserved-minecraft-content`. Large loose logs were
losslessly compressed; `compressed-logs.json` maps original names to `.log.gz`
files and records verification hashes. Other probe results and screenshots
remain in place even when their disposable prefixes were retired.

## Retained working inputs

- Current private candidate: `artifacts/Blockintosh-0.6.6-build61.app`.
- One diagnostic app, the standalone file picker and native game hosts.
- Current mcSoda cache, pristine MetalSharp 4.0, integrated MetalSharp 4.0
  blockintosh2, GPTK 4 and the pinned GPTK 2 experiment payload.
- Source trees, patches, build tools, Python environment, library archives,
  signing material, licensed games and profile backups.
- The two prefixes for ongoing work: `artifacts/gptk2-minecraft/prefix` and
  `artifacts/fex-relaunch/prefix`.

The mcSoda and GPTK 4 development caches previously linked into an older app.
They are now real directories under `artifacts/runtime`, copied and tree-hash
checked against build 61. Development hosts were rebuilt against those stable
paths. These are post-packaging caches, not pristine source-build inputs;
production packaging must still honor `sources.lock.json`. Some original
source-build archives were already absent before cleanup, so the verification
used the supported private-candidate `--test-base-app` route. No source pin was
changed to bypass that distinction.

A fresh private build from the retained candidate passed compilation, native
host checks and strict deep signature verification. Its temporary output was
removed. Details: `artifacts/cleanup-20261028/rebuild-smoke-test.json`.

## Preventing repeat buildup

`build-native-app.py` now uses an automatically cleaned temporary staging
directory. When a recent base app already contains the FEX runtime, the builder
replaces that staging copy rather than nesting a second runtime inside it.
Completed `.previous-*` apps still provide rollback copies; retire them when
they are no longer needed. Keep the current app and active runtime inputs.
