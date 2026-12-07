# CoreBackup

**A Windows backup and disk utility by CoreMace Technologies.**

CoreBackup is an all-in-one Windows utility designed to help you protect your files, manage backups, explore your drives, and monitor disk health — all from one application.

<sub>© 2018–2026 CoreMace Technologies</sub>

---

## Features

### Backup & Recovery
- Back up Desktop, Downloads, Documents, Pictures, Videos, and Music.
- Add custom folders to your backups.
- Incremental backups.
- Preview backups before running them.
- Verify copied files.
- Keep previous versions of changed files.
- Restore files from existing backups.
- Backup logs and progress tracking.
- Scheduled backups.

### File Explorer
- Built-in file explorer.
- Dual-pane browsing.
- Copy, move, rename, and delete files.
- Create new files and folders.
- ZIP compression and extraction.
- Search files and folders.
- View file properties.
- Pin frequently used folders.
- Built-in text editor.

### Disk Tools
- Find large files taking up storage space.
- Detect duplicate files.
- Scan and manage storage.
- View available drive space.

### SMART Monitoring
- Monitor drive health.
- Good, Caution, and Bad health statuses.
- Drive health information.
- Temperature monitoring.
- Power-on time and wear information.
- Error counts and SMART attributes.
- Optional integration with smartmontools.

**SMART monitoring is read-only. It does not modify your drives.**

### Drive Formatting
- Format removable drives.
- Support for available Windows file systems.
- Quick and full formatting options.
- Additional confirmation before formatting.

### Additional Features
- Modern Windows-inspired interface.
- Light and dark themes.
- Windows system tray integration.
- Optional startup with Windows.
- Automatic update checking.
- Background operations.
- Configurable backup settings and notifications.

---

## Screenshots

<img width="540" height="300" alt="image" src="https://github.com/user-attachments/assets/d286c042-7e7c-472f-b3b0-9b354054fcd0" />
<img width="1085" height="672" alt="image" src="https://github.com/user-attachments/assets/82b42cdc-80ad-493c-94ba-3f5fd47789aa" />
<img width="1085" height="672" alt="image" src="https://github.com/user-attachments/assets/32ff4f89-9d02-43ad-acb4-6f63db50c930" />
<img width="1085" height="672" alt="image" src="https://github.com/user-attachments/assets/0cecec7d-9e1c-4790-87f7-7dcfa1aab000" />





---

## Installation

**Requirements**
- Windows 10 or Windows 11 (64-bit).
- Administrator permissions for certain disk operations.

**Install CoreBackup**

1. Visit the [GitHub Releases](https://github.com/CoreMace-Technologies/CoreBackup/releases) page.
2. Download the latest installer.
3. Run the installer.
4. Follow the installation wizard.
5. Launch CoreBackup from the Start Menu.

---

## Automatic Updates

CoreBackup includes a built-in update system.

When a newer release is available, CoreBackup can:
1. Detect the latest GitHub release.
2. Download the new installer.
3. Verify its SHA-256 checksum.
4. Install the update.
5. Confirm the updated version.
6. Restart CoreBackup.

---

## Backup Information

CoreBackup stores backups inside a folder named `CoreBackup` in your selected backup destination.

Example:

```text
D:\
└── CoreBackup\
    ├── Desktop\
    ├── Downloads\
    ├── Documents\
    ├── Pictures\
    ├── Videos\
    ├── Music\
    └── Custom\
```

Previous file versions, when enabled, are stored separately within the backup structure.

**Important:** Always maintain additional copies of important data whenever possible.

---

## Technology

CoreBackup is built using:

- **Python** – Application logic.
- **PySide6 / Qt** – Graphical user interface.
- **PyInstaller** – Application packaging.
- **Inno Setup** – Windows installer.
- **smartmontools** (optional) – Extended SMART information.

---

## Developer

**CoreMace Technologies (CMT)**

CoreBackup is part of the CoreMace Technologies utility software collection.

- GitHub: https://github.com/CoreMace-Technologies
- Repository: https://github.com/CoreMace-Technologies/CoreBackup

---

## Disclaimer

CoreBackup is provided as-is. Always review your selected drives, backup destinations, and formatting options before performing operations.

Formatting a drive permanently removes its existing data. Maintain separate backups of important files.

© 2018–2026 CoreMace Technologies. All rights reserved.
