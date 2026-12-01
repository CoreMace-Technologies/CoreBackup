"""
Every preference on the Settings page is defined here.
"""
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QCheckBox, QComboBox, QSpinBox,
    QScrollArea, QFrame, QLineEdit,
)

from pages import button, label, page_layout

ACCENTS = {
    # name: (light accent, light hover, dark accent, dark hover)
    "Blue": ("#0067c0", "#1975c5", "#4cc2ff", "#6ccbff"),
    "Teal": ("#00707a", "#12808a", "#4fd1d9", "#74dce2"),
    "Green": ("#0f6c2f", "#1f7c3f", "#6ccb8b", "#88d6a1"),
    "Purple": ("#5c3fa8", "#6c4fb8", "#b4a0ff", "#c5b5ff"),
    "Orange": ("#a14a00", "#b15a10", "#ffab5e", "#ffbd80"),
    "Red": ("#a4262c", "#b4363c", "#ff9a9e", "#ffb0b3"),
}

# (key, label, default, choices or (min, max, suffix, zero text) or None)
GROUPS = [
    ("Appearance (applies after restart)", [
        ("theme", "Theme", "system",
         [("Match Windows", "system"), ("Light", "light"), ("Dark", "dark")]),
        ("accent", "Accent color", "Blue", [(n, n) for n in ACCENTS]),
        ("font_size", "Text size", 10, (9, 13, " pt", "")),
        ("row_height", "Folder list row height", 42, (28, 52, " px", "")),
        ("sidebar_width", "Sidebar width", 190, (160, 260, " px", "")),
    ]),
    ("Startup and window", [
        ("show_splash", "Show the splash screen", True, None),
        ("splash_seconds", "Shortest time the splash stays open", 8, (0, 20, " s", "No minimum")),
        ("check_destination", "Check the backup destination at startup", True, None),
        ("start_page", "Page shown at startup", "Dashboard",
         [(n, n) for n in ("Dashboard", "Backup", "File Explorer", "Recovery")]),
        ("remember_window", "Remember window size and position", True, None),
        ("start_maximized", "Start maximized", False, None),
        ("always_on_top", "Keep the window on top (applies after restart)", False, None),
        ("confirm_close", "Ask before closing while a task is running", True, None),
    ]),
    ("Backup behavior", [
        ("confirm_backup", "Ask before starting a backup", False, None),
        ("remember_folders", "Remember which folders are checked", True, None),
        ("show_details", "Show details while backing up", False, None),
        ("max_file_mb", "Skip files larger than", 0, (0, 1000000, " MB", "No limit")),
        ("newer_days", "Only back up files changed in the last", 0,
         (0, 3650, " days", "Any age")),
        ("skip_empty", "Skip empty files", False, None),
        ("exclude_dirs", "Folder names to leave out (comma separated)", "", None),
        ("retries", "Retry a failed file", 1, (0, 5, " times", "Never")),
        ("max_errors", "Stop the backup after this many failures", 0,
         (0, 10000, "", "Never stop")),
        ("version_days", "Delete previous versions older than", 0,
         (0, 3650, " days", "Keep all")),
    ]),
    ("Notifications and logs", [
        ("notify", "Show a notification when a backup finishes", True, None),
        ("sound", "Play a sound when a task finishes", False, None),
        ("reminder_days", "Remind me to back up after", 7, (0, 90, " days", "Off")),
        ("save_logs", "Save a log of each backup and restore", True, None),
        ("log_days", "Delete saved logs older than", 0, (0, 3650, " days", "Keep all")),
        ("clock_24", "Use 24-hour time in logs", True, None),
    ]),
    ("File Explorer (applies after restart)", [
        ("show_hidden", "Show hidden files", False, None),
        ("dual_pane", "Start with two panes", True, None),
        ("show_type", "Show the Type column", False, None),
        ("single_click", "Open items with a single click", False, None),
        ("remember_paths", "Reopen the last folders", True, None),
        ("confirm_delete", "Ask before moving items to the Recycle Bin", True, None),
        ("confirm_transfer", "Ask before copying or moving to the other pane", True, None),
        ("editor_mb", "Largest file the built-in editor opens", 2, (1, 20, " MB", "")),
        ("editor_wrap", "Wrap long lines in the editor", True, None),
    ]),
    ("Disk tools and formatting (applies after restart)", [
        ("large_limit", "Number of large files to list", 100, (10, 1000, "", "")),
        ("duplicate_kb", "Ignore duplicates smaller than", 0,
         (0, 1000000, " KB", "Include all")),
        ("format_system", "Default file system", "NTFS",
         [(n, n) for n in ("NTFS", "exFAT", "FAT32")]),
        ("format_quick", "Use quick format by default", True, None),
        ("format_fixed", "Allow formatting non-removable drives", False, None),
    ]),
]

