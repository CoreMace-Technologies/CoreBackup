"""
Built-in File Explorer with one or two panes.
"""
import os
import shutil
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, Signal, QDir, QStorageInfo, QStandardPaths
from PySide6.QtGui import QKeySequence, QShortcut, QPixmap, QImageReader
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QCheckBox,
    QTreeView, QTreeWidget, QTreeWidgetItem, QFileSystemModel, QMessageBox,
    QInputDialog, QPlainTextEdit, QSplitter, QMenu, QDialog, QScrollArea,
    QListWidget, QListWidgetItem, QHeaderView,
)

import core_tools as tools
import prefs
from pages import TITLE, TaskWorker, button, label, page_layout, move_to_trash, open_path, confirm

IMAGE_TYPES = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".ico", ".svg")
PLACE = Qt.ItemDataRole.UserRole


class TextEditor(QDialog):
    def __init__(self, parent, path: Path, text, encoding, newline, wrap):
        super().__init__(parent)
        self.path, self.encoding, self.newline = path, encoding, newline
        self.setWindowTitle(f"{path.name} - {TITLE}")
        self.resize(760, 540)
        layout = QVBoxLayout(self)
        self.edit = QPlainTextEdit()
        self.edit.setPlainText(text)
        self.edit.document().setModified(False)
        if not wrap:
            self.edit.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        layout.addWidget(self.edit, 1)
        row = QHBoxLayout()
        find = QLineEdit()
        find.setPlaceholderText("Find, then press Enter")
        find.returnPressed.connect(lambda: self.find_next(find.text()))
        row.addWidget(find, 1)
        save = button("Save", self.save, True)
        close = button("Close", self.reject)
        # Enter belongs to the find box, not to a button
        for b in (save, close):
            b.setAutoDefault(False)
            row.addWidget(b)
        layout.addLayout(row)
        QShortcut(QKeySequence("Ctrl+S"), self).activated.connect(self.save)

    def find_next(self, term):
        if term and not self.edit.find(term):
            cursor = self.edit.textCursor()
            cursor.movePosition(cursor.MoveOperation.Start)
            self.edit.setTextCursor(cursor)
            self.edit.find(term)

    def save(self) -> bool:
        try:
            tools.write_text(self.path, self.edit.toPlainText(), self.encoding,
                             self.newline)
        except (OSError, UnicodeError) as e:
            QMessageBox.warning(self, TITLE, f"Can't save:\n{e}")
            return False
        self.edit.document().setModified(False)
        return True

    def may_close(self) -> bool:
        if not self.edit.document().isModified():
            return True
        b = QMessageBox.StandardButton
        answer = QMessageBox.question(self, TITLE, "Save your changes?",
                                      b.Save | b.Discard | b.Cancel, b.Save)
        if answer == b.Save:
            return self.save()
        return answer == b.Discard

    def reject(self):  # Close button, Esc and the title bar all end up here
        if self.may_close():
            super().reject()


