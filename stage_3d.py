import json
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QListWidget, QListWidgetItem, QPushButton,
    QLabel, QDoubleSpinBox, QFormLayout, QWidget, QMessageBox, QFileDialog,
    QSplitter, QGroupBox
)
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from OpenGL.GL import *
from OpenGL.GLU import gluPerspective, gluLookAt


def cube_mesh():
    v = [(-1,-1,-1),(1,-1,-1),(1,1,-1),(-1,1,-1),(-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1)]
    faces = [(0,1,2,3),(4,7,6,5),(0,4,5,1),(3,2,6,7),(0,3,7,4),(1,5,6,2)]
    return {"vertices": v, "faces": faces}


def plane_mesh():
    return {"vertices":[(-5,0,-5),(5,0,-5),(5,0,5),(-5,0,5)],"faces":[(0,1,2,3)]}


class Viewport(QOpenGLWidget):
    def __init__(self, objects, parent=None):
        super().__init__(parent)
        self.objects = objects
        self.selected = 0
        self.yaw, self.pitch, self.distance = 42.0, 28.0, 12.0
        self.last_pos = None
        self.setMinimumSize(520, 420)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def initializeGL(self):
        glClearColor(0.105, 0.115, 0.15, 1.0)
        glEnable(GL_DEPTH_TEST)
        glEnable(GL_CULL_FACE)
        glEnable(GL_COLOR_MATERIAL)
        glEnable(GL_LIGHTING)
        glEnable(GL_LIGHT0)
        glLightfv(GL_LIGHT0, GL_POSITION, (4.0, 8.0, 6.0, 1.0))
        glLightfv(GL_LIGHT0, GL_DIFFUSE, (0.95, 0.95, 0.95, 1.0))
        glEnable(GL_NORMALIZE)

    def resizeGL(self, w, h):
        glViewport(0, 0, max(1,w), max(1,h))

    def paintGL(self):
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        glMatrixMode(GL_PROJECTION)
        glLoadIdentity()
        gluPerspective(45.0, self.width()/max(1.0,self.height()), 0.1, 500.0)
        glMatrixMode(GL_MODELVIEW)
        glLoadIdentity()
        import math
        yaw, pitch = math.radians(self.yaw), math.radians(self.pitch)
        x = self.distance * math.cos(pitch) * math.sin(yaw)
        y = self.distance * math.sin(pitch)
        z = self.distance * math.cos(pitch) * math.cos(yaw)
        gluLookAt(x,y,z, 0,0,0, 0,1,0)
        self.draw_grid()
        for i, obj in enumerate(self.objects):
            glPushMatrix()
            pos = obj.get("position",[0,0,0]); rot = obj.get("rotation",[0,0,0]); scale = obj.get("scale",[1,1,1])
            glTranslatef(*pos)
            glRotatef(rot[0],1,0,0); glRotatef(rot[1],0,1,0); glRotatef(rot[2],0,0,1)
            glScalef(*scale)
            if i == self.selected:
                glColor3f(0.38,0.48,0.98)
            else:
                glColor3f(0.68,0.72,0.82)
            self.draw_mesh(obj.get("mesh",cube_mesh()))
            glPopMatrix()

    def draw_grid(self):
        glDisable(GL_LIGHTING)
        glColor3f(0.28,0.30,0.36)
        glBegin(GL_LINES)
        for n in range(-20,21):
            glVertex3f(n, -0.015, -20); glVertex3f(n, -0.015, 20)
            glVertex3f(-20, -0.015, n); glVertex3f(20, -0.015, n)
        glEnd()
        glBegin(GL_LINES)
        glColor3f(0.85,0.25,0.25); glVertex3f(-20,0,0); glVertex3f(20,0,0)
        glColor3f(0.25,0.75,0.35); glVertex3f(0,0,-20); glVertex3f(0,0,20)
        glEnd()
        glEnable(GL_LIGHTING)

    def draw_mesh(self, mesh):
        vertices = mesh.get("vertices", [])
        glBegin(GL_TRIANGLES)
        for face in mesh.get("faces", []):
            if len(face) < 3: continue
            for j in range(1,len(face)-1):
                tri = (face[0],face[j],face[j+1])
                a,b,c = [vertices[k] for k in tri]
                ux,uy,uz = b[0]-a[0],b[1]-a[1],b[2]-a[2]
                vx,vy,vz = c[0]-a[0],c[1]-a[1],c[2]-a[2]
                nx,ny,nz = uy*vz-uz*vy, uz*vx-ux*vz, ux*vy-uy*vx
                glNormal3f(nx,ny,nz)
                glVertex3f(*a); glVertex3f(*b); glVertex3f(*c)
        glEnd()

    def mousePressEvent(self, event):
        self.last_pos = event.position().toPoint()

    def mouseMoveEvent(self, event):
        if self.last_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
            p = event.position().toPoint()
            delta = p - self.last_pos
            self.yaw += delta.x() * 0.65
            self.pitch = max(-85, min(85, self.pitch - delta.y() * 0.45))
            self.last_pos = p
            self.update()

    def mouseReleaseEvent(self, event):
        self.last_pos = None

    def wheelEvent(self, event):
        self.distance = max(2.5, min(80, self.distance - event.angleDelta().y()/120*0.9))
        self.update()


