# Telltale Studio

A desktop story-authoring tool for branching narrative games.

## First milestone

- Create and manage scenes.
- Write dialogue and branching choices.
- Add character names and dialogue portraits (portrait paths are stored in the project).
- Preview the story interactively.
- Save projects as portable JSON folders.
- Export a playable Windows `.exe` containing the story.

## Run from source

1. Install Python 3.11 or newer.
2. Run `python -m pip install -r requirements.txt`.
3. Run `python app.py`.

## Project format

A project is a folder containing `story.json` and any imported media. Use **File → Save Project** to save it.

## Exporting a game

Open a project and choose **Build → Export Windows Game (.exe)**. The editor uses PyInstaller to package the story player into a standalone executable. A Windows machine is required to produce a Windows executable.

## Automatic releases

Pushing to `main` runs the Windows build. Successful builds publish a versioned GitHub Release with a portable editor executable and a Windows Setup installer. The version is calculated from the latest release tag.