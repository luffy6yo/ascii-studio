from __future__ import annotations
from dataclasses import replace
from pathlib import Path
from PIL import Image
from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QImage, QPixmap, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QFormLayout, QHBoxLayout,
    QLabel, QMainWindow, QMessageBox, QProgressBar, QPushButton, QSlider, QSpinBox, QVBoxLayout, QWidget)
from app.core import engine

STYLE = """
QWidget{background:#101114;color:#e6e6ea;font-size:13px}
QLabel#preview{background:#191B20;border:1px solid #2b2e37;border-radius:12px;color:#8a8e99}
QPushButton,QComboBox,QSpinBox{background:#191B20;border:1px solid #2b2e37;border-radius:8px;padding:7px}
QPushButton:hover,QComboBox:focus,QSpinBox:focus{border-color:#7c6cff}
QPushButton:disabled{color:#555}
QProgressBar{border:0;background:#191B20;height:6px} QProgressBar::chunk{background:#7c6cff}
"""


def pixmap(img: Image.Image) -> QPixmap:
    rgba = img.convert("RGBA")
    q = QImage(rgba.tobytes(), rgba.width, rgba.height, rgba.width * 4, QImage.Format.Format_RGBA8888)
    return QPixmap.fromImage(q.copy())


class Worker(QThread):
    done = Signal(list, object)
    progress = Signal(int)
    failed = Signal(str)

    def __init__(self, path: str, options: engine.Options):
        super().__init__()
        self.path, self.options = path, options

    def run(self) -> None:
        try:
            data = engine.load(self.path, self.options, lambda p: self.progress.emit(p // 2),
                               self.isInterruptionRequested)
            result = []
            for i, (orig, frame) in enumerate(data):
                if self.isInterruptionRequested():
                    return
                result.append((orig, frame, engine.render(frame, self.options)))
                self.progress.emit(50 + (i + 1) * 50 // len(data))
            if result:
                self.done.emit(result, self.options)
        except Exception as e:
            self.failed.emit(str(e))


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("ASCII Studio")
        self.resize(1150, 700)
        self.setAcceptDrops(True)
        self.path, self.worker, self.result, self.index = "", None, [], 0
        self.options = engine.Options()
        self.timer = QTimer(self, singleShot=True, timeout=self.next_frame)

        def button(text, slot, row):
            b = QPushButton(text, clicked=slot)
            row.addWidget(b)
            return b

        bar = QHBoxLayout()
        button("Открыть", self.open_file, bar)
        self.convert_btn = button("Конвертировать", self.convert, bar)
        self.cancel_btn = button("Отмена", self.cancel, bar)
        self.play_btn = button("Пауза", self.toggle, bar)
        self.export_btn = button("Экспорт", self.export, bar)
        self.copy_btn = button("Копировать", self.copy, bar)
        self.views = [QLabel("Перетащи сюда картинку или GIF"), QLabel("Здесь будет ASCII")]
        previews = QHBoxLayout()
        for v in self.views:
            v.setObjectName("preview")
            v.setAlignment(Qt.AlignmentFlag.AlignCenter)
            v.setMinimumSize(250, 250)
            previews.addWidget(v, 1)

        form = QFormLayout()
        def spin(name, lo, hi, val):
            s = QSpinBox(minimum=lo, maximum=hi, value=val)
            form.addRow(name, s)
            return s
        def slider(name):
            s = QSlider(Qt.Orientation.Horizontal, minimum=20, maximum=250, value=100)
            form.addRow(name, s)
            return s
        self.width_box = spin("Ширина", 20, 300, 120)
        self.height_box = spin("Высота (0 = авто)", 0, 300, 0)
        self.fps = spin("FPS (0 = как в GIF)", 0, 60, 0)
        self.bright, self.contrast = slider("Яркость"), slider("Контраст")
        self.charset = QComboBox(editable=True)
        self.charset.addItems(engine.CHARSETS)
        self.charset.setToolTip("Выбери набор или впиши свои символы")
        form.addRow("Символы", self.charset)
        self.palette_box = QComboBox()
        for name, fg in [("Белый", "#e6e6ea"), ("Зелёный", "#58e08a"), ("Фиолетовый", "#a99cff"), ("Оригинал", "")]:
            self.palette_box.addItem(name, fg)
        form.addRow("Цвет", self.palette_box)
        self.invert = QCheckBox("Инвертировать")
        form.addRow(self.invert)
        side = QWidget()
        side.setFixedWidth(300)
        side.setLayout(form)

        left = QVBoxLayout()
        left.addLayout(bar)
        left.addLayout(previews, 1)
        self.progress = QProgressBar(textVisible=False)
        left.addWidget(self.progress)
        root = QHBoxLayout()
        root.addLayout(left, 1)
        root.addWidget(side)
        central = QWidget()
        central.setLayout(root)
        self.setCentralWidget(central)
        for key, slot in [("Ctrl+O", self.open_file), ("Ctrl+Return", self.convert), ("Ctrl+S", self.export)]:
            QShortcut(QKeySequence(key), self, slot)
        self.update_buttons()

    def busy(self) -> bool:
        return self.worker is not None and self.worker.isRunning()

    def update_buttons(self) -> None:
        busy = self.busy()
        self.convert_btn.setEnabled(bool(self.path) and not busy)
        self.cancel_btn.setEnabled(busy)
        self.export_btn.setEnabled(bool(self.result) and not busy)
        self.copy_btn.setEnabled(bool(self.result))
        self.play_btn.setEnabled(len(self.result) > 1)

    def load_path(self, path: str) -> None:
        if self.busy():
            return
        self.path = path
        self.convert()

    def open_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Открыть", "", "Картинки (*.png *.jpg *.jpeg *.bmp *.webp *.gif)")
        if path:
            self.load_path(path)

    def convert(self) -> None:
        if not self.path or self.busy():
            return
        text, fg = self.charset.currentText(), self.palette_box.currentData()
        options = engine.Options(self.width_box.value(), self.height_box.value(), self.bright.value() / 100,
            self.contrast.value() / 100, engine.CHARSETS.get(text, text), self.invert.isChecked(), not fg, fg or "#e6e6ea")
        self.worker = Worker(self.path, options)
        self.worker.progress.connect(self.progress.setValue)
        self.worker.done.connect(self.show_result)
        self.worker.failed.connect(lambda m: QMessageBox.warning(self, "Не получилось", m))
        self.worker.finished.connect(self.update_buttons)
        self.worker.start()
        self.update_buttons()

    def cancel(self) -> None:
        if self.busy():
            self.worker.requestInterruption()
            self.statusBar().showMessage("Отменено")

    def show_result(self, result: list, options: engine.Options) -> None:
        self.timer.stop()
        self.result, self.options, self.index = result, options, 0
        self.play_btn.setText("Пауза")
        kb = Path(self.path).stat().st_size / 1024
        f = result[0][1]
        size = sum(len("\n".join(r[1].lines).encode()) for r in result) / 1024
        self.statusBar().showMessage(f"{Path(self.path).name}: {kb:.0f} КБ, кадров {len(result)}, "
                                     f"ASCII {len(f.lines[0])}x{len(f.lines)}, текст {size:.0f} КБ")
        self.draw()
        if len(result) > 1:
            self.timer.start(self.delay())
        self.update_buttons()

    def delay(self) -> int:
        return 1000 // self.fps.value() if self.fps.value() else self.result[self.index][1].duration

    def draw(self) -> None:
        if not self.result:
            return
        orig, _, art = self.result[self.index]
        for view, img in zip(self.views, (orig, art)):
            view.setPixmap(pixmap(img).scaled(view.width() - 8, view.height() - 8,
                Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))

    def next_frame(self) -> None:
        self.index = (self.index + 1) % len(self.result)
        self.draw()
        self.timer.start(self.delay())

    def toggle(self) -> None:
        if self.timer.isActive():
            self.timer.stop()
            self.play_btn.setText("Играть")
        else:
            self.timer.start(self.delay())
            self.play_btn.setText("Пауза")

    def export(self) -> None:
        if not self.result or self.busy():
            return
        path, chosen = QFileDialog.getSaveFileName(self, "Экспорт", "ascii.png",
            "PNG (*.png);;TXT (*.txt);;HTML (*.html);;GIF (*.gif)")
        if not path:
            return
        if not Path(path).suffix:
            path += "." + chosen.split()[0].lower()
        frames = [r[1] for r in self.result]
        if self.fps.value():
            frames = [replace(f, duration=1000 // self.fps.value()) for f in frames]
        try:
            engine.export(path, frames, self.options)
            self.statusBar().showMessage(f"Сохранено: {path}")
        except Exception as e:
            QMessageBox.warning(self, "Не получилось сохранить", str(e))

    def copy(self) -> None:
        if self.result:
            QApplication.clipboard().setText("\n".join(self.result[self.index][1].lines))

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        self.draw()

    def dragEnterEvent(self, e) -> None:
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e) -> None:
        self.load_path(e.mimeData().urls()[0].toLocalFile())

    def closeEvent(self, e) -> None:
        if self.busy():
            self.worker.requestInterruption()
            self.worker.wait()
        super().closeEvent(e)
