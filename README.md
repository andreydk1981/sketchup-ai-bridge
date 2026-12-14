# SketchUp Local MCP

Lets an AI assistant (Claude Code, Codex, Cursor, Claude Desktop, …) see and edit the model open in your **SketchUp desktop app** on **Windows or macOS**. Everything runs on your computer: no cloud service, no account, no API key, no network listener. The AI can reach SketchUp only after you click the **AI** button in SketchUp.

How it works: Python stdio MCP server → local JSON queue in this folder → a Ruby timer on SketchUp's UI thread. Includes a SketchUp plugin (AI Bridge toolbar and status panel) and a local start-only CLI.

## Quick start: let your AI install it

You need the SketchUp desktop app (2021 or newer, tested with 2025; not SketchUp for Web) and an AI agent that can run commands on your computer, such as Claude Code, Codex or Cursor.

**1.** Paste this message to your AI agent:

> Please install the SketchUp AI Bridge for me from https://github.com/andreydk1981/sketchup-ai-bridge
>
> 1. Download it into a permanent folder named `sketchup-ai-bridge` in my home folder: use `git clone`, or if git is missing, download and unzip https://github.com/andreydk1981/sketchup-ai-bridge/archive/refs/heads/main.zip. Do not put it in Desktop, Documents or Downloads.
> 2. Read `INSTALL.md` in that folder and follow it. It runs `install.py` (needs Python 3.10 or newer; if Python is missing, tell me how to install it and wait for me).
> 3. Connect the MCP server `sketchup_local` to the AI app I am using right now, with the command that `install.py` prints.
> 4. Do not open, change or save any of my SketchUp models. When you finish, tell me in plain words what I must do next.

**2.** When the AI says it is done, save your work and **restart SketchUp**.

**3.** Open a model and click the **AI** button on the new small toolbar **AI Bridge - Local SketchUp**. A window must say **RUNNING**. (No toolbar? Use the menu **Extensions → AI Bridge - Local SketchUp → Start AI Bridge**.)

**4.** Start a **new** chat with your AI and ask: *“Look at my SketchUp model and tell me what is in it.”*

After every SketchUp restart, click the **AI** button again. Ask the AI to save only when you want it to; it never saves by itself.

## Manual setup

Requires SketchUp desktop 2021+ (validated with 2025), Python 3.10+ (3.12+ recommended) and an MCP client. Validated live on Windows. The macOS code paths are tested without a live SketchUp for Mac (see [VALIDATION.md](VALIDATION.md)); if you run it on a Mac, please report the result.

### 1. Get the code

Clone or unzip this repository into a permanent folder, for example `sketchup-ai-bridge` in your home folder. SketchUp loads the plugin code from here, so don't move it later. On macOS avoid Desktop, Documents and Downloads (privacy protection can block SketchUp from reading code there); on Windows avoid OneDrive-synced folders.

### 2. Run the installer

```bash
python install.py      # Windows
python3 install.py     # macOS
```

It creates `.venv`, installs the Python packages, installs the SketchUp plugin loader, tests the MCP server and prints the commands for step 3. Safe to run again. `--version 2024` selects a SketchUp version other than the newest installed.

The plugin loader is one small file in the current user's SketchUp Plugins folder:

