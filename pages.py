"""
Shared helpers and the Dashboard, Verify Backup and Disk Tools pages.
"""
import os
import shutil
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal, QFile, QStorageInfo, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit, QTreeWidget,
    QTreeWidgetItem, QFileDialog, QMessageBox, QProgressBar, QPlainTextEdit,
    QTabWidget, QHeaderView,
)

import core_tools as tools

TITLE = "CoreBackup"


class TaskWorker(QThread):
    """Runs one long function off the UI thread."""
    note = Signal(str)
    done = Signal(object, str)  # result, error message

    def __init__(self, func, *args, **kwargs):
        super().__init__()
        self.func, self.args, self.kwargs = func, args, kwargs
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def cancelled(self):
        return self._cancel

    def run(self):
        try:
            result = self.func(*self.args, cancelled=self.cancelled,
                               progress=self.note.emit, **self.kwargs)
            self.done.emit(result, "")
        except Exception as e:
            self.done.emit(None, f"{e.__class__.__name__}: {e}")


def button(text, slot, primary=False):
    b = QPushButton(text)
    if primary:
        b.setObjectName("primary")
    b.clicked.connect(lambda _=False: slot())
    return b


def label(text, name=""):
    w = QLabel(text)
    if name:
        w.setObjectName(name)
    return w


def page_layout(page, title, subtitle):
    layout = QVBoxLayout(page)
    layout.setContentsMargins(24, 20, 24, 16)
    layout.setSpacing(10)
    layout.addWidget(label(title, "title"))
    sub = label(subtitle, "muted")
    sub.setWordWrap(True)
    layout.addWidget(sub)
    layout.addSpacing(4)
    return layout


def move_to_trash(path) -> bool:
    result = QFile.moveToTrash(str(path))
    return bool(result[0] if isinstance(result, tuple) else result)


def open_path(path):
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def confirm(parent, text) -> bool:
    buttons = QMessageBox.StandardButton
    return QMessageBox.question(parent, TITLE, text, buttons.Yes | buttons.No,
                                buttons.No) == buttons.Yes


# ---------------------------------------------------------------- dashboard

class DashboardPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window_ = window
        layout = page_layout(self, "Dashboard", "Your backup status and drives.")

        self.last = label("", "heading")
        self.detail = label("", "muted")
        self.detail.setWordWrap(True)
        layout.addWidget(self.last)
        layout.addWidget(self.detail)

        row = QHBoxLayout()
        row.addWidget(button("Back up now", lambda: window.go_to("Backup"), True))
        row.addWidget(button("Restore files", lambda: window.go_to("Recovery")))
        row.addWidget(button("Browse files", lambda: window.go_to("File Explorer")))
        row.addStretch()
        layout.addLayout(row)
        layout.addSpacing(10)

        layout.addWidget(label("Drives", "heading"))
        self.drives = QTreeWidget()
        self.drives.setHeaderLabels(["Drive", "Used", "Free", "Total"])
        self.drives.setRootIsDecorated(False)
        header = self.drives.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.drives.setColumnWidth(1, 220)
        self.drives.itemDoubleClicked.connect(
            lambda item, _: open_path(item.data(0, Qt.ItemDataRole.UserRole)))
        layout.addWidget(self.drives, 1)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(button("Refresh", self.refresh))
        layout.addLayout(row)

    def refresh(self):
        settings = self.window_.settings
        stamp = str(settings.value("last_backup", ""))
        limit = settings.value("reminder_days", 7, type=int)
        try:
            when = datetime.fromisoformat(stamp)
        except ValueError:
            self.last.setText("No completed backup yet")
            self.detail.setText("Run your first backup to protect your files.")
        else:
            days = (datetime.now().date() - when.date()).days
            age = "today" if days <= 0 else "yesterday" if days == 1 else f"{days} days ago"
            self.last.setText(f"Last backup: {age}")
            text = f"{when:%B %d, %Y at %I:%M %p}   {settings.value('last_summary', '')}"
            if limit and days >= limit:
                text += "\nA new backup is due."
            self.detail.setText(text)

        self.drives.clear()
        for vol in QStorageInfo.mountedVolumes():
            total, free = vol.bytesTotal(), vol.bytesAvailable()
            if not vol.isValid() or not vol.isReady() or total <= 0:
                continue
            root = vol.rootPath()
            name = f"{vol.name()}  ({root})" if vol.name() else root
            item = QTreeWidgetItem([name, "", tools.human_size(free),
                                    tools.human_size(total)])
            item.setData(0, Qt.ItemDataRole.UserRole, root)
            self.drives.addTopLevelItem(item)
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(int((total - free) * 100 / total))
            bar.setTextVisible(False)
            bar.setFixedHeight(6)
            holder = QWidget()
            box = QHBoxLayout(holder)
            box.setContentsMargins(8, 8, 16, 8)
            box.addWidget(bar)
            self.drives.setItemWidget(item, 1, holder)


