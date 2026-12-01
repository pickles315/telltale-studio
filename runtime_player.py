import json
import math
import sys
import numpy as np
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtWidgets import (
    QApplication, QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QMessageBox, QWidget
)
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from OpenGL.GL import *
from OpenGL.GLU import gluPerspective, gluLookAt

try:
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
except Exception:
    QAudioOutput = QMediaPlayer = None


def resource_path(name):
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
    return base / name


def blender_to_gl(value):
    # Blender is Z-up; glTF is Y-up. Convert glTF coordinates to Blender coordinates.
    x, y, z = value
    return (x, -z, y)


def euler_camera_vectors(rotation):
    rx, ry, rz = [math.radians(float(v)) for v in rotation]
    # Blender XYZ Euler rotation, applied to local camera forward (-Z) and up (+Y).
    def rotate(v):
        x, y, z = v
        cy, sy = math.cos(rz), math.sin(rz)
        x, y = cy*x-sy*y, sy*x+cy*y
        cy, sy = math.cos(ry), math.sin(ry)
        x, z = cy*x+sy*z, -sy*x+cy*z
        cy, sy = math.cos(rx), math.sin(rx)
        y, z = cy*y-sy*z, sy*y+cy*z
        return (x, y, z)
    return rotate((0, 0, -1)), rotate((0, 1, 0))


def interpolate_matrix_track(samples, seconds):
    if not samples:
        return None
    if seconds <= float(samples[0].get("time", 0)):
        return samples[0].get("matrix")
    if seconds >= float(samples[-1].get("time", 0)):
        return samples[-1].get("matrix")
    for left, right in zip(samples, samples[1:]):
        t0, t1 = float(left.get("time", 0)), float(right.get("time", 0))
        if t0 <= seconds <= t1:
            factor = (seconds-t0) / max(0.00001, t1-t0)
            a = np.asarray(left.get("matrix"), dtype=float)
            b = np.asarray(right.get("matrix"), dtype=float)
            return (a + (b-a)*factor).tolist()
    return samples[-1].get("matrix")


def interpolate_camera(samples, seconds):
    if not samples:
        return None
    if seconds <= float(samples[0].get("time", 0)):
        return samples[0]
    if seconds >= float(samples[-1].get("time", 0)):
        return samples[-1]
    for left, right in zip(samples, samples[1:]):
        t0, t1 = float(left.get("time", 0)), float(right.get("time", 0))
        if t0 <= seconds <= t1:
            factor = (seconds - t0) / max(0.00001, t1 - t0)
            result = {}
            for key in ("position", "rotation"):
                a, b = left.get(key, [0,0,0]), right.get(key, [0,0,0])
                result[key] = [float(x) + (float(y)-float(x))*factor for x,y in zip(a,b)]
            result["lens"] = float(left.get("lens", 50)) + (float(right.get("lens", 50))-float(left.get("lens", 50)))*factor
            return result
    return samples[-1]


