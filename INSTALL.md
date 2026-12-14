# Installing the SketchUp AI Bridge — instructions for an AI agent

You are an AI agent with shell access, and your user asked you to install this bridge. Follow the steps in order. If a step fails, stop and tell the user in plain words what happened and what they need to do. Do not open, edit or save any SketchUp model during installation.

**What this is.** A local bridge that lets an AI assistant read and edit the model open in the SketchUp desktop app. Everything runs on this computer: no network listener, no account, no API key. Installation adds three things:

1. a Python environment in `.venv` inside this folder;
2. one small loader file in the user's SketchUp Plugins folder (it points back to this folder);
3. one MCP server entry named `sketchup_local` in the user's AI app.

## 0. Check the requirements

- **Windows or macOS** with the **SketchUp desktop app, version 2021 or newer** (tested with 2025), started at least once. SketchUp for Web and SketchUp for iPad cannot work.
- **Python 3.10 or newer** (3.12+ recommended). Check with `python --version` or `py -3 --version` on Windows, `python3 --version` on macOS. On macOS the Python that comes with Apple's developer tools is often 3.9, which is too old.
  If Python is missing or too old, ask the user to install the current version from https://www.python.org/downloads/ (on Windows they must tick **Add python.exe to PATH**), then continue. Do not install system software without asking.

## 1. Put the folder in a permanent place

SketchUp loads the plugin code from this folder every time it starts, so the folder must stay where it is.

- Recommended: a folder named `sketchup-ai-bridge` directly in the user's home folder.
- macOS: **not** inside Desktop, Documents or Downloads. macOS privacy protection can block SketchUp from reading code there.
- Windows: avoid folders synced by OneDrive (often Desktop and Documents).

If the folder is in a bad place, move it now, before step 2.

## 2. Run the installer

From this folder:

```bash
python install.py      # Windows
python3 install.py     # macOS
```

It creates `.venv`, installs the Python packages, installs the SketchUp plugin loader, tests the MCP server, and prints the exact commands for step 3. It must end with `SETUP COMPLETE`. It is safe to run again. Use `--version 2024` to choose a SketchUp version other than the newest installed one.

| Message | What to do |
| --- | --- |
| `No SketchUp user folder found` | Ask the user to start SketchUp once and close it, then rerun. |
| `Loader already exists with different content` | Another copy of this bridge is installed from a different folder. Show the user the file path from the message. Run `python install_launcher.py --uninstall` in the old folder, or delete that one file with the user's agreement, then rerun. |
| `Could not install Python packages` | Check the internet connection or proxy, then rerun. |
| `Python 3.10 or newer is required` | See step 0. |

## 3. Connect the AI app

Register the server in the AI app the user is using. `install.py` printed these commands with the real paths filled in; use them as printed.

- **Claude Code:** `claude mcp add --scope user sketchup_local -- "<venv python>" -B "<folder>/server.py"`
- **Codex:** `codex mcp add sketchup_local -- "<venv python>" -B "<folder>/server.py"`
- **Claude Desktop, Cursor and others:** add the printed JSON block to the app's MCP config file, keeping any servers already listed there.
  - Claude Desktop: `~/Library/Application Support/Claude/claude_desktop_config.json` (macOS), `%APPDATA%\Claude\claude_desktop_config.json` (Windows). Restart the app afterwards.
  - Cursor: `~/.cursor/mcp.json`.

`<venv python>` is `.venv\Scripts\python.exe` on Windows and `.venv/bin/python` on macOS, as an absolute path. If a server named `sketchup_local` already exists, check where it points and replace it only if it points to a different folder.

## 4. Tell the user what to do next

Say this in plain words:

1. Save your work in SketchUp and restart SketchUp.
2. Open a model. A small toolbar **AI Bridge - Local SketchUp** appears. Click its **AI** button. The window must say **RUNNING**. If you don't see the toolbar, use the menu **Extensions → AI Bridge - Local SketchUp → Start AI Bridge**.
3. Start a **new** chat or session in your AI app, so it sees the new tools.
4. After every SketchUp restart, click the **AI** button again. This is deliberate: the AI can reach SketchUp only when you switch it on.

If the user has unsaved work and cannot restart SketchUp now, they can load the plugin once through **Extensions → Developer → Ruby Console** with `load "<path of the loader file printed in step 2>"`.

## 5. Verify

After the user has restarted SketchUp and clicked **AI**:

```bash
python launcher.py status     # python3 on macOS; expect "state": "RUNNING"
```

Then, in a session that has the `sketchup_local` tools, call `bridge_status` and `model_info`. Both only read. Do not change the user's model as a test. If the user wants to see an edit, ask them to open a new empty model first, draw a 100 mm cube with `execute_ruby`, and do not save.

Before you use the bridge for real work, read [AGENTS.md](AGENTS.md).

## Troubleshooting

- **No toolbar and no Extensions menu entry after restart.** Open **Extensions → Developer → Ruby Console**, restart SketchUp and look for an error mentioning `launcher.rb`. `Operation not permitted` on macOS means the folder is in a protected place: uninstall (below), move the folder to the home folder, and install again.
- **`launcher.py status` shows no instances.** SketchUp is not running, or the plugin did not load (see above).
- **State is `BUSY_OR_STALE`.** No model window is open (macOS), or SketchUp is busy. Open a model and check again.
- **The AI app does not show the tools.** Start a new session, or restart the app. Check that the registered paths exist.
- **The folder was moved.** Run `install_launcher.py --uninstall` (or delete the loader file), run `install.py` again from the new place, and register the MCP server again with the new paths.

macOS support is new. If something fails on a Mac, please report the exact error message to the author.

## Update and uninstall

- **Update:** replace the files with the new version (for example `git pull`), run `install.py` again, then `python launcher.py reload` or restart SketchUp.
- **Uninstall:** `python install_launcher.py --uninstall`, remove the MCP entry (for example `claude mcp remove sketchup_local`), restart SketchUp, delete this folder.