# ------------------------------------------------------------ verify backup

class VerifyPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window_ = window
        self.worker = None
        layout = page_layout(
            self, "Verify Backup",
            "Compare a backup with the files on this PC. Every file is read, so large "
            "backups take a while. Nothing is changed.")

        row = QHBoxLayout()
        self.source = QLineEdit()
        self.source.setPlaceholderText("The folder or drive you backed up to")
        row.addWidget(self.source, 1)
        row.addWidget(button("Browse...", self.pick))
        layout.addLayout(row)

        self.report = QPlainTextEdit()
        self.report.setReadOnly(True)
        layout.addWidget(self.report, 1)

        row = QHBoxLayout()
        self.status = label("Ready")
        row.addWidget(self.status, 1)
        self.start_btn = button("Compare", self.start, True)
        self.stop = button("Cancel", self.cancel)
        self.stop.setEnabled(False)
        row.addWidget(self.start_btn)
        row.addWidget(self.stop)
        layout.addLayout(row)

    def refresh(self):
        if not self.source.text():
            self.source.setText(str(self.window_.settings.value("destination", "")))

    def pick(self):
        d = QFileDialog.getExistingDirectory(self, "Choose backup location",
                                             self.source.text())
        if d:
            self.source.setText(d)

    def start(self):
        if self.window_.busy():
            return QMessageBox.warning(self, TITLE, "Wait for the current task to finish.")
        text = self.source.text().strip()
        pairs = self.window_.backup_pairs(Path(text)) if text else []
        if not pairs:
            return QMessageBox.warning(self, TITLE, "No backup found at that location.")
        self.report.clear()
        self.status.setText("Comparing...")
        self.start_btn.setEnabled(False)
        self.stop.setEnabled(True)
        self.worker = TaskWorker(tools.compare_backup, pairs)
        self.worker.note.connect(self.status.setText)
        self.worker.done.connect(self.finished)
        self.worker.start()

    def cancel(self):
        if self.worker:
            self.worker.cancel()

    def finished(self, result, error):
        self.start_btn.setEnabled(True)
        self.stop.setEnabled(False)
        if error:
            self.status.setText("Comparison failed")
            return self.report.setPlainText(error)
        cancelled = self.worker.cancelled()
        self.status.setText("Cancelled (partial results)" if cancelled
                            else "Comparison finished")
        lines = [f"Identical files: {result['matching']:,}"]
        for key, title in (("different", "Different from the original"),
                           ("only_in_backup", "Only in the backup"),
                           ("not_backed_up", "Not in the backup"),
                           ("unreadable", "Could not be read")):
            entries = result[key]
            lines.append(f"\n{title}: {len(entries):,}")
            lines += [f"    {e}" for e in entries[:500]]
            if len(entries) > 500:
                lines.append(f"    ...and {len(entries) - 500:,} more")
        self.report.setPlainText("\n".join(lines))


# --------------------------------------------------------------- disk tools

