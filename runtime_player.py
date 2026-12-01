import json
import sys
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog, QVBoxLayout, QLabel, QPushButton, QMessageBox

def resource_path(name):
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
    return base / name

class Game(QDialog):
    def __init__(self, story):
        super().__init__()
        self.story = story
        self.current = story.get("start", next(iter(story["scenes"])))
        self.setWindowTitle(story.get("title", "Story"))
        self.resize(800, 520)
        self.setStyleSheet("QDialog{background:#11131c;color:#f3f3f8} QLabel{color:#f3f3f8} QPushButton{background:#555bd6;color:white;border:0;border-radius:6px;padding:13px;text-align:left} QPushButton:hover{background:#7379ef}")
        self.layout = QVBoxLayout(self)
        self.heading = QLabel()
        self.heading.setStyleSheet("font-size:25px;font-weight:bold")
        self.speaker = QLabel()
        self.speaker.setStyleSheet("font-size:15px;color:#aab0ff;font-weight:bold")
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.text.setStyleSheet("font-size:20px;")
        self.layout.addWidget(self.heading)
        self.layout.addWidget(self.speaker)
        self.layout.addWidget(self.text, 1)
        self.buttons = QVBoxLayout()
        self.layout.addLayout(self.buttons)
        self.show_scene()

    def show_scene(self):
        while self.buttons.count():
            item = self.buttons.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        scene = self.story["scenes"].get(self.current)
        if not scene:
            self.heading.setText("The End")
            self.speaker.setText("")
            self.text.setText("Thanks for playing.")
            return
        self.heading.setText(scene.get("title", ""))
        self.speaker.setText(scene.get("speaker", ""))
        self.text.setText(scene.get("text", ""))
        choices = [c for c in scene.get("choices", []) if c.get("text", "").strip()]
        if not choices:
            end = QPushButton("Finish")
            end.clicked.connect(self.close)
            self.buttons.addWidget(end)
        for choice in choices:
            button = QPushButton(choice["text"])
            target = choice.get("target", "")
            button.clicked.connect(lambda checked=False, t=target: self.go(t))
            self.buttons.addWidget(button)

    def go(self, target):
        if target not in self.story["scenes"]:
            QMessageBox.information(self, "End of story", "This branch has no next scene.")
            return
        self.current = target
        self.show_scene()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    try:
        story = json.loads(resource_path("story.json").read_text(encoding="utf-8"))
        if not story.get("scenes"):
            raise ValueError("This game contains no scenes.")
        game = Game(story)
        game.show()
        sys.exit(app.exec())
    except Exception as exc:
        QMessageBox.critical(None, "Game could not start", str(exc))
        sys.exit(1)