DEFAULTS = {key: default for _, items in GROUPS for key, _, default, _ in items}


def get(settings, key):
    default = DEFAULTS[key]
    return settings.value(key, default, type=type(default))


class SettingsPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window_ = window
        self.widgets = {}
        layout = page_layout(self, "Settings", "Changes are saved as you make them.")

        self.search = QLineEdit()
        self.search.setPlaceholderText("Find a setting")
        self.search.textChanged.connect(self.filter)
        layout.addWidget(self.search)

        body = QWidget()
        body.setObjectName("settingsBody")
        column = QVBoxLayout(body)
        column.setContentsMargins(0, 0, 12, 0)
        column.setSpacing(6)
        self.sections = []
        for title, items in GROUPS:
            head = label(title, "section")
            column.addWidget(head)
            rows = []
            for key, text, default, spec in items:
                row = QWidget()
                line = QHBoxLayout(row)
                line.setContentsMargins(0, 3, 0, 3)
                name = QLabel(text)
                line.addWidget(name, 1)
                control = self.make_control(key, default, spec)
                line.addWidget(control)
                column.addWidget(row)
                rows.append((text.lower(), row))
            self.sections.append((head, rows))
        column.addStretch()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(body)
        layout.addWidget(scroll, 1)

        row = QHBoxLayout()
        row.addStretch()
        self.reset_btn = button("Reset all settings", window.reset_settings)
        row.addWidget(self.reset_btn)
        layout.addLayout(row)

    def make_control(self, key, default, spec):
        settings = self.window_.settings
        value = get(settings, key)
        if isinstance(spec, list):
            control = QComboBox()
            for text, data in spec:
                control.addItem(text, data)
            control.setCurrentIndex(max(control.findData(value), 0))
            control.setMinimumWidth(170)
            control.currentIndexChanged.connect(
                lambda _, k=key, c=control: self.save(k, c.currentData()))
        elif isinstance(default, bool):
            control = QCheckBox()
            control.setChecked(value)
            control.toggled.connect(lambda on, k=key: self.save(k, on))
        elif isinstance(default, int):
            low, high, suffix, zero = spec
            control = QSpinBox()
            control.setRange(low, high)
            control.setSuffix(suffix)
            control.setSpecialValueText(zero)
            control.setValue(value)
            control.setMinimumWidth(170)
            control.valueChanged.connect(lambda v, k=key: self.save(k, v))
        else:
            control = QLineEdit(value)
            control.setMinimumWidth(220)
            control.textChanged.connect(lambda v, k=key: self.save(k, v))
        self.widgets[key] = control
        return control

    def save(self, key, value):
        self.window_.settings.setValue(key, value)

    def restore_defaults(self):
        for key, control in self.widgets.items():
            default = DEFAULTS[key]
            if isinstance(control, QComboBox):
                control.setCurrentIndex(max(control.findData(default), 0))
            elif isinstance(control, QCheckBox):
                control.setChecked(default)
            elif isinstance(control, QSpinBox):
                control.setValue(default)
            else:
                control.setText(default)

    def filter(self, text):
        term = text.strip().lower()
        for head, rows in self.sections:
            visible = False
            for name, row in rows:
                match = term in name
                row.setVisible(match)
                visible = visible or match
            head.setVisible(visible)
