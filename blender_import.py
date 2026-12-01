import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


BLENDER_SCRIPT = r"""
import bpy
import json
import math
import os
import sys

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
def arg(name, default=""):
    try:
        return args[args.index(name) + 1]
    except (ValueError, IndexError):
        return default

out_glb = arg("--out")
out_manifest = arg("--manifest")
scene = bpy.context.scene
fps = float(scene.render.fps) / max(0.0001, float(scene.render.fps_base))
frame_start = int(scene.frame_start)
frame_end = int(scene.frame_end)
frame_count = max(1, frame_end - frame_start + 1)
sample_step = max(1, int(math.ceil(frame_count / 1800.0)))
original_frame = scene.frame_current

def vec(values):
    return [float(x) for x in values]

def camera_samples(obj):
    samples = []
    frames = list(range(frame_start, frame_end + 1, sample_step))
    if frames[-1] != frame_end:
        frames.append(frame_end)
    for frame in frames:
        scene.frame_set(frame)
        matrix = obj.matrix_world
        location = matrix.to_translation()
        rotation = matrix.to_quaternion().to_euler("XYZ")
        samples.append({
            "frame": frame,
            "time": (frame - frame_start) / fps,
            "position": vec(location),
            "rotation": [math.degrees(v) for v in rotation],
            "lens": float(obj.data.lens)
        })
    return samples

cameras = []
lights = []
animations = []
objects = []
for obj in scene.objects:
    if obj.type not in {"EMPTY", "CAMERA", "LIGHT"}:
        objects.append({"name": obj.name, "type": obj.type})
    if obj.type == "CAMERA":
        cameras.append({
            "name": obj.name,
            "lens": float(obj.data.lens),
            "clip_start": float(obj.data.clip_start),
            "clip_end": float(obj.data.clip_end),
            "samples": camera_samples(obj)
        })
    elif obj.type == "LIGHT":
        lights.append({
            "name": obj.name,
            "light_type": obj.data.type,
            "color": vec(obj.data.color),
            "energy": float(obj.data.energy),
            "position": vec(obj.matrix_world.to_translation())
        })
    animation_data = getattr(obj, "animation_data", None)
    if animation_data:
        action = getattr(animation_data, "action", None)
        if action:
            try:
                start, end = action.frame_range
            except Exception:
                start, end = frame_start, frame_end
            animations.append({
                "name": action.name,
                "object": obj.name,
                "start_frame": float(start),
                "end_frame": float(end),
                "start": max(0.0, (float(start) - frame_start) / fps),
                "duration": max(0.0, (float(end) - float(start)) / fps)
            })
        for track in getattr(animation_data, "nla_tracks", []):
            for strip in track.strips:
                animations.append({
                    "name": strip.name,
                    "object": obj.name,
                    "start_frame": float(strip.frame_start),
                    "end_frame": float(strip.frame_end),
                    "start": max(0.0, (float(strip.frame_start) - frame_start) / fps),
                    "duration": max(0.0, (float(strip.frame_end) - float(strip.frame_start)) / fps)
                })

audio = []
editor = getattr(scene, "sequence_editor", None)
if editor:
    strips = getattr(editor, "strips_all", None)
    if strips is None:
        strips = getattr(editor, "sequences_all", [])
    for strip in strips:
        if getattr(strip, "type", "") != "SOUND":
            continue
        sound = getattr(strip, "sound", None)
        if not sound:
            continue
        source = bpy.path.abspath(sound.filepath)
        start_frame = float(getattr(strip, "frame_final_start", strip.frame_start))
        end_frame = float(getattr(strip, "frame_final_end", start_frame))
        audio.append({
            "name": strip.name,
            "source": source,
            "start": max(0.0, (start_frame - frame_start) / fps),
            "duration": max(0.0, (end_frame - start_frame) / fps),
            "volume": float(getattr(strip, "volume", 1.0)),
            "muted": bool(getattr(strip, "mute", False))
        })

# Sample evaluated world transforms for animated meshes so the lightweight runtime can play them.
object_tracks = []
animated_scene = any(getattr(obj, "animation_data", None) for obj in scene.objects)
if animated_scene:
    frames = list(range(frame_start, frame_end + 1, sample_step))
    if frames[-1] != frame_end:
        frames.append(frame_end)
    mesh_objects = [obj for obj in scene.objects if obj.type == "MESH"]
    for obj in mesh_objects:
        samples = []
        for frame in frames:
            scene.frame_set(frame)
            matrix = obj.matrix_world
            samples.append({
                "frame": frame,
                "time": (frame - frame_start) / fps,
                "matrix": [[float(matrix[row][col]) for col in range(4)] for row in range(4)]
            })
        object_tracks.append({"object": obj.name, "samples": samples})

camera_names = [cam.name for cam in scene.objects if cam.type == "CAMERA"]
manifest = {
    "source_blend": bpy.data.filepath,
    "scene": scene.name,
    "fps": fps,
    "frame_start": frame_start,
    "frame_end": frame_end,
    "duration": frame_count / fps,
    "active_camera": scene.camera.name if scene.camera else (camera_names[0] if camera_names else ""),
    "cameras": cameras,
    "lights": lights,
    "animations": animations,
    "audio": audio,
    "objects": objects,
    "geometry_nodes": [],
    "object_tracks": object_tracks
}
# Export geometry node names so the editor can create one selectable entry per mesh instance.
try:
    import bpy_extras
    bpy.ops.export_scene.gltf(
        filepath=out_glb,
        export_format="GLB",
        export_animations=True,
        export_cameras=True,
        export_lights=True,
        export_skins=True,
        export_morph=True,
        export_apply=True,
        export_nla_strips=True,
        export_force_sampling=True,
        export_frame_range=True
    )
except Exception as exc:
    raise RuntimeError("Blender could not export this file as glTF 2.0: " + str(exc))

scene.frame_set(original_frame)
# Read the exported GLB with Blender's own data only for names; the editor resolves geometry using trimesh.
for obj in scene.objects:
    if obj.type == "MESH":
        manifest["geometry_nodes"].append({"node": obj.name, "geometry": obj.data.name})
with open(out_manifest, "w", encoding="utf-8") as handle:
    json.dump(manifest, handle, ensure_ascii=False, indent=2)
"""