class Stage3DEditor(QDialog):
    def __init__(self, story, parent=None):
        super().__init__(parent)
        self.story = story
        stage = story.setdefault("stage3d", {"objects":[]})
        self.objects = stage.setdefault("objects", [])
        if not self.objects:
            self.objects.append({"name":"Cube","mesh":cube_mesh(),"position":[0,1,0],"rotation":[0,0,0],"scale":[1,1,1]})
            self.objects.append({"name":"Ground","mesh":plane_mesh(),"position":[0,0,0],"rotation":[0,0,0],"scale":[1,1,1]})
        self.setWindowTitle("Telltale Studio — 3D Stage")
        self.resize(1100,700)
        root = QVBoxLayout(self)
        bar = QHBoxLayout()
        bar.addWidget(QLabel("3D STAGE"))
        add_cube = QPushButton("+ Cube"); add_cube.clicked.connect(self.add_cube)
        add_plane = QPushButton("+ Plane"); add_plane.clicked.connect(self.add_plane)
        import_obj = QPushButton("Import OBJ"); import_obj.clicked.connect(self.import_obj)
        bar.addStretch(); bar.addWidget(add_cube); bar.addWidget(add_plane); bar.addWidget(import_obj)
        root.addLayout(bar)
        split = QSplitter()
        root.addWidget(split,1)
        self.viewport = Viewport(self.objects)
        split.addWidget(self.viewport)
        side = QWidget(); side_l = QVBoxLayout(side)
        side_l.addWidget(QLabel("OBJECTS"))
        self.list = QListWidget(); self.list.currentRowChanged.connect(self.select_object)
        side_l.addWidget(self.list,1)
        remove = QPushButton("Remove object"); remove.clicked.connect(self.remove_object); side_l.addWidget(remove)
        box = QGroupBox("TRANSFORM"); form = QFormLayout(box)
        self.fields = {}
        for key, labels in (("position",("X","Y","Z")),("rotation",("X","Y","Z")),("scale",("X","Y","Z"))):
            for axis,label in enumerate(labels):
                spin = QDoubleSpinBox(); spin.setRange(-10000,10000); spin.setDecimals(3); spin.setSingleStep(0.1)
                spin.valueChanged.connect(lambda value,k=key,a=axis:self.set_transform(k,a,value))
                form.addRow(f"{key.title()} {label}",spin)
                self.fields[(key,axis)] = spin
        side_l.addWidget(box)
        side_l.addWidget(QLabel("Drag with left mouse to orbit. Scroll to zoom."))
        split.addWidget(side); split.setSizes([820,260])
        self.refresh_list()
        self.setStyleSheet("QDialog,QWidget{background:#191c27;color:#eef0f8} QListWidget,QDoubleSpinBox{background:#252a39;border:1px solid #41485d;padding:5px} QPushButton{background:#555bd6;border:0;border-radius:5px;padding:8px 12px} QGroupBox{border:1px solid #41485d;margin-top:8px;padding:8px}")

    def refresh_list(self, selected=0):
        self.list.blockSignals(True); self.list.clear()
        for obj in self.objects: self.list.addItem(QListWidgetItem(obj.get("name","Object")))
        if self.objects: self.list.setCurrentRow(max(0,min(selected,len(self.objects)-1)))
        self.list.blockSignals(False)
        self.select_object(self.list.currentRow())

    def select_object(self, row):
        if row < 0 or row >= len(self.objects): return
        self.viewport.selected = row
        obj = self.objects[row]
        for key in ("position","rotation","scale"):
            values = obj.get(key,[1,1,1] if key=="scale" else [0,0,0])
            for axis,value in enumerate(values):
                spin=self.fields[(key,axis)]; spin.blockSignals(True); spin.setValue(float(value)); spin.blockSignals(False)
        self.viewport.update()

    def set_transform(self,key,axis,value):
        row=self.list.currentRow()
        if 0 <= row < len(self.objects):
            self.objects[row].setdefault(key,[1,1,1] if key=="scale" else [0,0,0])[axis]=value
            self.viewport.update()

    def add_cube(self):
        self.objects.append({"name":f"Cube {len(self.objects)+1}","mesh":cube_mesh(),"position":[0,1,0],"rotation":[0,0,0],"scale":[1,1,1]})
        self.refresh_list(len(self.objects)-1)

    def add_plane(self):
        self.objects.append({"name":f"Plane {len(self.objects)+1}","mesh":plane_mesh(),"position":[0,0,0],"rotation":[0,0,0],"scale":[1,1,1]})
        self.refresh_list(len(self.objects)-1)

    def remove_object(self):
        row=self.list.currentRow()
        if 0 <= row < len(self.objects):
            self.objects.pop(row); self.refresh_list(max(0,row-1)); self.viewport.update()

    def import_obj(self):
        path,_=QFileDialog.getOpenFileName(self,"Import 3D model","","Wavefront OBJ (*.obj)")
        if not path: return
        try:
            vertices=[]; faces=[]
            for line in Path(path).read_text(encoding="utf-8",errors="ignore").splitlines():
                parts=line.strip().split()
                if not parts: continue
                if parts[0]=="v" and len(parts)>=4:
                    vertices.append([float(parts[1]),float(parts[2]),float(parts[3])])
                elif parts[0]=="f" and len(parts)>=4:
                    face=[]
                    for item in parts[1:]:
                        index=int(item.split("/")[0])
                        face.append(index-1 if index>0 else len(vertices)+index)
                    if all(0<=i<len(vertices) for i in face): faces.append(face)
            if not vertices or not faces: raise ValueError("No usable mesh data was found in that OBJ file.")
            name=Path(path).stem
            self.objects.append({"name":name,"mesh":{"vertices":vertices,"faces":faces},"position":[0,0,0],"rotation":[0,0,0],"scale":[1,1,1],"source":str(path)})
            self.refresh_list(len(self.objects)-1)
        except Exception as exc:
            QMessageBox.critical(self,"Model import failed",str(exc))

    def closeEvent(self,event):
        self.story["stage3d"]={"objects":self.objects}
        parent=self.parent()
        if parent and hasattr(parent,"save_project") and getattr(parent,"project_dir",None):
            parent.save_project()
        super().closeEvent(event)
