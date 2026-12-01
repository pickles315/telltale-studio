# Telltale Studio

A desktop story-authoring tool for branching narrative games, with an early 3D scene and cinematic timeline workflow.

## Story editor

- Create and manage scenes.
- Write dialogue and branching choices.
- Preview the story interactively.
- Save projects as portable JSON folders.
- Export a playable Windows story-player `.exe`.

## 3D stage and Blender import

Open **Open 3D Stage** and choose **Import Blender .blend**. Blender must be installed on the computer running Telltale Studio. The importer runs Blender in background mode and converts the scene to a glTF Binary (`.glb`) asset inside the project.

The import carries across supported mesh geometry, materials, cameras, camera animation, lights and object animation. Camera motion is sampled into camera timeline data as well as kept in the exported GLB. Blender Video Sequence Editor sound strips are copied into the project as audio clips. Imported meshes can be selected and transformed in the 3D Stage viewport.

If Blender is installed in a non-standard location, set the `BLENDER_EXECUTABLE` environment variable to the full path of `blender.exe`.

## Clip editor

Use **Open Clip Editor** from the main window or the 3D Stage. It displays imported camera, animation, lighting and audio tracks on a timeline. Clip start times and durations can be edited in the table, and imported audio can be previewed. You can also import additional audio files directly.

## Current 3D/runtime scope

The standalone story-player now has a real-time 3D cinematic window. It loads imported GLB meshes, follows sampled Blender camera movement, plays sampled mesh transform animation, applies imported lights, and starts copied audio clips at their timeline positions. In the story game, use **Play Cinematic** to open and play the imported sequence. This is an early renderer: advanced Blender materials, shader nodes, constraints, physics, particles, and every glTF animation feature are not yet reproduced exactly.

## Run from source

1. Install Python 3.11 or newer.
2. Run `python -m pip install -r requirements.txt`.
3. Run `python app.py`.

## Project format

A project is a folder containing `story.json` and an `assets/` folder for imported media and Blender scene exports. Use **File → Save Project** to save it.

## Exporting a game

Open a project and choose **Build → Export Windows Game (.exe)**. The editor uses PyInstaller to package the story player and project assets into a standalone executable. A Windows machine is required to produce a Windows executable.

## Automatic releases

Pushing to `main` runs the Windows build. Successful builds publish a versioned GitHub Release with a portable editor executable and a Windows Setup installer. The version is calculated from the latest release tag.
