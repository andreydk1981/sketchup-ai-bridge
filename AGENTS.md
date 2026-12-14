# SketchUp AI Bridge: agent entry point

This repository controls an open desktop SketchUp through a local file queue. Never assume a running bridge targets the requested model.

1. Run `python launcher.py status` from this repository (stdlib only; use `python3` on macOS). If no live launcher appears, open SketchUp with the extension installed. Installation instructions are in README.md; do not restart an unsaved model.
2. If stopped, run `python launcher.py start`. For multiple instances, select the intended PID from status and use `--pid`. An active Start is idempotent. No arbitrary code is accepted by this start channel.
3. Alternatively use SketchUp **Extensions > AI Bridge - Local SketchUp > Start AI Bridge**. The toolbar has AI (Start) and ? (Status). The status panel explains its purpose and provides Start/Refresh/Stop.
4. Verify RUNNING, then call MCP `model_info`. Bind every model command to the returned `session_id`, `model_token` and exact full `path`. Confirm that this is the user's intended document.
5. Use one undo operation per `execute_ruby`; no nested transactions, save/open/undo or processes in Ruby. Dedicated save and undo tools exist. Trusted local Ruby is not sandboxed.
6. On timeout inspect `job_status` using the returned job ID; never blindly repeat an edit. On launcher timeout inspect status/result before retrying.
7. Preserve user edits and obtain authorization for model changes. Starting the bridge itself does not save, open or edit geometry.
8. After bridge/camera code updates use `python launcher.py reload --pid PID`, never routinely paste startup code into Ruby Console. Reload rejects busy/queued work, changes the session, and preserves the open model and unsaved changes. Inspect model_info again. Use camera_info/set_camera/zoom_to for views. A new stdio connection discovers newly added MCP tools.

Code map: `bridge.rb` is the SketchUp queue worker; `server.py` is the stdio MCP server; `extension/launcher.rb` owns the toolbar/panel and start queue; `launcher.py` is the agent CLI; `install.py` is the one-command setup (see INSTALL.md); `install_launcher.py` (Windows and macOS) installs or removes the plugin loader pointing here. `AI_BRIDGE.json` is machine-readable discovery metadata.

Keep `var/`, `.venv/`, credentials and `.skp`/`.skb` out of Git. No network listener or automatic bridge start. Do not enable either silently. Test only the affected code; live geometry smoke tests require their dedicated disposable model, never a production drawing.
