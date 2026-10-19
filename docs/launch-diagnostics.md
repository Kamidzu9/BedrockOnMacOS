Current 0.6.5 defaults to `-all,err+seh,warn+seh,+bomruntime`, preserving exception
warnings/errors without the routine C++ throw trace flood. Full SEH tracing is
still available explicitly. Final graphics snapshots now include synchronization,
Windows profile/AppData/temp paths and Metal surface configuration.

# Beta launch diagnostics

Build 35 enables Wine SEH exception output by default (`-all,+seh,+bomruntime`).
Existing explicit developer `--debug-channels` selections still override that
default. SEH includes handled exceptions as well as crashes; an exception line
alone does not establish the cause of a failure.

After reproducing a crash, open **Activity → Open launch logs** and collect the
newest `.log` and matching `.events.jsonl` file. They are stored in
`~/Library/Application Support/BedrockOnMacOS/logs/launches/` (or the selected
`BOM_DATA_DIR` during development). The log's exact path also appears in Activity.
Each Play/Editor operation creates a separate pair, with private file permissions.
Clearing Activity or quitting the launcher does not remove them.

The launcher sends the launch worker's stdout and stderr directly to the log,
including prefix preparation, Xodus, Wine and the Game Mode host. It tails that
file into Activity without truncating the saved output. Background Wine services
can keep writing after the monitored process exits without blocking relaunch.
The log is local; Blockintosh does not upload it automatically.

Immediately before the final Wine/Game Mode host spawn, `child-graphics` records
the selected backend, actual child executable, DLL search paths and overrides,
GPTK bridge, `D3DM_MTL4`, HUD, HiDPI, pacing and injected libraries, plus `WINEDEBUG`.
Unset variables are explicit `null` values. This snapshot is taken after the
native picker and pacing helper prepare the environment. It uses an allowlist,
not a dump of account tokens or the process's complete environment. Paths and
raw runtime output may still contain personal information; inspect files before
posting them publicly.

`process-exit` events record Wine and Xodus separately, including the raw POSIX
return code and its shell status. For example, `returncode: -11`, `signal:
SIGSEGV`, `shellStatus: 139` identifies signal termination. Python and the launcher
preserve the nonzero child status instead of replacing it with 1; raw signal
values remain in the event file. These are operating-system process statuses,
not a reconstruction of a full 32-bit Windows exception code; consult the SEH
output for that code. Xodus also reports its handoff's exit/signal and returns
128 plus the signal rather than success when that handoff is killed.

A Gaming Services retry shares the session log but has a new attempt identifier.
An earlier attempt's Wine exit cannot override the current attempt. Failure
before Wine starts has an Xodus exit and no Wine exit or child graphics snapshot.
These diagnostics help identify the tester's failure; they do not establish
that their crash is fixed.

Metal presentation diagnostics include `BOM_METAL_WINDOW`: native macOS
fullscreen, full display coverage, window/layer opacity and drawable dimensions.
These fields are read on the AppKit main thread and logged only when changed.
They describe configuration, not the compositor’s actual Direct/Composited choice.
