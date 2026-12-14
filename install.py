"""One-command setup for the SketchUp AI Bridge on Windows and macOS.

Creates the Python environment, installs dependencies, installs the SketchUp plugin,
tests the MCP server, and prints the exact command that connects an AI client.
Standard library only. Safe to run again.

    Windows:  python install.py
    macOS:    python3 install.py
"""
import argparse
import json
import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MIN_PYTHON = (3, 10)
EXPECTED_TOOLS = {"bridge_status", "model_info", "execute_ruby", "job_status"}

SELF_TEST = """
import asyncio, sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
async def main():
    params = StdioServerParameters(command=sys.executable, args=["-B", sys.argv[1]])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            print("TOOLS=" + ",".join(t.name for t in (await session.list_tools()).tools))
asyncio.run(main())
"""


def step(number, text):
    print(f"\n[{number}/4] {text}", flush=True)


def venv_python():
    if platform.system() == "Windows":
        return ROOT / ".venv" / "Scripts" / "python.exe"
    return ROOT / ".venv" / "bin" / "python"


def run(command, **kwargs):
    return subprocess.run([str(part) for part in command], cwd=ROOT, **kwargs)


def ensure_environment():
    python = venv_python()
    if not python.exists():
        print("Creating .venv ...", flush=True)
        if run([sys.executable, "-m", "venv", ROOT / ".venv"]).returncode != 0 or not python.exists():
            raise SystemExit("Could not create the Python environment (.venv). Reinstall Python from https://www.python.org/downloads/ and rerun.")
    pip = [python, "-m", "pip", "install", "--disable-pip-version-check", "-q"]
    print("Installing Python packages (needs internet, about a minute) ...", flush=True)
    if run(pip + ["-r", "requirements-lock.txt"]).returncode != 0:
        # The exact pins are not published for every computer (e.g. Intel Macs): let pip choose compatible builds.
        print("Exact tested versions are unavailable for this computer; installing compatible ones ...", flush=True)
        if run(pip + ["--prefer-binary", "-r", "requirements.txt"]).returncode != 0:
            raise SystemExit("Could not install Python packages. Check the internet connection and rerun.")
    return python


def self_test(python):
    try:
        result = run([python, "-B", "-c", SELF_TEST, ROOT / "server.py"], capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        raise SystemExit("MCP server self-test timed out.")
    line = next((x for x in result.stdout.splitlines() if x.startswith("TOOLS=")), "")
    tools = set(filter(None, line.removeprefix("TOOLS=").split(",")))
    if result.returncode != 0 or not EXPECTED_TOOLS <= tools:
        raise SystemExit("MCP server self-test failed:\n" + (result.stderr or result.stdout)[-2000:])
    return sorted(tools)


def connection(python):
    """Exact commands/config for common AI clients, with this computer's real paths."""
    server = ROOT / "server.py"
    config = {"mcpServers": {"sketchup_local": {"command": str(python), "args": ["-B", str(server)]}}}
    return {
        "claude_code": f'claude mcp add --scope user sketchup_local -- "{python}" -B "{server}"',
        "codex": f'codex mcp add sketchup_local -- "{python}" -B "{server}"',
        "json_config": config,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--version", help="SketchUp year, e.g. 2025. Default: newest installed.")
    parser.add_argument("--skip-plugin", action="store_true", help="Do not touch the SketchUp Plugins folder.")
    args = parser.parse_args()

    if platform.system() not in {"Windows", "Darwin"}:
        raise SystemExit("SketchUp desktop runs on Windows and macOS only.")
    if sys.version_info < MIN_PYTHON:
        raise SystemExit(f"Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]} or newer is required (3.12+ recommended); this is "
                         f"{platform.python_version()}. Install a current Python from https://www.python.org/downloads/ and rerun.")

    step(1, "Python environment")
    python = ensure_environment()
    print("OK")

    step(2, "SketchUp plugin")
    if args.skip_plugin:
        print("Skipped (--skip-plugin).")
    else:
        import install_launcher
        print(install_launcher.install(args.version))

    step(3, "MCP server self-test")
    tools = self_test(python)
    print(f"OK: server starts and offers {len(tools)} tools.")

    step(4, "Connect your AI")
    info = connection(python)
    print("Run ONE of these once (or let your AI agent run it):\n")
    print("  Claude Code:\n    " + info["claude_code"] + "\n")
    print("  Codex:\n    " + info["codex"] + "\n")
    print("  Claude Desktop, Cursor and other apps: add this to the app's MCP config file:\n")
    print("    " + json.dumps(info["json_config"], indent=2, ensure_ascii=False).replace("\n", "\n    "))
    print("\nThen:\n"
          "  1. Restart SketchUp (save your work first). A small toolbar 'AI Bridge - Local SketchUp' appears.\n"
          "  2. Open a model and click the AI button on that toolbar. The status must say RUNNING.\n"
          "  3. Start a NEW chat/session in your AI app and ask: \"Use sketchup_local model_info and tell me what is in my SketchUp model.\"\n"
          "\nSETUP COMPLETE.")
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    raise SystemExit(main())
