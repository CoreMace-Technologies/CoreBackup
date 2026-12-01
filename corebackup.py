"""
CoreBackup - by CoreMace Technologies | CMT Utility Suite
Backs up Desktop, Downloads, Pictures, Documents, Videos and Music.
Requires: Python 3.10+, PySide6.  Icons live in the ./icons folder.
Keep the other .py files from this project in the same folder as this one.
"""
import os
import sys
import shutil
import stat
import time
from datetime import datetime
from pathlib import Path
from string import Template

from PySide6.QtCore import (Qt, QThread, Signal, QTimer, QSettings,
                            QStandardPaths, QSize, QStorageInfo, QUrl, QPoint,
                            QPropertyAnimation, QEasingCurve)
from PySide6.QtGui import (QFont, QGuiApplication, QIcon, QPixmap, QPainter,
                           QColor, QPalette, QDesktopServices, QKeySequence,
                           QShortcut)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication, QWidget, QMainWindow, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QProgressBar, QLineEdit, QFileDialog, QPlainTextEdit,
    QMessageBox, QTreeWidget, QTreeWidgetItem, QHeaderView, QStackedWidget,
    QListWidget, QListWidgetItem, QComboBox, QCheckBox, QSpinBox, QSystemTrayIcon,
    QFrame, QGraphicsOpacityEffect,
)

import core_tools as tools
import prefs
from core_tools import file_hash
from pages import DashboardPage, VerifyPage, DiskToolsPage
from explorer import FileExplorerPage
from formatter import FormatPage, list_drives
from about import AboutPage

APP_NAME = "CoreBackup"
COMPANY = "CoreMace Technologies"
VERSION = "3.0.0"
COPYRIGHT = f"\u00a9 2018-2026 {COMPANY}"

# Light and dark colors, picked to match Windows 11
LIGHT = dict(bg="#f3f3f3", surface="#ffffff", border="#dcdcdc", text="#1b1b1b",
             muted="#6b6b6b", accent="#0067c0", accent_hover="#1975c5",
             accent_text="#ffffff", hover="#ebebeb", ok="#107c10")
DARK = dict(bg="#202020", surface="#2b2b2b", border="#3d3d3d", text="#f3f3f3",
            muted="#a6a6a6", accent="#4cc2ff", accent_hover="#6ccbff",
            accent_text="#000000", hover="#383838", ok="#6ccb5f")
P = LIGHT

TEMP_SUFFIXES = (".tmp", ".temp", ".crdownload", ".part")
TEMP_NAMES = ("thumbs.db", "desktop.ini", ".ds_store")
PAGES = ("Dashboard", "Backup", "File Explorer", "Formatting", "Recovery",
         "Verify Backup", "Disk Tools", "Optional Settings", "Backup Logs",
         "Settings", "About CoreBackup")

SP = QStandardPaths.StandardLocation
FOLDERS = {
    "Desktop": SP.DesktopLocation,
    "Downloads": SP.DownloadLocation,
    "Pictures": SP.PicturesLocation,
    "Documents": SP.DocumentsLocation,
    "Videos": SP.MoviesLocation,
    "Music": SP.MusicLocation,
}


def resource_path(name: str) -> Path:
    """Path to a bundled file, from source or a PyInstaller build."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / name


ICON_DIR = resource_path("icons")


def folder_path(name: str) -> Path:
    return Path(QStandardPaths.writableLocation(FOLDERS[name]))


def load_icon(name: str, color: str, size: int = 18) -> QPixmap:
    """Tinted icon from the icons folder. Blank if the file is missing."""
    dpr = 2
    px = QPixmap(size * dpr, size * dpr)
    px.fill(Qt.GlobalColor.transparent)
    svg, png = ICON_DIR / f"{name}.svg", ICON_DIR / f"{name}.png"
    p = QPainter(px)
    if svg.exists():
        QSvgRenderer(str(svg)).render(p)
    elif png.exists():
        src = QPixmap(str(png)).scaled(
            size * dpr, size * dpr, Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation)
        p.drawPixmap((px.width() - src.width()) // 2,
                     (px.height() - src.height()) // 2, src)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    p.fillRect(px.rect(), QColor(color))
    p.end()
    px.setDevicePixelRatio(dpr)
    return px


def logo_pixmap(height: int):
    """logo.png from the icons folder or beside the script, else None."""
    for f in (ICON_DIR / "logo.png", resource_path("logo.png")):
        if f.exists():
            pm = QPixmap(str(f)).scaledToHeight(
                height * 2, Qt.TransformationMode.SmoothTransformation)
            pm.setDevicePixelRatio(2)
            return pm
    return None


def tinted_logo(filename: str, color: str, height: int):
    """Loads icons/<filename> (white-on-transparent PNG), recolored to `color`."""
    f = ICON_DIR / filename
    if not f.exists():
        return None
    pm = QPixmap(str(f)).scaledToHeight(
        height * 2, Qt.TransformationMode.SmoothTransformation)
    p = QPainter(pm)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    p.fillRect(pm.rect(), QColor(color))
    p.end()
    pm.setDevicePixelRatio(2)
    return pm


def system_is_dark() -> bool:
    try:
        return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except Exception:
        return False


def log_dir() -> Path:
    base = QStandardPaths.writableLocation(SP.AppDataLocation)
    return Path(base) / "logs"


def open_folder(path: Path):
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def is_hidden(path: Path) -> bool:
    if path.name.startswith("."):
        return True
    try:
        attrs = getattr(path.stat(), "st_file_attributes", 0)
    except OSError:
        return False
    return bool(attrs & getattr(stat, "FILE_ATTRIBUTE_HIDDEN", 2))


def make_palette(p: dict) -> QPalette:
    pal = QPalette()
    R = QPalette.ColorRole
    for role, key in ((R.Window, "bg"), (R.WindowText, "text"), (R.Base, "surface"),
                      (R.AlternateBase, "bg"), (R.Text, "text"), (R.Button, "surface"),
                      (R.ButtonText, "text"), (R.ToolTipBase, "surface"),
                      (R.ToolTipText, "text"), (R.Highlight, "accent"),
                      (R.HighlightedText, "accent_text"), (R.PlaceholderText, "muted")):
        pal.setColor(role, QColor(p[key]))
    return pal


def make_style(p: dict) -> str:
    return Template("""
QMainWindow, #root { background: $bg; }
#title { font-size: 20px; font-weight: 600; }
#heading { font-size: 14px; font-weight: 600; }
#muted { color: $muted; }
QTreeWidget { background: $surface; border: 1px solid $border; border-radius: 4px;
    outline: 0; }
QHeaderView::section { background: $surface; color: $muted; border: none;
    border-bottom: 1px solid $border; padding: 7px 8px; font-weight: 500; }
QLineEdit { background: $surface; border: 1px solid $border; border-radius: 4px;
    padding: 6px 8px; selection-background-color: $accent; }
QLineEdit:focus { border: 1px solid $accent; }
QPushButton { background: $surface; border: 1px solid $border; border-radius: 4px;
    padding: 6px 16px; }
QPushButton:hover { background: $hover; }
QPushButton:disabled { color: $muted; background: $bg; }
QPushButton#primary { background: $accent; color: $accent_text; border: 1px solid $accent;
    font-weight: 600; padding: 6px 22px; }
QPushButton#primary:hover { background: $accent_hover; border-color: $accent_hover; }
QPushButton#primary:disabled { background: $border; border-color: $border; color: $muted; }
QPushButton#text { background: transparent; border: none; color: $accent; padding: 4px 8px; }
QPushButton#text:hover { background: $hover; }
QProgressBar { border: none; background: $border; border-radius: 3px; }
QProgressBar::chunk { background: $accent; border-radius: 3px; }
#sidebar { background: $surface; border-right: 1px solid $border; }
#brand { font-size: 15px; font-weight: 600; }
#navgroup { color: $muted; font-size: 12px; padding-left: 10px; }
QPushButton#nav { text-align: left; background: transparent; border: none;
    border-radius: 4px; padding: 0 8px 0 14px; color: $text; }