def find_blender():
    configured = os.environ.get("BLENDER_EXECUTABLE")
    if configured:
        explicit = Path(configured).expanduser()
        if explicit.is_file():
            return explicit
    candidates = []
    found = shutil.which("blender")
    if found:
        candidates.append(Path(found))
    roots = [
        os.environ.get("ProgramFiles", r"C:\Program Files"),
        os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
        os.environ.get("LOCALAPPDATA", "")
    ]
    for root in roots:
        if root:
            candidates.extend(Path(root).glob("Blender Foundation/Blender*/blender.exe"))
            candidates.extend(Path(root).glob("Programs/Blender Foundation/Blender*/blender.exe"))
    for candidate in sorted(candidates, key=lambda p: str(p), reverse=True):
        if candidate.is_file():
            return candidate
    return None


def import_blend_file(blend_path, project_dir):
    blend_path = Path(blend_path).expanduser().resolve()
    project_dir = Path(project_dir).expanduser().resolve()
    if not blend_path.is_file() or blend_path.suffix.lower() != ".blend":
        raise ValueError("Choose a valid Blender .blend file.")
    blender = find_blender()
    if not blender:
        raise FileNotFoundError(
            "Blender was not found. Install Blender, or set BLENDER_EXECUTABLE to the full path of blender.exe."
        )

    safe_name = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in blend_path.stem).strip("_") or "BlenderScene"
    target = project_dir / "assets" / "blender" / safe_name
    suffix = 2
    while target.exists():
        target = project_dir / "assets" / "blender" / f"{safe_name}_{suffix}"
        suffix += 1
    target.mkdir(parents=True, exist_ok=True)
    glb_path = target / "scene.glb"
    manifest_path = target / "scene_manifest.json"

    with tempfile.TemporaryDirectory(prefix="telltale_blender_") as temp:
        script_path = Path(temp) / "export_blend.py"
        script_path.write_text(BLENDER_SCRIPT, encoding="utf-8")
        command = [
            str(blender), "--background", str(blend_path),
            "--python", str(script_path), "--",
            "--out", str(glb_path), "--manifest", str(manifest_path)
        ]
        try:
            result = subprocess.run(
                command, capture_output=True, text=True, timeout=600,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("Blender import timed out after 10 minutes.") from exc
        if result.returncode != 0 or not glb_path.is_file() or not manifest_path.is_file():
            details = (result.stderr or "") + "\n" + (result.stdout or "")
            raise RuntimeError("Blender import failed.\n" + details[-7000:])

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    relative_glb = glb_path.relative_to(project_dir).as_posix()
    relative_manifest = manifest_path.relative_to(project_dir).as_posix()
    manifest["glb"] = relative_glb
    manifest["manifest"] = relative_manifest

    copied_audio = []
    audio_dir = target / "Audio"
    for index, clip in enumerate(manifest.get("audio", []), start=1):
        source = Path(clip.get("source", ""))
        if not source.is_file():
            clip["asset"] = ""
            clip["missing_source"] = True
            continue
        audio_dir.mkdir(parents=True, exist_ok=True)
        audio_name = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in source.name)
        destination = audio_dir / f"{index:03d}_{audio_name}"
        shutil.copy2(source, destination)
        clip["asset"] = destination.relative_to(project_dir).as_posix()
        clip["missing_source"] = False
        copied_audio.append(clip["asset"])

    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    objects = []
    for item in manifest.get("geometry_nodes", []):
        objects.append({
            "name": item.get("node") or "Blender Mesh",
            "asset": relative_glb,
            "node": item.get("node", ""),
            "geometry": item.get("geometry", ""),
            "position": [0.0, 0.0, 0.0],
            "rotation": [0.0, 0.0, 0.0],
            "scale": [1.0, 1.0, 1.0]
        })

    timeline = []
    duration = float(manifest.get("duration", 0.0))
    for camera in manifest.get("cameras", []):
        timeline.append({
            "type": "Camera",
            "name": camera.get("name", "Camera"),
            "start": 0.0,
            "duration": duration,
            "source": relative_glb,
            "keyframes": camera.get("samples", [])
        })
    for track in manifest.get("object_tracks", []):
        timeline.append({
            "type": "Animation",
            "name": track.get("object", "Object") + " Motion",
            "object": track.get("object", ""),
            "start": 0.0,
            "duration": duration,
            "source": relative_glb,
            "keyframes": track.get("samples", [])
        })
    for animation in manifest.get("animations", []):
        timeline.append({
            "type": "Animation",
            "name": animation.get("name", "Animation"),
            "object": animation.get("object", ""),
            "start": float(animation.get("start", 0.0)),
            "duration": float(animation.get("duration", 0.0)),
            "source": relative_glb
        })
    for light in manifest.get("lights", []):
        timeline.append({
            "type": "Lighting",
            "name": light.get("name", "Light"),
            "start": 0.0,
            "duration": duration,
            "source": relative_glb
        })
    for clip in manifest.get("audio", []):
        if clip.get("asset"):
            timeline.append({
                "type": "Audio",
                "name": clip.get("name", "Audio"),
                "start": float(clip.get("start", 0.0)),
                "duration": float(clip.get("duration", 0.0)),
                "asset": clip["asset"],
                "volume": float(clip.get("volume", 1.0)),
                "muted": bool(clip.get("muted", False))
            })

    return {
        "name": blend_path.stem,
        "source": str(blend_path),
        "glb": relative_glb,
        "manifest": relative_manifest,
        "duration": duration,
        "fps": float(manifest.get("fps", 24.0)),
        "cameras": manifest.get("cameras", []),
        "lights": manifest.get("lights", []),
        "animations": manifest.get("animations", []),
        "object_tracks": manifest.get("object_tracks", []),
        "audio": manifest.get("audio", []),
        "objects": objects,
        "timeline": timeline
    }
