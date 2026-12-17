"""Owner-thread Qt wakeups. Source timing and work scheduling belong to the match."""
from PySide6.QtCore import QObject, QTimer, Slot


class MatchClock(QObject):
    def __init__(self, match, after_tick, shutdown_display, parent):
        super().__init__(parent)
        self._match = match
        self._after_tick = after_tick
        self._shutdown_display = shutdown_display
        self.closed = False
        self.timer = QTimer(self)
        self.timer.setInterval(15)
        self.timer.timeout.connect(self.advance)

    @Slot()
    def advance(self):
        if self.closed:
            return
        self._match.tick()
        self._after_tick()

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.timer.stop()
        try:
            self._shutdown_display()
        finally:
            self._match.close()