QPushButton#nav:hover { background: $hover; }
QPushButton#nav:checked { background: $hover; font-weight: 600; }
#indicator { background: $accent; border-radius: 1px; }
QListWidget#files { background: $surface; border: 1px solid $border; border-radius: 4px;
    outline: 0; }
#section { font-size: 13px; font-weight: 600; padding-top: 12px;
    border-bottom: 1px solid $border; padding-bottom: 5px; }
#settingsBody { background: $bg; }
QScrollArea { background: $bg; }
QPushButton#tool { padding: 5px 10px; }
QTextBrowser { background: $surface; border: none; padding: 8px; }
QTreeView { background: $surface; border: 1px solid $border; border-radius: 4px;
    outline: 0; }
QTreeView::item { padding: 3px 0; }
QTreeView::item:selected { background: $accent; color: $accent_text; }
QTabWidget::pane { border: 1px solid $border; border-radius: 4px; }
QTabBar::tab { padding: 7px 16px; border: none; color: $muted; }
QTabBar::tab:selected { color: $text; border-bottom: 2px solid $accent; }
QSpinBox { background: $surface; border: 1px solid $border; border-radius: 4px;
    padding: 4px 8px; }
QComboBox { background: $surface; border: 1px solid $border; border-radius: 4px;
    padding: 5px 8px; }
QPlainTextEdit { background: $surface; border: 1px solid $border; border-radius: 4px;
    font-family: Consolas, 'Cascadia Mono', monospace; font-size: 12px; padding: 4px; }
