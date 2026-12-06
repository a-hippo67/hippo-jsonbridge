"""Qt 3D 查看器控件：QPainter 软渲染三角网格（无 Qt3D/OpenGL 依赖，无头可测）。  / Qt 3D viewer widget: QPainter software-rendered triangle mesh (no Qt3D/OpenGL dependency, headless-testable).

交互对齐主流工程编辑器（Blender / 3ds Max / SketchUp）的惯例：  / interactions follow mainstream DCC editors (Blender / 3ds Max / SketchUp):
    左键拖拽      轨道旋转（turntable：水平绕世界 Y 轴，垂直绕相机 X 轴）  / left-drag        orbit (turntable: horizontal around world Y, vertical around camera X)
    右/中键拖拽   平移（屏幕空间）  / right/middle-drag   pan (screen space)
    滚轮 / +/-    缩放  / wheel / +/-    zoom
    1 / 3 / 7    前 / 右 / 顶视图  / 1 / 3 / 7    front / right / top view
    0 或 5        等轴测视图  / 0 or 5        isometric view
    F             适配视图（复位 pan/zoom）  / F             fit view (reset pan/zoom)
    W             线框模式切换  / W             toggle wireframe
    空格          转台自动旋转开关  / space         turntable auto-spin toggle
    R             重置视角  / R             reset view

渲染管线：模型坐标 → 偏航×俯仰旋转 → 平移 → 透视投影 → 画布坐标，  / pipeline: model coords -> yaw*pitch rotation -> translation -> perspective projection -> canvas coords,
背面剔除 + 深度排序 painter's algorithm，双光源明暗填充；可选线框；  / backface culling + depth-sorted painter's algorithm, two-light shaded fill; optional wireframe;
地面网格 + XYZ 坐标轴辅助。视图状态全部是普通属性，无头测试可直接断言。  / ground grid + XYZ axis gizmos. View state is plain attributes, directly assertable in headless tests.
"""
from __future__ import annotations
from .i18n import tr  # noqa: E402

import math
from typing import List, Optional, Tuple

from PySide6.QtCore import Qt, QPointF, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF, QFont
from PySide6.QtWidgets import QWidget

from .tools import Mesh

#: 视角预设名 -> (俯仰角 ax, 偏航角 ay)（弧度）  / view preset name -> (pitch ax, yaw ay) (radians)
VIEW_PRESETS = {
    "iso": (-0.5, 0.6),
    "front": (0.0, 0.0),
    "right": (0.0, math.pi / 2),
    "top": (-math.pi / 2 + 1e-4, 0.0),
}


def rotate_point(p: Tuple[float, float, float], ax: float, ay: float
                 ) -> Tuple[float, float, float]:
    """世界 Y 偏航 + 相机 X 俯仰旋转（与拖拽方向直觉一致的 turntable）。 / World-Y yaw + camera-X pitch rotation (turntable matching drag intuition)."""
    x, y, z = p
    cx, sx = math.cos(ay), math.sin(ay)
    x, z = x * cx + z * sx, -x * sx + z * cx
    cy, sy = math.cos(ax), math.sin(ax)
    y, z = y * cy - z * sy, y * sy + z * cy
    return x, y, z


def clamp_pitch(ax: float) -> float:
    """俯仰限制在 ±89°（turntable 不允许翻转过头）。 / Pitch clamped to ±89° (turntable forbids flipping over the top)."""
    limit = math.radians(89.0)
    return max(-limit, min(limit, ax))