class FilePane(QWidget):
    activated = Signal(object)
    open_file = Signal(object)

    def __init__(self, start: Path, settings):
        super().__init__()
        self.path = Path.home()
        self.history, self.future = [], []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        top = QHBoxLayout()
        top.setSpacing(4)
        self.back_btn = button("Back", self.back)
        self.forward_btn = button("Forward", self.forward)
        for b in (self.back_btn, self.forward_btn, button("Up", self.up)):
            top.addWidget(b)
        top.addStretch()
        layout.addLayout(top)

        self.address = QLineEdit()
        self.address.returnPressed.connect(
            lambda: self.go(Path(self.address.text().strip())))
        layout.addWidget(self.address)

        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filter this folder")
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self.apply_filter)
        layout.addWidget(self.filter)

        self.model = QFileSystemModel(self)
        self.model.setReadOnly(True)
        self.model.setNameFilterDisables(False)
        self.view = QTreeView()
        self.view.setModel(self.model)
        self.view.setRootIsDecorated(False)
        self.view.setItemsExpandable(False)
        self.view.setSortingEnabled(True)
        self.view.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        self.view.setSelectionMode(QTreeView.SelectionMode.ExtendedSelection)
        self.view.setSelectionBehavior(QTreeView.SelectionBehavior.SelectRows)
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        if prefs.get(settings, "single_click"):
            self.view.clicked.connect(self.single_click)
        else:
            self.view.doubleClicked.connect(self.open_index)
        self.view.pressed.connect(lambda _: self.activated.emit(self))
        header = self.view.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.view.setColumnWidth(1, 80)
        self.view.setColumnWidth(3, 130)
        self.view.setColumnHidden(2, not prefs.get(settings, "show_type"))
        layout.addWidget(self.view, 1)

        self.info = label("", "muted")
        layout.addWidget(self.info)
        self.view.selectionModel().selectionChanged.connect(lambda *_: self.update_info())
        self.go(start if start.is_dir() else Path.home(), remember=False)

    def set_hidden(self, show):
        flags = QDir.Filter.AllEntries | QDir.Filter.NoDotAndDotDot | QDir.Filter.AllDirs
        if show:
            flags |= QDir.Filter.Hidden | QDir.Filter.System
        self.model.setFilter(flags)

    def apply_filter(self, text):
        # with AllDirs set, folders stay visible and files are filtered by name
        self.model.setNameFilters([f"*{text}*"] if text else [])

    def go(self, path: Path, remember=True):
        if not str(path) or not path.is_dir():
            self.address.setText(str(self.path))
            return
        if remember and path != self.path:
            self.history.append(self.path)
            self.future.clear()
        self.path = path
        self.filter.clear()
        self.model.setRootPath(str(path))
        self.view.setRootIndex(self.model.index(str(path)))
        self.view.clearSelection()
        self.address.setText(str(path))
        self.back_btn.setEnabled(bool(self.history))
        self.forward_btn.setEnabled(bool(self.future))
        self.update_info()
        self.activated.emit(self)

    def back(self):
        self.step(self.history, self.future)

    def forward(self):
        self.step(self.future, self.history)

    def step(self, take, give):
        while take:
            target = take.pop()
            if target.is_dir():
                give.append(self.path)
                return self.go(target, remember=False)
        self.back_btn.setEnabled(bool(self.history))
        self.forward_btn.setEnabled(bool(self.future))

    def up(self):
        self.go(self.path.parent)

    def single_click(self, index):
        keys = QApplication.keyboardModifiers()
        if keys == Qt.KeyboardModifier.NoModifier:
            self.open_index(index)

    def open_index(self, index):
        path = Path(self.model.filePath(index))
        if path.is_dir():
            self.go(path)
        else:
            self.open_file.emit(path)

    def selected(self) -> list:
        return [Path(self.model.filePath(i))
                for i in self.view.selectionModel().selectedRows(0)]

    def update_info(self):
        try:
            free = tools.human_size(shutil.disk_usage(self.path).free)
        except OSError:
            free = "unknown"
        count = len(self.view.selectionModel().selectedRows(0))
        self.info.setText(f"{count} selected   |   {free} free")


class FileExplorerPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window_ = window
        self.worker = None
        self.clipboard = ([], False)  # paths, cut
        settings = window.settings
        layout = page_layout(self, "File Explorer",
                             "Browse, edit and organize files without leaving CoreBackup.")

        remember = prefs.get(settings, "remember_paths")
        starts = [Path(str(settings.value(key, "") or Path.home())) if remember
                  else Path.home() for key in ("pane_left", "pane_right")]

        outer = QSplitter(Qt.Orientation.Horizontal)
        side = QWidget()
        side_layout = QVBoxLayout(side)
        side_layout.setContentsMargins(0, 0, 0, 0)
        self.places = QListWidget()
        self.places.setObjectName("files")
        self.places.itemClicked.connect(lambda i: self.active.go(Path(i.data(PLACE))))
        side_layout.addWidget(self.places, 1)
        side_layout.addWidget(button("Pin this folder", self.pin))
        side_layout.addWidget(button("Unpin", self.unpin))
        outer.addWidget(side)

        self.left = FilePane(starts[0], settings)
        self.right = FilePane(starts[1], settings)
        self.active = self.left
        for pane in (self.left, self.right):
            pane.activated.connect(self.set_active)
            pane.open_file.connect(self.open_file)
            pane.view.customContextMenuRequested.connect(
                lambda pos, p=pane: self.menu(p, pos))
            pane.set_hidden(prefs.get(settings, "show_hidden"))
            outer.addWidget(pane)
        outer.setChildrenCollapsible(False)
        outer.setSizes([150, 420, 420])
        outer.setStretchFactor(1, 1)
        outer.setStretchFactor(2, 1)

        # (text, slot, shortcut)
        rows = [
            [("Open", self.open_selected, "Return"), ("Cut", self.cut, "Ctrl+X"),
             ("Copy", self.copy, "Ctrl+C"), ("Paste", self.paste, "Ctrl+V"),
             ("Rename", self.rename, "F2"), ("Delete", self.delete, "Delete"),
             ("New folder", self.new_folder, "Ctrl+Shift+N"),
             ("New file", self.new_file, "Ctrl+N")],
            [("Copy across", lambda: self.send(False), "F5"),
             ("Move across", lambda: self.send(True), "F6"),
             ("Duplicate", self.duplicate, "Ctrl+D"), ("Zip", self.compress, ""),
             ("Unzip", self.extract, ""), ("Search", self.search, "Ctrl+F"),
             ("Properties", self.properties, "Alt+Return"),
             ("Select all", lambda: self.active.view.selectAll(), "")],
        ]
        self.action_buttons = []
        for entries in rows:
            line = QHBoxLayout()
            line.setSpacing(4)
            for text, slot, key in entries:
                b = button(text, slot)
                b.setObjectName("tool")
                if key:
                    b.setToolTip(key)
                    for view in (self.left.view, self.right.view):
                        shortcut = QShortcut(QKeySequence(key), view)
                        shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
                        shortcut.activated.connect(slot)
                self.action_buttons.append(b)
                line.addWidget(b)
            line.addStretch()
            layout.addLayout(line)
        for key, slot in (("Backspace", lambda: self.active.up()),
                          ("Alt+Left", lambda: self.active.back()),
                          ("Alt+Right", lambda: self.active.forward())):
            for view in (self.left.view, self.right.view):
                shortcut = QShortcut(QKeySequence(key), view)
                shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
                shortcut.activated.connect(slot)

        layout.addWidget(outer, 1)

        bottom = QHBoxLayout()
        self.status = label("Ready", "muted")
        bottom.addWidget(self.status, 1)
        self.dual = QCheckBox("Two panes")
        self.dual.setChecked(prefs.get(settings, "dual_pane"))
        self.dual.toggled.connect(self.set_dual)
        hidden = QCheckBox("Show hidden")
        hidden.setChecked(prefs.get(settings, "show_hidden"))
        hidden.toggled.connect(
            lambda on: (self.left.set_hidden(on), self.right.set_hidden(on)))
        self.stop = button("Cancel", self.cancel)
        self.stop.setEnabled(False)
        for w in (self.dual, hidden, self.stop):
            bottom.addWidget(w)
        layout.addLayout(bottom)
        self.set_dual(self.dual.isChecked())
        self.refresh()

    # ---- panes and places ----
    def set_active(self, pane):
        if hasattr(self, "status"):
            self.active = pane

    def other(self):
        return self.right if self.active is self.left else self.left

    def set_dual(self, on):
        self.right.setVisible(on)
        if not on:
            self.active = self.left

    def pins(self) -> list:
        value = self.window_.settings.value("pins", [])
        if isinstance(value, str):
            value = [value]
        return [str(v) for v in value or [] if v]

    def refresh(self):
        self.places.clear()
        sp = QStandardPaths.StandardLocation
        entries = [("Home", str(Path.home()))]
        for text, kind in (("Desktop", sp.DesktopLocation),
                           ("Documents", sp.DocumentsLocation),
                           ("Downloads", sp.DownloadLocation),
                           ("Pictures", sp.PicturesLocation),
                           ("Music", sp.MusicLocation), ("Videos", sp.MoviesLocation)):
            entries.append((text, QStandardPaths.writableLocation(kind)))
        entries += [(f"Pinned: {Path(p).name or p}", p) for p in self.pins()]
        entries += [(f"Drive {v.rootPath()}", v.rootPath())
                    for v in QStorageInfo.mountedVolumes()
                    if v.isValid() and v.isReady()]
        for text, path in entries:
            item = QListWidgetItem(text)
            item.setData(PLACE, path)
            item.setToolTip(path)
            self.places.addItem(item)
        for pane in (self.left, self.right):
            pane.update_info()

    def pin(self):
        path = str(self.active.path)
        if path not in self.pins():
            self.window_.settings.setValue("pins", self.pins() + [path])
            self.refresh()

    def unpin(self):
        item = self.places.currentItem()
        if item and item.data(PLACE) in self.pins():
            self.window_.settings.setValue(
                "pins", [p for p in self.pins() if p != item.data(PLACE)])
            self.refresh()
        else:
            QMessageBox.information(self, TITLE, "Click a pinned folder first.")

    def save_paths(self):
        self.window_.settings.setValue("pane_left", str(self.left.path))
        self.window_.settings.setValue("pane_right", str(self.right.path))

    def menu(self, pane, pos):
        self.set_active(pane)
        menu = QMenu(self)
        if pane.selected():
            for text, slot in (("Open", self.open_selected),
                               ("Open with Windows", self.open_external),
                               ("Cut", self.cut), ("Copy", self.copy),
                               ("Rename", self.rename), ("Duplicate", self.duplicate),
                               ("Copy path", self.copy_path), ("Zip", self.compress),
                               ("Unzip", self.extract), ("Delete", self.delete),
                               ("Properties", self.properties)):
                menu.addAction(text, slot)
            menu.addSeparator()
        menu.addAction("Paste", self.paste)
        menu.addAction("New folder", self.new_folder)
        menu.addAction("New file", self.new_file)
        menu.exec(pane.view.viewport().mapToGlobal(pos))

    # ---- opening ----
    def open_selected(self):
        items = self.active.selected()
        if not items:
            return
        if items[0].is_dir():
            self.active.go(items[0])
        else:
            self.open_file(items[0])

    def open_external(self):
        for path in self.active.selected()[:1]:
            open_path(path)

    def open_file(self, path: Path):
        if path.suffix.lower() in IMAGE_TYPES:
            return self.show_image(path)
        limit = prefs.get(self.window_.settings, "editor_mb") * 1024 * 1024
        try:
            content = tools.read_text(path, limit)
        except OSError as e:
            return QMessageBox.warning(self, TITLE, f"Can't open that file:\n{e}")
        if content is None:
            if confirm(self, f"{path.name} can't be shown inside CoreBackup.\n\n"
                             "Open it with its Windows program?"):
                open_path(path)
            return
        if self.window_.busy():
            return QMessageBox.warning(self, TITLE, "Wait for the current task to finish.")
        TextEditor(self, path, *content,
                   prefs.get(self.window_.settings, "editor_wrap")).exec()

    def show_image(self, path):
        reader = QImageReader(str(path))
        reader.setAutoTransform(True)
        image = reader.read()
        if image.isNull():
            return QMessageBox.warning(self, TITLE, "That image can't be read.")
        dialog = QDialog(self)
        dialog.setWindowTitle(f"{path.name} ({image.width()} x {image.height()})")
        dialog.resize(800, 600)
        picture = QPixmap.fromImage(image)
        if picture.width() > 760 or picture.height() > 540:
            picture = picture.scaled(760, 540, Qt.AspectRatioMode.KeepAspectRatio,
                                     Qt.TransformationMode.SmoothTransformation)
        view = QLabel()
        view.setPixmap(picture)
        view.setAlignment(Qt.AlignmentFlag.AlignCenter)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(view)
        QVBoxLayout(dialog).addWidget(scroll)
        dialog.exec()

    # ---- tasks ----
    def ready(self) -> bool:
        if self.window_.busy():
            QMessageBox.warning(self, TITLE, "Wait for the current task to finish.")
            return False
        return True

    def need_selection(self) -> list:
        items = self.active.selected()
        if not items:
            QMessageBox.information(self, TITLE, "Select something first.")
        return items

    def run_task(self, name, func, *args, **kwargs):
        self.worker = TaskWorker(func, *args, **kwargs)
        self.worker.note.connect(lambda text: self.status.setText(f"{name}: {text}"))
        self.worker.done.connect(lambda result, error: self.finished(name, result, error))
        for b in self.action_buttons:
            b.setEnabled(False)
        self.stop.setEnabled(True)
        self.status.setText(f"{name}...")
        self.worker.start()

    def cancel(self):
        if self.worker:
            self.worker.cancel()

    def finished(self, name, result, error):
        for b in self.action_buttons:
            b.setEnabled(True)
        self.stop.setEnabled(False)
        self.refresh()
        if error:
            self.status.setText(f"{name} failed")
            return QMessageBox.warning(self, TITLE, error)
        state = "cancelled" if self.worker.cancelled() else "finished"
        text, errors = f"{name} {state}", []
        if isinstance(result, tuple):
            done, skipped, errors = result
            text += f": {done:,} done, {skipped:,} skipped, {len(errors):,} failed"
        self.status.setText(text)
        self.window_.write_log(text)
        self.window_.task_finished()
        if errors:
            QMessageBox.warning(self, TITLE, "\n".join(errors[:15]))

    def conflict_choice(self, items, dest):
        """False keeps existing files, True replaces them, None cancels."""
        conflicts = tools.find_conflicts(items, dest)
        if not conflicts:
            return False
        box = QMessageBox(self)
        box.setWindowTitle(TITLE)
        box.setText(f"{len(conflicts)} item(s) already exist in the destination.")
        keep = box.addButton("Keep existing", QMessageBox.ButtonRole.AcceptRole)
        over = box.addButton("Replace", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(keep)
        box.exec()
        if box.clickedButton() not in (keep, over):
            return None
        return box.clickedButton() is over

    def send(self, move):
        if not self.dual.isChecked():
            return QMessageBox.information(self, TITLE, "Turn on two panes first.")
        if not self.ready():
            return
        items, dest = self.need_selection(), self.other().path
        if not items:
            return
        if os.path.samefile(self.active.path, dest):
            return QMessageBox.information(
                self, TITLE, "Both panes show the same folder. Open a different one.")
        verb = "Move" if move else "Copy"
        replace = self.conflict_choice(items, dest)
        if replace is None:
            return
        if (prefs.get(self.window_.settings, "confirm_transfer")
                and not confirm(self, f"{verb} {len(items)} item(s) to:\n{dest}")):
            return
        self.run_task(verb, tools.transfer, items, dest, move=move, replace=replace)

    def cut(self):
        self.remember(True)

    def copy(self):
        self.remember(False)

    def remember(self, cut):
        items = self.need_selection()
        if items:
            self.clipboard = (items, cut)
            self.status.setText(f"{len(items)} item(s) ready to "
                                f"{'move' if cut else 'copy'}. Choose a folder and paste.")

    def paste(self):
        items, cut = self.clipboard
        items = [p for p in items if p.exists()]
        if not items:
            return QMessageBox.information(self, TITLE, "Nothing to paste.")
        if not self.ready():
            return
        dest = self.active.path
        if all(os.path.samefile(p.parent, dest) for p in items):
            if not cut:
                self.run_task("Copy", tools.duplicate, items)
            return
        replace = self.conflict_choice(items, dest)
        if replace is None:
            return
        if cut:
            self.clipboard = ([], False)
        self.run_task("Move" if cut else "Copy", tools.transfer, items, dest,
                      move=cut, replace=replace)

    def duplicate(self):
        if self.ready():
            items = self.need_selection()
            if items:
                self.run_task("Duplicate", tools.duplicate, items)

    def compress(self):
        if not self.ready():
            return
        items = self.need_selection()
        if not items:
            return
        name, ok = QInputDialog.getText(self, TITLE, "Name of the zip file:",
                                        QLineEdit.EchoMode.Normal, items[0].stem)
        if ok and self.valid_name(name.strip()):
            target = self.active.path / (name.strip().removesuffix(".zip") + ".zip")
            if target.exists():
                return QMessageBox.warning(self, TITLE, "That name is already in use.")
            self.run_task("Zip", tools.make_zip, items, target)

    def extract(self):
        if not self.ready():
            return
        items = self.need_selection()
        if not items:
            return
        if len(items) != 1 or items[0].suffix.lower() != ".zip":
            return QMessageBox.information(self, TITLE, "Select one zip file.")
        self.run_task("Unzip", tools.extract_zip, items[0], self.active.path)

    def valid_name(self, name) -> bool:
        if not name:
            return False
        if name != Path(name).name or name in (".", "..") or any(c in name for c in '<>:"/\\|?*'):
            QMessageBox.warning(self, TITLE, "That name contains characters Windows "
                                             "doesn't allow.")
            return False
        return True

    def create_item(self, kind, make):
        if not self.ready():
            return
        name, ok = QInputDialog.getText(self, TITLE, f"New {kind} name:")
        if ok and self.valid_name(name.strip()):
            try:
                make(self.active.path / name.strip())
            except OSError as e:
                QMessageBox.warning(self, TITLE, f"Can't create that {kind}:\n{e}")

    def new_folder(self):
        self.create_item("folder", lambda p: p.mkdir())

    def new_file(self):
        self.create_item("file", lambda p: p.touch(exist_ok=False))

    def rename(self):
        if not self.ready():
            return
        items = self.active.selected()
        if len(items) != 1:
            return QMessageBox.information(self, TITLE, "Select one item to rename.")
        old = items[0]
        name, ok = QInputDialog.getText(self, TITLE, "New name:",
                                        QLineEdit.EchoMode.Normal, old.name)
        name = name.strip()
        if not ok or name == old.name or not self.valid_name(name):
            return
        new = old.with_name(name)
        if new.exists() and not os.path.samefile(old, new):
            return QMessageBox.warning(self, TITLE, "That name is already in use.")
        try:
            old.rename(new)
        except OSError as e:
            QMessageBox.warning(self, TITLE, f"Can't rename:\n{e}")

    def delete(self):
        if not self.ready():
            return
        items = self.need_selection()
        if not items:
            return
        names = "\n".join(p.name for p in items[:10])
        if len(items) > 10:
            names += f"\n...and {len(items) - 10} more"
        if (prefs.get(self.window_.settings, "confirm_delete")
                and not confirm(self, f"Move to the Recycle Bin?\n\n{names}")):
            return
        failed = [p.name for p in items if not move_to_trash(p)]
        self.refresh()
        if failed:
            QMessageBox.warning(self, TITLE, "Could not be moved to the Recycle Bin:\n"
                                + "\n".join(failed[:15]))

    def copy_path(self):
        QApplication.clipboard().setText(
            "\n".join(str(p) for p in self.active.selected()))

    def properties(self):
        if not self.ready():
            return
        items = self.active.selected() or [self.active.path]
        self.worker = TaskWorker(tools.describe, items)
        self.worker.done.connect(self.show_properties)
        self.stop.setEnabled(True)
        self.status.setText("Reading properties...")
        self.worker.start()

    def show_properties(self, result, error):
        self.stop.setEnabled(False)
        self.status.setText("Ready")
        if error:
            return QMessageBox.warning(self, TITLE, error)
        lines = [f"Location: {result['location']}", f"Files: {result['files']:,}",
                 f"Folders: {result['folders']:,}",
                 f"Size: {tools.human_size(result['size'])} ({result['size']:,} bytes)"]
        if result["modified"]:
            lines.append(f"Modified: {datetime.fromtimestamp(result['modified']):%c}")
        if result["sha256"]:
            lines.append(f"SHA-256: {result['sha256']}")
        box = QMessageBox(self)
        box.setWindowTitle("Properties")
        box.setText(f"{result['name']}\n\n" + "\n".join(lines))
        box.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        box.exec()

    # ---- search ----
    def search(self):
        if not self.ready():
            return
        term, ok = QInputDialog.getText(
            self, TITLE, f"Search names in {self.active.path} and its folders:")
        if not ok or not term.strip():
            return
        self.worker = TaskWorker(tools.search_names, self.active.path, term.strip())
        self.worker.note.connect(self.status.setText)
        self.worker.done.connect(self.show_results)
        self.stop.setEnabled(True)
        self.status.setText("Searching...")
        self.worker.start()

    def show_results(self, result, error):
        self.stop.setEnabled(False)
        self.status.setText("Ready")
        if error:
            return QMessageBox.warning(self, TITLE, error)
        dialog = QDialog(self)
        dialog.setWindowTitle(f"{len(result):,} results")
        dialog.resize(720, 460)
        layout = QVBoxLayout(dialog)
        tree = QTreeWidget()
        tree.setHeaderLabels(["Name", "Folder"])
        tree.setRootIsDecorated(False)
        tree.setColumnWidth(0, 260)
        for path in result:
            item = QTreeWidgetItem([path.name, str(path.parent)])
            item.setData(0, PLACE, str(path))
            tree.addTopLevelItem(item)

        def show(item, _column=0):
            path = Path(item.data(0, PLACE))
            self.active.go(path if path.is_dir() else path.parent)
            dialog.accept()

        tree.itemDoubleClicked.connect(show)
        layout.addWidget(label("Double-click a result to go to it. "
                               "Up to 1,000 results are listed.", "muted"))
        layout.addWidget(tree, 1)
        dialog.exec()
