"""Ephemeral board-space ink shared by the two Qt windows."""
import time

import cv2
import numpy as np
from PySide6.QtCore import QObject, Property, QTimer, Qt, Signal, Slot


_FULL_BOARD = (0., 0., 1., 1.)
_MIN_DISTANCE = 0.0025
_MAX_POINTS = 1024
_BATCH_POINTS = 8192
_HOLD_MS = 2500
_FADE_SECONDS = 0.8


def _simplify(points, limit):
    """Retain endpoints and sharp turns, increasing tolerance only under pressure."""
    if len(points) <= limit:
        return points
    curve = np.asarray(points, dtype=np.float32)
    epsilon = _MIN_DISTANCE / 4
    while True:
        reduced = cv2.approxPolyDP(curve, epsilon, False)
        if len(reduced) <= limit:
            return reduced.reshape(-1, 2).tolist()
        epsilon *= 2


class TelestrationState(QObject):
    allowedChanged = Signal()
    toolChanged = Signal()
    drawingChanged = Signal()
    colorKeyChanged = Signal()
    paletteOpenChanged = Signal()
    penRevisionChanged = Signal()
    laserRevisionChanged = Signal()
    laserOpacityChanged = Signal()
    boardRectChanged = Signal()
    presenceChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._context = None
        self._allowed = self._palette = False
        self._tool, self._color = "pointer", "red"
        self._rect = _FULL_BOARD
        self._pen, self._laser = [], []
        self._pen_revision = self._laser_revision = 0
        self._serial = self._active = 0
        self._opacity = 0.
        self._fade_start = None
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.timeout.connect(self._tick)

    allowed = Property(bool, lambda self: self._allowed, notify=allowedChanged)
    tool = Property(str, lambda self: self._tool, notify=toolChanged)
    drawing = Property(bool, lambda self: self._allowed and self._tool != "pointer", notify=drawingChanged)
    colorKey = Property(str, lambda self: self._color, notify=colorKeyChanged)
    paletteOpen = Property(bool, lambda self: self._palette, notify=paletteOpenChanged)
    penRevision = Property(int, lambda self: self._pen_revision, notify=penRevisionChanged)
    laserRevision = Property(int, lambda self: self._laser_revision, notify=laserRevisionChanged)
    laserOpacity = Property(float, lambda self: self._opacity, notify=laserOpacityChanged)
    penStrokes = Property("QVariantList", lambda self: self._pen, notify=penRevisionChanged)
    laserStrokes = Property("QVariantList", lambda self: self._laser, notify=laserRevisionChanged)
    hasPenStrokes = Property(bool, lambda self: bool(self._pen), notify=penRevisionChanged)
    hasLaserStrokes = Property(bool, lambda self: bool(self._laser), notify=laserRevisionChanged)
    hasAnyStrokes = Property(bool, lambda self: bool(self._pen or self._laser), notify=presenceChanged)

    @Property("QVariantMap", notify=boardRectChanged)
    def boardRect(self):
        x, y, width, height = self._rect
        return dict(x=x, y=y, width=width, height=height)

    def _changed(self, strokes):
        if strokes is self._pen:
            self._pen_revision += 1
            self.penRevisionChanged.emit()
        else:
            self._laser_revision += 1
            self.laserRevisionChanged.emit()

    def _set_tool(self, tool):
        self.cancelStroke()
        self.closePalette()
        if tool != self._tool and (self._allowed or tool == "pointer"):
            was_drawing = self.drawing
            self._tool = tool
            self.toolChanged.emit()
            if self.drawing != was_drawing:
                self.drawingChanged.emit()

    @Slot()
    def selectPointer(self):
        self._set_tool("pointer")

    @Slot()
    def exitDrawing(self):
        self.selectPointer()

    @Slot()
    def selectLaser(self):
        if self._tool != "laser":
            self._set_tool("laser")
        else:
            self._palette = not self._palette
            self.paletteOpenChanged.emit()

    @Slot()
    def pressPen(self):
        if self._tool != "pen":
            self._set_tool("pen")
        else:
            self._palette = not self._palette
            self.paletteOpenChanged.emit()

    @Slot(str)
    def selectColor(self, key):
        if self._allowed and key in ("red", "amber", "cyan", "white"):
            self._set_tool(self._tool if self._tool in ("laser", "pen") else "pen")
            if key != self._color:
                self._color = key
                self.colorKeyChanged.emit()

    @Slot()
    def closePalette(self):
        if self._palette:
            self._palette = False
            self.paletteOpenChanged.emit()

    def _point(self, nx, ny):
        x, y, w, h = self._rect
        return [max(0., min(1., (nx - x) / w)), max(0., min(1., (ny - y) / h))]

    @property
    def _batch(self):
        return self._pen if self._tool == "pen" else self._laser

    @Slot(float, float, result=int)
    def beginStroke(self, nx, ny):
        if not self.drawing:
            return 0
        self.cancelStroke()
        self.closePalette()
        self._serial += 1
        self._active = self._serial
        stroke = dict(colorKey=self._color, points=[self._point(nx, ny)])
        if self._tool == "laser":
            self._timer.stop()
            self._set_opacity(1.)
        first = not self.hasAnyStrokes
        self._batch.append(stroke)
        self._changed(self._batch)
        if first:
            self.presenceChanged.emit()
        return self._active

    @Slot(float, float)
    @Slot(float, float, int)
    def appendPoint(self, nx, ny, token=None):
        if not self._active or token not in (None, self._active):
            return
        stroke = self._batch[-1]
        points = stroke["points"]
        x, y = self._point(nx, ny)
        px, py = points[-1]
        if (x - px)**2 + (y - py)**2 < _MIN_DISTANCE**2:
            return
        points.append([x, y])
        if len(points) > _MAX_POINTS:
            stroke["points"] = _simplify(points, _MAX_POINTS // 2)
        self._changed(self._batch)

    @Slot()
    @Slot(int)
    def endStroke(self, token=None):
        if not self._active or token not in (None, self._active):
            return
        self._active = 0
        batch = self._batch
        # Budget completed ink separately so cancelling a draft never alters it.
        if sum(len(s["points"]) for s in batch) > _BATCH_POINTS:
            # A tap needs one point, a line at least two. Retire only whole
            # oldest marks when even their endpoints no longer fit.
            minimum = sum(min(2, len(s["points"])) for s in batch)
            while minimum > _BATCH_POINTS:
                minimum -= min(2, len(batch.pop(0)["points"]))
            limit = max(2, _BATCH_POINTS // len(batch))
            for stroke in batch:
                stroke["points"] = _simplify(stroke["points"], limit)
            self._changed(batch)
        if batch is self._laser:
            self._hold()

    @Slot()
    @Slot(int)
    def cancelStroke(self, token=None):
        if not self._active or token not in (None, self._active):
            return
        self._active = 0
        batch = self._batch
        batch.pop()
        if batch is self._laser:
            if batch:
                self._hold()
            else:
                self._set_opacity(0.)
        self._changed(batch)
        if not self.hasAnyStrokes:
            self.presenceChanged.emit()

    @Slot()
    def undoPen(self):
        drafts = int(bool(self._active) and self._tool == "pen")
        if len(self._pen) > drafts:
            self._pen.pop(-1 - drafts)
            self._changed(self._pen)
            if not self.hasAnyStrokes:
                self.presenceChanged.emit()

    def _set_opacity(self, value):
        if value != self._opacity:
            self._opacity = value
            self.laserOpacityChanged.emit()

    def _hold(self):
        self._fade_start = None
        self._timer.setSingleShot(True)
        self._timer.start(_HOLD_MS)

    def _tick(self):
        now = time.monotonic()
        if self._fade_start is None:
            self._fade_start = now
            self._timer.setSingleShot(False)
            self._timer.start(20)
            return
        remaining = max(0., 1. - (now - self._fade_start) / _FADE_SECONDS)
        self._set_opacity(remaining * remaining)
        if not remaining:
            self._timer.stop()
            self._laser.clear()
            self._changed(self._laser)
            if not self._pen:
                self.presenceChanged.emit()

    @Slot()
    def clearAll(self):
        self._active = 0
        self._timer.stop()
        self._set_opacity(0.)
        self.closePalette()
        if self.hasAnyStrokes:
            for batch in (self._pen, self._laser):
                if batch:
                    batch.clear()
                    self._changed(batch)
            self.presenceChanged.emit()

    def reset(self):
        self.clearAll()
        self.selectPointer()

    def sync_context(self, context_key, allowed, board_rect=_FULL_BOARD):
        if self._context != context_key or self._allowed != allowed:
            self.reset()
            self._context = context_key
            if self._allowed != allowed:
                self._allowed = allowed
                self.allowedChanged.emit()
        if self._rect != board_rect:
            self.cancelStroke()
            self._rect = board_rect
            self.boardRectChanged.emit()

    def close(self):
        self.sync_context(None, False)
