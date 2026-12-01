import shutil
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QPainter, QPen, QBrush, QColor
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QFileDialog,
    QMessageBox, QTableWidget, QTableWidgetItem, QHeaderView, QSplitter,
    QWidget, QScrollArea, QAbstractItemView
)

try:
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
except Exception:
    QAudioOutput = QMediaPlayer = None


class TimelineCanvas(QWidget):
    def __init__(self, clips, on_select, parent=None):
        super().__init__(parent)
        self.clips = clips
        self.on_select = on_select
        self.selected = -1
        self.scale = 90.0
        self.left = 170
        self.row_height = 42
        self.setMinimumHeight(140)
        self.setMinimumWidth(900)

    def sizeHint(self):
        end = max([float(c.get("start", 0)) + max(0.2, float(c.get("duration", 0))) for c in self.clips] or [8])
        return self.minimumSizeHint().__class__(int(self.left + max(8, end) * self.scale + 40),
                                                  max(140, 50 + len(self.clips) * self.row_height))

    def minimumSizeHint(self):
        from PySide6.QtCore import QSize
        return QSize(900, 140)

    def set_clips(self, clips):
        self.clips = clips
        width = max(900, int(self.left + max([float(c.get("start", 0)) + max(0.2, float(c.get("duration", 0))) for c in clips] or [8]) * self.scale + 40))
        self.setMinimumSize(width, max(140, 50 + len(clips) * self.row_height))
        self.resize(width, max(140, 50 + len(clips) * self.row_height))
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#151925"))
        painter.setPen(QPen(QColor("#343b50"), 1))
        painter.drawLine(self.left, 28, self.width(), 28)
        for second in range(0, int((self.width() - self.left) / self.scale) + 1):
            x = int(self.left + second * self.scale)
            painter.drawLine(x, 28, x, self.height())
            painter.setPen(QColor("#9aa3bd"))
            painter.drawText(x + 4, 19, f"{second}s")
            painter.setPen(QPen(QColor("#343b50"), 1))
        for row, clip in enumerate(self.clips):
            y = 34 + row * self.row_height
            painter.setPen(QColor("#c5cbe0"))
            label = f'{clip.get("type","Clip")}: {clip.get("name","Untitled")}'
            painter.drawText(8, y + 23, label[:25])
            painter.setPen(QPen(QColor("#30374b"), 1))
            painter.drawLine(self.left, y + self.row_height - 2, self.width(), y + self.row_height - 2)
            start = max(0.0, float(clip.get("start", 0)))
            duration = max(0.15, float(clip.get("duration", 0)))
            x = int(self.left + start * self.scale)
            w = max(10, int(duration * self.scale))
            colors = {"Audio": "#3e9f8b", "Camera": "#7776df", "Animation": "#bc8b45",
                      "Lighting": "#b66a9c", "Scene": "#578cb8"}
            color = QColor(colors.get(clip.get("type"), "#65718f"))
            if row == self.selected:
                color = color.lighter(135)
            painter.setPen(QPen(color.lighter(125), 1))
            painter.setBrush(QBrush(color))
            painter.drawRoundedRect(x, y + 5, w, 26, 5, 5)
            painter.setPen(QColor("#ffffff"))
            painter.drawText(x + 6, y + 23, (clip.get("name", "Clip") or "Clip")[:max(2, w // 8)])
            if clip.get("type") in ("Camera", "Animation"):
                painter.setPen(QPen(QColor("#ffffff"), 1))
                for keyframe in clip.get("keyframes", []):
                    key_time = float(keyframe.get("time", 0.0))
                    marker_x = int(self.left + (start + key_time) * self.scale)
                    painter.drawLine(marker_x, y + 2, marker_x, y + 34)

    def mousePressEvent(self, event):
        row = int((event.position().y() - 34) // self.row_height)
        if 0 <= row < len(self.clips):
            self.selected = row
            self.on_select(row)
            self.update()


class ClipEditor(QDialog):
    def __init__(self, story, project_dir, parent=None):
        super().__init__(parent)
        self.story = story
        self.project_dir = Path(project_dir)
        self.stage = story.setdefault("stage3d", {})
        self.clips = self.stage.setdefault("timeline", [])
        self._refreshing = False
        self.setWindowTitle("Telltale Studio — Clip Editor")
        self.resize(1160, 720)
        root = QVBoxLayout(self)
        heading = QHBoxLayout()
        heading.addWidget(QLabel("SEQUENCE / CLIP EDITOR"))
        heading.addStretch()
        add_audio = QPushButton("+ Import Audio")
        add_audio.clicked.connect(self.import_audio)
        self.play_button = QPushButton("Play selected audio")
        self.play_button.clicked.connect(self.play_selected)
        heading.addWidget(add_audio)
        heading.addWidget(self.play_button)
        root.addLayout(heading)

        self.canvas = TimelineCanvas(self.clips, self.select_row)
        scroll = QScrollArea()
        scroll.setWidgetResizable(False)
        scroll.setWidget(self.canvas)
        scroll.setMinimumHeight(190)
        root.addWidget(scroll)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Track", "Clip", "Start (sec)", "Duration (sec)", "Asset / Source"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.itemSelectionChanged.connect(self.select_from_table)
        self.table.itemChanged.connect(self.update_clip)
        root.addWidget(self.table, 1)
        note = QLabel("Blender camera, animation and lighting tracks are imported from the .blend. Drag-free timing edits are available in the table; audio clips can be previewed here.")
        note.setWordWrap(True)
        note.setStyleSheet("color:#aeb6cf;padding:5px")
        root.addWidget(note)
        if QMediaPlayer:
            self.audio_output = QAudioOutput(self)
            self.player = QMediaPlayer(self)
            self.player.setAudioOutput(self.audio_output)
        else:
            self.audio_output = self.player = None
        self.refresh()

        self.setStyleSheet("""
            QDialog,QWidget { background:#191c27; color:#eef0f8; }
            QTableWidget { background:#232838; gridline-color:#41485d; }
            QHeaderView::section { background:#30374a; padding:7px; border:0; }
            QPushButton { background:#555bd6; border:0; border-radius:5px; padding:9px 12px; }
            QPushButton:hover { background:#7076ef; }
        """)

    def refresh(self, selected=0):
        self._refreshing = True
        self.table.setRowCount(0)
        for clip in self.clips:
            row = self.table.rowCount()
            self.table.insertRow(row)
            values = [
                str(clip.get("type", "Clip")),
                (str(clip.get("name", "Untitled")) + (f' — {len(clip.get("keyframes", []))} camera samples' if clip.get("type") == "Camera" and clip.get("keyframes") else "")),
                f'{float(clip.get("start", 0)):.3f}',
                f'{float(clip.get("duration", 0)):.3f}',
                str(clip.get("asset") or clip.get("source") or "")
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                if col in (0, 1, 4):
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.table.setItem(row, col, item)
        self.canvas.set_clips(self.clips)
        if self.clips:
            self.table.selectRow(max(0, min(selected, len(self.clips)-1)))
            self.canvas.selected = max(0, min(selected, len(self.clips)-1))
            self.canvas.update()
        self._refreshing = False

    def select_row(self, row):
        if 0 <= row < self.table.rowCount():
            self.table.selectRow(row)

    def select_from_table(self):
        row = self.table.currentRow()
        if row >= 0:
            self.canvas.selected = row
            self.canvas.update()

    def update_clip(self, item):
        if self._refreshing or item.column() not in (2, 3):
            return
        row = item.row()
        if row >= len(self.clips):
            return
        try:
            value = max(0.0, float(item.text()))
            self.clips[row]["start" if item.column() == 2 else "duration"] = value
            self.canvas.set_clips(self.clips)
        except ValueError:
            QMessageBox.warning(self, "Invalid timing", "Enter a number of seconds, such as 2.5.")
            self.refresh(row)

    def import_audio(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Import audio", "", "Audio files (*.wav *.mp3 *.ogg *.flac *.m4a *.aac);;All files (*.*)"
        )
        if not path:
            return
        try:
            folder = self.project_dir / "assets" / "audio"
            folder.mkdir(parents=True, exist_ok=True)
            source = Path(path)
            destination = folder / source.name
            if destination.exists():
                destination = folder / f"{source.stem}_imported{source.suffix}"
            shutil.copy2(source, destination)
            self.clips.append({
                "type": "Audio", "name": source.stem,
                "start": 0.0, "duration": 0.0,
                "asset": destination.relative_to(self.project_dir).as_posix(),
                "volume": 1.0, "muted": False
            })
            self.refresh(len(self.clips)-1)
        except Exception as exc:
            QMessageBox.critical(self, "Audio import failed", str(exc))

    def closeEvent(self, event):
        parent = self.parent()
        while parent and not hasattr(parent, "save_project"):
            parent = parent.parent() if hasattr(parent, "parent") else None
        if parent and getattr(parent, "project_dir", None):
            parent.save_project()
        super().closeEvent(event)

    def play_selected(self):
        row = self.table.currentRow()
        if row < 0 or row >= len(self.clips):
            return
        clip = self.clips[row]
        asset = clip.get("asset", "")
        if clip.get("type") != "Audio" or not asset:
            QMessageBox.information(self, "Preview unavailable", "Select an audio clip. Camera, animation and lighting tracks are scene data.")
            return
        path = self.project_dir / asset
        if not path.is_file():
            QMessageBox.warning(self, "Audio missing", f"Could not find:\n{path}")
            return
        if self.player:
            self.player.setSource(QUrl.fromLocalFile(str(path.resolve())))
            self.audio_output.setVolume(max(0.0, min(1.0, float(clip.get("volume", 1.0)))))
            self.player.play()
        else:
            QMessageBox.information(self, "Audio preview unavailable", "Qt Multimedia is not available in this installation.")