class Viewer3D(QWidget):
    """可嵌入任意布局的 3D 预览控件。 / An embeddable 3D preview widget."""

    ZOOM_MIN, ZOOM_MAX = 0.15, 12.0

    def __init__(self, parent=None):
        super().__init__(parent)
        self.mesh: Optional[Mesh] = None
        self.ax = VIEW_PRESETS["iso"][0]     # 俯仰 / pitch
        self.ay = VIEW_PRESETS["iso"][1]     # 偏航 / yaw
        self.zoom = 1.0
        self.pan = [0.0, 0.0]                # 屏幕像素平移 / screen-pixel pan
        self.wireframe = False
        self.show_grid = True
        self.show_axes = True
        self.turntable = False               # 自动旋转开关 / turntable on/off
        self.turntable_speed = 0.02          # 弧度/帧 / radians/frame
        self._drag = None                    # (button, x, y)
        self.setMinimumSize(320, 240)
        self.setAutoFillBackground(True)
        self.setFocusPolicy(Qt.StrongFocus)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

    # ---- 数据 ----  / data
    def set_mesh(self, mesh: Optional[Mesh]) -> None:
        self.mesh = mesh.normalized() if mesh else None
        self.fit()
        self.update()

    def clear(self) -> None:
        self.mesh = None
        self.update()

    # ---- 视图操作（无头可测） ----  / view operations (headless-testable)
    def fit(self) -> None:
        """适配视图：清平移、缩放回 1（网格已归一化到 ±1）。 / Fit view: clears pan, zoom back to 1 (mesh already normalized to ±1)."""
        self.pan = [0.0, 0.0]
        self.zoom = 1.0
        self.update()

    def reset_view(self) -> None:
        self.set_view("iso")

    def set_view(self, preset: str) -> None:
        """切换视角预设：iso / front / right / top。 / Switches view preset: iso / front / right / top."""
        ax, ay = VIEW_PRESETS[preset]
        self.ax, self.ay = ax, ay
        self.fit()
        self.update()

    def orbit(self, dx: float, dy: float) -> None:
        """轨道旋转（弧度增量；俯仰截断在 ±89°）。 / Orbit rotation (radian deltas; pitch clamped to ±89°)."""
        self.ay += dx
        self.ax = clamp_pitch(self.ax + dy)
        self.update()

    def pan_by(self, dx_px: float, dy_px: float) -> None:
        """屏幕像素平移。 / Pan by screen pixels."""
        self.pan[0] += dx_px
        self.pan[1] += dy_px
        self.update()

    def zoom_by(self, factor: float) -> None:
        self.zoom = max(self.ZOOM_MIN, min(self.ZOOM_MAX, self.zoom * factor))
        self.update()

    def zoom_in(self) -> None:
        self.zoom_by(1.25)

    def zoom_out(self) -> None:
        self.zoom_by(1 / 1.25)

    def toggle_wireframe(self) -> bool:
        self.wireframe = not self.wireframe
        self.update()
        return self.wireframe

    def toggle_turntable(self) -> bool:
        self.turntable = not self.turntable
        if self.turntable:
            self._timer.start(33)   # ~30fps
        else:
            self._timer.stop()
        return self.turntable

    def _tick(self) -> None:
        if self.turntable:
            self.ay += self.turntable_speed
            self.ay %= math.tau
            self.update()

    # ---- 交互 ----  / interaction
    def mousePressEvent(self, e):
        self._drag = (e.button(), e.position().x(), e.position().y())
        e.accept()

    def mouseMoveEvent(self, e):
        if self._drag is None:
            e.accept()
            return
        btn, px, py = self._drag
        dx = e.position().x() - px
        dy = e.position().y() - py
        self._drag = (btn, e.position().x(), e.position().y())
        if btn == Qt.LeftButton and not (e.modifiers() & Qt.ShiftModifier):
            self.orbit(dx * 0.01, dy * 0.01)
        else:                                   # 右/中键，或 Shift+左键 = 平移 / right/middle button, or Shift+left = pan
            self.pan_by(dx, dy)
        e.accept()

    def mouseReleaseEvent(self, e):
        self._drag = None
        e.accept()

    def wheelEvent(self, e):
        self.zoom_by(1.15 if e.angleDelta().y() > 0 else 1 / 1.15)
        e.accept()

    def keyPressEvent(self, e):
        key = e.key()
        if key == Qt.Key_1:
            self.set_view("front")
        elif key == Qt.Key_3:
            self.set_view("right")
        elif key == Qt.Key_7:
            self.set_view("top")
        elif key in (Qt.Key_0, Qt.Key_5):
            self.set_view("iso")
        elif key == Qt.Key_F or key == Qt.Key_Home:
            self.fit()
        elif key == Qt.Key_W:
            self.toggle_wireframe()
        elif key == Qt.Key_Space:
            self.toggle_turntable()
        elif key == Qt.Key_R:
            self.reset_view()
        elif key == Qt.Key_Plus or key == Qt.Key_Equal:
            self.zoom_in()
        elif key == Qt.Key_Minus:
            self.zoom_out()
        else:
            super().keyPressEvent(e)
            return
        e.accept()

    # ---- 渲染 ----  / rendering
    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#1e1e28"))
        p.setRenderHint(QPainter.Antialiasing, True)
        if not self.mesh or not self.mesh.vertices or not self.mesh.faces:
            p.setPen(QColor("#9aa0b0"))
            p.drawText(self.rect(), Qt.AlignCenter,
                       tr("加载 3D 模型后可查看\n" "左键旋转 · 右键平移 · 滚轮缩放\n" "1/3/7 视图 · F 适配 · 空格转台 · W 线框"))
            self._hud(p)
            p.end()
            return

        w, h = self.width(), self.height()
        cx, cy = w / 2.0 + self.pan[0], h / 2.0 + self.pan[1]
        k = min(w, h) * 0.32 * self.zoom
        verts = [rotate_point(v, self.ax, self.ay) for v in self.mesh.vertices]

        def project(v):
            x, y, z = v
            depth = 5.0 + z
            if depth < 0.1:
                depth = 0.1
            f = k / depth
            return QPointF(cx + x * f, cy - y * f), depth

        proj = [project(v) for v in verts]

        if self.show_grid:
            self._draw_grid(p, verts, project)
        if self.show_axes:
            self._draw_axes(p, project)

        faces = []
        for f in self.mesh.faces:
            if max(f) >= len(verts):
                continue
            a, b, c = verts[f[0]], verts[f[1]], verts[f[2]]
            u = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
            v = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
            nx = u[1] * v[2] - u[2] * v[1]
            ny = u[2] * v[0] - u[0] * v[2]
            nz = u[0] * v[1] - u[1] * v[0]
            ln = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
            nz /= ln
            if nz <= 0:      # 背面剔除（面朝相机的法线 z>0） / backface cull (normal z>0 faces camera)
                continue
            depth = sum(proj[i][1] for i in f) / 3.0
            # 双光源：头灯（沿 +Z）+ 补光（左上）  / two lights: headlight (along +Z) + fill light (upper left)
            light = 0.30 + 0.55 * max(0.0, nz) + 0.25 * max(0.0, -(nx + ny) / ln)
            faces.append((depth, f, min(1.25, light)))

        # 远的先画（painter's algorithm）  / draw far first (painter's algorithm)
        faces.sort(key=lambda item: item[0], reverse=True)
        if self.wireframe:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor("#7fd4ff"), 1.0))
            for _, f, _light in faces:
                p.drawPolygon(QPolygonF([proj[i][0] for i in f]))
        else:
            for _, f, light in faces:
                poly = QPolygonF([proj[i][0] for i in f])
                # 顶点色混合：有顶点色时按面三顶点均值着色  / vertex-color blend: with vertex colors, shade by the mean of the face's three vertices
                if self.mesh.colors:
                    r = sum(self.mesh.colors[i][0] for i in f) / 3.0
                    g = sum(self.mesh.colors[i][1] for i in f) / 3.0
                    b = sum(self.mesh.colors[i][2] for i in f) / 3.0
                    color = QColor.fromRgbF(
                        min(1.0, r * light + 0.06 * light),
                        min(1.0, g * light + 0.06 * light),
                        min(1.0, b * light + 0.10 * light))
                else:
                    shade = int(150 * light)
                    color = QColor(min(255, shade + 40), min(255, shade + 70),
                                   min(255, shade + 130))
                p.setBrush(color)
                p.setPen(QPen(QColor(20, 22, 32), 0.6))
                p.drawPolygon(poly)
        self._hud(p)
        p.end()

    # ---- 辅助元素 ----  / gizmos
    def _draw_grid(self, p: QPainter, verts, project) -> None:
        """地面网格：模型 bbox 平面，旋转后画 7x7 格线（远平面裁剪）。 / Ground grid: the model bbox plane, rotated then drawn as 7x7 grid lines (far-plane clipped)."""
        if not verts:
            return
        base = min(v[1] for v in verts)
        wxs = [v[0] for v in self.mesh.vertices]
        wzs = [v[2] for v in self.mesh.vertices]
        span = max(max(wxs) - min(wxs), max(wzs) - min(wzs), 1.0) * 0.8
        grid = []
        for i in range(-3, 4):
            t = i * span / 3.0
            grid.append(((min(wxs) - span, base, t), (max(wxs) + span, base, t)))
            grid.append(((t, base, min(wzs) - span), (t, base, max(wzs) + span)))
        p.setPen(QPen(QColor(255, 255, 255, 26), 1.0))
        for a, b in grid:
            pa = rotate_point(a, self.ax, self.ay)
            pb = rotate_point(b, self.ax, self.ay)
            if (5.0 + pa[2]) < 0.2 or (5.0 + pb[2]) < 0.2:
                continue
            p.drawLine(project(pa)[0], project(pb)[0])

    def _draw_axes(self, p: QPainter, project) -> None:
        """XYZ 坐标轴（RGB = XYZ），原点在模型底部中心下方。 / XYZ axes (RGB = XYZ), origin below the model's bottom center."""
        origin = (0.0, -1.15, 0.0)
        L = 0.9
        axes = [((L, 0, 0), QColor("#ff5555")),   # X 红 / X red
                ((0, L, 0), QColor("#55ff77")),   # Y 绿 / Y green
                ((0, 0, L), QColor("#5588ff"))]   # Z 蓝 / Z blue
        o2 = rotate_point(origin, self.ax, self.ay)
        if (5.0 + o2[2]) < 0.2:
            return
        for d, color in axes:
            e2 = rotate_point((origin[0] + d[0], origin[1] + d[1], origin[2] + d[2]),
                              self.ax, self.ay)
            if (5.0 + e2[2]) < 0.2:
                continue
            p.setPen(QPen(color, 1.6))
            p.drawLine(project(o2)[0], project(e2)[0])
        p.setPen(QPen(QColor(255, 255, 255, 90), 1.0))

    def _hud(self, p: QPainter) -> None:
        """左下角操作提示 + 右上角视角状态。 / Bottom-left control hints + top-right view status."""
        p.setFont(QFont("Consolas", 8))
        p.setPen(QColor(255, 255, 255, 110))
        p.drawText(8, self.height() - 8,
                   tr("左键旋转  右/中键平移  滚轮缩放  1/3/7 前右顶  F 适配  W 线框  空格转台"))
        state = []
        if self.wireframe:
            state.append(tr("线框"))
        if self.turntable:
            state.append(tr("转台"))
        label = "ax=%+d° ay=%+d° zoom=%.2fx%s" % (
            math.degrees(self.ax), math.degrees(self.ay) % 360,
            self.zoom, ("  [" + "/".join(state) + "]") if state else "")
        p.setPen(QColor(255, 255, 255, 130))
        p.drawText(self.width() - 8 - p.fontMetrics().horizontalAdvance(label),
                   16, label)
