"""
Zero-dependency Model Context Protocol (MCP) stdio server for MS Paint Agent.
Speaks JSON-RPC 2.0 over newline-delimited stdio (protocol 2024-11-05) with
zero external pip packages beyond the core repo requirements.

Tools exposed:
  - list_capabilities : list built-in worlds, styles, and example pass plans
  - calibrate         : auto-calibrate Windows 11 MS Paint for display/theme/DPI/PC speed
  - simulate          : fast offline preview (writes PNG + .stats.json, never touches desktop)
  - paint_world       : paint a zero-reference pure-math world live inside MS Paint
  - paint_image       : paint a user-supplied image live inside MS Paint
  - paint_procedural  : run direct multi-layer procedural/transparent RGBA studio demos
"""

import json
import subprocess
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_DIR = SCRIPTS_DIR.parent
SERVER_INFO = {"name": "mspaint-agent", "version": "3.2.0"}
PROTOCOL_VERSION = "2024-11-05"

BUILT_IN_WORLDS = [
    "sky-citadel",
    "shinkai-alpine",
    "stormy-lighthouse",
    "grand-palace-canal",
    "cosmic-monolith",
    "cyberpunk-alley",
]
BUILT_IN_STYLES = [
    "portrait",
    "painterly",
    "oil-watercolor",
    "charcoal",
    "curl-impasto",
    "ink-wash",
    "pointillism",
    "pixel-art",
    "cel-shading",
    "vintage-photo",
]

