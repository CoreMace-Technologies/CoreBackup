"""
In-app drive formatting (Windows). Formatting is done by Windows' own
Format-Volume command after several safety checks.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QThread, Signal, QStorageInfo
from PySide6.QtWidgets import (
    QApplication, QWidget, QHBoxLayout, QLabel, QLineEdit, QComboBox, QCheckBox,
    QProgressBar, QMessageBox, QInputDialog, QPlainTextEdit, QFormLayout,
)

import prefs
from pages import TITLE, button, label, page_layout

LABEL_LIMITS = {"NTFS": 32, "exFAT": 11, "FAT32": 11}
FAT32_LIMIT = 32 * 1024**3

# Values arrive through environment variables, so nothing typed by the user
# becomes part of the command. The script repeats the system disk checks itself.
SCRIPT = """
$ErrorActionPreference = 'Stop'
try {
    $letter = $env:CB_LETTER
    $partition = Get-Partition -DriveLetter $letter
    $disk = Get-Disk -Number $partition.DiskNumber
    if ($disk.IsBoot -or $disk.IsSystem -or $partition.IsBoot -or $partition.IsSystem) {
        throw 'This drive is on the disk Windows starts from.'
    }
    $paging = Get-CimInstance Win32_PageFileUsage |
        Where-Object { $_.Name -like ($letter + ':*') }
    if ($paging) { throw 'Windows is using this drive for its page file.' }
    $options = @{
        DriveLetter = $letter
        FileSystem = $env:CB_SYSTEM
        NewFileSystemLabel = $env:CB_LABEL
        Force = $true
        Confirm = $false
    }
    if ($env:CB_FULL -eq '1') { $options.Full = $true }
    Format-Volume @options | Out-Null
    exit 0
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}
"""


def is_admin() -> bool:
    if sys.platform != "win32":
        return False
    import ctypes
    return bool(ctypes.windll.shell32.IsUserAnAdmin())


def volume_serial(letter: str):
    """Identifies the volume, so a swapped drive is noticed. None if unknown."""
    if sys.platform != "win32":
        return None
    import ctypes
    serial = ctypes.c_ulong()
    ok = ctypes.windll.kernel32.GetVolumeInformationW(
        f"{letter}:\\", None, 0, ctypes.byref(serial), None, None, None, 0)
    return serial.value if ok else None


def clean_label(text: str, system: str) -> str:
    allowed = "".join(c for c in text if c.isalnum() or c in " _-")
    return allowed.strip()[:LABEL_LIMITS[system]]


def list_drives(allow_fixed: bool, app_dir: Path) -> list:
    """Drives that may be offered for formatting."""
    if sys.platform != "win32":
        return []
    import ctypes
    protected = {os.environ.get("SystemDrive", "C:")[:1].upper(),
                 Path.home().drive[:1].upper(),
                 Path(sys.executable).drive[:1].upper(),
                 app_dir.drive[:1].upper()}
    kinds = {2: "Removable"}
    if allow_fixed:
        kinds[3] = "Local disk"
    drives = []
    for vol in QStorageInfo.mountedVolumes():
        root = vol.rootPath()
        if len(root) < 2 or root[1] != ":" or root[0].upper() in protected:
            continue
        kind = ctypes.windll.kernel32.GetDriveTypeW(root[:2] + "\\")
        if kind not in kinds:
            continue
        letter = root[0].upper()
        drives.append(dict(letter=letter, name=vol.name() or "No label",
                           kind=kinds[kind], size=vol.bytesTotal(),
                           free=vol.bytesAvailable(),
                           system=bytes(vol.fileSystemType()).decode(errors="replace"),
                           serial=volume_serial(letter)))
    return drives


class FormatWorker(QThread):
    done = Signal(bool, str)

    def __init__(self, letter, system, volume_label, full):
        super().__init__()
        self.env = dict(os.environ, CB_LETTER=letter, CB_SYSTEM=system,
                        CB_LABEL=volume_label, CB_FULL="1" if full else "0")

    def run(self):
        shell = Path(os.environ.get("SystemRoot", r"C:\Windows"),
                     "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
        try:
            result = subprocess.run(
                [str(shell), "-NoProfile", "-NonInteractive", "-Command", SCRIPT],
                env=self.env, capture_output=True, text=True, errors="replace",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            self.done.emit(result.returncode == 0, result.stderr.strip())
        except OSError as e:
            self.done.emit(False, str(e))


class FormatPage(QWidget):
    def __init__(self, window, app_dir: Path):
        super().__init__()
        self.window_, self.app_dir = window, app_dir
        self.worker = None
        self.found = []
        layout = page_layout(
            self, "Formatting",
            "Erase a secondary drive and give it a new file system. The Windows drive "
            "is never listed.")

        row = QHBoxLayout()
        self.drives = QComboBox()
        self.drives.currentIndexChanged.connect(lambda _: self.show_drive())
        row.addWidget(self.drives, 1)
        self.refresh_btn = button("Refresh", self.refresh)
        row.addWidget(self.refresh_btn)
        layout.addLayout(row)

        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        layout.addWidget(self.details, 1)

        form = QFormLayout()
        self.system = QComboBox()
        self.system.addItems(list(LABEL_LIMITS))
        self.system.setCurrentText(prefs.get(window.settings, "format_system"))
        self.label_edit = QLineEdit("Backup")
        self.quick = QCheckBox("Quick format")
        self.quick.setChecked(prefs.get(window.settings, "format_quick"))
        form.addRow("File system", self.system)
        form.addRow("Drive name", self.label_edit)
        form.addRow("", self.quick)
        layout.addLayout(form)

        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        layout.addWidget(self.bar)

        row = QHBoxLayout()
        self.status = label("", "muted")
        self.status.setWordWrap(True)
        row.addWidget(self.status, 1)
        self.admin_btn = button("Restart as administrator", self.restart_admin)
        self.format_btn = button("Format drive", self.start, True)
        row.addWidget(self.admin_btn)
        row.addWidget(self.format_btn)
        layout.addLayout(row)

    def refresh(self):
        if self.worker and self.worker.isRunning():
            return
        self.found = list_drives(prefs.get(self.window_.settings, "format_fixed"),
                                 self.app_dir)
        self.drives.clear()
        for d in self.found:
            self.drives.addItem(f"{d['letter']}:  {d['name']}  ({d['kind']}, "
                                f"{d['size'] / 1024**3:,.1f} GB)")
        admin = is_admin()
        self.admin_btn.setVisible(sys.platform == "win32" and not admin)
        self.format_btn.setEnabled(admin and bool(self.found))
        if sys.platform != "win32":
            self.status.setText("Formatting is available on Windows only.")
        elif not admin:
            self.status.setText("Windows requires administrator rights to format.")
        elif not self.found:
            self.status.setText("No eligible drive. Connect one and press Refresh. "
                                "Non-removable drives can be allowed in Settings.")
        else:
            self.status.setText("Ready")
        self.show_drive()

    def current(self):
        index = self.drives.currentIndex()
        return self.found[index] if 0 <= index < len(self.found) else None

    def show_drive(self):
        d = self.current()
        if not d:
            return self.details.clear()
        lines = [f"Drive:        {d['letter']}:  {d['name']}",
                 f"Type:         {d['kind']}",
                 f"File system:  {d['system']}",
                 f"Size:         {d['size'] / 1024**3:,.1f} GB",
                 f"Free:         {d['free'] / 1024**3:,.1f} GB", "",
                 "Items on this drive:"]
        try:
            names = sorted(os.listdir(f"{d['letter']}:\\"))
            lines += [f"    {n}" for n in names[:100]] or ["    (empty)"]
        except OSError:
            lines.append("    (could not be read)")
        self.details.setPlainText("\n".join(lines))

    def restart_admin(self):
        if self.window_.busy():
            return QMessageBox.warning(self, TITLE, "Wait for the current task to finish.")
        import ctypes
        args = [] if getattr(sys, "frozen", False) else [str(Path(sys.argv[0]).resolve())]
        result = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.executable, subprocess.list2cmdline(args), None, 1)
        if result > 32:
            QApplication.quit()

    def start(self):
        if self.window_.busy():
            return QMessageBox.warning(self, TITLE, "Wait for the current task to finish.")
        d = self.current()
        if not d or not is_admin():
            return
        system = self.system.currentText()
        if system == "FAT32" and d["size"] > FAT32_LIMIT:
            return QMessageBox.warning(
                self, TITLE, "Windows can't format drives over 32 GB as FAT32. "
                             "Choose exFAT or NTFS.")
        warning = (f"Everything on drive {d['letter']}: ({d['name']}) will be erased "
                   "and cannot be restored by CoreBackup.")
        try:
            used = shutil.disk_usage(f"{d['letter']}:\\").used
            warning += f"\nIn use: {used / 1024**3:,.2f} GB"
        except OSError:
            pass
        typed, ok = QInputDialog.getText(
            self, TITLE, f"{warning}\n\nType the drive letter {d['letter']} to confirm:")
        if not ok or typed.strip().rstrip(":").upper() != d["letter"]:
            return
        # look again right before erasing, in case drives were swapped
        fresh = list_drives(prefs.get(self.window_.settings, "format_fixed"), self.app_dir)
        if not any(f["letter"] == d["letter"] and f["serial"] == d["serial"]
                   and f["size"] == d["size"] for f in fresh):
            self.refresh()
            return QMessageBox.warning(self, TITLE, "The drives changed. Nothing was erased.")
        self.set_running(True)
        self.status.setText(f"Formatting {d['letter']}: Do not remove the drive.")
        self.worker = FormatWorker(d["letter"], system,
                                   clean_label(self.label_edit.text(), system),
                                   not self.quick.isChecked())
        self.worker.done.connect(
            lambda good, message, letter=d["letter"]: self.finished(letter, good, message))
        self.worker.start()

    def set_running(self, on):
        for w in (self.drives, self.refresh_btn, self.system, self.label_edit,
                  self.quick, self.format_btn):
            w.setEnabled(not on)
        self.bar.setRange(0, 0 if on else 100)

    def finished(self, letter, good, message):
        self.set_running(False)
        self.bar.setValue(100 if good else 0)
        text = (f"Drive {letter}: was formatted" if good
                else f"Drive {letter}: was not formatted. {message}")
        self.window_.write_log(text)
        self.worker.wait()
        self.refresh()
        self.status.setText(text)
        self.window_.task_finished()
        show = QMessageBox.information if good else QMessageBox.critical
        show(self, TITLE, text)