- Windows: `%APPDATA%\SketchUp\SketchUp <version>\SketchUp\Plugins\`
- macOS: `~/Library/Application Support/SketchUp <version>/SketchUp/Plugins/`

All plugin code and icons stay in this repository (`extension/launcher.rb`, `bridge.rb`). `python install_launcher.py --uninstall` removes the loader. The installer refuses to overwrite a loader it did not write. If you move the folder, uninstall first, then install again from the new place.

On the next SketchUp start, the **AI Bridge - Local SketchUp** toolbar and Extensions submenu appear. **AI** starts the bridge; **?** opens status with Start, Refresh and Stop buttons. Ruby Console can stay closed. Repeated Start preserves an active session. Closing the panel does not stop the bridge. For an already open SketchUp with an unsaved model, load the installed loader once through Ruby Console instead of restarting.

### 3. Register the MCP server in your AI client

`install.py` prints these with your real paths. `<python>` is `.venv\Scripts\python.exe` on Windows and `.venv/bin/python` on macOS; use absolute paths.

```bash
# Claude Code
claude mcp add --scope user sketchup_local -- "<repo>/<python>" -B "<repo>/server.py"
# Codex
codex mcp add sketchup_local -- "<repo>/<python>" -B "<repo>/server.py"
```

For Claude Desktop or Cursor, add the printed JSON block to the client's MCP config. The client needs a new session to discover the tools. `requirements-lock.txt` pins the tested package versions; where those are not published for a computer (for example Intel Macs), the installer falls back to `requirements.txt`.

### Agent start and discovery

AI agents: read [INSTALL.md](INSTALL.md) to install, [AGENTS.md](AGENTS.md) and [AI_BRIDGE.json](AI_BRIDGE.json) to operate. With SketchUp open and the plugin loaded (use `python3` on macOS):

```bash
python launcher.py status
python launcher.py start
# If multiple SketchUp instances are open, select one explicitly:
python launcher.py start --pid 12345
```

CLI output is UTF-8 JSON. Status includes model path, process, session, heartbeat, errors and UI location. The start channel accepts only expiring, process-bound start requests, not Ruby or shell code. Runtime files live under ignored `var/launcher`. An agent needs local filesystem/command access or UI control to use this; installing the plugin does not give every AI access automatically.

### Reload after code updates

Run `python launcher.py reload --pid PID`, or use Extensions > Reload AI Bridge / the status panel's Reload Bridge button. Reload preserves the open model and unsaved edits, rejects busy/queued commands and stale sessions, syntax-checks bridge files before loading, and issues a new session. Read model_info again afterwards. It does not restart SketchUp or save the model. Updating an already loaded older launcher requires one initial load of `extension/launcher.rb`; later bridge updates need no console.

### Manual fallback

Without the plugin, once after each SketchUp restart open **Extensions → Developer → Ruby Console** and load the bridge using your repository path (forward slashes on both systems):

```ruby
load "/absolute/path/to/sketchup-ai-bridge/bridge.rb"
```

The console may then be closed. To stop the bridge:

```ruby
LocalSketchupMCP.stop
```

## Tools

| Tool | Purpose |
| --- | --- |
| `bridge_status` | Heartbeat, SketchUp process and current model identity |
| `model_info` | Active model, selection, first 200 root groups/components |
| `inspect_entities` | Paged root or group/component children, persistent IDs and bounds in mm |
| `execute_ruby` | Trusted Ruby in one undoable operation; errors abort geometry changes |
| `undo` | Undo latest MCP edit only, with intervening-transaction guard |
| `save_model` | Explicit save/save-as; overwrite must be explicit |
| `export_view` | Current viewport PNG under `var/exports` |
| `export_cad` | Native 3D DWG/DXF, saved active model, model units, explicit overwrite; no source save |
| `job_status` | Durable result/status after a timeout |
| `camera_info` | Camera eye/target in world mm, up vector and projection |
| `set_camera` | Validated eye/target/up, perspective or parallel, FOV or height; no geometry changes |
| `zoom_to` | Fit a nested group/component by full persistent-ID instance path; keep direction |

Camera tools require the same session/token/path binding as edits. `set_camera` validates all inputs before changing the view. `zoom_to` takes a full path such as `[root_group_id, child_component_id]` so nested transforms are respected. Camera changes do not save the model or alter geometry; use `save_model` explicitly. Reload `bridge.rb` once after updating, and reconnect the stdio MCP client to discover new tools.

First call `model_info`; pass returned `session_id`, `model_token`, and `path` as `expected_path` to subsequent commands. Unsaved models use an empty path but still require the model token. After opening/reloading a model, inspect again. Geometry coordinates in Ruby and transformation matrices use SketchUp's **inches**; use `.mm` for millimetres. Entity bounds are in their parent's coordinates, not automatically world coordinates.

Example Ruby body:

```ruby
group = model.entities.add_group
group.name = "100 mm test cube"
face = group.entities.add_face([0,0,0], [100.mm,0,0], [100.mm,100.mm,0], [0,100.mm,0])
face.reverse! if face.normal.z < 0
face.pushpull(100.mm)
{ id: group.persistent_id }
```

## Execution contract and limits

- One bridge process owns the queue via an exclusive lock. Commands execute serially on SketchUp's UI thread. Reloading the bridge changes its session ID.
- Requests are atomically published, then claimed by rename before execution. Claims and results remain under ignored `var/queue`. A claimed job is never replayed automatically.
- The tool waits 20 seconds; unstarted requests expire after 30 seconds. After timeout, use the returned `job_id` with `job_status`. `running_or_interrupted` is deliberately ambiguous after a crash: inspect the model before deciding what to do. A running Ruby call cannot be safely interrupted.
- `execute_ruby` is **arbitrary trusted local Ruby, not a sandbox**. It has the same privileges as SketchUp. Undo/abort covers model geometry, not filesystem/network/UI side effects. Do not run untrusted content, nested transactions, save/open/undo, shell commands or long loops through it. Use dedicated tools for save and undo.
- Undo rejects another job ID or an intervening SketchUp transaction. Some non-transactional UI changes are outside that check. Keep operations short; do not edit simultaneously from UI and MCP.
- Paths and model tokens prevent accidental edits to the wrong model, not hostile Ruby code. Restrict access to the repository/queue to trusted local users. Do not expose the queue over a network.
- No automatic cleanup deletes job history. It may contain model paths and Ruby source; `var/`, models, exports, virtual environments and credentials are excluded from Git.
- The server does not open/close models automatically. Open the intended model in SketchUp and inspect it before changes.

## Validation

### CAD export

`export_cad` binds to the current session/token/path and requires a saved model
outside component edit mode. It exports faces using the native SketchUp exporter;
edges and materials are optional, while annotations and construction geometry are
excluded. Units follow the model's `UnitsOptions/LengthUnit`; verify physical
dimensions before delivery. It publishes a temporary sibling only after successful
export, isolates the exporter's sidecar reports in a private staging directory,
rejects `ORIGINAL` targets, and preserves an existing output on export
failure. On timeout inspect the durable job rather than repeating export.

After updating `bridge.rb`, use `launcher.py reload --pid PID`. A new stdio client
discovers `export_cad`; scripts may also invoke the same `server.export_cad` function
with current model binding. Do not call `model.export` through `execute_ruby`.

Fast transport tests (no SketchUp required):

```bash
python -m unittest discover -s tests -p "test_*.py"   # run with the venv python
```

The opt-in `tests/live_smoke.py` requires a **new untouched unsaved model**, removes its template figure, saves only under this repository's ignored `var/tests`, creates/reads/undoes a 100 mm cube, and checks wrong-model rejection, Ruby rollback, PNG export, overwrite guard and durable status. It refuses an existing test target. Never run it against a production model. Evidence stays in `var/tests/live-smoke-report.json`.

`tests/live_safety.py` is a second opt-in check restricted to that saved empty test model. It checks no-op Undo, stale/expired requests and duplicate suppression. See [VALIDATION.md](VALIDATION.md) for the actual acceptance record.

## GitHub readiness

This repository contains bridge/server source, SketchUp plugin, icons, installer, agent instructions, dependency pins and tests. Models, queue contents, logs, credentials and virtual environments are excluded. No redistribution license is granted.

### Native file opening
`open_model(session_id, model_token, expected_path, input_path)` opens an existing absolute SKP through the native API without input injection. It refuses modified models and active editing contexts, checks the resulting path, and changes the model token. Inspect `model_info` again after completion. Never replay pending jobs. Native CAD import is not exposed: a live SketchUp 2025 import crashed; use verified geometry and poses through `execute_ruby` instead.
