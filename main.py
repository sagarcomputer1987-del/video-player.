"""
Video Player (Python + PySide6)

Features: playlist, local files and links, drag and drop, play/pause, seek,
10 s and 5 s skips, frame stepping, volume and mute, playback speed,
previous/next, auto-play next, repeat, fullscreen, screenshots, shortcuts.
"""
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QInputDialog,
    QLabel, QListWidget, QMainWindow, QMessageBox, QPushButton, QSlider,
    QStackedWidget, QStyle, QVBoxLayout, QWidget,
)

VIDEO_EXTS = {".mp4", ".webm", ".mkv", ".mov", ".avi", ".m4v", ".ogv", ".wmv"}
SPEEDS = [0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0]
FILE_FILTER = "Videos (*.mp4 *.webm *.mkv *.mov *.avi *.m4v *.ogv *.wmv);;All files (*)"


def fmt_ms(ms):
    s = max(0, int(ms // 1000))
    h, m, sec = s // 3600, (s % 3600) // 60, s % 60
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


class SeekSlider(QSlider):
    """Slider that jumps straight to the clicked position."""

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.maximum() > 0:
            value = QStyle.sliderValueFromPosition(
                self.minimum(), self.maximum(), int(event.position().x()), self.width())
            self.setValue(value)
            self.sliderMoved.emit(value)
        super().mousePressEvent(event)


class VideoView(QVideoWidget):
    """Video surface: click toggles play, double-click toggles fullscreen."""
    clicked = Signal()
    doubleClicked = Signal()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.doubleClicked.emit()


class VideoPlayer(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Video Player")
        self.resize(1120, 660)
        self.setAcceptDrops(True)

        self.items = []      # list of (display name, QUrl)
        self.current = -1

        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.audio.setVolume(0.8)
        self.player.setAudioOutput(self.audio)

        self._build_ui()
        self._build_menu()
        self._connect()
        self.update_enabled()

    # ---------- UI ----------

    def _icon(self, which):
        return self.style().standardIcon(which)

    def _button(self, icon, tip, slot):
        b = QPushButton()
        b.setIcon(self._icon(icon))
        b.setToolTip(tip)
        b.setFixedSize(38, 34)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.clicked.connect(slot)
        return b

    def _build_ui(self):
        central = QWidget()
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Left: video area and controls
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.setSpacing(0)

        self.stack = QStackedWidget()
        self.hint = QLabel("Open a video, drag files here, or press Ctrl+O")
        self.hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hint.setStyleSheet("background:#0e0d0b;color:#9a9184;font-size:18px;")
        self.video = VideoView()
        self.video.setStyleSheet("background:black;")
        self.player.setVideoOutput(self.video)
        self.stack.addWidget(self.hint)
        self.stack.addWidget(self.video)
        lv.addWidget(self.stack, 1)

        controls = QWidget()
        controls.setStyleSheet("background:#16140f;color:#f1eadb;")
        cv = QVBoxLayout(controls)
        cv.setContentsMargins(14, 8, 14, 10)

        self.seek = SeekSlider(Qt.Orientation.Horizontal)
        self.seek.setRange(0, 0)
        self.seek.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        cv.addWidget(self.seek)

        row = QHBoxLayout()
        row.setSpacing(4)
        self.btn_prev = self._button(QStyle.StandardPixmap.SP_MediaSkipBackward, "Previous (B)", self.prev)
        self.btn_back = self._button(QStyle.StandardPixmap.SP_MediaSeekBackward, "Back 10 s (J)", lambda: self.seek_by(-10000))
        self.btn_play = self._button(QStyle.StandardPixmap.SP_MediaPlay, "Play / pause (Space)", self.toggle_play)
        self.btn_fwd = self._button(QStyle.StandardPixmap.SP_MediaSeekForward, "Forward 10 s (L)", lambda: self.seek_by(10000))
        self.btn_next = self._button(QStyle.StandardPixmap.SP_MediaSkipForward, "Next (N)", self.next)
        for b in (self.btn_prev, self.btn_back, self.btn_play, self.btn_fwd, self.btn_next):
            row.addWidget(b)

        self.time_lbl = QLabel("0:00 / 0:00")
        self.time_lbl.setStyleSheet("margin-left:10px;color:#9a9184;")
        row.addWidget(self.time_lbl)
        row.addStretch(1)

        self.btn_mute = self._button(QStyle.StandardPixmap.SP_MediaVolume, "Mute (M)", self.toggle_mute)
        self.vol = QSlider(Qt.Orientation.Horizontal)
        self.vol.setRange(0, 100)
        self.vol.setValue(80)
        self.vol.setFixedWidth(110)
        self.vol.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        row.addWidget(self.btn_mute)
        row.addWidget(self.vol)

        self.rate = QComboBox()
        self.rate.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        for s in SPEEDS:
            self.rate.addItem(f"{s:g}×", s)
        self.rate.setCurrentIndex(SPEEDS.index(1.0))
        self.rate.setToolTip("Playback speed ([ and ])")
        row.addWidget(self.rate)

        self.btn_shot = self._button(QStyle.StandardPixmap.SP_DialogSaveButton, "Screenshot (S)", self.screenshot)
        self.btn_full = self._button(QStyle.StandardPixmap.SP_TitleBarMaxButton, "Fullscreen (F)", self.toggle_fullscreen)
        row.addWidget(self.btn_shot)
        row.addWidget(self.btn_full)

        cv.addLayout(row)
        lv.addWidget(controls)

        # Right: playlist
        self.side = QWidget()
        self.side.setFixedWidth(290)
        self.side.setStyleSheet("background:#16140f;color:#f1eadb;")
        sv = QVBoxLayout(self.side)
        sv.setContentsMargins(14, 14, 14, 14)

        title = QLabel("Playlist")
        title.setStyleSheet("font-family:Georgia,serif;font-size:20px;")
        sv.addWidget(title)

        self.list = QListWidget()
        self.list.setStyleSheet("QListWidget{background:transparent;border:none;} QListWidget::item{padding:8px;border-radius:8px;} QListWidget::item:selected{background:#2a2418;color:#f2b24b;}")
        self.list.itemDoubleClicked.connect(lambda item: self.play_index(self.list.row(item)))
        sv.addWidget(self.list, 1)

        self.btn_add = QPushButton("Add files")
        self.btn_link = QPushButton("Add link")
        self.btn_remove = QPushButton("Remove selected")
        self.btn_clear = QPushButton("Clear playlist")
        for b in (self.btn_add, self.btn_link, self.btn_remove, self.btn_clear):
            sv.addWidget(b)

        self.chk_auto = QCheckBox("Play the next video automatically")
        self.chk_auto.setChecked(True)
        self.chk_loop = QCheckBox("Repeat the current video")
        sv.addWidget(self.chk_auto)
        sv.addWidget(self.chk_loop)

        root.addWidget(left, 1)
        root.addWidget(self.side)
        self.setCentralWidget(central)
        self.statusBar().showMessage("Ready")

    def _build_menu(self):
        file_menu = self.menuBar().addMenu("&File")
        for text, shortcut, slot in [
            ("Open files…", "Ctrl+O", self.add_files),
            ("Open link…", "Ctrl+U", self.add_link),
            ("Save screenshot…", "S", self.screenshot),
            ("Quit", "Ctrl+Q", self.close),
        ]:
            act = QAction(text, self)
            act.setShortcut(QKeySequence(shortcut))
            act.triggered.connect(slot)
            file_menu.addAction(act)

    def _connect(self):
        self.player.positionChanged.connect(self.on_position)
        self.player.durationChanged.connect(self.on_duration)
        self.player.playbackStateChanged.connect(self.on_state)
        self.player.mediaStatusChanged.connect(self.on_status)
        self.player.errorOccurred.connect(self.on_error)
        self.audio.mutedChanged.connect(self.on_mute_changed)

        self.seek.sliderMoved.connect(self.player.setPosition)
        self.vol.valueChanged.connect(lambda v: self.audio.setVolume(v / 100))
        self.rate.currentIndexChanged.connect(lambda i: self.player.setPlaybackRate(self.rate.itemData(i)))

        self.video.clicked.connect(self.toggle_play)
        self.video.doubleClicked.connect(self.toggle_fullscreen)

        self.btn_add.clicked.connect(self.add_files)
        self.btn_link.clicked.connect(self.add_link)
        self.btn_remove.clicked.connect(self.remove_selected)
        self.btn_clear.clicked.connect(self.clear_list)
        self.chk_loop.toggled.connect(self.update_loop)

    # ---------- Playlist ----------

    def add_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Choose videos", "", FILE_FILTER)
        if paths:
            self.add_paths(paths)

    def add_paths(self, paths):
        first_new = None
        skipped = 0
        for p in paths:
            path = Path(p)
            if path.suffix.lower() not in VIDEO_EXTS:
                skipped += 1
                continue
            self.items.append((path.name, QUrl.fromLocalFile(str(path))))
            self.list.addItem(path.name)
            if first_new is None:
                first_new = len(self.items) - 1
        if first_new is None:
            self.statusBar().showMessage("No supported video files found. Try MP4, WebM, or MKV.", 6000)
            return
        if skipped:
            self.statusBar().showMessage(f"Added {len(paths) - skipped} file(s); skipped {skipped} unsupported.", 6000)
        if self.current < 0:
            self.play_index(first_new)
        self.update_enabled()

    def add_link(self):
        text, ok = QInputDialog.getText(self, "Open link", "Direct video URL (https://…):")
        if not ok or not text.strip():
            return
        url = QUrl(text.strip())
        if not url.isValid() or url.scheme() not in ("http", "https"):
            QMessageBox.warning(self, "Invalid link", "Enter a full link that starts with http:// or https://")
            return
        name = Path(url.path()).name or url.host()
        self.items.append((name, url))
        self.list.addItem(name)
        self.play_index(len(self.items) - 1)

    def play_index(self, i):
        if not (0 <= i < len(self.items)):
            return
        self.current = i
        name, url = self.items[i]
        self.player.setSource(url)
        self.stack.setCurrentIndex(1)
        self.list.setCurrentRow(i)
        self.setWindowTitle(f"{name} · Video Player")
        self.player.play()
        self.update_enabled()

    def remove_row(self, row):
        removing_current = row == self.current
        del self.items[row]
        self.list.takeItem(row)
        if row < self.current:
            self.current -= 1
        if removing_current:
            self.current = -1
            self.player.stop()
            self.player.setSource(QUrl())
            if self.items:
                self.play_index(min(row, len(self.items) - 1))
            else:
                self.stack.setCurrentIndex(0)
                self.setWindowTitle("Video Player")
        self.update_enabled()

    def remove_selected(self):
        rows = sorted({self.list.row(i) for i in self.list.selectedItems()}, reverse=True)
        for r in rows:
            self.remove_row(r)

    def clear_list(self):
        self.player.stop()
        self.player.setSource(QUrl())
        self.items.clear()
        self.list.clear()
        self.current = -1
        self.stack.setCurrentIndex(0)
        self.setWindowTitle("Video Player")
        self.update_enabled()

    def prev(self):
        if self.player.position() > 3000:
            self.player.setPosition(0)
        elif self.current > 0:
            self.play_index(self.current - 1)

    def next(self):
        if self.current < len(self.items) - 1:
            self.play_index(self.current + 1)

    # ---------- Playback ----------

    def toggle_play(self):
        if self.current < 0:
            return
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def seek_by(self, ms):
        if self.current < 0:
            return
        target = self.player.position() + ms
        dur = self.player.duration()
        if dur > 0:
            target = min(max(0, target), dur)
        self.player.setPosition(max(0, target))
        self.statusBar().showMessage(f"{'+' if ms > 0 else ''}{ms // 1000} s", 1000)

    def step_frame(self, direction):
        if self.current < 0:
            return
        self.player.pause()
        self.player.setPosition(max(0, self.player.position() + int(direction * 1000 / 30)))

    def seek_percent(self, digit):
        dur = self.player.duration()
        if self.current >= 0 and dur > 0:
            self.player.setPosition(int(dur * digit / 10))

    def toggle_mute(self):
        self.audio.setMuted(not self.audio.isMuted())

    def change_volume(self, delta):
        self.vol.setValue(max(0, min(100, self.vol.value() + delta)))
        self.statusBar().showMessage(f"Volume {self.vol.value()}%", 1000)

    def step_rate(self, direction):
        idx = max(0, min(len(SPEEDS) - 1, self.rate.currentIndex() + direction))
        self.rate.setCurrentIndex(idx)
        self.statusBar().showMessage(f"Speed {SPEEDS[idx]:g}×", 1000)

    def update_loop(self, checked):
        self.player.setLoops(QMediaPlayer.Loops.Infinite if checked else QMediaPlayer.Loops.Once)

    def toggle_fullscreen(self):
        self.set_fullscreen(not self.isFullScreen())

    def set_fullscreen(self, on):
        if on:
            self.showFullScreen()
        else:
            self.showNormal()
        self.side.setVisible(not on)
        self.btn_full.setToolTip("Exit fullscreen (F)" if on else "Fullscreen (F)")

    def screenshot(self):
        if self.current < 0:
            self.statusBar().showMessage("Open a video first.", 3000)
            return
        frame = self.player.videoSink().videoFrame()
        image = frame.toImage() if frame.isValid() else None
        if image is None or image.isNull():
            self.statusBar().showMessage("No frame to capture yet. Let the video play for a moment.", 4000)
            return
        stem = Path(self.items[self.current][0]).stem
        default = f"{stem}-{fmt_ms(self.player.position()).replace(':', '-')}.png"
        path, _ = QFileDialog.getSaveFileName(self, "Save screenshot", default, "PNG image (*.png)")
        if path:
            if image.save(path):
                self.statusBar().showMessage(f"Saved {Path(path).name}", 4000)
            else:
                QMessageBox.warning(self, "Save failed", "The screenshot could not be saved.")

    # ---------- Player signals ----------

    def on_position(self, ms):
        if not self.seek.isSliderDown():
            self.seek.setValue(ms)
        self.time_lbl.setText(f"{fmt_ms(ms)} / {fmt_ms(self.player.duration())}")

    def on_duration(self, ms):
        self.seek.setRange(0, max(ms, 0))
        self.time_lbl.setText(f"{fmt_ms(self.player.position())} / {fmt_ms(ms)}")

    def on_state(self, state):
        playing = state == QMediaPlayer.PlaybackState.PlayingState
        self.btn_play.setIcon(self._icon(
            QStyle.StandardPixmap.SP_MediaPause if playing else QStyle.StandardPixmap.SP_MediaPlay))

    def on_status(self, status):
        if status == QMediaPlayer.MediaStatus.EndOfMedia:
            if self.chk_loop.isChecked():
                self.player.setPosition(0)
                self.player.play()
            elif self.chk_auto.isChecked() and self.current < len(self.items) - 1:
                self.next()
        elif status == QMediaPlayer.MediaStatus.InvalidMedia:
            self.statusBar().showMessage("This file cannot be played. The format may be unsupported.", 8000)

    def on_error(self, error, message):
        if error == QMediaPlayer.Error.NoError:
            return
        self.statusBar().showMessage(f"Playback error: {message}", 8000)

    def on_mute_changed(self, muted):
        self.btn_mute.setIcon(self._icon(
            QStyle.StandardPixmap.SP_MediaVolumeMuted if muted else QStyle.StandardPixmap.SP_MediaVolume))
        self.btn_mute.setToolTip("Unmute (M)" if muted else "Mute (M)")

    def update_enabled(self):
        has = self.current >= 0
        self.btn_play.setEnabled(has)
        self.btn_back.setEnabled(has)
        self.btn_fwd.setEnabled(has)
        self.btn_prev.setEnabled(self.current > 0)
        self.btn_next.setEnabled(has and self.current < len(self.items) - 1)
        self.btn_shot.setEnabled(has)
        self.seek.setEnabled(has)
        self.btn_remove.setEnabled(bool(self.items))
        self.btn_clear.setEnabled(bool(self.items))

    # ---------- Input ----------

    def keyPressEvent(self, event):
        if event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier):
            return super().keyPressEvent(event)
        k = event.key()
        K = Qt.Key
        if k in (K.Key_Space, K.Key_K):
            self.toggle_play()
        elif k == K.Key_J:
            self.seek_by(-10000)
        elif k == K.Key_L:
            self.seek_by(10000)
        elif k == K.Key_Left:
            self.seek_by(-5000)
        elif k == K.Key_Right:
            self.seek_by(5000)
        elif k == K.Key_Up:
            self.change_volume(5)
        elif k == K.Key_Down:
            self.change_volume(-5)
        elif k == K.Key_M:
            self.toggle_mute()
        elif k == K.Key_F:
            self.toggle_fullscreen()
        elif k == K.Key_Escape and self.isFullScreen():
            self.set_fullscreen(False)
        elif k == K.Key_S:
            self.screenshot()
        elif k == K.Key_N:
            self.next()
        elif k == K.Key_B:
            self.prev()
        elif k == K.Key_R:
            self.chk_loop.toggle()
        elif k == K.Key_BracketLeft:
            self.step_rate(-1)
        elif k == K.Key_BracketRight:
            self.step_rate(1)
        elif k == K.Key_Period:
            self.step_frame(1)
        elif k == K.Key_Comma:
            self.step_frame(-1)
        elif K.Key_0 <= k <= K.Key_9:
            self.seek_percent(k - K.Key_0)
        else:
            return super().keyPressEvent(event)
        event.accept()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.add_paths(paths)
        event.acceptProposedAction()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Video Player")
    win = VideoPlayer()
    win.show()
    if len(sys.argv) > 1:
        win.add_paths(sys.argv[1:])
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