TOOLS = [
    {
        "name": "list_capabilities",
        "description": "List built-in zero-reference pure-math worlds, painting styles, and example pass plans.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "calibrate",
        "description": "Auto-calibrate Windows 11 MS Paint UI coordinates, Light/Dark theme, DPI, and PC stroke speed.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "force_close": {
                    "type": "boolean",
                    "description": "If true, terminate all running mspaint.exe processes before calibrating.",
                    "default": False,
                },
                "out": {
                    "type": "string",
                    "description": "Optional custom calibration.json output path.",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "simulate",
        "description": "Run an offline painting simulation (never touches mouse/keyboard or MS Paint) and write PNG + .stats.json.",
        "inputSchema": {
            "type": "object",
            "required": ["output"],
            "properties": {
                "world": {"type": "string", "enum": BUILT_IN_WORLDS},
                "input": {"type": "string", "description": "Path to a local reference image."},
                "output": {"type": "string", "description": "Output PNG path."},
                "style": {"type": "string", "enum": BUILT_IN_STYLES, "default": "oil-watercolor"},
                "pass_plan": {"type": "string", "description": "Optional custom pass-plan JSON path."},
                "width": {"type": "integer", "default": 0},
                "height": {"type": "integer", "default": 0},
                "multilayer": {"type": "boolean", "default": False},
                "pixel_colors": {"type": "integer", "default": 16},
                "seed": {"type": "integer", "default": 42},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "paint_world",
        "description": "Paint a zero-reference pure-math 3D world live inside Windows 11 Microsoft Paint (hold Esc to abort).",
        "inputSchema": {
            "type": "object",
            "required": ["world", "output"],
            "properties": {
                "world": {"type": "string", "enum": BUILT_IN_WORLDS},
                "output": {"type": "string", "description": "Output PNG path."},
                "style": {"type": "string", "enum": BUILT_IN_STYLES, "default": "oil-watercolor"},
                "pass_plan": {"type": "string", "description": "Optional custom pass-plan JSON path."},
                "width": {"type": "integer", "default": 0},
                "height": {"type": "integer", "default": 0},
                "multilayer": {"type": "boolean", "default": False},
                "supersample": {"type": "boolean", "default": False},
                "bicubic_base": {"type": "boolean", "default": False},
                "pen_taper": {"type": "boolean", "default": True},
                "native_capture": {"type": "boolean", "default": True},
                "fast_palette": {"type": "boolean", "default": True},
                "save_project": {"type": "string", "description": "Optional .paint multi-layer output path."},
                "overwrite_project": {"type": "boolean", "default": False},
                "record": {"type": "string", "description": "Optional live MP4 recording path."},
                "record_fps": {"type": "integer", "default": 30},
                "timelapse": {"type": "string", "description": "Optional 60fps timelapse MP4 output path."},
                "speed": {"type": "number", "default": 8.0},
                "auto_calibrate": {"type": "boolean", "default": True},
                "force_close": {"type": "boolean", "default": False},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "paint_image",
        "description": "Paint a local reference image live inside Windows 11 Microsoft Paint (hold Esc to abort).",
        "inputSchema": {
            "type": "object",
            "required": ["input", "output"],
            "properties": {
                "input": {"type": "string", "description": "Path to a local reference image."},
                "output": {"type": "string", "description": "Output PNG path."},
                "style": {"type": "string", "enum": BUILT_IN_STYLES, "default": "portrait"},
                "pass_plan": {"type": "string", "description": "Optional custom pass-plan JSON path."},
                "width": {"type": "integer", "default": 0},
                "height": {"type": "integer", "default": 0},
                "pixel_colors": {"type": "integer", "default": 16},
                "pen_taper": {"type": "boolean", "default": False},
                "native_capture": {"type": "boolean", "default": True},
                "fast_palette": {"type": "boolean", "default": True},
                "save_project": {"type": "string", "description": "Optional .paint multi-layer output path."},
                "overwrite_project": {"type": "boolean", "default": False},
                "record": {"type": "string", "description": "Optional live MP4 recording path."},
                "record_fps": {"type": "integer", "default": 30},
                "timelapse": {"type": "string", "description": "Optional 60fps timelapse MP4 output path."},
                "speed": {"type": "number", "default": 8.0},
                "auto_calibrate": {"type": "boolean", "default": True},
                "force_close": {"type": "boolean", "default": False},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "paint_procedural",
        "description": "Run a direct multi-layer procedural MS Paint studio demo (aurora-pagoda or transparent RGBA v3-emblem).",
        "inputSchema": {
            "type": "object",
            "required": ["output"],
            "properties": {
                "demo": {"type": "string", "enum": ["aurora-pagoda", "v3-emblem"], "default": "aurora-pagoda"},
                "output": {"type": "string", "description": "Output PNG path."},
                "width": {"type": "integer", "default": 960},
                "height": {"type": "integer", "default": 540},
                "record": {"type": "string"},
                "timelapse": {"type": "string"},
                "auto_calibrate": {"type": "boolean", "default": True},
                "force_close": {"type": "boolean", "default": False},
            },
            "additionalProperties": False,
        },
    },
]


def _run_script(cmd: list) -> dict:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    return {
        "returncode": proc.returncode,
        "stdout": proc.stdout[-4000:],
        "stderr": proc.stderr[-2000:],
    }


def _build_paint_cmd(args: dict, live: bool) -> list:
    cmd = [sys.executable, "-B", str(SCRIPTS_DIR / "paint_artwork.py"), "--output", str(args["output"])]
    if args.get("world"):
        cmd += ["--world", str(args["world"])]
    if args.get("input"):
        cmd += ["--input", str(args["input"])]
    if args.get("style"):
        cmd += ["--style", str(args["style"])]
    if args.get("pass_plan"):
        cmd += ["--pass-plan", str(args["pass_plan"])]
    if args.get("width"):
        cmd += ["--width", str(int(args["width"]))]
    if args.get("height"):
        cmd += ["--height", str(int(args["height"]))]
    if args.get("pixel_colors"):
        cmd += ["--pixel-colors", str(int(args["pixel_colors"]))]
    if args.get("seed") is not None:
        cmd += ["--seed", str(int(args["seed"]))]
    if args.get("multilayer"):
        cmd.append("--multilayer")

    if live:
        cmd.append("--live")
        if args.get("supersample"):
            cmd.append("--supersample")
        if args.get("bicubic_base"):
            cmd.append("--bicubic-base")
        if args.get("pen_taper"):
            cmd.append("--pen-taper")
        if args.get("native_capture", True):
            cmd.append("--native-capture")
        if args.get("fast_palette", True):
            cmd.append("--fast-palette")
        if args.get("save_project"):
            cmd += ["--save-project", str(args["save_project"])]
        if args.get("overwrite_project"):
            cmd.append("--overwrite-project")
        if args.get("record"):
            cmd += ["--record", str(args["record"]), "--record-fps", str(int(args.get("record_fps", 30)))]
        if args.get("timelapse"):
            cmd += ["--timelapse", str(args["timelapse"]), "--speed", str(float(args.get("speed", 8.0)))]
        if args.get("auto_calibrate", True):
            cmd.append("--auto-calibrate")
        if args.get("force_close"):
            cmd.append("--force-close")
    else:
        cmd.append("--simulate")
    return cmd


def call_tool(name: str, arguments: dict) -> dict:
    args = arguments or {}
    if name == "list_capabilities":
        examples_dir = REPO_DIR / "examples"
        pass_plans = sorted(p.relative_to(REPO_DIR).as_posix() for p in examples_dir.glob("*.json")) if examples_dir.exists() else []
        payload = {
            "platform": sys.platform,
            "live_painting_supported": sys.platform == "win32",
            "worlds": BUILT_IN_WORLDS,
            "styles": BUILT_IN_STYLES,
            "example_pass_plans": pass_plans,
            "metamorphic_showcase": "examples/metamorphic_5stage/paint_metamorphic.py",
        }
        return {"content": [{"type": "text", "text": json.dumps(payload, indent=2)}], "isError": False}

    if name == "calibrate":
        if sys.platform != "win32":
            return {"content": [{"type": "text", "text": "Calibration requires Windows 11 with Microsoft Paint."}], "isError": True}
        cmd = [sys.executable, "-B", str(SCRIPTS_DIR / "calibrate_mspaint.py")]
        if args.get("out"):
            cmd += ["--out", str(args["out"])]
        if args.get("force_close"):
            cmd.append("--force-close")
        res = _run_script(cmd)
        return {"content": [{"type": "text", "text": json.dumps(res, indent=2)}], "isError": res["returncode"] != 0}

    if name in ("simulate", "paint_world", "paint_image"):
        live = name != "simulate"
        if live and sys.platform != "win32":
            return {"content": [{"type": "text", "text": "Live MS Paint control requires Windows 11."}], "isError": True}
        if not args.get("world") and not args.get("input"):
            return {"content": [{"type": "text", "text": "Provide either 'world' or 'input'."}], "isError": True}
        res = _run_script(_build_paint_cmd(args, live=live))
        out_p = Path(args["output"])
        stats_p = out_p.with_name(out_p.stem + ".stats.json")
        if stats_p.exists():
            try:
                res["stats"] = json.loads(stats_p.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {"content": [{"type": "text", "text": json.dumps(res, indent=2)}], "isError": res["returncode"] != 0}

    if name == "paint_procedural":
        if sys.platform != "win32":
            return {"content": [{"type": "text", "text": "Live MS Paint control requires Windows 11."}], "isError": True}
        cmd = [
            sys.executable, "-B", str(SCRIPTS_DIR / "procedural_studio.py"),
            "--demo", str(args.get("demo", "aurora-pagoda")),
            "--output", str(args["output"]),
            "--width", str(int(args.get("width", 960))),
            "--height", str(int(args.get("height", 540))),
        ]
        if args.get("record"):
            cmd += ["--record", str(args["record"])]
        if args.get("timelapse"):
            cmd += ["--timelapse", str(args["timelapse"])]
        if args.get("auto_calibrate", True):
            cmd.append("--auto-calibrate")
        if args.get("force_close"):
            cmd.append("--force-close")
        res = _run_script(cmd)
        return {"content": [{"type": "text", "text": json.dumps(res, indent=2)}], "isError": res["returncode"] != 0}

    return {"content": [{"type": "text", "text": f"Unknown tool: {name}"}], "isError": True}


def handle_request(msg: dict):
    method = msg.get("method")
    req_id = msg.get("id")
    params = msg.get("params") or {}

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        }
    if method == "notifications/initialized":
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        res = call_tool(params.get("name", ""), params.get("arguments") or {})
        return {"jsonrpc": "2.0", "id": req_id, "result": res}
    if req_id is None:
        return None
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def main():
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}}
        else:
            resp = handle_request(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
