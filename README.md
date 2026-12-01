# Telltale Studio

Telltale Studio is a desktop tool for creating branching story games, with an early 3D stage, Blender scene import, a cinematic clip timeline, and a standalone Windows game-player export.

## Features

### Story editor

- Create and organize scenes.
- Write dialogue and assign speakers.
- Add branching choices between scenes.
- Preview the story and its branches.
- Save projects as folders containing `story.json` and an `assets/` directory.
- Export a playable Windows story-player executable.

### 3D stage

Open **Open 3D Stage** to work with a simple 3D scene.

- View and navigate the stage with orbit and zoom controls.
- Add basic cube and plane objects.
- Import OBJ models.
- Select, transform, and delete supported objects.
- Import a Blender `.blend` scene.

### Importing a Blender scene

Choose **Import Blender .blend** in the 3D Stage. Blender must be installed on the computer running Telltale Studio. The importer launches Blender in background mode, exports supported scene geometry to a GLB file, and creates a manifest containing timeline data.

The import can bring in:

- Mesh geometry and supported material data.
- Cameras and sampled camera movement.
- Light data, including light positions, colors, and energy values.
- Animated mesh-object transforms sampled over the scene timeline.
- Blender Video Sequence Editor sound strips, copied into the project as audio assets.

If Blender is installed in a non-standard location, set the `BLENDER_EXECUTABLE` environment variable to the full path of `blender.exe`.

**Important:** Blender import is not a perfect conversion of the Blender renderer. Armature/ skeletal deformation, shape keys, complex shader nodes, constraints, physics simulations, particles, and some advanced material features are not fully supported. Imported lighting and materials are approximated by the current runtime renderer.

### Clip editor

Open **Open Clip Editor** from the main window or the 3D Stage.

- Inspect imported camera and animation keyframe markers.
- View imported lighting and audio timeline information.
- Edit clip start times and durations in the timeline table.
- Preview imported audio.
- Import additional audio files.

### Cinematic playback

The exported story-player includes an early real-time 3D cinematic player.

When a project contains an imported Blender scene, use **Play Cinematic** in the game player to open the cinematic window. It can:

- Render the imported GLB meshes.
- Follow sampled Blender camera position, rotation, and lens data.
- Play sampled mesh-object transform animation.
- Apply imported lights using the runtime's approximate lighting model.
- Play copied audio clips at their timeline start times.
- Play, pause, and restart the sequence.

This is an initial cinematic runtime, not a complete Blender or Telltale rendering engine. In particular, skeletal character animation and advanced Blender effects are not yet reproduced. Camera interpolation and lighting are also simplified.

## Run from source

Requirements:

- Python 3.11 or newer.
- Blender installed if you want to import `.blend` files.
- The Python packages listed in `requirements.txt`.

Install dependencies and launch the editor:

```bash
python -m pip install -r requirements.txt
python app.py
```

## Project format

A project is a folder containing:

- `story.json` — scenes, dialogue, choices, and stage/cinematic metadata.
- `assets/` — imported models, Blender exports, and audio files.

Use **File → Save Project** to save your work. Keep the `assets/` folder with `story.json`; the project references media stored there.

## Exporting a Windows game

Open a project and choose **Build → Export Windows Game (.exe)**. Telltale Studio uses PyInstaller to package the story player and project assets into a standalone executable.

A Windows machine is required to build a Windows executable. Test the exported game on the target computer, especially when the project contains imported 3D assets or audio.

## Automatic GitHub releases

Pushing changes to `main` starts the Windows build workflow. When the workflow succeeds, it publishes a versioned GitHub Release containing the portable editor executable and Windows Setup installer. The version is calculated from the latest release tag.

A release is available only after its GitHub Actions build completes successfully.