""").substitute(p)


class BackupWorker(QThread):
    progress = Signal(int, int)
    stage = Signal(str)
    log = Signal(str)
    finished_summary = Signal(int, int, int, bool)  # copied, skipped, failed, cancelled

    def __init__(self, sources: dict, dest: Path, options: dict = None):
        super().__init__()
        self.sources, self.dest = sources, dest
        self.options = options or {}
        self._cancel = False
        self.paused = False
        self.error = ""  # set when the backup can't go ahead

    def cancel(self):
        self._cancel = True

    @staticmethod
    def _unchanged(src: Path, dst: Path) -> bool:
        try:
            if not dst.exists():
                return False
            s, d = src.stat(), dst.stat()
            return s.st_size == d.st_size and abs(s.st_mtime - d.st_mtime) < 2
        except OSError:
            return False

    def _excluded(self, path: Path) -> bool:
        name = path.name.lower()
        opts = self.options
        if opts.get("skip_hidden") and is_hidden(path):
            return True
        if path.is_dir():
            return name in opts.get("exclude_dirs", ())
        if opts.get("skip_temp") and (
                name in TEMP_NAMES or name.startswith("~$")
                or name.endswith(TEMP_SUFFIXES)):
            return True
        if path.suffix.lower() in opts.get("extensions", ()):
            return True
        try:
            info = path.stat()
        except OSError:
            return False  # reported as a failure when copying
        if opts.get("max_mb") and info.st_size > opts["max_mb"] * 1024 * 1024:
            return True
        if opts.get("skip_empty") and info.st_size == 0:
            return True
        days = opts.get("newer_days")
        return bool(days) and info.st_mtime < time.time() - days * 86400

    def _copy(self, file: Path, target: Path):
        for attempt in range(self.options.get("retries", 0) + 1):
            try:
                shutil.copy2(file, target)
                if self.options.get("verify") and file_hash(file) != file_hash(target):
                    target.unlink()
                    raise OSError("copy did not match the original")
                return
            except OSError:
                if attempt >= self.options.get("retries", 0) or self._cancel:
                    raise
                time.sleep(0.5)

    def run(self):
        root = self.dest / APP_NAME
        root_resolved = root.resolve() if root.exists() else root
        copied = skipped = failed = 0
        jobs = []
        excluded = 0

        self.log.emit("Scanning files...")
        for name, src in self.sources.items():
            for dirpath, dirnames, filenames in os.walk(src):
                if self._cancel:
                    break
                dirnames[:] = [d for d in dirnames
                               if Path(dirpath, d).resolve() != root_resolved
                              and not self._excluded(Path(dirpath, d))]
                for f in filenames:
                    if self._excluded(Path(dirpath, f)):
                        excluded += 1
                    else:
                        jobs.append((name, src, Path(dirpath, f)))
            if self._cancel:
                break

        total = len(jobs)
        self.log.emit(f"Found {total:,} files.")
        if excluded:
            self.log.emit(f"Left out {excluded:,} files because of your options.")

        pending, needed = {}, 0
        for name, src, file in jobs:
            if self._cancel:
                break
            try:
                target = root / name / file.relative_to(src)
                if not self._unchanged(file, target):
                    size = file.stat().st_size
                    # replacing a file only needs the difference, unless it is kept
                    if target.is_file() and not self.options.get("versions"):
                        size -= target.stat().st_size
                    pending[name] = pending.get(name, 0) + 1
                    needed += size
            except OSError:
                pass
        needed = max(needed, 0)
        self.log.emit(f"To copy: {sum(pending.values()):,} files, "
                      f"{tools.human_size(needed)}")
        if self.options.get("dry_run"):
            for name, count in pending.items():
                self.log.emit(f"    {name}: {count:,} files")
            self.finished_summary.emit(sum(pending.values()), total - sum(pending.values()),
                                       0, self._cancel)
            return
        try:
            probe = self.dest
            while not probe.exists() and probe != probe.parent:
                probe = probe.parent
            free = shutil.disk_usage(probe).free
        except OSError:
            free = None
        if free is not None and needed > free:
            self.error = (f"Not enough space. {tools.human_size(needed)} needed, "
                          f"{tools.human_size(free)} free.")
            self.finished_summary.emit(0, 0, 0, False)
            return
        try:
            custom = {n: p for n, p in self.sources.items() if n.startswith("Custom/")}
            tools.write_manifest(root, custom)
        except OSError as e:
            self.error = f"Can't write to the destination: {e}"
            self.finished_summary.emit(0, 0, 0, False)
            return
        stamp = f"{datetime.now():%Y-%m-%d_%H-%M-%S}"
        self.progress.emit(0, max(total, 1))
        current = None

        for i, (name, src, file) in enumerate(jobs, 1):
            while self.paused and not self._cancel:
                time.sleep(0.1)
            if self._cancel:
                break
            if name != current:
                current = name
                self.stage.emit(name)
                self.log.emit(f"Backing up {name}")
            try:
                target = root / name / file.relative_to(src)
                if self._unchanged(file, target):
                    skipped += 1
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if self.options.get("versions") and target.is_file():
                        old = (root / tools.VERSIONS_DIR / stamp
                               / target.relative_to(root))
                        old.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(target, old)
                    self._copy(file, target)
                    copied += 1
            except Exception as e:
                failed += 1
                self.log.emit(f"Failed: {file.name} ({e.__class__.__name__})")
                limit = self.options.get("max_errors")
                if limit and failed >= limit:
                    self.error = (f"Backup stopped after {failed:,} failed files. "
                                  f"{copied:,} files were copied.")
                    break
            if i % 10 == 0 or i == total:
                self.progress.emit(i, total)

        if not (self._cancel or self.error or failed):
            removed = tools.prune_versions(root, self.options.get("version_days", 0))
            if removed:
                self.log.emit(f"Removed {removed} old version folder(s).")
        self.finished_summary.emit(copied, skipped, failed, self._cancel)


class RestoreWorker(QThread):
    progress = Signal(int, int)
    log = Signal(str)
    finished_summary = Signal(int, int, int, bool)  # restored, skipped, failed, cancelled

    def __init__(self, jobs: list, replace: bool):
        super().__init__()
        self.jobs, self.replace = jobs, replace  # jobs: (backup folder, target folder)
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        restored = skipped = failed = 0
        files = []
        self.log.emit("Reading the backup...")
        for src, dst in self.jobs:
            for dirpath, _, filenames in os.walk(src):
                if self._cancel:
                    break
                for f in filenames:
                    file = Path(dirpath, f)
                    files.append((file, dst / file.relative_to(src)))

        total = len(files)
        self.log.emit(f"Found {total:,} files to restore.")
        self.progress.emit(0, max(total, 1))
        for i, (file, target) in enumerate(files, 1):
            if self._cancel:
                break
            try:
                if target.exists() and (not self.replace
                                        or BackupWorker._unchanged(file, target)):
                    skipped += 1
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(file, target)
                    restored += 1
            except Exception as e:
                failed += 1
                self.log.emit(f"Failed: {file.name} ({e.__class__.__name__})")
            if i % 10 == 0 or i == total:
                self.progress.emit(i, total)

        self.finished_summary.emit(restored, skipped, failed, self._cancel)


# ---- animation helpers -----------------------------------------------------
def fade_in(w, ms: int = 300):
    w.setWindowOpacity(0.0)
    a = QPropertyAnimation(w, b"windowOpacity", w)
    a.setDuration(ms)
    a.setStartValue(0.0)
    a.setEndValue(1.0)
    a.setEasingCurve(QEasingCurve.Type.OutCubic)
    a.start()
    w._fade = a


class SmoothBar(QProgressBar):
    """Progress bar whose value glides instead of jumping."""

    def __init__(self):
        super().__init__()
        self._glide = QPropertyAnimation(self, b"value", self)
        self._glide.setDuration(260)
        self._glide.setEasingCurve(QEasingCurve.Type.OutCubic)

    def glide(self, value: int):
        self._glide.stop()
        self._glide.setStartValue(self.value())
        self._glide.setEndValue(value)
        self._glide.start()

    def reset_now(self):
        self._glide.stop()
        self.setMaximum(100)
        self.setValue(0)


class FadeStack(QStackedWidget):
    """Stacked pages that cross-fade when you switch."""

    def __init__(self):
        super().__init__()
        self._anim = None

    def fade_to(self, index: int):
        if index == self.currentIndex():
            return
        if self._anim:
            self._anim.stop()
        for k in range(self.count()):
            self.widget(k).setGraphicsEffect(None)
        self.setCurrentIndex(index)
        if not self.isVisible():          # first load: no animation
            return
        page = self.widget(index)
        effect = QGraphicsOpacityEffect(page)
        effect.setOpacity(0.0)
        page.setGraphicsEffect(effect)
        a = QPropertyAnimation(effect, b"opacity", self)
        a.setDuration(220)
        a.setStartValue(0.0)
        a.setEndValue(1.0)
        a.setEasingCurve(QEasingCurve.Type.OutCubic)
        a.finished.connect(lambda: page.setGraphicsEffect(None))
        a.start()
        self._anim = a


# ---- sidebar ---------------------------------------------------------------
# Groups are only for display. Rows still follow the PAGES order.
NAV_GROUPS = (
    (None, ("Dashboard", "Backup")),
    ("Tools", ("File Explorer", "Formatting", "Recovery", "Verify Backup",
               "Disk Tools")),
    ("App", ("Optional Settings", "Backup Logs", "Settings", "About CoreBackup")),
)
NAV_ICONS = {
    "Dashboard": "home", "Backup": "shield", "File Explorer": "browse",
    "Formatting": "hard-drive", "Recovery": "restore", "Verify Backup": "check-circle",
    "Disk Tools": "database", "Optional Settings": "sliders",
    "Backup Logs": "terminal", "Settings": "settings", "About CoreBackup": "info",
}
NAV_LABELS = {"Optional Settings": "Options", "About CoreBackup": "About"}


class NavButton(QPushButton):
    def __init__(self, icon_name: str, text: str):
        super().__init__("  " + text)
        self.icon_name = icon_name
        self.setObjectName("nav")
        self.setCheckable(True)
        self.setFixedHeight(34)
        self.setIconSize(QSize(18, 18))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggled.connect(lambda _: self.refresh_icon())
        self.refresh_icon()

    def nextCheckState(self):          # clicking the open page keeps it selected
        self.setChecked(True)

    def refresh_icon(self):
        color = P["accent"] if self.isChecked() else P["text"]
        self.setIcon(QIcon(load_icon(self.icon_name, color, 18)))


class Sidebar(QFrame):
    """Navigation panel. Offers the same calls the old list widget did:
    currentRowChanged, setCurrentRow, currentRow and count."""
    currentRowChanged = Signal(int)

    def __init__(self):
        super().__init__()
        self.setObjectName("sidebar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.row = -1
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 18, 8, 14)
        lay.setSpacing(2)

        brand = QHBoxLayout()
        brand.setContentsMargins(8, 0, 0, 0)
        brand.setSpacing(10)
        pm = logo_pixmap(24)
        if pm is None:
            pm = load_icon("shield", P["accent"], 22)
        mark = QLabel()
        mark.setPixmap(pm)
        name = QLabel(APP_NAME)
        name.setObjectName("brand")
        brand.addWidget(mark)
        brand.addWidget(name)
        brand.addStretch()
        lay.addLayout(brand)
        lay.addSpacing(14)

        self.buttons = [None] * len(PAGES)

        def add(page: str):
            i = PAGES.index(page)
            b = NavButton(NAV_ICONS.get(page, "folder"), NAV_LABELS.get(page, page))
            b.clicked.connect(lambda _=False, i=i: self.pick(i))
            self.buttons[i] = b
            lay.addWidget(b)

        for title, pages in NAV_GROUPS:
            if title:
                lay.addSpacing(10)
                label = QLabel(title)
                label.setObjectName("navgroup")
                lay.addWidget(label)
                lay.addSpacing(2)
            for page in pages:
                add(page)
        for page in PAGES:                 # anything not grouped still gets a button
            if self.buttons[PAGES.index(page)] is None:
                add(page)
        lay.addStretch()

        cmt = tinted_logo("cmt_logo.png", P["muted"], 14)
        if cmt is not None:
            c = QLabel()
            c.setPixmap(cmt)
            lay.addWidget(c)
            lay.addSpacing(4)
        ver = QLabel(f"Version {VERSION}")
        ver.setObjectName("muted")
        lay.addWidget(ver)

        self.indicator = QFrame(self)
        self.indicator.setObjectName("indicator")
        self.indicator.setFixedSize(3, 16)
        self.indicator.hide()
        self._anim = QPropertyAnimation(self.indicator, b"pos", self)
        self._anim.setDuration(240)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def pick(self, index: int):
        self.buttons[index].setChecked(True)
        self.setCurrentRow(index)

    def count(self) -> int:
        return len(self.buttons)

    def currentRow(self) -> int:
        return self.row

    def setCurrentRow(self, index: int):
        if index == self.row or not 0 <= index < len(self.buttons):
            return
        self.row = index
        for j, b in enumerate(self.buttons):
            b.setChecked(j == index)
        self.place(index, animate=True)
        self.currentRowChanged.emit(index)

    def place(self, index: int, animate: bool):
        b = self.buttons[index]
        target = QPoint(b.x() + 3, b.y() + (b.height() - 16) // 2)
        self.indicator.show()
        if animate and self.isVisible():
            self._anim.stop()
            self._anim.setStartValue(self.indicator.pos())
            self._anim.setEndValue(target)
            self._anim.start()
        else:
            self.indicator.move(target)
        self.indicator.raise_()

    def showEvent(self, e):
        super().showEvent(e)
        QTimer.singleShot(0, lambda: self.row >= 0 and self.place(self.row, False))


class Splash(QWidget):
    """Runs the startup steps and reports each one as it really happens."""
    ready = Signal(list)

    def __init__(self, minimum_seconds: float):
        super().__init__()
        self.minimum = minimum_seconds
        self.setObjectName("splash")
        self.setWindowFlags(Qt.WindowType.SplashScreen
                            | Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"#splash {{ background: {P['bg']}; "
                           f"border: 1px solid {P['border']}; }}")
        self.setFixedSize(540, 300)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(36, 30, 36, 26)
        outer.setSpacing(0)

        pm = logo_pixmap(40)
        if pm:
            logo = QLabel()
            logo.setPixmap(pm)
            outer.addWidget(logo, 0, Qt.AlignmentFlag.AlignLeft)
        outer.addStretch()

        name = QLabel(APP_NAME)
        name.setStyleSheet("font-size: 30px; font-weight: 600;")
        ver = QLabel(f"Version {VERSION}")
        ver.setObjectName("muted")
        copy = QLabel(COPYRIGHT)
        copy.setObjectName("muted")
        outer.addWidget(name)
        outer.addSpacing(2)
        outer.addWidget(ver)
        outer.addWidget(copy)
        outer.addSpacing(30)

        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        outer.addWidget(self.bar)
        outer.addSpacing(10)

        bottom = QHBoxLayout()
        self.status = QLabel("Starting...")
        self.status.setObjectName("muted")
        bottom.addWidget(self.status, 0, Qt.AlignmentFlag.AlignBottom)
        bottom.addStretch()
        cmt = tinted_logo("cmt_logo.png", P["text"], 20)
        if cmt:
            cmt_label = QLabel()
            cmt_label.setPixmap(cmt)
            bottom.addWidget(cmt_label, 0, Qt.AlignmentFlag.AlignBottom
                             | Qt.AlignmentFlag.AlignRight)
        outer.addLayout(bottom)

        self.steps, self.results = [], []
        self.started = 0.0

    def begin(self, steps: list):
        """steps: (message, function returning (ok, detail))."""
        self.steps = steps
        screen = QGuiApplication.primaryScreen().availableGeometry()
        self.move(screen.center() - self.rect().center())
        self.show()
        fade_in(self, 300)
        self.started = time.monotonic()
        QTimer.singleShot(150, self.announce)

    def fade_close(self):
        a = QPropertyAnimation(self, b"windowOpacity", self)
        a.setDuration(280)
        a.setStartValue(1.0)
        a.setEndValue(0.0)
        a.setEasingCurve(QEasingCurve.Type.InCubic)
        a.finished.connect(self.close)
        a.start()
        self._fade_out = a

    def announce(self):
        index = len(self.results)
        self.status.setText(f"{self.steps[index][0]}...")
        # give the text a moment to paint before the work begins
        QTimer.singleShot(60, self.perform)

    def perform(self):
        name, action = self.steps[len(self.results)]
        self.results.append(run_step(name, action))
        done = len(self.results)
        self.bar.setValue(int(done * 1000 / len(self.steps)))
        _, ok, detail = self.results[-1]
        self.status.setText(f"{name}: {detail}" if ok else f"{name} failed")
        if done < len(self.steps):
            due = self.started + self.minimum * done / len(self.steps)
            delay = max(int((due - time.monotonic()) * 1000), 120)
            QTimer.singleShot(delay, self.announce)
        else:
            problems = sum(not ok for _, ok, _ in self.results)
            self.status.setText(f"Finished with {problems} problem(s)" if problems
                                else f"All {done} checks passed")
            QTimer.singleShot(900, lambda: self.ready.emit(self.results))


def run_step(name, action):
    try:
        ok, detail = action()
    except Exception as e:
        ok, detail = False, f"{e.__class__.__name__}: {e}"
    return name, ok, detail


class MainWindow(QMainWindow):
    LOG_H = 150

    def __init__(self, settings: QSettings):
        super().__init__()
        self.settings = settings
        self.worker = None
        self.restorer = None
        self.run_lines = None
        self.run_kind = ""
        self.current = None
        self.items = {}
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(1000, 640)
        self.resize(1160, 740)
        self.tray = None

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        shell = QHBoxLayout(root)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)
        self.sidebar = Sidebar()
        self.sidebar.setFixedWidth(prefs.get(settings, "sidebar_width"))
        self.pages = FadeStack()
        shell.addWidget(self.sidebar)
        shell.addWidget(self.pages, 1)

        backup_page = QWidget()
        outer = QVBoxLayout(backup_page)
        outer.setContentsMargins(24, 20, 24, 16)
        outer.setSpacing(12)

        # header
        head = QHBoxLayout()
        head.setSpacing(12)
        tb = QVBoxLayout()
        tb.setSpacing(0)
        title = QLabel(APP_NAME)
        title.setObjectName("title")
        sub = QLabel("Choose the folders to back up and where to save them.")
        sub.setObjectName("muted")
        tb.addWidget(title)
        tb.addWidget(sub)
        head.addLayout(tb)
        head.addStretch()
        outer.addLayout(head)
        outer.addSpacing(4)

        # folder list
        lh = QHBoxLayout()
        h = QLabel("Folders to back up")
        h.setObjectName("heading")
        lh.addWidget(h)
        lh.addStretch()
        self.add_btn = QPushButton("Add folder...")
        self.remove_btn = QPushButton("Remove added")
        for b, slot in ((self.add_btn, self.add_folder),
                        (self.remove_btn, self.remove_folder)):
            b.setObjectName("text")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, f=slot: f())
            lh.addWidget(b)
        for text, state in (("Select all", True), ("Select none", False)):
            b = QPushButton(text)
            b.setObjectName("text")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, s=state: self.set_all(s))
            lh.addWidget(b)
        outer.addLayout(lh)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Folder", "Location", "Status"])
        self.tree.setRootIsDecorated(False)
        self.tree.setIndentation(0)
        self.tree.setSelectionMode(QTreeWidget.SelectionMode.SingleSelection)
        self.tree.setIconSize(QSize(18, 18))
        self.tree.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        hdr = self.tree.header()
        hdr.setStretchLastSection(False)
        hdr.setSectionsMovable(False)
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.tree.setColumnWidth(0, 190)
        self.tree.setColumnWidth(2, 110)
        for n in FOLDERS:
            it = QTreeWidgetItem([n, str(folder_path(n)), ""])
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            on = self.saved_check(n)
            it.setCheckState(0, Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
            it.setIcon(0, QIcon(load_icon(n.lower(), P["text"], 18)))
            it.setForeground(1, QColor(P["muted"]))
            it.setSizeHint(0, QSize(0, prefs.get(settings, "row_height")))
            self.tree.addTopLevelItem(it)
            self.items[n] = it
        for path in self.custom_paths():
            self.add_folder_item(path)
        outer.addWidget(self.tree, 1)
        outer.addSpacing(4)

        # destination
        dh = QHBoxLayout()
        dl = QLabel("Save backup to")
        dl.setObjectName("heading")
        self.free = QLabel("")
        self.free.setObjectName("muted")
        dh.addWidget(dl)
        dh.addStretch()
        dh.addWidget(self.free)
        outer.addLayout(dh)

        dr = QHBoxLayout()
        dr.setSpacing(8)
        self.dest = QLineEdit(str(self.settings.value("destination", "")))
        self.dest.setPlaceholderText("Folder or drive, for example an external disk")
        self.dest.textChanged.connect(self.update_free)
        self.browse = QPushButton("Browse...")
        self.browse.clicked.connect(self.pick_dest)
        dr.addWidget(self.dest, 1)
        dr.addWidget(self.browse)
        outer.addLayout(dr)
        outer.addSpacing(4)

        # progress
        self.bar = SmoothBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        outer.addWidget(self.bar)
        pr = QHBoxLayout()
        self.state = QLabel("Ready")
        self.count = QLabel("")
        self.count.setObjectName("muted")
        pr.addWidget(self.state)
        pr.addStretch()
        pr.addWidget(self.count)
        outer.addLayout(pr)

        # buttons
        br = QHBoxLayout()
        br.setSpacing(8)
        self.details = QPushButton("Show details")
        self.details.setObjectName("text")
        self.details.setCursor(Qt.CursorShape.PointingHandCursor)
        self.details.clicked.connect(self.toggle_log)
        self.start_btn = QPushButton("Start backup")
        self.start_btn.setObjectName("primary")
        self.start_btn.setDefault(True)
        self.start_btn.clicked.connect(self.start_backup)
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self.cancel_backup)
        self.preview_btn = QPushButton("Preview")
        self.preview_btn.clicked.connect(lambda _=False: self.start_backup(preview=True))
        self.pause_btn = QPushButton("Pause")
        self.pause_btn.setEnabled(False)
        self.pause_btn.clicked.connect(self.toggle_pause)
        br.addWidget(self.details)
        br.addStretch()
        br.addWidget(self.preview_btn)
        br.addWidget(self.start_btn)
        br.addWidget(self.pause_btn)
        br.addWidget(self.cancel_btn)
        outer.addLayout(br)

        self.logbox = QPlainTextEdit()
        self.logbox.setReadOnly(True)
        self.logbox.setMaximumHeight(0)
        outer.addWidget(self.logbox)
        self._log_open = False
        self._log_anim = None

        self.placeholders = {}
        for name in PAGES:
            self.placeholders[name] = backup_page if name == "Backup" else QWidget()
            self.pages.addWidget(self.placeholders[name])

    def page_builders(self) -> list:
        """(page name, function that creates it), in startup order."""
        def make(attribute, factory):
            def build():
                widget = factory()
                setattr(self, attribute, widget)
                return widget
            return build

        return [
            ("Dashboard", make("dashboard", lambda: DashboardPage(self))),
            ("File Explorer", make("browser", lambda: FileExplorerPage(self))),
            ("Formatting", make("formatting",
                                lambda: FormatPage(self, resource_path("")))),
            ("Recovery", self.build_recovery),
            ("Verify Backup", make("verifier", lambda: VerifyPage(self))),
            ("Disk Tools", make("disk_tools", lambda: DiskToolsPage(self))),
            ("Optional Settings", self.build_options),
            ("Backup Logs", self.build_logs),
            ("Settings", make("settings_page", lambda: prefs.SettingsPage(self))),
            ("About CoreBackup", lambda: AboutPage(
                APP_NAME, VERSION, COPYRIGHT, logo_pixmap(40),
                tinted_logo("cmt_logo.png", P["text"], 22))),
        ]

    def build_page(self, name, builder):
        widget = builder()
        index = PAGES.index(name)
        old = self.placeholders[name]
        self.pages.removeWidget(old)
        old.deleteLater()
        self.pages.insertWidget(index, widget)
        self.placeholders[name] = widget
        return True, "Loaded"

    def finish_setup(self, results: list):
        self.sidebar.currentRowChanged.connect(self.show_page)
        start = prefs.get(self.settings, "start_page")
        self.go_to(start if start in PAGES else "Dashboard")
        for number in range(1, 10):
            shortcut = QShortcut(QKeySequence(f"Ctrl+{number}"), self)
            shortcut.activated.connect(
                lambda row=number - 1: self.sidebar.setCurrentRow(row))
        if prefs.get(self.settings, "always_on_top"):
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        geometry = self.settings.value("geometry")
        if geometry and prefs.get(self.settings, "remember_window"):
            self.restoreGeometry(geometry)
        self.write_log(f"{APP_NAME} {VERSION} started")
        for name, ok, detail in results:
            self.write_log(f"{name}: {detail}" + ("" if ok else "  (check this)"))
        self.update_free()

    # ---- pages ----
    def new_page(self, title, subtitle):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 20, 24, 16)
        layout.setSpacing(10)
        t = QLabel(title)
        t.setObjectName("title")
        s = QLabel(subtitle)
        s.setObjectName("muted")
        s.setWordWrap(True)
        layout.addWidget(t)
        layout.addWidget(s)
        layout.addSpacing(8)
        return page, layout

    @staticmethod
    def heading(text):
        label = QLabel(text)
        label.setObjectName("heading")
        return label

    @staticmethod
    def button(text, slot, primary=False):
        b = QPushButton(text)
        if primary:
            b.setObjectName("primary")
        b.clicked.connect(lambda _=False: slot())
        return b

    def show_page(self, index):
        self.pages.fade_to(index)
        name = PAGES[index]
        if name == "Dashboard":
            self.dashboard.refresh()
        elif name == "File Explorer":
            self.browser.refresh()
        elif name == "Verify Backup":
            self.verifier.refresh()
        elif name == "Formatting":
            self.formatting.refresh()
        elif name == "Recovery":
            if not self.restore_src.text():
                self.restore_src.setText(self.dest.text())
            self.scan_backup()
        elif name == "Backup Logs":
            self.refresh_logs()

    # ---- recovery ----
    def build_recovery(self):
        page, layout = self.new_page(
            "Recovery", "Restore files from a CoreBackup backup.")
        layout.addWidget(self.heading("Backup location"))
        row = QHBoxLayout()
        self.restore_src = QLineEdit()
        self.restore_src.setPlaceholderText("The folder or drive you backed up to")
        self.restore_src.editingFinished.connect(self.scan_backup)
        self.restore_browse = self.button("Browse...", self.pick_restore_src)
        row.addWidget(self.restore_src, 1)
        row.addWidget(self.restore_browse)
        layout.addLayout(row)

        layout.addWidget(self.heading("Folders to restore"))
        self.restore_list = QListWidget()
        self.restore_list.setObjectName("files")
        layout.addWidget(self.restore_list, 1)

        layout.addWidget(self.heading("Restore to"))
        self.restore_mode = QComboBox()
        self.restore_mode.addItems(["Original folders", "A different folder..."])
        layout.addWidget(self.restore_mode)
        self.replace_box = QCheckBox("Replace files that already exist")
        layout.addWidget(self.replace_box)

        self.restore_bar = SmoothBar()
        self.restore_bar.setTextVisible(False)
        self.restore_bar.setFixedHeight(6)
        layout.addWidget(self.restore_bar)
        row = QHBoxLayout()
        self.restore_state = QLabel("Ready")
        self.restore_state.setWordWrap(True)
        self.restore_btn = self.button("Restore", self.start_restore, True)
        self.restore_cancel = self.button("Cancel", self.cancel_restore)
        self.restore_cancel.setEnabled(False)
        row.addWidget(self.restore_state, 1)
        row.addWidget(self.restore_btn)
        row.addWidget(self.restore_cancel)
        layout.addLayout(row)
        return page

    def pick_restore_src(self):
        d = QFileDialog.getExistingDirectory(self, "Choose backup location",
                                             self.restore_src.text())
        if d:
            self.restore_src.setText(d)
            self.scan_backup()

    def backup_root(self):
        text = self.restore_src.text().strip()
        if not text:
            return None
        p = Path(text)
        return p / APP_NAME if (p / APP_NAME).is_dir() else p

    def scan_backup(self):
        if self.restorer and self.restorer.isRunning():
            return
        self.restore_list.clear()
        root = self.backup_root()
        for n, backup, original in self.backup_pairs(root) if root else []:
            text = f"{n}   (from {original})" if n.startswith("Custom/") else n
            it = QListWidgetItem(text)
            it.setData(Qt.ItemDataRole.UserRole, (n, str(original)))
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked)
            self.restore_list.addItem(it)
        found = self.restore_list.count() > 0
        self.restore_btn.setEnabled(found)
        self.restore_state.setText("Ready" if found else "No backup found at this location")

    def start_restore(self):
        if self.busy():
            return QMessageBox.warning(self, APP_NAME, "Wait for the current task to finish.")
        root = self.backup_root()
        items = [self.restore_list.item(i) for i in range(self.restore_list.count())]
        chosen = [it.data(Qt.ItemDataRole.UserRole) for it in items
                  if it.checkState() == Qt.CheckState.Checked]
        if not root or not chosen:
            return QMessageBox.warning(self, APP_NAME, "Select at least one folder to restore.")
        other = None
        if self.restore_mode.currentIndex() == 1:
            d = QFileDialog.getExistingDirectory(self, "Restore into")
            if not d:
                return
            other = Path(d)
        replace = self.replace_box.isChecked()
        if replace:
            answer = QMessageBox.question(
                self, APP_NAME, "Files that differ from the backup will be overwritten. "
                                "Continue?")
            if answer != QMessageBox.StandardButton.Yes:
                return
        jobs = [(root / n, other / n if other else Path(original))
                for n, original in chosen]
        self.begin_run("Restore")
        self.set_busy(True)
        self.restore_cancel.setEnabled(True)
        self.restore_bar.reset_now()
        self.restore_state.setText("Reading the backup...")
        self.restorer = RestoreWorker(jobs, replace)
        self.restorer.log.connect(self.write_log)
        self.restorer.progress.connect(self.on_restore_progress)
        self.restorer.finished_summary.connect(self.on_restore_done)
        self.restorer.start()

    def cancel_restore(self):
        if self.restorer:
            self.restorer.cancel()
            self.restore_state.setText("Cancelling...")

    def on_restore_progress(self, done, total):
        if self.restore_bar.maximum() != total:
            self.restore_bar.setMaximum(total)
        self.restore_bar.glide(done)
        self.restore_state.setText(f"Restoring {done:,} of {total:,} files")

    def on_restore_done(self, restored, skipped, failed, cancelled):
        verdict = "Restore cancelled" if cancelled else "Restore complete"
        msg = f"{verdict}: {restored:,} restored, {skipped:,} skipped, {failed:,} failed"
        self.restore_state.setText(msg)
        self.write_log(msg)
        self.end_run()
        self.task_finished()
        self.set_busy(False)
        self.restore_cancel.setEnabled(False)
        if not cancelled:
            self.restore_bar.glide(self.restore_bar.maximum())

    # ---- optional settings ----
    def check_option(self, layout, text, key, default=False):
        box = QCheckBox(text)
        box.setChecked(self.settings.value(key, default, type=bool))
        box.toggled.connect(lambda on, k=key: self.settings.setValue(k, on))
        layout.addWidget(box)
        return box

    def build_options(self):
        page, layout = self.new_page(
            "Optional Settings", "Extra choices for your next backup.")
        self.option_boxes = [
            self.check_option(layout, "Skip hidden files and folders", "skip_hidden"),
            self.check_option(layout, "Skip temporary and system clutter files", "skip_temp"),
            self.check_option(layout, "Verify each file after copying (slower)", "verify"),
            self.check_option(layout, "Keep the previous version of changed files",
                              "versions"),
            self.check_option(layout, "Open the backup folder when finished", "open_after"),
        ]
        note = QLabel("Previous versions are saved in the _versions folder inside "
                      "your backup and use extra space.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addSpacing(8)
        layout.addWidget(self.heading("File types to leave out"))
        self.ext_edit = QLineEdit(str(self.settings.value("extensions", "")))
        self.ext_edit.setPlaceholderText("For example: .iso, .mp4")
        self.ext_edit.textChanged.connect(
            lambda t: self.settings.setValue("extensions", t))
        layout.addWidget(self.ext_edit)
        layout.addStretch()
        return page

    def backup_options(self):
        opts = {k: self.settings.value(k, False, type=bool)
                for k in ("skip_hidden", "skip_temp", "verify", "versions")}
        parts = self.ext_edit.text().replace(";", ",").split(",")
        cleaned = (p.strip().lower().lstrip("*.") for p in parts)
        opts["extensions"] = tuple("." + p for p in cleaned if p)
        folders = prefs.get(self.settings, "exclude_dirs").split(",")
        opts["exclude_dirs"] = tuple(f.strip().lower() for f in folders if f.strip())
        opts["max_mb"] = prefs.get(self.settings, "max_file_mb")
        for key in ("newer_days", "skip_empty", "retries", "max_errors", "version_days"):
            opts[key] = prefs.get(self.settings, key)
        return opts

    # ---- backup logs ----
    def build_logs(self):
        page, layout = self.new_page(
            "Backup Logs", "A record of each backup and restore.")
        row = QHBoxLayout()
        self.log_list = QListWidget()
        self.log_list.setObjectName("files")
        self.log_list.setFixedWidth(230)
        self.log_list.currentTextChanged.connect(self.show_log_file)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        row.addWidget(self.log_list)
        row.addWidget(self.log_view, 1)
        self.log_search = QLineEdit()
        self.log_search.setPlaceholderText("Filter the selected log, for example: Failed")
        self.log_search.textChanged.connect(
            lambda _: self.show_log_file(
                self.log_list.currentItem().text() if self.log_list.currentItem() else ""))
        layout.addWidget(self.log_search)
        layout.addLayout(row, 1)
        row = QHBoxLayout()
        row.addWidget(self.button("Open log folder", self.open_logs))
        row.addStretch()
        row.addWidget(self.button("Export...", self.export_log))
        row.addWidget(self.button("Delete selected", self.delete_log))
        layout.addLayout(row)
        return page

    def refresh_logs(self):
        self.log_list.clear()
        self.log_view.clear()
        files = sorted(log_dir().glob("*.log"), reverse=True)
        self.log_list.addItems([f.name for f in files])
        if files:
            self.log_list.setCurrentRow(0)
        else:
            self.log_view.setPlainText("No logs yet.")

    def show_log_file(self, name):
        if not name:
            return
        try:
            text = (log_dir() / name).read_text(encoding="utf-8", errors="replace")
            term = self.log_search.text().lower()
            if term:
                text = "\n".join(x for x in text.splitlines() if term in x.lower())
            self.log_view.setPlainText(text)
        except OSError as e:
            self.log_view.setPlainText(f"Can't open this log: {e}")

    def open_logs(self):
        log_dir().mkdir(parents=True, exist_ok=True)
        open_folder(log_dir())

    def export_log(self):
        it = self.log_list.currentItem()
        if not it:
            return
        target, _ = QFileDialog.getSaveFileName(
            self, "Export log", str(Path.home() / it.text()), "Log files (*.log *.txt)")
        if not target:
            return
        try:
            shutil.copyfile(log_dir() / it.text(), target)
        except (OSError, shutil.SameFileError) as e:
            QMessageBox.warning(self, APP_NAME, f"Can't export that log:\n{e}")

    def delete_log(self):
        it = self.log_list.currentItem()
        if not it:
            return
        answer = QMessageBox.question(self, APP_NAME, f"Delete {it.text()}?")
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            (log_dir() / it.text()).unlink()
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, f"Can't delete that log:\n{e}")
        self.refresh_logs()

    def begin_run(self, kind):
        self.run_kind, self.run_lines = kind, []

    def end_run(self):
        if self.run_lines is None or not prefs.get(self.settings, "save_logs"):
            self.run_lines = None
            return
        name = f"{datetime.now():%Y-%m-%d_%H-%M-%S}_{self.run_kind}.log"
        try:
            log_dir().mkdir(parents=True, exist_ok=True)
            (log_dir() / name).write_text("\n".join(self.run_lines) + "\n",
                                          encoding="utf-8")
        except OSError as e:
            self.logbox.appendPlainText(f"Could not save the log: {e}")
        self.run_lines = None
        self.refresh_logs()

    # ---- settings ----
    def reset_settings(self):
        if self.busy():
            return QMessageBox.warning(self, APP_NAME, "Wait for the current task to finish.")
        answer = QMessageBox.question(
            self, APP_NAME, "Reset all settings to their defaults? Added and pinned "
                            "folders are removed from the lists. Your backups and logs "
                            "are kept.")
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.settings_page.restore_defaults()
        for box in self.option_boxes:
            box.setChecked(False)
        self.ext_edit.clear()
        for name in [n for n in self.items if n.startswith("Custom/")]:
            self.take_item(name)
        self.set_all(True)
        self.dest.clear()
        self.settings.clear()
        self.browser.refresh()

    # ---- added folders ----
    def custom_paths(self) -> list:
        value = self.settings.value("custom_folders", [])
        if isinstance(value, str):  # a one-item list can come back as a string
            value = [value]
        return [str(v) for v in value or [] if v]

    def add_folder_item(self, path):
        name = tools.custom_name(path)
        if name in self.items:
            return
        it = QTreeWidgetItem([Path(path).name or path, path, ""])
        it.setData(0, Qt.ItemDataRole.UserRole, path)
        it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        on = self.saved_check(name)
        it.setCheckState(0, Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
        if any((ICON_DIR / f"folder{ext}").exists() for ext in (".svg", ".png")):
            it.setIcon(0, QIcon(load_icon("folder", P["text"], 18)))
        else:
            it.setIcon(0, self.style().standardIcon(self.style().StandardPixmap.SP_DirIcon))
        it.setForeground(1, QColor(P["muted"]))
        it.setSizeHint(0, QSize(0, prefs.get(self.settings, "row_height")))
        self.tree.addTopLevelItem(it)
        self.items[name] = it

    def add_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Add a folder to back up")
        if not d:
            return
        path = str(Path(d))
        known = {os.path.normcase(str(folder_path(n))) for n in FOLDERS}
        if os.path.normcase(path) in known or tools.custom_name(path) in self.items:
            return QMessageBox.information(self, APP_NAME, "That folder is already listed.")
        self.settings.setValue("custom_folders", self.custom_paths() + [path])
        self.add_folder_item(path)

    def take_item(self, name):
        it = self.items.pop(name)
        self.tree.takeTopLevelItem(self.tree.indexOfTopLevelItem(it))

    def remove_folder(self):
        selected = self.tree.selectedItems()
        path = selected[0].data(0, Qt.ItemDataRole.UserRole) if selected else None
        if not path:
            return QMessageBox.information(
                self, APP_NAME, "Click one of the folders you added, then try again.")
        self.settings.setValue("custom_folders",
                               [p for p in self.custom_paths() if p != path])
        self.take_item(tools.custom_name(path))

    def source_path(self, name) -> Path:
        if name in FOLDERS:
            return folder_path(name)
        return Path(self.items[name].data(0, Qt.ItemDataRole.UserRole))

    def backup_pairs(self, location: Path) -> list:
        """(name, backup folder, original folder) for everything in a backup."""
        root = location / APP_NAME if (location / APP_NAME).is_dir() else location
        known = {n: folder_path(n) for n in FOLDERS}
        known.update({n: Path(p) for n, p in tools.read_manifest(root).items()})
        return [(n, root / n, original) for n, original in known.items()
                if (root / n).is_dir()]

    # ---- helpers ----
    def saved_check(self, name) -> bool:
        if not prefs.get(self.settings, "remember_folders"):
            return True
        return self.settings.value(f"chk_{name}", True, type=bool)

    def task_finished(self):
        if prefs.get(self.settings, "sound"):
            QApplication.beep()

    def go_to(self, name):
        self.sidebar.setCurrentRow(PAGES.index(name))

    def busy(self):
        """True while something is reading or writing the user's files."""
        workers = (self.worker, self.restorer, self.browser.worker, self.verifier.worker,
                   self.formatting.worker,
                   *(tab.worker for tab in self.disk_tools.tabs))
        return any(w and w.isRunning() for w in workers)

    def toggle_pause(self):
        if not self.worker:
            return
        self.worker.paused = not self.worker.paused
        self.pause_btn.setText("Resume" if self.worker.paused else "Pause")
        if self.worker.paused:
            self.state.setText("Paused")

    def notify(self, text):
        if not (self.settings.value("notify", True, type=bool)
                and QSystemTrayIcon.isSystemTrayAvailable()):
            return
        if self.tray is None:
            icon = self.windowIcon()
            if icon.isNull():
                icon = self.style().standardIcon(self.style().StandardPixmap.SP_DriveHDIcon)
            self.tray = QSystemTrayIcon(icon, self)
        self.tray.show()
        self.tray.showMessage(APP_NAME, text)
        QTimer.singleShot(10000, self.tray.hide)

    def set_busy(self, on):
        for w in (self.start_btn, self.browse, self.dest, self.tree, self.restore_btn,
                  self.restore_src, self.restore_browse, self.restore_list,
                  self.restore_mode, self.replace_box, self.add_btn,
                  self.remove_btn, self.preview_btn):
            w.setEnabled(not on)
    def write_log(self, text):
        clock = "%H:%M:%S" if prefs.get(self.settings, "clock_24") else "%I:%M:%S %p"
        line = f"{datetime.now().strftime(clock)}   {text}"
        self.logbox.appendPlainText(line)
        if self.run_lines is not None:
            self.run_lines.append(line)

    def toggle_log(self):
        show = not self._log_open
        self._log_open = show
        if self._log_anim:
            self._log_anim.stop()
        a = QPropertyAnimation(self.logbox, b"maximumHeight", self)
        a.setDuration(260)
        a.setEasingCurve(QEasingCurve.Type.InOutCubic)
        a.setStartValue(self.logbox.maximumHeight())
        a.setEndValue(self.LOG_H if show else 0)
        a.start()
        self._log_anim = a
        self.details.setText("Hide details" if show else "Show details")

    def set_all(self, state):
        for it in self.items.values():
            it.setCheckState(0, Qt.CheckState.Checked if state else Qt.CheckState.Unchecked)

    def set_status(self, name, text, color=None):
        it = self.items[name]
        it.setText(2, text)
        it.setForeground(2, QColor(color or P["muted"]))

    def update_free(self):
        text = self.dest.text().strip()
        if not text:
            return self.free.setText("")
        p = Path(text)
        try:
            while not p.exists() and p != p.parent:
                p = p.parent
            self.free.setText(f"{shutil.disk_usage(p).free / 1024**3:,.1f} GB free")
        except Exception:
            self.free.setText("")

    def pick_dest(self):
        d = QFileDialog.getExistingDirectory(self, "Choose backup destination", self.dest.text())
        if d:
            self.dest.setText(d)

    # ---- backup flow ----
    def start_backup(self, preview=False):
        if self.busy():
            return QMessageBox.warning(self, APP_NAME, "Wait for the current task to finish.")
        selected = {n: self.source_path(n) for n, it in self.items.items()
                    if it.checkState(0) == Qt.CheckState.Checked
                    and self.source_path(n).exists()}
        if not selected:
            return QMessageBox.warning(self, APP_NAME, "Select at least one folder to back up.")
        if not self.dest.text().strip():
            return QMessageBox.warning(self, APP_NAME, "Please choose where to save the backup.")
        dest = Path(self.dest.text().strip())
        try:
            if not preview:
                dest.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            return QMessageBox.critical(self, APP_NAME, f"Can't use that destination:\n{e}")

        if (not preview and prefs.get(self.settings, "confirm_backup")
                and QMessageBox.question(
                    self, APP_NAME, f"Back up {len(selected)} folder(s) to {dest}?")
                != QMessageBox.StandardButton.Yes):
            return
        self.settings.setValue("destination", str(dest))
        for n, it in self.items.items():
            self.settings.setValue(f"chk_{n}", it.checkState(0) == Qt.CheckState.Checked)
            self.set_status(n, "Waiting" if n in selected else "")

        self.current = None
        self.begin_run("Preview" if preview else "Backup")
        self.write_log(f"Destination: {dest}")
        self.set_busy(True)
        self.cancel_btn.setEnabled(True)
        self.bar.reset_now()
        self.state.setText("Scanning files...")
        self.count.setText("")
        options = dict(self.backup_options(), dry_run=preview)
        self.pause_btn.setEnabled(not preview)
        self.pause_btn.setText("Pause")
        show = preview or prefs.get(self.settings, "show_details")
        if show and not self._log_open:
            self.toggle_log()
        self.worker = BackupWorker(selected, dest, options)
        self.worker.log.connect(self.write_log)
        self.worker.stage.connect(self.on_stage)
        self.worker.progress.connect(self.on_progress)
        self.worker.finished_summary.connect(self.on_done)
        self.worker.start()

    def cancel_backup(self):
        if self.worker:
            self.worker.cancel()
            self.state.setText("Cancelling...")

    def on_stage(self, name):
        if self.current:
            self.set_status(self.current, "Done", P["ok"])
        self.current = name
        self.set_status(name, "Copying...", P["accent"])

    def on_progress(self, done, total):
        if self.bar.maximum() != total:
            self.bar.setMaximum(total)
        self.bar.glide(done)
        self.state.setText("Backing up your files")
        self.count.setText(f"{done:,} of {total:,} files")

    def on_done(self, copied, skipped, failed, cancelled):
        error = self.worker.error
        preview = self.worker.options.get("dry_run")
        incomplete = cancelled or preview or error
        for n, it in self.items.items():
            if it.text(2) == "Waiting":
                self.set_status(n, "" if incomplete else "Done", P["ok"])
        if self.current:
            if cancelled:
                self.set_status(self.current, "Stopped")
            else:
                self.set_status(self.current, "Done", P["ok"])
        self.set_busy(False)
        self.pause_btn.setEnabled(False)
        self.pause_btn.setText("Pause")
        self.cancel_btn.setEnabled(False)
        verdict = "Backup cancelled" if cancelled else "Backup complete"
        msg = f"{verdict}: {copied:,} copied, {skipped:,} unchanged, {failed:,} failed"
        if error:
            msg = error
        elif preview:
            msg = ("Preview cancelled" if cancelled else
                   f"Preview: {copied:,} files to copy, {skipped:,} unchanged")
        self.state.setText(msg)
        self.count.setText("")
        self.write_log(msg)
        self.end_run()
        if preview:
            return
        self.task_finished()
        if error:
            QMessageBox.warning(self, APP_NAME, error)
        elif not cancelled:
            self.bar.glide(self.bar.maximum())
            self.settings.setValue("last_backup", datetime.now().isoformat())
            self.settings.setValue("last_summary",
                                   f"{copied:,} copied, {failed:,} failed")
            self.notify(msg)
            if self.settings.value("open_after", False, type=bool):
                open_folder(Path(self.dest.text().strip()) / APP_NAME)

    def closeEvent(self, e):
        if self.formatting.worker and self.formatting.worker.isRunning():
            QMessageBox.warning(self, APP_NAME,
                                "A drive is being formatted. Wait for it to finish.")
            return e.ignore()
        if self.busy() and prefs.get(self.settings, "confirm_close"):
            answer = QMessageBox.question(
                self, APP_NAME, "A task is still running. Stop it and close?")
            if answer != QMessageBox.StandardButton.Yes:
                return e.ignore()
        workers = (self.worker, self.restorer, self.browser.worker, self.verifier.worker,
                   *(tab.worker for tab in self.disk_tools.tabs))
        for w in workers:
            if w and w.isRunning():
                w.cancel()
                w.wait(3000)
        if self.run_lines is not None:
            self.write_log("Closed before the task finished")
            self.end_run()
        self.browser.save_paths()
        if prefs.get(self.settings, "remember_window"):
            self.settings.setValue("geometry", self.saveGeometry())
        e.accept()