class CinematicViewport(QOpenGLWidget):
    def __init__(self, stage, project_root, parent=None):
        super().__init__(parent)
        self.stage = stage
        self.project_root = Path(project_root)
        self.meshes = []
        self.camera_tracks = []
        self.object_tracks = {}
        self.lights = []
        self.elapsed = 0.0
        self.duration = 0.0
        self._load_assets()
        self.setMinimumSize(720, 460)

    def _load_assets(self):
        try:
            import trimesh
        except Exception as exc:
            raise RuntimeError("The 3D playback runtime needs trimesh: " + str(exc))
        imports = self.stage.get("imports", [])
        for imported in imports:
            asset = imported.get("glb")
            if not asset:
                continue
            path = self.project_root / asset
            if not path.is_file():
                continue
            scene = trimesh.load(str(path), force="scene", process=False)
            if not isinstance(scene, trimesh.Scene):
                continue
            for node_name in scene.graph.nodes_geometry:
                matrix, geometry_name = scene.graph.get(node_name)
                geometry = scene.geometry.get(geometry_name)
                if geometry is None or not hasattr(geometry, "vertices") or not hasattr(geometry, "faces"):
                    continue
                mesh = geometry.copy()
                mesh.apply_transform(matrix)
                vertices = [blender_to_gl(v) for v in mesh.vertices.tolist()]
                faces = mesh.faces.tolist()
                self.meshes.append({"name":str(node_name), "vertices":vertices, "faces":faces})
            self.duration = max(self.duration, float(imported.get("duration", 0)))
            for camera in imported.get("cameras", []):
                samples = camera.get("samples", [])
                if samples:
                    self.camera_tracks.append({
                        "name": camera.get("name", "Camera"),
                        "samples": samples,
                        "duration": float(imported.get("duration", 0))
                    })
            for track in imported.get("object_tracks", []):
                if track.get("object") and track.get("samples"):
                    self.object_tracks[track["object"]] = track["samples"]
            self.lights.extend(imported.get("lights", []))
        self.duration = max(self.duration, 1.0)

    def initializeGL(self):
        glClearColor(0.035, 0.043, 0.065, 1.0)
        glEnable(GL_DEPTH_TEST)
        glEnable(GL_CULL_FACE)
        glCullFace(GL_BACK)
        glFrontFace(GL_CCW)
        glEnable(GL_LIGHTING)
        glEnable(GL_LIGHT0)
        glEnable(GL_NORMALIZE)
        glLightfv(GL_LIGHT0, GL_DIFFUSE, (0.92,0.92,0.92,1.0))
        glLightfv(GL_LIGHT0, GL_AMBIENT, (0.22,0.22,0.25,1.0))
        glLightfv(GL_LIGHT0, GL_POSITION, (4.0,6.0,8.0,1.0))

    def resizeGL(self, width, height):
        glViewport(0, 0, max(1,width), max(1,height))

    def paintGL(self):
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        glMatrixMode(GL_PROJECTION)
        glLoadIdentity()
        camera = self.active_camera()
        lens = float(camera.get("lens", 50)) if camera else 50.0
        fov = 2.0 * math.degrees(math.atan(36.0 / max(1.0, 2.0*lens)))
        gluPerspective(max(20.0,min(100.0,fov)), self.width()/max(1.0,self.height()), 0.05, 5000.0)
        glMatrixMode(GL_MODELVIEW)
        glLoadIdentity()
        if camera:
            position = camera.get("position", [7, -9, 6])
            forward, up = euler_camera_vectors(camera.get("rotation", [0,0,0]))
            target = [float(position[i]) + forward[i] for i in range(3)]
            gluLookAt(*(float(v) for v in position), *target, *up)
        else:
            gluLookAt(7, -9, 6, 0, 0, 0, 0, 0, 1)
        self._apply_lights()
        glColor3f(0.78,0.80,0.86)
        for mesh in self.meshes:
            samples = self.object_tracks.get(mesh["name"])
            if samples:
                self._draw_animated_mesh(mesh, samples)
            else:
                self._draw_mesh(mesh)

    def active_camera(self):
        if not self.camera_tracks:
            return None
        return interpolate_camera(self.camera_tracks[0]["samples"], self.elapsed)

    def _apply_lights(self):
        for index, light in enumerate(self.lights[:7]):
            slot = GL_LIGHT0 + index
            glEnable(slot)
            pos = light.get("position", [4,4,6])
            color = light.get("color", [1,1,1])
            energy = max(0.0, min(1.0, float(light.get("energy", 1000))/1500.0))
            glLightfv(slot, GL_POSITION, (*pos,1.0))
            glLightfv(slot, GL_DIFFUSE, (color[0]*energy,color[1]*energy,color[2]*energy,1.0))

    def _draw_animated_mesh(self, mesh, samples):
        state = interpolate_matrix_track(samples, self.elapsed)
        if state is None:
            self._draw_mesh(mesh)
            return
        base = np.asarray(samples[0].get("matrix"), dtype=float)
        current = np.asarray(state, dtype=float)
        try:
            delta = current @ np.linalg.inv(base)
        except np.linalg.LinAlgError:
            self._draw_mesh(mesh)
            return
        transformed = []
        for vertex in mesh["vertices"]:
            point = delta @ np.asarray([vertex[0], vertex[1], vertex[2], 1.0])
            transformed.append([float(point[0]), float(point[1]), float(point[2])])
        self._draw_mesh({"vertices": transformed, "faces": mesh["faces"]})

    def _draw_mesh(self, mesh):
        vertices, faces = mesh["vertices"], mesh["faces"]
        glBegin(GL_TRIANGLES)
        for face in faces:
            if len(face) < 3:
                continue
            for offset in range(1, len(face)-1):
                tri = (face[0], face[offset], face[offset+1])
                try:
                    a,b,c = [vertices[int(i)] for i in tri]
                except (IndexError, ValueError):
                    continue
                ux,uy,uz = b[0]-a[0],b[1]-a[1],b[2]-a[2]
                vx,vy,vz = c[0]-a[0],c[1]-a[1],c[2]-a[2]
                nx,ny,nz = uy*vz-uz*vy, uz*vx-ux*vz, ux*vy-uy*vx
                length = math.sqrt(nx*nx+ny*ny+nz*nz)
                if length:
                    glNormal3f(nx/length,ny/length,nz/length)
                glVertex3f(*a); glVertex3f(*b); glVertex3f(*c)
        glEnd()

    def set_time(self, seconds):
        self.elapsed = max(0.0, min(self.duration, float(seconds)))
        self.update()


