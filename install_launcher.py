"""Install the SketchUp AI Bridge loader into the current user's SketchUp Plugins folder.

Works on Windows and macOS. Standard library only. The loader is a three-line .rb file
that `require`s extension/launcher.rb from this repository, so all code stays here.
"""
import argparse
import json
import os
import platform
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOADER_NAME = "sketchup_ai_bridge_launcher.rb"


def sketchup_base(system=None, env=None, home=None):
    """Folder that holds one 'SketchUp <version>' folder per installed version."""
    system = system or platform.system()
    env = os.environ if env is None else env
    home = Path(home) if home else Path.home()
    if system == "Windows":
        appdata = env.get("APPDATA")
        if not appdata:
            raise SystemExit("APPDATA is not set; cannot locate SketchUp Plugins folder.")
        return Path(appdata) / "SketchUp"
    if system == "Darwin":
        return home / "Library" / "Application Support"
    raise SystemExit(f"Unsupported OS: {system}. SketchUp desktop runs on Windows and macOS only.")


def plugins_dir(base: Path, version: str):
    return base / f"SketchUp {version}" / "SketchUp" / "Plugins"


def installed_versions(base: Path):
    found = []
    if base.is_dir():
        for child in base.iterdir():
            match = re.fullmatch(r"SketchUp (\d{4})", child.name)
            if match and plugins_dir(base, match.group(1)).parent.is_dir():
                found.append(match.group(1))
    return sorted(found)


def loader_content(newline: str):
    source = (ROOT / "extension" / "launcher.rb").as_posix()
    literal = json.dumps(source, ensure_ascii=False)
    lines = ["# frozen_string_literal: true",
             "# AI Bridge launcher. Source is versioned alongside the MCP bridge.",
             f"require {literal}"]
    return newline.join(lines) + newline


def own_loaders(plugins: Path, content: str):
    """Loader files of any name whose content already points at this folder."""
    wanted = content.replace("\r\n", "\n")
    found = []
    for path in sorted(plugins.glob("*.rb")):
        try:
            if path.stat().st_size <= 4096 and path.read_text(encoding="utf-8").replace("\r\n", "\n") == wanted:
                found.append(path)
        except (OSError, UnicodeDecodeError):
            pass
    return found


def install(version=None, system=None, env=None, home=None, uninstall=False):
    system = system or platform.system()
    base = sketchup_base(system, env, home)
    versions = installed_versions(base)
    if version is None:
        if not versions:
            raise SystemExit(f"No SketchUp user folder found under {base}. Install SketchUp desktop and start it once, then rerun.")
        version = versions[-1]
    plugins = plugins_dir(base, version)
    if not plugins.parent.is_dir():
        raise SystemExit(f"SketchUp {version} user folder not found: {plugins.parent}. Start SketchUp {version} once, then rerun. Found versions: {versions or 'none'}")
    if not plugins.is_dir():
        if uninstall:
            return f"Nothing to remove: {plugins} does not exist"
        plugins.mkdir()  # A fresh SketchUp (common on macOS) has no Plugins folder yet.
    newline = "\r\n" if system == "Windows" else "\n"
    content = loader_content(newline)
    target = plugins / LOADER_NAME
    # An identical loader under any file name counts as installed, so SketchUp never loads two copies.
    existing = own_loaders(plugins, content)
    if uninstall:
        for path in existing:
            path.unlink()
        if existing:
            return "Removed: " + ", ".join(str(p) for p in existing) + ". Restart SketchUp to unload the toolbar."
        if target.exists():
            raise SystemExit(f"Loader has different content (another copy of the bridge?); inspect before removing: {target}")
        return f"Nothing to remove in {plugins}"
    if existing:
        return f"Already installed: {existing[0]}"
    if target.exists():
        raise SystemExit(f"Loader already exists with different content; inspect before replacing: {target}")
    target.write_text(content, encoding="utf-8", newline="")
    return (f"Installed for SketchUp {version}: {target}\n"
            "Restart SketchUp when convenient, or load this installed loader once from Ruby Console.")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--version", help="SketchUp year, e.g. 2025. Default: newest installed.")
    parser.add_argument("--uninstall", action="store_true", help="Remove the loader written by this script.")
    args = parser.parse_args()
    print(install(args.version, uninstall=args.uninstall))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