def startup_steps(settings: QSettings, holder: dict) -> list:
    """The real work done while the splash screen is showing."""
    def load_settings():
        settings.sync()
        ok = settings.status() == QSettings.Status.NoError
        return ok, "Loaded" if ok else "Could not be read"

    def check_icons():
        names = [n.lower() for n in FOLDERS] + sorted(set(NAV_ICONS.values()))
        missing = [n for n in names
                   if not any((ICON_DIR / f"{n}{x}").exists() for x in (".svg", ".png"))
                   or load_icon(n, P["text"]).isNull()]
        if logo_pixmap(40) is None:
            missing.append("logo")
        return not missing, ("All loaded" if not missing
                             else "Missing " + ", ".join(missing))

    def check_folders():
        missing = [n for n in FOLDERS if not folder_path(n).is_dir()]
        return not missing, ("All found" if not missing
                             else "Missing " + ", ".join(missing))

    def prepare_logs():
        folder = log_dir()
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / ".write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        removed = tools.prune_logs(folder, prefs.get(settings, "log_days"))
        return True, f"Ready, {removed} old removed" if removed else "Ready"

    def check_destination():
        text = str(settings.value("destination", ""))
        if not text:
            return True, "None chosen yet"
        if not prefs.get(settings, "check_destination"):
            return True, "Check turned off"
        path = Path(text)
        if not path.is_dir():
            return False, "Not connected or missing"
        probe = path / ".corebackup_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True, f"{tools.human_size(shutil.disk_usage(path).free)} free"

    def read_drives():
        drives = [v for v in QStorageInfo.mountedVolumes() if v.isValid() and v.isReady()]
        return bool(drives), f"{len(drives)} found"

    def create_window():
        holder["win"] = MainWindow(settings)
        return True, "Loaded"

    steps = [("Loading settings", load_settings), ("Loading icons", check_icons),
             ("Locating your folders", check_folders),
             ("Preparing logs", prepare_logs),
             ("Checking backup destination", check_destination),
             ("Reading drives", read_drives), ("Loading Backup", create_window)]

    # page names are fixed; each builder is looked up once the window exists
    for name in (p for p in PAGES if p != "Backup"):
        def load(page=name):
            window = holder["win"]
            return window.build_page(page, dict(window.page_builders())[page])
        steps.append((f"Loading {name}", load))

    def verify():
        window = holder["win"]
        count = window.pages.count()
        ok = count == len(PAGES) == window.sidebar.count()
        return ok, f"{count} pages ready" if ok else "Pages are missing"

    steps.append(("Verifying", verify))
    return steps


