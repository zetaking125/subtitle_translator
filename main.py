import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pdf_translator"))

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QFileDialog, QProgressBar, QComboBox, QFrame, QMessageBox, QLineEdit, QListWidget)
from engines import create_engine
from subtitle_utils import translate_file

HERE = os.path.dirname(os.path.abspath(__file__))


class Worker(QThread):
    progress = pyqtSignal(int, int, str)
    finished_ok = pyqtSignal(int)
    error = pyqtSignal(str)

    def __init__(self, files, out_dir, source, target, engine, config):
        super().__init__()
        self.files = files
        self.out_dir = out_dir
        self.source = source
        self.target = target
        self.engine = engine
        self.config = config

    def run(self):
        eng = create_engine(self.engine, self.source, self.target, self.config)
        done = 0
        try:
            for fp in self.files:
                base = os.path.splitext(os.path.basename(fp))[0]
                out_path = os.path.join(self.out_dir, base + "_" + self.target + ".srt")
                self.progress.emit(done, len(self.files), f"ترجمه {os.path.basename(fp)}...")
                def cb(cur, total):
                    self.progress.emit(done, len(self.files), f"{os.path.basename(fp)} ({cur}/{total})")
                translate_file(fp, out_path, eng, self.source, self.target, progress_callback=cb)
                done += 1
            self.finished_ok.emit(done)
        except Exception as e:
            self.error.emit(str(e))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("مترجم زیرنویس")
        self.resize(760, 600)
        self.files = []
        self.out_dir = os.path.join(HERE, "output")
        os.makedirs(self.out_dir, exist_ok=True)
        self._build_ui()

    def _build_ui(self):
        c = QWidget(); self.setCentralWidget(c)
        root = QVBoxLayout(c)
        root.setContentsMargins(20,20,20,20); root.setSpacing(12)
        h = QLabel("مترجم دسته‌ای زیرنویس (SRT/VTT/ASS...)"); h.setAlignment(Qt.AlignmentFlag.AlignCenter)
        h.setStyleSheet("font-size:18px;font-weight:700;")
        root.addWidget(h)

        btns = QHBoxLayout()
        add_btn = QPushButton("افزودن فایل‌ها")
        add_btn.clicked.connect(self._add)
        clear_btn = QPushButton("پاک کردن لیست")
        clear_btn.clicked.connect(self._clear)
        out_btn = QPushButton("پوشه خروجی")
        out_btn.clicked.connect(self._out)
        btns.addWidget(add_btn); btns.addWidget(clear_btn); btns.addWidget(out_btn)
        root.addLayout(btns)

        self.listw = QListWidget()
        root.addWidget(self.listw, stretch=1)

        row = QHBoxLayout()
        self.src = QComboBox(); self.src.addItems(["auto","en","fa","ar","de","fr","es","ru","tr","zh-CN"]); self.src.setCurrentText("auto")
        self.tgt = QComboBox(); self.tgt.addItems(["fa","en","ar","de","fr","es","ru","tr","zh-CN"]); self.tgt.setCurrentText("fa")
        row.addWidget(QLabel("مبدأ:")); row.addWidget(self.src)
        row.addWidget(QLabel("مقصد:")); row.addWidget(self.tgt)
        root.addLayout(row)

        mode = QHBoxLayout()
        mode.addWidget(QLabel("موتور:"))
        self.mode = QComboBox()
        self.mode.addItem("گوگل (رایگان)","google")
        self.mode.addItem("هوش مصنوعی","ai")
        mode.addWidget(self.mode); mode.addStretch()
        root.addLayout(mode)

        self.ai = QFrame(); self.ai.setVisible(False)
        al = QVBoxLayout(self.ai)
        self.base = QLineEdit("https://text.pollinations.ai/openai"); al.addWidget(self.base)
        self.model = QLineEdit("openai"); al.addWidget(self.model)
        self.key = QLineEdit(); self.key.setEchoMode(QLineEdit.EchoMode.Password); al.addWidget(self.key)
        root.addWidget(self.ai)
        self.mode.currentIndexChanged.connect(lambda: self.ai.setVisible(self.mode.currentData()=="ai"))

        self.btn = QPushButton("ترجمه و ذخیره")
        self.btn.clicked.connect(self._start)
        root.addWidget(self.btn)
        self.prog = QProgressBar(); root.addWidget(self.prog)
        self.status = QLabel("آماده"); root.addWidget(self.status)

    def _add(self):
        fs, _ = QFileDialog.getOpenFileNames(self, "انتخاب زیرنویس", "", "Subtitle Files (*.srt *.vtt *.ass *.ssa *.sbv *.lrc);;All Files (*)")
        for f in fs:
            if f not in self.files:
                self.files.append(f); self.listw.addItem(os.path.basename(f))

    def _clear(self):
        self.files.clear(); self.listw.clear()

    def _out(self):
        d = QFileDialog.getExistingDirectory(self, "پوشه خروجی", self.out_dir)
        if d: self.out_dir = d

    def _start(self):
        if not self.files:
            QMessageBox.warning(self, "خطا", "فایلی انتخاب نشده"); return
        eng = self.mode.currentData()
        config = {}
        if eng == "ai":
            config = {"base_url": self.base.text().strip(), "model": self.model.text().strip(), "api_key": self.key.text().strip()}
        self.btn.setEnabled(False); self.prog.setValue(0)
        self.worker = Worker(self.files, self.out_dir, self.src.currentText(), self.tgt.currentText(), eng, config)
        self.worker.progress.connect(lambda c,t,m: (self.prog.setValue(int(c/t*100) if t else 0), self.status.setText(m)))
        self.worker.finished_ok.connect(self._done)
        self.worker.error.connect(self._err)
        self.worker.start()

    def _done(self, n):
        self.prog.setValue(100); self.status.setText(f"{n} فایل ترجمه شد -> {self.out_dir}")
        self.btn.setEnabled(True)
        QMessageBox.information(self, "موفق", f"{n} فایل در {self.out_dir}")

    def _err(self, m):
        self.status.setText("خطا: "+m); self.btn.setEnabled(True)
        QMessageBox.critical(self, "خطا", m)


def main():
    app = QApplication(sys.argv)
    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    w = MainWindow(); w.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
