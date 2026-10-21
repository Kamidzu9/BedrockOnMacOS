# Exit dialog white text blocks — October 20, 2026

Owner screenshots reproduce solid white blocks in the exit dialog body under
both DXMT and GPTK 4 D3DMetal (Metal 3 fallback). Buttons and the main menu
remain readable. This is not evidence of a GPTK-specific failure.

Reading the installed `ui.brarchive` confirms that
`popup_dialog.modal_label_text` selects `font_type: smooth`. The installed
`font.brarchive` metadata maps OldSmoothFont to `font/smooth/smooth_` using
MSDF glyph textures. The corresponding `.fontdata` metrics exist, but the
texture archive `data/resource_packs/vanilla/__brarchive/font/smooth.brarchive`
is missing. Its expected size, read from the cached package NTFS inventory,
is 168,885,953 bytes. This is a concrete installation defect and a strong
explanation for the broken smooth text; visual confirmation after restoration
is still required.

The same inventory reports four other missing files:

- `data/ray_tracing/blue_noise/blue_noise_LE.bin` (67,108,864 bytes)
- `data/renderer/materials/ActorPatternForwardPBR.material.bin` (85,220,203 bytes)
- `data/renderer/materials/ActorPatternGlintForwardPBR.material.bin` (54,968,830 bytes)
- `nvngx_dlss.dll` (54,779,504 bytes)

The reason these files originally disappeared has not been established.
Do not attribute their loss to a particular tool or renderer without evidence.

Xodus previously compared remote and cached package hashes without checking
that the extracted file still existed. Local patch
`0010-repair-missing-extracted-files.patch` additionally checks file type and
length in both the download-size calculation and work queue, allowing a repeat
acquisition of the same version to restore missing or truncated files.
Regression coverage exercises absent, truncated, complete and directory paths,
including Windows path separators; all seven Xodus CLI tests pass.

The local repair targets exactly version 1.26.5203.0 from the existing indexed
Microsoft CDN URLs. No resource pack is needed for the actual repair. The
previous font-override pack is an uninstalled diagnostic, not the product fix.

## Restoration result

The exact-version repair completed successfully. The restored smooth archive
matches its expected size (168,885,953 bytes), parses into 355 entries, and
contains a 1024×1024 RGBA Latin glyph atlas (`smooth_00.png`) with valid PNG
chunk checksums. The other four missing files now have their expected lengths.
Verification details are retained locally in
`artifacts/exit-dialog-font-probe/restored-font-verification.json`.
Minecraft needs a restart to discard any cached failed texture loads. A live
post-restart exit-dialog check remains outstanding; no visual success is claimed.

## Visual confirmation

The owner supplied a post-restart screenshot at 9:05 PM on October 20, 2026.
The exit dialog now correctly displays “Do you want to exit Minecraft?” in
its smooth font, with OK and Cancel remaining readable. Restoring the original
missing assets resolved the reported white-block text; no font override pack
was required.