def main():
    global P
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setOrganizationName(COMPANY)
    app.setApplicationName(APP_NAME)
    settings = QSettings(COMPANY, APP_NAME)
    theme = prefs.get(settings, "theme")
    dark = theme == "dark" or (theme == "system" and system_is_dark())
    accent = prefs.ACCENTS.get(prefs.get(settings, "accent"), prefs.ACCENTS["Blue"])
    P = dict(DARK if dark else LIGHT)
    P["accent"], P["accent_hover"] = accent[2:] if dark else accent[:2]
    app.setPalette(make_palette(P))
    font = QFont()
    font.setFamilies(["Segoe UI Variable Text", "Segoe UI"])
    font.setPointSize(prefs.get(settings, "font_size"))
    app.setFont(font)
    app.setStyleSheet(make_style(P))
    for f in (ICON_DIR / "logo.ico", resource_path("logo.ico")):
        if f.exists():
            app.setWindowIcon(QIcon(str(f)))
            break

    holder = {}
    steps = startup_steps(settings, holder)
    show_splash = prefs.get(settings, "show_splash")
    splash = Splash(prefs.get(settings, "splash_seconds")) if show_splash else None

    def launch(results):
        failed = [f"{name}: {detail}" for name, ok, detail in results if not ok]
        window = holder.get("win")
        # the app can only open if every page was built
        usable = window is not None and all(
            ok for name, ok, _ in results if name.startswith("Loading ")
            and name.removeprefix("Loading ") in PAGES)
        if not usable:
            QMessageBox.critical(splash, APP_NAME, "CoreBackup could not start:\n\n"
                                 + "\n".join(failed))
            return app.exit(1)
        window.finish_setup(results)
        if prefs.get(settings, "start_maximized"):
            window.showMaximized()
        else:
            window.show()
        fade_in(window, 320)
        if splash:
            splash.fade_close()
        if failed:
            QMessageBox.warning(window, APP_NAME, "Some startup checks need attention:"
                                "\n\n" + "\n".join(failed))

    if splash:
        splash.ready.connect(launch)
        splash.begin(steps)
    else:
        QTimer.singleShot(0, lambda: launch([run_step(*s) for s in steps]))
    sys.exit(app.exec())


def show_fatal(text: str):
    """If startup crashes, show the error instead of silently closing."""
    log = Path.home() / "CoreBackup_error.log"
    try:
        log.write_text(text, encoding="utf-8")
    except Exception:
        pass
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(
            0, f"CoreBackup failed to start.\n\n{text[-1500:]}\n\nSaved to: {log}",
            "CoreBackup Error", 0x10)
    except Exception:
        print(text)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except BaseException:
        import traceback
        show_fatal(traceback.format_exc())