class CinematicPlayer(QDialog):
    def __init__(self, story, project_root, parent=None):
        super().__init__(parent)
        self.story = story
        self.project_root = Path(project_root)
        self.stage = story.get("stage3d", {})
        self.timeline = self.stage.get("timeline", [])
        self.setWindowTitle(story.get("title", "Story") + " — Cinematic")
        self.resize(1000, 680)
        root = QVBoxLayout(self)
        self.viewport = CinematicViewport(self.stage, self.project_root, self)
        root.addWidget(self.viewport, 1)
        row = QHBoxLayout()
        self.status = QLabel("Ready")
        self.play_button = QPushButton("Play")
        self.play_button.clicked.connect(self.toggle_play)
        self.restart_button = QPushButton("Restart")
        self.restart_button.clicked.connect(self.restart)
        row.addWidget(self.status, 1)
        row.addWidget(self.restart_button)
        row.addWidget(self.play_button)
        root.addLayout(row)
        self.elapsed = 0.0
        self.playing = False
        self.audio_players = []
        self._prepare_audio()
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.tick)
        self.setStyleSheet("QDialog,QWidget{background:#111522;color:#f1f3fa} QPushButton{background:#555bd6;border:0;border-radius:5px;padding:9px 16px}")
        if not self.viewport.meshes:
            self.status.setText("No imported 3D meshes found. Import a .blend scene first.")

    def _prepare_audio(self):
        if not QMediaPlayer:
            return
        for clip in self.timeline:
            if clip.get("type") != "Audio" or clip.get("muted") or not clip.get("asset"):
                continue
            path = self.project_root / clip["asset"]
            if not path.is_file():
                continue
            output = QAudioOutput(self)
            output.setVolume(max(0.0,min(1.0,float(clip.get("volume",1.0)))))
            player = QMediaPlayer(self)
            player.setAudioOutput(output)
            player.setSource(QUrl.fromLocalFile(str(path.resolve())))
            self.audio_players.append((float(clip.get("start",0)), float(clip.get("duration",0)), player))

    def toggle_play(self):
        if self.playing:
            self.pause()
        else:
            if self.elapsed >= self.viewport.duration:
                self.restart()
            self.playing = True
            self.play_button.setText("Pause")
            self.timer.start()

    def pause(self):
        self.playing = False
        self.timer.stop()
        self.play_button.setText("Play")
        for _,_,player in self.audio_players:
            player.pause()

    def restart(self):
        self.pause()
        self.elapsed = 0.0
        self.viewport.set_time(0)
        for _,_,player in self.audio_players:
            player.stop()
        self.status.setText("00:00.00")

    def tick(self):
        self.elapsed += self.timer.interval()/1000.0
        self.viewport.set_time(self.elapsed)
        for start,duration,player in self.audio_players:
            if start <= self.elapsed and (duration <= 0 or self.elapsed <= start+duration):
                if player.playbackState() != QMediaPlayer.PlaybackState.PlayingState:
                    if player.position() == 0 or self.elapsed-start < 0.08:
                        player.setPosition(0)
                    player.play()
            elif player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
                player.pause()
        self.status.setText(f"{self.elapsed:06.2f}s / {self.viewport.duration:06.2f}s")
        if self.elapsed >= self.viewport.duration:
            self.pause()
            self.status.setText("Cinematic finished")

    def closeEvent(self, event):
        self.pause()
        for _,_,player in self.audio_players:
            player.stop()
        super().closeEvent(event)


class Game(QDialog):
    def __init__(self, story):
        super().__init__()
        self.story = story
        self.current = story.get("start", next(iter(story["scenes"])))
        self.project_root = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
        self.cinematic = None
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
        self.cinematic_button = QPushButton("Play Cinematic")
        self.cinematic_button.clicked.connect(self.play_cinematic)
        if story.get("stage3d", {}).get("imports"):
            self.layout.addWidget(self.cinematic_button)
        else:
            self.cinematic_button.hide()
        self.buttons = QVBoxLayout()
        self.layout.addLayout(self.buttons)
        self.show_scene()

    def play_cinematic(self):
        try:
            if self.cinematic is None:
                self.cinematic = CinematicPlayer(self.story, self.project_root, self)
            self.cinematic.show()
            self.cinematic.raise_()
            self.cinematic.activateWindow()
            self.cinematic.restart()
            self.cinematic.toggle_play()
        except Exception as exc:
            QMessageBox.critical(self, "Cinematic could not start", str(exc))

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
