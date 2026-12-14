"""Local stdio MCP. SketchUp owns execution; timeouts never resubmit jobs."""
import asyncio
import json
import os
from pathlib import Path
import re
import time
import uuid

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

ROOT = Path(__file__).resolve().parent
SPOOL = ROOT / "var" / "queue"
SPOOL.mkdir(parents=True, exist_ok=True)
READ = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=True, openWorldHint=True)
mcp = FastMCP("sketchup-local", instructions=(
    "Inspect model_info before edits. Bind commands to its session_id, model_token and full path. "
    "Never repeat a timed-out edit: inspect job_status with its job_id. Ruby is trusted local code, "
    "not sandboxed. Use one undo operation per execute_ruby; do not nest operations, save, open models, "
    "call undo or launch processes inside it. Save only through save_model. Use launcher.py start/reload, not routine Ruby Console startup. Use camera_info/set_camera/zoom_to for views."
))


def read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None


def atomic_json(path: Path, value):
    tmp = path.with_suffix(f".{uuid.uuid4().hex}.tmp")
    with tmp.open("w", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, allow_nan=False)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(tmp, path)


def job_record(job_id: str):
    if not re.fullmatch(r"[0-9a-f]{32}", job_id):
        raise ValueError("Invalid job_id")
    for suffix in ("result", "running", "request"):
        value = read_json(SPOOL / f"{job_id}.{suffix}.json")
        if value is not None:
            return {"job_id": job_id, "state": {"request": "queued", "running": "running_or_interrupted"}.get(suffix, value.get("state")), **value}
    return {"job_id": job_id, "state": "not_found"}


async def submit(action: str, payload: dict, wait_seconds=20):
    bridge = read_json(SPOOL / "bridge.json")
    if not bridge or time.time() - bridge.get("heartbeat", 0) > 10:
        raise RuntimeError("SketchUp bridge offline/busy. Start it with `launcher.py start` or the AI Bridge toolbar; inspect prior job before retrying an edit.")
    job_id = uuid.uuid4().hex
    request = {"job_id": job_id, "action": action, "created_at": time.time(),
               "expires_at": time.time() + 30, "bridge_session": bridge["session_id"], **payload}
    atomic_json(SPOOL / f"{job_id}.request.json", request)
    deadline = time.monotonic() + wait_seconds
    while time.monotonic() < deadline:
        result = read_json(SPOOL / f"{job_id}.result.json")
        if result is not None:
            return result
        await asyncio.sleep(0.1)
    return {"job_id": job_id, "state": "pending_or_unknown", "message": "Do not resubmit. Use job_status. Queued jobs expire after 30s; running jobs cannot be safely interrupted."}


@mcp.tool(annotations=READ)
def bridge_status() -> dict:
    """Read bridge heartbeat without waiting on SketchUp."""
    result = read_json(SPOOL / "bridge.json") or {"state": "offline"}
    return {**result, "heartbeat_age_seconds": time.time() - result.get("heartbeat", 0)}


@mcp.tool(annotations=READ)
async def model_info() -> dict:
    """Read active model identity, selection and top-level group/component inventory, in mm."""
    return await submit("model_info", {})


def existing_input(path: str, extensions: set[str]) -> str:
    value = Path(path)
    if not value.is_absolute() or value.suffix.lower() not in extensions or not value.is_file():
        raise ValueError("Existing absolute input path with supported extension required")
    return str(value)


@mcp.tool(annotations=WRITE)
async def open_model(session_id: str, model_token: str, expected_path: str, input_path: str) -> dict:
    """Open an existing SKP through the native API. Refuses unsaved changes; no UI input. Inspect model_info after completion. Never replay a timeout."""
    path = existing_input(input_path, {".skp"})
    return await submit("open", dict(session_id=session_id, model_token=model_token, expected_path=expected_path, input_path=path))


@mcp.tool(annotations=READ)
async def inspect_entities(session_id: str, model_token: str, expected_path: str, parent_id: int = 0, offset: int = 0, limit: int = 100) -> dict:
    """Read children of group/component persistent ID, or model root (0). Bounds use parent coordinates; transforms use SketchUp inches."""
    if not 1 <= limit <= 500 or offset < 0:
        raise ValueError("limit 1..500; offset >= 0")
    return await submit("inspect", dict(session_id=session_id, model_token=model_token, expected_path=expected_path, parent_id=parent_id, offset=offset, limit=limit))