class ScanTab(QWidget):
    """Folder picker, results tree and scan buttons shared by the disk tools."""

    def __init__(self, window, columns, func, **options):
        super().__init__()
        self.window_, self.func, self.options = window, func, options
        self.worker = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        row = QHBoxLayout()
        self.folder = QLineEdit(str(Path.home()))
        row.addWidget(self.folder, 1)
        row.addWidget(button("Browse...", self.pick))
        layout.addLayout(row)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(columns)
        header = self.tree.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.setColumnWidth(1, 110)
        self.tree.itemDoubleClicked.connect(self.reveal)
        layout.addWidget(self.tree, 1)

        row = QHBoxLayout()
        self.status = label("Double-click a result to open its folder.", "muted")
        row.addWidget(self.status, 1)
        self.start_btn = button("Scan", self.start, True)
        self.stop = button("Cancel", self.cancel)
        self.stop.setEnabled(False)
        self.delete_btn = button("Delete checked", self.delete)
        for b in (self.delete_btn, self.start_btn, self.stop):
            row.addWidget(b)
        layout.addLayout(row)

    def pick(self):
        d = QFileDialog.getExistingDirectory(self, "Folder to scan", self.folder.text())
        if d:
            self.folder.setText(d)

    def start(self):
        folder = Path(self.folder.text().strip())
        if not self.folder.text().strip() or not folder.is_dir():
            return QMessageBox.warning(self, TITLE, "Choose a folder to scan.")
        if self.worker and self.worker.isRunning():
            return
        self.tree.clear()
        self.status.setText("Scanning...")
        self.start_btn.setEnabled(False)
        self.delete_btn.setEnabled(False)
        self.stop.setEnabled(True)
        self.worker = TaskWorker(self.func, folder, **self.options)
        self.worker.note.connect(self.status.setText)
        self.worker.done.connect(self.finished)
        self.worker.start()

    def cancel(self):
        if self.worker:
            self.worker.cancel()

    def finished(self, result, error):
        self.start_btn.setEnabled(True)
        self.delete_btn.setEnabled(True)
        self.stop.setEnabled(False)
        if error:
            return self.status.setText(error)
        summary = self.fill(result)
        if self.worker.cancelled():
            summary = "Cancelled. " + summary
        self.status.setText(summary)

    def file_item(self, path, size):
        item = QTreeWidgetItem([str(path), tools.human_size(size)])
        item.setData(0, Qt.ItemDataRole.UserRole, str(path))
        item.setCheckState(0, Qt.CheckState.Unchecked)
        return item

    def file_items(self):
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            if top.childCount():
                for j in range(top.childCount()):
                    yield top.child(j)
            elif top.data(0, Qt.ItemDataRole.UserRole):
                yield top

    def reveal(self, item, _column):
        path = item.data(0, Qt.ItemDataRole.UserRole)
        if path:
            open_path(Path(path).parent)

    def removes_every_copy(self) -> bool:
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            if top.childCount() and all(
                    top.child(j).checkState(0) == Qt.CheckState.Checked
                    for j in range(top.childCount())):
                return True
        return False

    def delete(self):
        if self.window_.busy():
            return QMessageBox.warning(self, TITLE, "Wait for the current task to finish.")
        chosen = [i for i in self.file_items()
                  if i.checkState(0) == Qt.CheckState.Checked]
        if not chosen:
            return QMessageBox.information(self, TITLE, "Check the files to delete.")
        if self.removes_every_copy():
            return QMessageBox.warning(
                self, TITLE, "Leave at least one copy in each group unchecked.")
        if not confirm(self, f"Move {len(chosen)} file(s) to the Recycle Bin?"):
            return
        failed = 0
        for item in chosen:
            if move_to_trash(item.data(0, Qt.ItemDataRole.UserRole)):
                parent = item.parent()
                if parent:
                    parent.removeChild(item)
                else:
                    self.tree.takeTopLevelItem(self.tree.indexOfTopLevelItem(item))
            else:
                failed += 1
        self.status.setText(f"Moved {len(chosen) - failed} to the Recycle Bin, "
                            f"{failed} failed")


class LargeFilesTab(ScanTab):
    def __init__(self, window):
        super().__init__(window, ["File", "Size"], tools.largest_files,
                         limit=window.settings.value("large_limit", 100, type=int))

    def fill(self, result):
        for size, path in result:
            self.tree.addTopLevelItem(self.file_item(path, size))
        return f"Showing the {len(result)} largest files"


class DuplicatesTab(ScanTab):
    def __init__(self, window):
        kb = window.settings.value("duplicate_kb", 0, type=int)
        super().__init__(window, ["File", "Size"], tools.find_duplicates,
                         min_size=kb * 1024)

    def fill(self, result):
        wasted = 0
        for size, paths in result:
            wasted += size * (len(paths) - 1)
        for size, paths in result[:500]:
            group = QTreeWidgetItem([f"{len(paths)} identical copies of {paths[0].name}",
                                     tools.human_size(size)])
            for path in paths:
                group.addChild(self.file_item(path, size))
            self.tree.addTopLevelItem(group)
            group.setExpanded(True)
        shown = " (largest 500 shown)" if len(result) > 500 else ""
        return (f"{len(result):,} groups, {tools.human_size(wasted)} "
                f"used by extra copies{shown}")


class DiskToolsPage(QWidget):
    def __init__(self, window):
        super().__init__()
        layout = page_layout(self, "Disk Tools",
                             "Find what is taking up space. Deleted files go to the "
                             "Recycle Bin.")
        self.tabs = [LargeFilesTab(window), DuplicatesTab(window)]
        view = QTabWidget()
        view.addTab(self.tabs[0], "Large files")
        view.addTab(self.tabs[1], "Duplicate files")
        layout.addWidget(view, 1)

    def refresh(self):
        pass
