"""Workflow 6: Blender 4.2.3 LTS headless Cycles PBR + OpenImageDenoise (no OptiX) + turntable ($0)."""

import argparse
import json
import os
import subprocess
import tarfile
import urllib.request
from pathlib import Path
from typing import Any

BLENDER_423_URL = "https://download.blender.org/release/Blender4.2/blender-4.2.3-linux-x64.tar.xz"
BLENDER_DEFAULT_ROOT = Path("/tmp/blender-4.2.3")


def build_base_parser(description: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--input", action="append", default=[], help="Input file path(s)")
    parser.add_argument("--output-dir", default="./out", help="Output directory")
    parser.add_argument("--params-json", default="{}", help="JSON-encoded workflow parameters")
    return parser


def emit_result(payload: dict[str, Any]) -> None:
    print(f"COLE_RESULT_JSON:{json.dumps(payload)}", flush=True)


def ensure_out_dir(path_str: str) -> Path:
    out = Path(path_str)
    out.mkdir(parents=True, exist_ok=True)
    return out


def ensure_blender_423(install_root: Path = BLENDER_DEFAULT_ROOT) -> Path:
    """Ensure Blender 4.2.3 LTS is installed on the Colab VM and return its binary path."""
    direct_bin = install_root / "blender"
    if direct_bin.is_file() and os.access(direct_bin, os.X_OK):
        return direct_bin

    install_root.mkdir(parents=True, exist_ok=True)
    archive_path = install_root.parent / "blender-4.2.3-linux-x64.tar.xz"
    if not archive_path.is_file():
        urllib.request.urlretrieve(BLENDER_423_URL, archive_path)

    with tarfile.open(archive_path, "r:xz") as tf:
        tf.extractall(install_root)

    if direct_bin.is_file():
        return direct_bin
    for candidate in install_root.rglob("blender"):
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return candidate
    raise FileNotFoundError(f"Blender 4.2.3 executable not found under {install_root}")


def build_blender_render_script(config: dict[str, Any]) -> str:
    """Build the headless Blender 4.2.3 LTS Python script (Cycles + OpenImageDenoise, AgX)."""
    cfg_json = json.dumps(config)
    return f'''import json
import math
import subprocess
from pathlib import Path
import bpy
from mathutils import Vector

CFG = json.loads({cfg_json!r})
OUT_DIR = Path(CFG["output_dir"])
INPUTS = [Path(p) for p in CFG.get("inputs", [])]

def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)

def import_inputs(paths):
    blend_files = [p for p in paths if p.suffix.lower() == ".blend"]
    if blend_files:
        bpy.ops.wm.open_mainfile(filepath=str(blend_files[0]))
        return
    reset_scene()
    for p in paths:
        ext = p.suffix.lower()
        if ext in (".glb", ".gltf"):
            bpy.ops.import_scene.gltf(filepath=str(p))
        elif ext == ".obj":
            bpy.ops.wm.obj_import(filepath=str(p))
        elif ext == ".fbx":
            bpy.ops.import_scene.fbx(filepath=str(p))
        elif ext == ".stl":
            bpy.ops.wm.stl_import(filepath=str(p))
    if not [o for o in bpy.context.scene.objects if o.type == "MESH"]:
        bpy.ops.mesh.primitive_monkey_add(size=2.0, location=(0, 0, 1.0))

def setup_studio_lighting():
    scene = bpy.context.scene
    if not any(o.type == "LIGHT" for o in scene.objects):
        for name, loc, energy, size in [
            ("KeyLight", (4.0, -4.0, 5.0), 400.0, 3.0),
            ("FillLight", (-4.5, -2.5, 3.0), 180.0, 4.0),
            ("RimLight", (0.0, 5.0, 4.0), 250.0, 2.5),
        ]:
            bpy.ops.object.light_add(type="AREA", location=loc)
            light = bpy.context.active_object
            light.name = name
            light.data.energy = energy
            light.data.size = size
            direction = Vector((0.0, 0.0, 0.5)) - light.location
            light.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()

def configure_cycles_oidn(samples, width, height):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = int(samples)
    # T4 safety: strictly use OpenImageDenoise, never OptiX.
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.view_settings.view_transform = "AgX"
    scene.render.resolution_x = int(width)
    scene.render.resolution_y = int(height)
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"

    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "CUDA"
    prefs.get_devices()
    has_cuda = any(d.type == "CUDA" for d in prefs.devices)
    for d in prefs.devices:
        d.use = d.type == "CUDA"
    scene.cycles.device = "GPU" if has_cuda else "CPU"

def compute_bounds():
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if not meshes:
        return Vector((0.0, 0.0, 0.0)), 3.0
    coords = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
    min_v = Vector((min(v.x for v in coords), min(v.y for v in coords), min(v.z for v in coords)))
    max_v = Vector((max(v.x for v in coords), max(v.y for v in coords), max(v.z for v in coords)))
    center = (min_v + max_v) * 0.5
    radius = max((max_v - min_v).length * 1.4, 2.5)
    return center, radius

def ensure_camera():
    cam = bpy.context.scene.camera
    if cam is None:
        bpy.ops.object.camera_add()
        cam = bpy.context.active_object
        bpy.context.scene.camera = cam
    return cam

def point_camera(cam, target, azimuth_deg, elevation_deg, radius):
    az = math.radians(azimuth_deg)
    el = math.radians(elevation_deg)
    x = target.x + radius * math.cos(el) * math.cos(az)
    y = target.y + radius * math.cos(el) * math.sin(az)
    z = target.z + radius * math.sin(el)
    cam.location = (x, y, z)
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()

import_inputs(INPUTS)
setup_studio_lighting()
center, radius = compute_bounds()
cam = ensure_camera()

configure_cycles_oidn(CFG["plate_samples"], CFG["plate_width"], CFG["plate_height"])
plates = []
for idx, (az, el) in enumerate([(35, 20), (125, 20), (215, 20), (305, 20), (0, 65), (45, 5)], start=1):
    point_camera(cam, center, az, el, radius)
    out_file = OUT_DIR / f"plate_{{idx:02d}}.png"
    bpy.context.scene.render.filepath = str(out_file)
    bpy.ops.render.render(write_still=True)
    plates.append(str(out_file))

if CFG.get("turntable", True):
    frames_dir = OUT_DIR / "_turntable_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    configure_cycles_oidn(CFG["turntable_samples"], CFG["turntable_width"], CFG["turntable_height"])
    total_frames = int(CFG["turntable_frames"])
    for f_idx in range(total_frames):
        point_camera(cam, center, (360.0 * f_idx) / total_frames, 18.0, radius)
        bpy.context.scene.render.filepath = str(frames_dir / f"frame_{{f_idx:04d}}.png")
        bpy.ops.render.render(write_still=True)
    mp4_path = OUT_DIR / "walkthrough_4k60.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-framerate", str(int(CFG["turntable_fps"])),
            "-i", str(frames_dir / "frame_%04d.png"),
            "-c:v", "libx264", "-pix_fmt", "yuv420p",
            str(mp4_path),
        ],
        check=True,
    )
'''


def main() -> int:
    parser = build_base_parser("Blender 4.2.3 LTS headless Cycles + OpenImageDenoise 6-plate & turntable")
    args = parser.parse_args()
    out_dir = ensure_out_dir(args.output_dir)
    params = json.loads(args.params_json)

    turntable = bool(params.get("turntable", True))
    config = {
        "output_dir": str(out_dir),
        "inputs": args.input,
        "plate_width": int(params.get("plate_width", 1920)),
        "plate_height": int(params.get("plate_height", 1080)),
        "plate_samples": int(params.get("plate_samples", 64)),
        "turntable": turntable,
        "turntable_width": int(params.get("turntable_width", 1280)),
        "turntable_height": int(params.get("turntable_height", 720)),
        "turntable_fps": int(params.get("turntable_fps", 24)),
        "turntable_frames": int(params.get("turntable_frames", 72)),
        "turntable_samples": int(params.get("turntable_samples", 32)),
    }

    blender_bin = ensure_blender_423()
    script_path = out_dir / "_render_job.py"
    script_path.write_text(build_blender_render_script(config), encoding="utf-8")
    subprocess.run(
        [str(blender_bin), "--background", "--python", str(script_path)],
        check=True,
    )

    outputs = [str(out_dir / f"plate_{i:02d}.png") for i in range(1, 7)]
    if turntable:
        outputs.append(str(out_dir / "walkthrough_4k60.mp4"))

    denoiser = "OPENIMAGEDENOISE"
    manifest = {
        "blender_version": "4.2.3-LTS",
        "render_engine": "CYCLES",
        "denoiser": denoiser,
        "optix_disabled": True,
        "color_management": "AgX",
        "inputs": args.input,
        "turntable": turntable,
        "outputs": outputs,
        "estimated_cost_usd": 0.0,
    }
    manifest_path = out_dir / "blender_render_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    outputs.append(str(manifest_path))
    emit_result({"ok": True, "outputs": outputs, "denoiser": denoiser, "estimated_cost_usd": 0.0})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