@mcp.tool(annotations=WRITE)
async def execute_ruby(session_id: str, model_token: str, expected_path: str, code: str, operation_name: str = "MCP edit") -> dict:
    """Execute trusted Ruby with local `model`; return JSON-serializable last expression. One undo operation; errors abort geometry edits. No file/UI/shell side effects, nested operations, save, open or undo in code."""
    if len(code) > 100_000:
        raise ValueError("Code too large")
    return await submit("ruby", dict(session_id=session_id, model_token=model_token, expected_path=expected_path, code=code, operation_name=operation_name))


@mcp.tool(annotations=WRITE)
async def undo(session_id: str, model_token: str, expected_path: str, edit_job_id: str) -> dict:
    """Undo the last successful MCP Ruby edit only if no intervening transaction occurred."""
    return await submit("undo", dict(session_id=session_id, model_token=model_token, expected_path=expected_path, edit_job_id=edit_job_id))


@mcp.tool(annotations=WRITE)
async def save_model(session_id: str, model_token: str, expected_path: str, output_path: str, overwrite: bool = False) -> dict:
    """Explicit save/save-as to absolute .skp path. Existing target requires overwrite=true."""
    return await submit("save", dict(session_id=session_id, model_token=model_token, expected_path=expected_path, output_path=output_path, overwrite=overwrite))


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=False))
async def export_view(session_id: str, model_token: str, expected_path: str, width: int = 1400, height: int = 1000) -> dict:
    """Export current view to a new PNG under this project's ignored var/exports."""
    if not 64 <= width <= 4096 or not 64 <= height <= 4096:
        raise ValueError("Image dimensions must be 64..4096")
    return await submit("export", dict(session_id=session_id, model_token=model_token, expected_path=expected_path, width=width, height=height))


@mcp.tool(annotations=READ)
def job_status(job_id: str) -> dict:
    """Read durable job state after any timeout. Never automatically replay interrupted jobs."""
    return job_record(job_id)


@mcp.tool(annotations=WRITE)
async def export_cad(session_id: str, model_token: str, expected_path: str,
                     output_path: str, acad_version: str = "acad_2013",
                     edges: bool = False, materials: bool = False,
                     overwrite: bool = False) -> dict:
    """Native 3D DWG/DXF export of the saved active model. Uses model units.

    Faces included; text, dimensions and construction geometry excluded. Writes
    through a temporary sibling and publishes only after native export succeeds.
    Does not save or alter the model. After timeout inspect job_status; never replay.
    """
    target = Path(output_path)
    versions = {"acad_12", "acad_13", "acad_14", "acad_2000", "acad_2004",
                "acad_2007", "acad_2010", "acad_2013"}
    if not target.is_absolute() or target.suffix.lower() not in {".dwg", ".dxf"}:
        raise ValueError("Absolute .dwg or .dxf output path required")
    if any(part.casefold() == "original" for part in target.parts):
        raise ValueError("Export into ORIGINAL is forbidden")
    if not target.parent.is_dir():
        raise ValueError("Output parent directory missing")
    if target.exists() and (not overwrite or not target.is_file()):
        raise ValueError("Target exists; set overwrite explicitly for a file")
    if acad_version not in versions:
        raise ValueError("Unsupported CAD version")
    return await submit("export_cad", dict(session_id=session_id,
        model_token=model_token, expected_path=expected_path, output_path=str(target),
        acad_version=acad_version, edges=edges, materials=materials, overwrite=overwrite))


@mcp.tool(annotations=READ)
async def camera_info(session_id: str, model_token: str, expected_path: str) -> dict:
    """Read camera position in world mm, projection and framing."""
    return await submit("camera_info", dict(session_id=session_id, model_token=model_token, expected_path=expected_path))


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=False))
async def set_camera(session_id: str, model_token: str, expected_path: str,
                     eye_mm: list[float], target_mm: list[float], up: list[float],
                     perspective: bool = False, height_mm: float = 200, fov: float = 35) -> dict:
    """Set camera without changing geometry. World mm; height for parallel, fov degrees for perspective. Validated before applying."""
    return await submit("set_camera", dict(session_id=session_id, model_token=model_token, expected_path=expected_path,
        eye_mm=eye_mm, target_mm=target_mm, up=up, perspective=perspective, height_mm=height_mm, fov=fov))


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=False))
async def zoom_to(session_id: str, model_token: str, expected_path: str, entity_path: list[int]) -> dict:
    """Fit a group/component using its full persistent-ID instance path from model root. Preserves viewing direction."""
    return await submit("zoom_to", dict(session_id=session_id, model_token=model_token, expected_path=expected_path, entity_path=entity_path))


if __name__ == "__main__":
    mcp.run(transport="stdio")
