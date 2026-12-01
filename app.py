import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from stage_3d import Stage3DEditor
from clip_editor import ClipEditor
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QListWidget,
    QListWidgetItem, QLabel, QLineEdit, QTextEdit, QPushButton, QMessageBox,
    QFileDialog, QFormLayout, QDialog, QComboBox, QSplitter, QGroupBox
)

APP_NAME = "Telltale Studio"
VERSION = "0.1.0"


def fresh_scene(number=1):
    return {"title": f"Scene {number}", "speaker": "Narrator", "text": "Write your story here...",
            "choices": [{"text": "Continue", "target": ""}]}


class StoryPreview(QDialog):
    def __init__(self, story, start_id, parent=None):
        super().__init__(parent)
        self.story = story
        self.current_id = start_id
        self.setWindowTitle("Story Preview")
        self.resize(650, 420)
        layout = QVBoxLayout(self)
        self.scene_title = QLabel()
        self.scene_title.setStyleSheet("font-size: 22px; font-weight: bold;")
        self.speaker = QLabel()
        self.speaker.setStyleSheet("font-weight: bold; color: #9da9ff;")
        self.body = QLabel()
        self.body.setWordWrap(True)
        self.body.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.body.setStyleSheet("font-size: 17px;")
        layout.addWidget(self.scene_title)
        layout.addWidget(self.speaker)
        layout.addWidget(self.body, 1)
        self.choices = QVBoxLayout()
        layout.addLayout(self.choices)
        self.render()

    def render(self):
        while self.choices.count():
            item = self.choices.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        scene = self.story.get("scenes", {}).get(self.current_id)
        if not scene:
            self.scene_title.setText("The End")
            self.speaker.setText("")
            self.body.setText("This branch has reached an ending.")
            return
        self.scene_title.setText(scene.get("title", "Untitled Scene"))
        self.speaker.setText(scene.get("speaker", ""))
        self.body.setText(scene.get("text", ""))
        choices = scene.get("choices", [])
        valid = [c for c in choices if c.get("text", "").strip()]
        if not valid:
            button = QPushButton("Finish")
            button.clicked.connect(self.accept)
            self.choices.addWidget(button)
            return
        for choice in valid:
            button = QPushButton(choice["text"])
            button.setMinimumHeight(42)
            target = choice.get("target", "")
            button.clicked.connect(lambda checked=False, t=target: self.go(t))
            self.choices.addWidget(button)

    def go(self, target):
        if target not in self.story.get("scenes", {}):
            QMessageBox.information(self, "End of branch", "This choice has no destination yet.")
            return
        self.current_id = target
        self.render()


