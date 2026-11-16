"""
Interactive PyQt6 Photo Canvas for viewing photos, drawing face boxes,
moving/resizing existing boxes, and selecting/renaming faces.
"""

from __future__ import annotations

from typing import List, Optional, Tuple

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QImageReader,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPen,
    QPixmap,
    QWheelEvent,
)
from PyQt6.QtWidgets import QGraphicsPixmapItem, QGraphicsScene, QGraphicsView

from metadata_engine import FaceTag

SOURCE_COLORS = {
    "both": QColor("#2ECC71"),     # Synced (Picasa + Standard)
    "picasa": QColor("#4A90E2"),   # Picasa only
    "wlpg": QColor("#F39C12"),     # Windows/Standard only
    "edited": QColor("#FF4081"),   # New / Edited (unsaved)
}

HANDLE_RADIUS_PX = 6.0


class PhotoCanvas(QGraphicsView):
    """Interactive image canvas with zoom/pan and face-box draw/move/resize."""

    face_selected = pyqtSignal(int)          # index (-1 if none)
    faces_changed = pyqtSignal()             # emitted when box added/moved/resized/deleted
    face_drawn = pyqtSignal(int)             # emitted when a new box is drawn (index)
    face_double_clicked = pyqtSignal(int)    # emitted on double-click of a face box

    def __init__(self, parent=None):
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self._pixmap_item: Optional[QGraphicsPixmapItem] = None
        self._img_w = 0
        self._img_h = 0

        self._faces: List[FaceTag] = []
        self._selected_idx: int = -1
        self._hover_idx: int = -1
        self._show_boxes: bool = True

        # Interaction state: 'none', 'pan', 'draw', 'move', 'resize'
        self._mode = "none"
        self._pan_start = QPointF()
        self._space_held = False
        self._drag_start_scene = QPointF()
        self._drag_current_scene = QPointF()
        self._orig_rect = QRectF()
        self._resize_handle = ""  # 'tl','t','tr','r','br','b','bl','l'

        self.setRenderHints(
            QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.SmoothPixmapTransform
            | QPainter.RenderHint.TextAntialiasing
        )
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setStyleSheet("QGraphicsView { background-color: #0E1015; border: none; }")

    def image_size(self) -> Tuple[int, int]:
        return self._img_w, self._img_h

    def set_show_boxes(self, show: bool) -> None:
        self._show_boxes = show
        self.viewport().update()

    def load_image(self, file_path: str) -> Tuple[int, int]:
        self._scene.clear()
        self._pixmap_item = None
        self._img_w = 0
        self._img_h = 0
        self._selected_idx = -1
        self._hover_idx = -1

        reader = QImageReader(file_path)
        reader.setAutoTransform(True)
        img = reader.read()
        if img.isNull():
            return 0, 0

        pixmap = QPixmap.fromImage(img)
        self._img_w = pixmap.width()
        self._img_h = pixmap.height()
        self._pixmap_item = self._scene.addPixmap(pixmap)
        self._scene.setSceneRect(0, 0, self._img_w, self._img_h)
        self.fit_in_view()
        return self._img_w, self._img_h

    def clear_image(self) -> None:
        self._scene.clear()
        self._pixmap_item = None
        self._img_w = 0
        self._img_h = 0
        self._faces = []
        self._selected_idx = -1
        self.viewport().update()

    def set_faces(self, faces: List[FaceTag], selected_idx: int = -1) -> None:
        self._faces = faces
        if 0 <= selected_idx < len(faces):
            self._selected_idx = selected_idx
        elif self._selected_idx >= len(faces):
            self._selected_idx = len(faces) - 1 if faces else -1
        self.viewport().update()

    def select_face(self, idx: int) -> None:
        if 0 <= idx < len(self._faces):
            self._selected_idx = idx
        else:
            self._selected_idx = -1
        self.viewport().update()

    def selected_index(self) -> int:
        return self._selected_idx

    def fit_in_view(self) -> None:
        if self._pixmap_item is None or self._img_w <= 0:
            return
        self.fitInView(self._pixmap_item, Qt.AspectRatioMode.KeepAspectRatio)

    def zoom_100(self) -> None:
        self.resetTransform()

    def zoom_step(self, factor: float) -> None:
        self.scale(factor, factor)

    # ---- Coordinate helpers ----

    def _face_to_scene_rect(self, face: FaceTag) -> QRectF:
        return QRectF(
            face.x * self._img_w,
            face.y * self._img_h,
            face.w * self._img_w,
            face.h * self._img_h,
        )

    def _scene_rect_to_norm(self, r: QRectF) -> Tuple[float, float, float, float]:
        if self._img_w <= 0 or self._img_h <= 0:
            return 0.0, 0.0, 0.1, 0.1
        norm = r.normalized()
        x = max(0.0, min(1.0, norm.left() / self._img_w))
        y = max(0.0, min(1.0, norm.top() / self._img_h))
        w = max(0.005, min(1.0 - x, norm.width() / self._img_w))
        h = max(0.005, min(1.0 - y, norm.height() / self._img_h))
        return x, y, w, h

    def _handle_rects_view(self, scene_rect: QRectF) -> dict:
        """Return dict of handle_name -> QRectF in viewport coordinates."""
        tl = self.mapFromScene(scene_rect.topLeft())
        br = self.mapFromScene(scene_rect.bottomRight())
        vx1, vy1 = tl.x(), tl.y()
        vx2, vy2 = br.x(), br.y()
        mx, my = (vx1 + vx2) / 2.0, (vy1 + vy2) / 2.0
        r = HANDLE_RADIUS_PX
        pts = {
            "tl": (vx1, vy1),
            "t": (mx, vy1),
            "tr": (vx2, vy1),
            "r": (vx2, my),
            "br": (vx2, vy2),
            "b": (mx, vy2),
            "bl": (vx1, vy2),
            "l": (vx1, my),
        }
        return {k: QRectF(px - r, py - r, r * 2, r * 2) for k, (px, py) in pts.items()}

    def _hit_test_handle(self, view_pos: QPointF) -> str:
        if self._selected_idx < 0 or self._selected_idx >= len(self._faces) or not self._show_boxes:
            return ""
        srect = self._face_to_scene_rect(self._faces[self._selected_idx])
        for name, hrect in self._handle_rects_view(srect).items():
            if hrect.contains(view_pos):
                return name
        return ""

    def _hit_test_face(self, scene_pos: QPointF) -> int:
        if not self._show_boxes:
            return -1
        # Check selected first, then reverse order (topmost)
        if 0 <= self._selected_idx < len(self._faces):
            if self._face_to_scene_rect(self._faces[self._selected_idx]).contains(scene_pos):
                return self._selected_idx
        for idx in range(len(self._faces) - 1, -1, -1):
            if self._face_to_scene_rect(self._faces[idx]).contains(scene_pos):
                return idx
        return -1

    # ---- Events ----

    def wheelEvent(self, event: QWheelEvent) -> None:
        if self._pixmap_item is None:
            return
        delta = event.angleDelta().y()
        if delta > 0:
            self.scale(1.15, 1.15)
        elif delta < 0:
            self.scale(1.0 / 1.15, 1.0 / 1.15)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Space and not event.isAutoRepeat():
            self._space_held = True
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            return
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and 0 <= self._selected_idx < len(self._faces):
            del self._faces[self._selected_idx]
            if self._selected_idx >= len(self._faces):
                self._selected_idx = len(self._faces) - 1
            self.face_selected.emit(self._selected_idx)
            self.faces_changed.emit()
            self.viewport().update()
            return
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Space and not event.isAutoRepeat():
            self._space_held = False
            if self._mode != "pan":
                self.setCursor(Qt.CursorShape.ArrowCursor)
            return
        super().keyReleaseEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self._pixmap_item is None:
            return
        vpos = event.position()
        spos = self.mapToScene(vpos.toPoint())

        # Pan with Middle, Right, or Space+Left
        if (
            event.button() in (Qt.MouseButton.MiddleButton, Qt.MouseButton.RightButton)
            or (event.button() == Qt.MouseButton.LeftButton and self._space_held)
        ):
            self._mode = "pan"
            self._pan_start = vpos
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return

        if event.button() == Qt.MouseButton.LeftButton:
            # 1. Check resize handle of selected face
            handle = self._hit_test_handle(vpos)
            if handle:
                self._mode = "resize"
                self._resize_handle = handle
                self._drag_start_scene = spos
                self._orig_rect = self._face_to_scene_rect(self._faces[self._selected_idx])
                event.accept()
                return

            # 2. Check clicking inside an existing face box
            hit_idx = self._hit_test_face(spos)
            if hit_idx >= 0:
                self._selected_idx = hit_idx
                self.face_selected.emit(hit_idx)
                self._mode = "move"
                self._drag_start_scene = spos
                self._orig_rect = self._face_to_scene_rect(self._faces[hit_idx])
                self.viewport().update()
                event.accept()
                return

            # 3. Clicked empty space -> start drawing a new face box
            self._selected_idx = -1
            self.face_selected.emit(-1)
            self._mode = "draw"
            self._drag_start_scene = spos
            self._drag_current_scene = spos
            self.viewport().update()
            event.accept()
            return

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._pixmap_item is None:
            return
        vpos = event.position()
        spos = self.mapToScene(vpos.toPoint())

        if self._mode == "pan":
            delta = vpos - self._pan_start
            self._pan_start = vpos
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - int(delta.x()))
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - int(delta.y()))
            event.accept()
            return

        if self._mode == "draw":
            self._drag_current_scene = spos
            self.viewport().update()
            event.accept()
            return

        if self._mode == "move" and 0 <= self._selected_idx < len(self._faces):
            dx = spos.x() - self._drag_start_scene.x()
            dy = spos.y() - self._drag_start_scene.y()
            new_rect = self._orig_rect.translated(dx, dy)
            # Clamp inside image bounds
            if new_rect.left() < 0:
                new_rect.moveLeft(0)
            if new_rect.top() < 0:
                new_rect.moveTop(0)
            if new_rect.right() > self._img_w:
                new_rect.moveRight(self._img_w)
            if new_rect.bottom() > self._img_h:
                new_rect.moveBottom(self._img_h)
            x, y, w, h = self._scene_rect_to_norm(new_rect)
            f = self._faces[self._selected_idx]
            f.x, f.y, f.w, f.h = x, y, w, h
            f.source = "edited"
            self.viewport().update()
            event.accept()
            return

        if self._mode == "resize" and 0 <= self._selected_idx < len(self._faces):
            r = QRectF(self._orig_rect)
            sx = max(0.0, min(float(self._img_w), spos.x()))
            sy = max(0.0, min(float(self._img_h), spos.y()))
            min_sz = 12.0
            hnd = self._resize_handle
            if "l" in hnd:
                r.setLeft(min(sx, r.right() - min_sz))
            if "r" in hnd:
                r.setRight(max(sx, r.left() + min_sz))
            if "t" in hnd:
                r.setTop(min(sy, r.bottom() - min_sz))
            if "b" in hnd:
                r.setBottom(max(sy, r.top() + min_sz))
            x, y, w, h = self._scene_rect_to_norm(r)
            f = self._faces[self._selected_idx]
            f.x, f.y, f.w, f.h = x, y, w, h
            f.source = "edited"
            self.viewport().update()
            event.accept()
            return

        # Hover cursor feedback
        handle = self._hit_test_handle(vpos)
        if handle in ("tl", "br"):
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        elif handle in ("tr", "bl"):
            self.setCursor(Qt.CursorShape.SizeBDiagCursor)
        elif handle in ("t", "b"):
            self.setCursor(Qt.CursorShape.SizeVerCursor)
        elif handle in ("l", "r"):
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        else:
            hit_idx = self._hit_test_face(spos)
            if hit_idx != self._hover_idx:
                self._hover_idx = hit_idx
                self.viewport().update()
            if self._space_held:
                self.setCursor(Qt.CursorShape.OpenHandCursor)
            elif hit_idx >= 0:
                self.setCursor(Qt.CursorShape.SizeAllCursor)
            else:
                self.setCursor(Qt.CursorShape.CrossCursor)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._mode == "pan":
            self._mode = "none"
            self.setCursor(Qt.CursorShape.OpenHandCursor if self._space_held else Qt.CursorShape.CrossCursor)
            event.accept()
            return

        if self._mode in ("move", "resize"):
            self._mode = "none"
            self.faces_changed.emit()
            event.accept()
            return

        if self._mode == "draw":
            self._mode = "none"
            rect_scene = QRectF(self._drag_start_scene, self._drag_current_scene).normalized()
            # Clamp to image bounds
            rect_scene = rect_scene.intersected(QRectF(0, 0, self._img_w, self._img_h))
            # Require at least 10x10 viewport pixels to count as a box
            tl_v = self.mapFromScene(rect_scene.topLeft())
            br_v = self.mapFromScene(rect_scene.bottomRight())
            if abs(br_v.x() - tl_v.x()) >= 10 and abs(br_v.y() - tl_v.y()) >= 10:
                x, y, w, h = self._scene_rect_to_norm(rect_scene)
                new_face = FaceTag(name="", x=x, y=y, w=w, h=h, source="edited")
                self._faces.append(new_face)
                new_idx = len(self._faces) - 1
                self._selected_idx = new_idx
                self.face_selected.emit(new_idx)
                self.faces_changed.emit()
                self.face_drawn.emit(new_idx)
            self.viewport().update()
            event.accept()
            return

        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if self._pixmap_item is None or event.button() != Qt.MouseButton.LeftButton:
            return
        spos = self.mapToScene(event.position().toPoint())
        hit_idx = self._hit_test_face(spos)
        if hit_idx >= 0:
            self._selected_idx = hit_idx
            self.face_selected.emit(hit_idx)
            self.face_double_clicked.emit(hit_idx)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self._pixmap_item is None or not self._show_boxes:
            return

        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)

        label_font = QFont("Segoe UI", 9, QFont.Weight.DemiBold)
        painter.setFont(label_font)
        fm = painter.fontMetrics()

        for idx, face in enumerate(self._faces):
            srect = self._face_to_scene_rect(face)
            tl = self.mapFromScene(srect.topLeft())
            br = self.mapFromScene(srect.bottomRight())
            vrect = QRectF(QPointF(tl), QPointF(br)).normalized()

            is_sel = idx == self._selected_idx
            is_hov = idx == self._hover_idx
            base_color = SOURCE_COLORS.get(face.source, QColor("#FFFFFF"))

            pen = QPen(base_color, 3.0 if is_sel else (2.4 if is_hov else 1.8))
            if face.source == "edited":
                pen.setStyle(Qt.PenStyle.DashLine)
            painter.setPen(pen)

            if is_sel or is_hov:
                fill = QColor(base_color)
                fill.setAlpha(35 if is_sel else 20)
                painter.setBrush(QBrush(fill))
            else:
                painter.setBrush(Qt.BrushStyle.NoBrush)

            painter.drawRect(vrect)

            # Name pill below box (or above if near bottom)
            display_name = face.name if face.name else "(Unnamed)"
            text_w = fm.horizontalAdvance(display_name) + 14
            text_h = fm.height() + 6
            pill_x = vrect.left()
            pill_y = vrect.bottom() + 4
            if pill_y + text_h > self.viewport().height() - 4:
                pill_y = max(4.0, vrect.top() - text_h - 4)
            pill_rect = QRectF(pill_x, pill_y, text_w, text_h)

            pill_bg = QColor("#14171E")
            pill_bg.setAlpha(220)
            painter.setPen(QPen(base_color, 1.2))
            painter.setBrush(QBrush(pill_bg))
            painter.drawRoundedRect(pill_rect, 4, 4)

            painter.setPen(QColor("#FFFFFF") if face.name else QColor("#FF80AB"))
            painter.drawText(pill_rect, Qt.AlignmentFlag.AlignCenter, display_name)

            # Draw resize handles on selected box
            if is_sel:
                painter.setPen(QPen(QColor("#14171E"), 1.5))
                painter.setBrush(QBrush(QColor("#FFFFFF")))
                for hrect in self._handle_rects_view(srect).values():
                    painter.drawRect(hrect)

        # Draw active rubber-band rectangle while drawing
        if self._mode == "draw":
            tl = self.mapFromScene(self._drag_start_scene)
            br = self.mapFromScene(self._drag_current_scene)
            r = QRectF(QPointF(tl), QPointF(br)).normalized()
            painter.setPen(QPen(QColor("#00E676"), 2.0, Qt.PenStyle.DashLine))
            fill = QColor("#00E676")
            fill.setAlpha(30)
            painter.setBrush(QBrush(fill))
            painter.drawRect(r)

        painter.end()
