# Validation — 2026-10-21

Environment: Windows, SketchUp 2025, Python 3.12, MCP Python SDK 1.30.0.

Completed on a separate model under ignored `var/tests/mcp-smoke.skp`:

- MCP stdio initialize, tool discovery and calls through the official SDK client.
- Native Codex discovery of all 8 `sketchup_local` tools, followed by real model inspection, creation of a 100 × 100 × 100 mm cube, and Undo through the connected tools in the active chat.
- Root and nested entity inspection: cube dimensions and six faces verified.
- Ruby exception aborts geometry edits.
- Wrong model path and stale model token rejected before execution.
- Undo rejects a repeated request and a no-op Ruby command.
- Explicit save/save-as, overwrite guard, PNG export and durable job status verified.
- Queued commands from expired deadlines or old bridge sessions rejected.
- A duplicate of a completed request is quarantined without replay.
- Saved empty model reopened; model token changed and entity count stayed zero.
- Three isolated queue tests passed: timeout state retained without duplicate submission, offline bridge does not enqueue, invalid job ID rejected.

Live JSON reports and generated models/images are intentionally ignored by Git. No third-party API or paid model calls were needed. Long-running Ruby interruption, macOS and older SketchUp releases have not been validated.
# Launcher acceptance — 2026-10-22

SketchUp 2025 on Windows, existing open production model inspected read-only.

- Installed loader from `install-launcher.ps1`; loaded it into the existing session without restarting SketchUp. Toolbar appeared and bridge initially remained STOPPED.
- `launcher.py start` changed STOPPED to RUNNING; MCP `model_info` succeeded.
- Toolbar AI button and repeated CLI Start preserved the active session ID.
- Panel Stop changed status to STOPPED; CLI restart and panel Start both returned RUNNING.
- Closed/reopened status with toolbar ?; callbacks still worked (Stop/Start verified after reopening).
- Expired requests, unsupported actions and mismatched target PIDs were rejected by the live Ruby launcher.
- Three focused Python tests passed: invalid/stale status filtering, idempotent running Start and ambiguous instance rejection.
- Model path, root component ID/count/bounds/transform and existing modified flag remained unchanged; no geometry commands or model saves were performed.
- Normal next-process plugin autoload was not tested by restarting the user's unsaved model. The installed loader was loaded successfully in that same SketchUp version.


# Cross-platform installer and macOS readiness — 2026-12-13

Windows 11, SketchUp 2025, Python 3.11 and 3.12. No Mac was available: macOS behaviour is covered by the offline checks below, not by a live SketchUp for Mac.

- Unit tests: 20 passed (`python -m unittest discover -s tests -p "test_*.py"`), including installer paths for Windows and macOS, a missing Plugins folder on a fresh SketchUp, reuse of an identical older loader, refusal to overwrite a foreign loader, and uninstall.
- `tests/offline_ruby_check.py`: 20 checks passed in SketchUp 2025's own Ruby 3.2 with a fake SketchUp API. Covers syntax of all Ruby files, plugin and bridge start with no model open (macOS), no warning spam while waiting, a model path reported decomposed (NFD) matched against the same path typed composed (NFC), rejection of a wrong path and token, closing and reopening a model. The same script fails against the previous code.
- Clean install from a copy of the repository in a folder with spaces and Cyrillic letters, against an empty fake SketchUp user folder: `install.py` created the environment from `requirements-lock.txt`, created the Plugins folder, wrote the loader, and the MCP self-test listed 13 tools.
- End to end on that clean install with a fake SketchUp process: the installed loader loaded the plugin, `launcher.py status` and `start` reached RUNNING, and a real MCP client completed `bridge_status`, `model_info`, `inspect_entities` and `execute_ruby`; a Ruby error aborted the operation and a wrong model path was rejected.
- Package availability for macOS checked with `pip download --only-binary`: all pins exist for Apple Silicon on Python 3.11–3.15. `cryptography==50.0.2` has no Intel Mac build; with the installer's fallback to `requirements.txt` all packages resolve on Intel Macs (Python 3.12–3.14).
- Live on Windows: the updated `bridge.rb` was loaded into a running SketchUp 2025 with `launcher.py reload`; `model_info` and `camera_info` succeeded, a path in different case and slashes was accepted, a wrong path was rejected, and the model's modified flag, revision and entity count were unchanged. No geometry commands, no save.

Not validated: a live SketchUp for Mac (plugin autoload, toolbar, macOS privacy prompts), SketchUp versions other than 2025, and registration commands for AI clients other than Codex.