class Editor(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} — {VERSION}")
        self.resize(1120, 720)
        self.story = {"title": "Untitled Story", "start": "scene_1",
                      "scenes": {"scene_1": fresh_scene()}}
        self.current_id = "scene_1"
        self.project_dir = None
        self.loading = False
        self.build_ui()
        self.refresh_scene_list()
        self.load_current()

    def build_ui(self):
        file_menu = self.menuBar().addMenu("File")
        for label, slot in [("New Project", self.new_project), ("Open Project", self.open_project),
                            ("Save Project", self.save_project), ("Save Project As", self.save_as)]:
            action = QAction(label, self)
            action.triggered.connect(slot)
            file_menu.addAction(action)
        stage_action = QAction("Open 3D Stage", self)
        stage_action.triggered.connect(self.open_3d_stage)
        self.menuBar().addAction(stage_action)
        timeline_action = QAction("Open Clip Editor", self)
        timeline_action.triggered.connect(self.open_clip_editor)
        self.menuBar().addAction(timeline_action)
        build_menu = self.menuBar().addMenu("Build")
        export_action = QAction("Export Windows Game (.exe)", self)
        export_action.triggered.connect(self.export_game)
        build_menu.addAction(export_action)
        preview_action = QAction("Preview Story", self)
        preview_action.triggered.connect(self.preview)
        build_menu.addAction(preview_action)

        root = QWidget()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        header = QHBoxLayout()
        title = QLabel("TELLTALE STUDIO")
        title.setStyleSheet("font-size: 22px; font-weight: 800; letter-spacing: 3px;")
        self.project_title = QLineEdit(self.story["title"])
        self.project_title.setPlaceholderText("Story title")
        self.project_title.textChanged.connect(self.set_story_title)
        header.addWidget(title)
        header.addStretch()
        header.addWidget(QLabel("PROJECT"))
        header.addWidget(self.project_title, 1)
        outer.addLayout(header)

        split = QSplitter()
        outer.addWidget(split, 1)
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.addWidget(QLabel("STORY SCENES"))
        self.scene_list = QListWidget()
        self.scene_list.currentItemChanged.connect(self.select_scene)
        left_layout.addWidget(self.scene_list, 1)
        buttons = QHBoxLayout()
        add = QPushButton("+ Scene")
        add.clicked.connect(self.add_scene)
        remove = QPushButton("− Remove")
        remove.clicked.connect(self.remove_scene)
        buttons.addWidget(add)
        buttons.addWidget(remove)
        left_layout.addLayout(buttons)
        split.addWidget(left)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        form = QFormLayout()
        self.scene_title = QLineEdit()
        self.speaker = QLineEdit()
        self.dialogue = QTextEdit()
        self.dialogue.setPlaceholderText("Write what the player sees or hears...")
        self.dialogue.setMinimumHeight(180)
        form.addRow("Scene title", self.scene_title)
        form.addRow("Speaker / character", self.speaker)
        form.addRow("Dialogue / narration", self.dialogue)
        right_layout.addLayout(form)
        self.scene_title.textChanged.connect(self.update_scene)
        self.speaker.textChanged.connect(self.update_scene)
        self.dialogue.textChanged.connect(self.update_scene)

        group = QGroupBox("CHOICES — each choice leads to another scene")
        group_layout = QVBoxLayout(group)
        self.choice_rows = QVBoxLayout()
        group_layout.addLayout(self.choice_rows)
        add_choice = QPushButton("+ Add Choice")
        add_choice.clicked.connect(self.add_choice)
        group_layout.addWidget(add_choice)
        right_layout.addWidget(group, 1)
        split.addWidget(right)
        split.setSizes([260, 850])
        self.statusBar().showMessage("Ready — create scenes, write dialogue, and connect choices.")

        self.setStyleSheet("""
            QMainWindow, QWidget { background: #171923; color: #e8e9f2; }
            QLineEdit, QTextEdit, QListWidget, QComboBox {
                background: #222635; border: 1px solid #3b4156; border-radius: 5px;
                padding: 7px; color: #f2f3fa;
            }
            QPushButton { background: #555bd6; border: 0; border-radius: 5px; padding: 9px 13px; }
            QPushButton:hover { background: #7076ef; }
            QGroupBox { border: 1px solid #41475e; border-radius: 7px; margin-top: 10px; padding: 9px; }
            QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; }
        """)

    def open_3d_stage(self):
        Stage3DEditor(self.story, self).exec()
        self.statusBar().showMessage("3D stage updated.", 4000)

    def open_clip_editor(self):
        if not self.project_dir and not self.save_as():
            return
        ClipEditor(self.story, self.project_dir, self).exec()
        self.save_project()

    def set_story_title(self, value):
        self.story["title"] = value

    def refresh_scene_list(self):
        self.scene_list.blockSignals(True)
        self.scene_list.clear()
        for sid, scene in self.story["scenes"].items():
            item = QListWidgetItem(scene.get("title", sid))
            item.setData(Qt.ItemDataRole.UserRole, sid)
            self.scene_list.addItem(item)
            if sid == self.current_id:
                self.scene_list.setCurrentItem(item)
        self.scene_list.blockSignals(False)

    def select_scene(self, current, previous=None):
        if current:
            self.current_id = current.data(Qt.ItemDataRole.UserRole)
            self.load_current()

    def load_current(self):
        scene = self.story["scenes"].get(self.current_id)
        if not scene:
            return
        self.loading = True
        self.scene_title.setText(scene.get("title", ""))
        self.speaker.setText(scene.get("speaker", ""))
        self.dialogue.setPlainText(scene.get("text", ""))
        self.loading = False
        self.rebuild_choices()

    def update_scene(self, *args):
        if self.loading or self.current_id not in self.story["scenes"]:
            return
        scene = self.story["scenes"][self.current_id]
        scene["title"] = self.scene_title.text()
        scene["speaker"] = self.speaker.text()
        scene["text"] = self.dialogue.toPlainText()
        item = self.scene_list.currentItem()
        if item:
            item.setText(scene["title"] or "Untitled Scene")

    def rebuild_choices(self):
        while self.choice_rows.count():
            item = self.choice_rows.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        scene = self.story["scenes"][self.current_id]
        if not scene.get("choices"):
            scene["choices"] = []
        for index, choice in enumerate(scene["choices"]):
            row = QHBoxLayout()
            text_edit = QLineEdit(choice.get("text", ""))
            text_edit.setPlaceholderText("Choice text")
            target = QComboBox()
            target.addItem("— End / no destination —", "")
            for sid, data in self.story["scenes"].items():
                target.addItem(data.get("title", sid), sid)
            pos = target.findData(choice.get("target", ""))
            target.setCurrentIndex(max(0, pos))
            text_edit.textChanged.connect(lambda value, i=index: self.set_choice(i, "text", value))
            target.currentIndexChanged.connect(lambda _, box=target, i=index: self.set_choice(i, "target", box.currentData()))
            delete = QPushButton("×")
            delete.setFixedWidth(36)
            delete.clicked.connect(lambda checked=False, i=index: self.delete_choice(i))
            row.addWidget(text_edit, 2)
            row.addWidget(target, 2)
            row.addWidget(delete)
            wrapper = QWidget()
            wrapper.setLayout(row)
            self.choice_rows.addWidget(wrapper)

    def set_choice(self, index, key, value):
        choices = self.story["scenes"][self.current_id]["choices"]
        if index < len(choices):
            choices[index][key] = value

    def add_choice(self):
        self.story["scenes"][self.current_id].setdefault("choices", []).append({"text": "New choice", "target": ""})
        self.rebuild_choices()

    def delete_choice(self, index):
        choices = self.story["scenes"][self.current_id]["choices"]
        if index < len(choices):
            choices.pop(index)
        self.rebuild_choices()

    def add_scene(self):
        number = len(self.story["scenes"]) + 1
        sid = f"scene_{number}"
        while sid in self.story["scenes"]:
            number += 1
            sid = f"scene_{number}"
        self.story["scenes"][sid] = fresh_scene(number)
        self.story["scenes"][self.current_id].setdefault("choices", []).append(
            {"text": "Go to " + self.story["scenes"][sid]["title"], "target": sid})
        self.current_id = sid
        self.refresh_scene_list()
        self.load_current()

    def remove_scene(self):
        if len(self.story["scenes"]) <= 1:
            QMessageBox.warning(self, "Can't remove scene", "A story needs at least one scene.")
            return
        sid = self.current_id
        del self.story["scenes"][sid]
        for scene in self.story["scenes"].values():
            scene["choices"] = [c for c in scene.get("choices", []) if c.get("target") != sid]
        self.current_id = next(iter(self.story["scenes"]))
        if self.story.get("start") == sid:
            self.story["start"] = self.current_id
        self.refresh_scene_list()
        self.load_current()

    def new_project(self):
        self.story = {"title": "Untitled Story", "start": "scene_1", "scenes": {"scene_1": fresh_scene()}}
        self.project_dir = None
        self.current_id = "scene_1"
        self.project_title.setText(self.story["title"])
        self.refresh_scene_list()
        self.load_current()

    def save_project(self):
        if not self.project_dir:
            return self.save_as()
        path = Path(self.project_dir) / "story.json"
        path.write_text(json.dumps(self.story, indent=2, ensure_ascii=False), encoding="utf-8")
        self.statusBar().showMessage(f"Saved {path}", 5000)
        return True

    def save_as(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose project folder")
        if not folder:
            return False
        self.project_dir = folder
        self.save_project()
        return True

    def open_project(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open story project", "", "Story project (story.json);;JSON files (*.json)")
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            if not isinstance(data.get("scenes"), dict) or not data["scenes"]:
                raise ValueError("The project needs at least one scene.")
            self.story = data
            self.project_dir = str(Path(path).parent)
            self.current_id = self.story.get("start") if self.story.get("start") in data["scenes"] else next(iter(data["scenes"]))
            self.project_title.setText(self.story.get("title", "Untitled Story"))
            self.refresh_scene_list()
            self.load_current()
        except Exception as exc:
            QMessageBox.critical(self, "Could not open project", str(exc))

    def preview(self):
        self.update_scene()
        StoryPreview(self.story, self.story.get("start", self.current_id), self).exec()

    def export_game(self):
        self.update_scene()
        if not self.project_dir and not self.save_as():
            return
        self.save_project()
        suggested = re.sub(r"[^A-Za-z0-9_-]+", "_", self.story.get("title", "MyStory")).strip("_") or "MyStory"
        output, _ = QFileDialog.getSaveFileName(self, "Export playable Windows game", str(Path(self.project_dir) / (suggested + ".exe")), "Windows executable (*.exe)")
        if not output:
            return
        if not output.lower().endswith(".exe"):
            output += ".exe"
        player = Path(__file__).with_name("runtime_player.py")
        if not player.exists():
            QMessageBox.critical(self, "Export unavailable", "runtime_player.py is missing from this installation.")
            return
        self.statusBar().showMessage("Building your game EXE… this can take a few minutes.")
        QApplication.processEvents()
        try:
            with tempfile.TemporaryDirectory(prefix="telltale_export_") as temp:
                temp_path = Path(temp)
                shutil.copy2(player, temp_path / "runtime_player.py")
                shutil.copy2(Path(self.project_dir) / "story.json", temp_path / "story.json")
                name = Path(output).stem
                command = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile",
                           "--windowed", "--name", name, "--add-data",
                           f"story.json{os.pathsep}.", "runtime_player.py"]
                assets_dir = Path(self.project_dir) / "assets"
                if assets_dir.is_dir():
                    shutil.copytree(assets_dir, temp_path / "assets")
                    command.extend(["--add-data", f"assets{os.pathsep}assets"])
                result = subprocess.run(command, cwd=temp, capture_output=True, text=True)
                built = temp_path / "dist" / (name + ".exe")
                if result.returncode != 0 or not built.exists():
                    details = (result.stderr or result.stdout)[-5000:]
                    raise RuntimeError(details or "PyInstaller did not produce an executable.")
                Path(output).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(built, output)
            self.statusBar().showMessage("Game exported successfully.", 8000)
            QMessageBox.information(self, "Export complete", f"Playable game created:\n{output}")
        except Exception as exc:
            self.statusBar().showMessage("Export failed.", 8000)
            QMessageBox.critical(self, "Export failed", str(exc))


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = Editor()
    window.show()
    sys.exit(app.exec())
