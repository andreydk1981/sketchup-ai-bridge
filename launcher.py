"""Local start-only control for an installed SketchUp AI Bridge launcher."""
import argparse, json, time, uuid, os, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent
DIRECTORY = ROOT / "var" / "launcher"
def fresh_statuses():
    found = []
    for path in DIRECTORY.glob("*.status.json"):
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(value, dict) or not isinstance(value.get("pid"), int) or value.get("state") not in {"RUNNING", "STOPPED", "BUSY_OR_STALE"}:
                continue
            age = time.time() - value["heartbeat"]
            if 0 <= age < 5:
                found.append(value)
        except (ValueError, TypeError, KeyError, OSError):
            pass
    return found
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["status", "start", "reload"])
    parser.add_argument("--pid", type=int)
    args = parser.parse_args()
    active = fresh_statuses()
    if args.pid is not None:
        active = [s for s in active if s["pid"] == args.pid]
    if args.action == "status":
        print(json.dumps({"launcher_available": bool(active), "instances": active}, ensure_ascii=False, indent=2))
        return 0 if active else 1
    if len(active) != 1:
        print(json.dumps({"ok": False, "error": "Need one live launcher. Open SketchUp with extension installed; use --pid if multiple instances.", "instances": active}))
        return 1
    target = active[0]
    if target["state"] == "RUNNING" and args.action == "start":
        print(json.dumps({"ok": True, "status": target, "already_running": True}))
        return 0
    ident = str(target["pid"]) + "-" + uuid.uuid4().hex
    path = DIRECTORY / (ident + ".request.json")
    temp = path.with_suffix(".tmp")
    if args.action == "reload" and target["state"] == "BUSY_OR_STALE":
        print(json.dumps({"ok":False,"error":"Bridge busy or stale; reload refused"}))
        return 1
    temp.write_text(json.dumps({"pid": target["pid"], "action": args.action, "created_at": time.time(), "session_id":target.get("bridge_session"), "expires_at": time.time()+10}), encoding="utf-8")
    os.replace(temp, path)
    result = DIRECTORY / (ident + ".result.json")
    until = time.monotonic()+15
    while time.monotonic() < until:
        if result.exists():
            data = json.loads(result.read_text(encoding="utf-8"))
            print(json.dumps(data,ensure_ascii=False,indent=2))
            return 0 if data.get("ok") and data.get("status",{}).get("state")=="RUNNING" else 1
        time.sleep(.2)
    print(json.dumps({"ok":False,"error":"Launcher timeout; inspect status before retrying.","request_id":ident}))
    return 1
if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
