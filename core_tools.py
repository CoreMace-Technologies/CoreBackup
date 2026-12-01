"""
File operations used by CoreBackup. No UI code in here.
"""
import hashlib
import json
import os
import shutil
import stat
import time
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

CHUNK = 1024 * 1024
MANIFEST = "corebackup_folders.json"
VERSIONS_DIR = "_versions"


def human_size(size: float) -> str:
    for unit in ("bytes", "KB", "MB", "GB"):
        if size < 1024:
            return f"{size:,.0f} {unit}" if unit == "bytes" else f"{size:,.1f} {unit}"
        size /= 1024
    return f"{size:,.1f} TB"


def file_hash(path, cancelled=lambda: False) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        while chunk := fh.read(CHUNK):
            if cancelled():
                raise InterruptedError
            digest.update(chunk)
    return digest.hexdigest()


def is_link(path) -> bool:
    """True for symlinks and Windows junctions."""
    if os.path.islink(path):
        return True
    try:
        info = os.lstat(path)
    except OSError:
        return False
    mount_point = getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", None)
    return mount_point is not None and getattr(info, "st_reparse_tag", 0) == mount_point


def walk_files(folder, cancelled=lambda: False):
    """Every regular file below folder, without following links."""
    for dirpath, dirnames, filenames in os.walk(folder):
        if cancelled():
            return
        dirnames[:] = [d for d in dirnames if not is_link(os.path.join(dirpath, d))]
        for name in filenames:
            path = os.path.join(dirpath, name)
            if not is_link(path):
                yield Path(path)


def is_inside(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except (ValueError, OSError):
        return False


def find_conflicts(sources, dest_dir) -> list:
    return [Path(s).name for s in sources if (Path(dest_dir) / Path(s).name).exists()]


def transfer(sources, dest_dir, move=False, replace=False,
             cancelled=lambda: False, progress=lambda text: None):
    """Copy or move files and folders into dest_dir.

    Existing files are skipped unless replace is set. A file is only removed
    from its old location after it has been copied. Returns (done, skipped, errors).
    """
    done = skipped = 0
    errors = []

    def one_file(src: Path, dst: Path):
        nonlocal done, skipped
        if dst.exists() and (not replace or os.path.samefile(src, dst)):
            skipped += 1
            return
        if dst.is_dir():
            raise IsADirectoryError(dst)
        dst.parent.mkdir(parents=True, exist_ok=True)
        progress(src.name)
        # copy to a side file first so a failed copy never damages the target
        part = dst.with_name(dst.name + ".cbpart")
        try:
            shutil.copy2(src, part)
            os.replace(part, dst)
        finally:
            if part.exists():
                part.unlink()
        if move:
            src.unlink()
        done += 1

    for source in map(Path, sources):
        if cancelled():
            break
        target = Path(dest_dir) / source.name
        try:
            if is_link(source):
                errors.append(f"{source.name}: links are not copied")
            elif source.is_dir():
                if is_inside(Path(dest_dir), source):
                    errors.append(f"{source.name}: can't place a folder inside itself")
                    continue
                if move and not target.exists():
                    try:
                        os.rename(source, target)  # instant on the same drive
                        done += 1
                        continue
                    except OSError:
                        pass
                target.mkdir(parents=True, exist_ok=True)
                for dirpath, dirnames, filenames in os.walk(source):
                    if cancelled():
                        break
                    here = Path(dirpath)
                    for d in list(dirnames):
                        if is_link(here / d):
                            errors.append(f"{d}: link left where it is")
                            dirnames.remove(d)
                        else:
                            (target / (here / d).relative_to(source)).mkdir(exist_ok=True)
                    for name in filenames:
                        if cancelled():
                            break
                        file = here / name
                        try:
                            if is_link(file):
                                errors.append(f"{name}: link left where it is")
                            else:
                                one_file(file, target / file.relative_to(source))
                        except OSError as e:
                            errors.append(f"{name}: {e.strerror or e}")
                if move and not cancelled():
                    # only empty folders are removed
                    for dirpath, _, _ in os.walk(source, topdown=False):
                        try:
                            os.rmdir(dirpath)
                        except OSError:
                            pass
            else:
                one_file(source, target)
        except OSError as e:
            errors.append(f"{source.name}: {e.strerror or e}")
    return done, skipped, errors


def largest_files(folder, limit=100, cancelled=lambda: False,
                  progress=lambda text: None):
    found = []
    for count, path in enumerate(walk_files(folder, cancelled), 1):
        try:
            found.append((path.stat().st_size, path))
        except OSError:
            continue
        if count % 500 == 0:
            progress(f"Checked {count:,} files")
    found.sort(key=lambda item: item[0], reverse=True)
    return found[:limit]


def find_duplicates(folder, min_size=1, cancelled=lambda: False,
                    progress=lambda text: None):
    """Groups of identical files as (size, [paths]), biggest waste first."""
    by_size = {}
    for path in walk_files(folder, cancelled):
        try:
            size = path.stat().st_size
        except OSError:
            continue
        if size >= max(min_size, 1):
            by_size.setdefault(size, []).append(path)

    candidates = [(s, paths) for s, paths in by_size.items() if len(paths) > 1]
    total = sum(len(paths) for _, paths in candidates)
    checked = 0
    groups = []
    for size, paths in candidates:
        by_hash = {}
        for path in paths:
            if cancelled():
                return groups
            checked += 1
            progress(f"Comparing {checked:,} of {total:,} files")
            try:
                by_hash.setdefault(file_hash(path, cancelled), []).append(path)
            except InterruptedError:
                return groups
            except OSError:
                continue
        groups += [(size, same) for same in by_hash.values() if len(same) > 1]
    groups.sort(key=lambda g: g[0] * (len(g[1]) - 1), reverse=True)
    return groups


def compare_backup(pairs, cancelled=lambda: False, progress=lambda text: None):
    """pairs: (name, backup folder, original folder). Compares file contents."""
    result = {"matching": 0, "different": [], "only_in_backup": [], "unreadable": [],
              "not_backed_up": []}
    count = 0
    for name, backup, original in pairs:
        root = backup.parent.parent if name.startswith("Custom/") else backup.parent
        for file in walk_files(backup, cancelled):
            if cancelled():
                return result
            count += 1
            if count % 25 == 0:
                progress(f"Compared {count:,} files")
            relative = file.relative_to(backup)
            source = original / relative
            label = f"{name}/{relative.as_posix()}"
            try:
                if not source.is_file():
                    result["only_in_backup"].append(label)
                elif (source.stat().st_size == file.stat().st_size
                      and file_hash(source, cancelled) == file_hash(file, cancelled)):
                    result["matching"] += 1
                else:
                    result["different"].append(label)
            except InterruptedError:
                return result
            except OSError:
                result["unreadable"].append(label)
        for source in walk_files(original, cancelled):
            # the backup itself may live inside one of the original folders
            if is_inside(source, root):
                continue
            relative = source.relative_to(original)
            if not (backup / relative).exists():
                result["not_backed_up"].append(f"{name}/{relative.as_posix()}")
    return result


def custom_name(path) -> str:
    """Stable folder name inside the backup for a user-added folder."""
    path = Path(path)
    tag = hashlib.sha1(os.path.normcase(str(path)).encode("utf-8")).hexdigest()[:6]
    return f"Custom/{path.name or 'Drive'} ({tag})"


def read_manifest(root) -> dict:
    """Custom folders recorded in a backup: {name: original path}."""
    try:
        data = json.loads((Path(root) / MANIFEST).read_text(encoding="utf-8"))
        items = data.items()
    except (OSError, ValueError, AttributeError):
        return {}
    clean = {}
    for name, original in items:
        parts = name.split("/")
        if (len(parts) == 2 and parts[0] == "Custom" and parts[1] not in ("", ".", "..")
                and "\\" not in name and isinstance(original, str)
                and Path(original).is_absolute()):
            clean[name] = original
    return clean


def write_manifest(root, folders: dict):
    merged = read_manifest(root)
    merged.update({name: str(path) for name, path in folders.items()})
    if merged:
        Path(root).mkdir(parents=True, exist_ok=True)
        (Path(root) / MANIFEST).write_text(json.dumps(merged, indent=2), encoding="utf-8")


def unique_path(path: Path) -> Path:
    """path, or "name - Copy" style variants until one is free."""
    if not path.exists():
        return path
    stem, suffix = (path.name, "") if path.is_dir() else (path.stem, path.suffix)
    number = 1
    while True:
        extra = " - Copy" if number == 1 else f" - Copy ({number})"
        candidate = path.with_name(stem + extra + suffix)
        if not candidate.exists():
            return candidate
        number += 1


def duplicate(sources, cancelled=lambda: False, progress=lambda text: None):
    done = 0
    errors = []
    for source in map(Path, sources):
        if cancelled():
            break
        target = unique_path(source)
        progress(source.name)
        try:
            if is_link(source):
                errors.append(f"{source.name}: links are not copied")
                continue
            if source.is_dir():
                target.mkdir()
                for file in walk_files(source, cancelled):
                    out = target / file.relative_to(source)
                    out.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(file, out)
            else:
                shutil.copy2(source, target)
            done += 1
        except OSError as e:
            errors.append(f"{source.name}: {e.strerror or e}")
    return done, 0, errors


def make_zip(sources, target, cancelled=lambda: False, progress=lambda text: None):
    target = Path(target)
    part = target.with_name(target.name + ".cbpart")
    done = 0
    errors = []
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED,
                             strict_timestamps=False) as archive:
            for source in map(Path, sources):
                files = walk_files(source, cancelled) if source.is_dir() else [source]
                for file in files:
                    if cancelled():
                        break
                    if file == part:
                        continue
                    progress(file.name)
                    try:
                        archive.write(file, file.relative_to(source.parent).as_posix())
                        done += 1
                    except OSError as e:
                        errors.append(f"{file.name}: {e.strerror or e}")
        if not cancelled():
            if target.exists():
                raise FileExistsError(f"{target.name} already exists")
            os.replace(part, target)
    finally:
        if part.exists():
            part.unlink()
    return done, 0, errors


def extract_zip(archive_path, dest_dir, cancelled=lambda: False,
                progress=lambda text: None):
    """Extracts into a new folder named after the archive."""
    archive_path = Path(archive_path)
    folder = unique_path(Path(dest_dir) / (archive_path.stem or "Extracted"))
    done = 0
    errors = []
    with zipfile.ZipFile(archive_path) as archive:
        folder.mkdir()
        base = folder.resolve()
        for info in archive.infolist():
            if cancelled():
                break
            out = (folder / info.filename).resolve()
            # refuse entries that would land outside the new folder
            if base != out and base not in out.parents:
                errors.append(f"{info.filename}: unsafe path, not extracted")
                continue
            progress(info.filename)
            try:
                archive.extract(info, folder)
                if not info.is_dir():
                    done += 1
            except (OSError, RuntimeError, NotImplementedError, zipfile.BadZipFile) as e:
                errors.append(f"{info.filename}: {e}")
    return done, 0, errors


def search_names(folder, term, limit=1000, cancelled=lambda: False,
                 progress=lambda text: None):
    term = term.lower()
    found = []
    for dirpath, dirnames, filenames in os.walk(folder):
        if cancelled():
            break
        progress(f"Searching {dirpath}"[:90])
        for name in dirnames + filenames:
            if term in name.lower():
                found.append(Path(dirpath, name))
                if len(found) >= limit:
                    return found
        dirnames[:] = [d for d in dirnames if not is_link(os.path.join(dirpath, d))]
    return found


def describe(items, cancelled=lambda: False, progress=lambda text: None):
    """Totals for the Properties window."""
    items = [Path(p) for p in items]
    single = items[0] if len(items) == 1 else None
    result = dict(name=single.name or str(single) if single else f"{len(items)} items",
                  location=str(items[0].parent), files=0, folders=0, size=0,
                  modified=single.stat().st_mtime if single else None, sha256="")
    for item in items:
        if item.is_dir():
            for dirpath, dirnames, filenames in os.walk(item):
                if cancelled():
                    break
                result["folders"] += len(dirnames)
                for name in filenames:
                    try:
                        result["size"] += os.lstat(os.path.join(dirpath, name)).st_size
                        result["files"] += 1
                    except OSError:
                        pass
        else:
            result["files"] += 1
            result["size"] += item.stat().st_size
    if single and single.is_file() and result["size"] <= 200 * CHUNK:
        result["sha256"] = file_hash(single, cancelled)
    return result


def read_text(path, limit):
    """(text, encoding, newline) for a text file, or None if it isn't one."""
    path = Path(path)
    if path.stat().st_size > limit:
        return None
    data = path.read_bytes()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        encoding = "utf-16"
    elif b"\0" in data:
        return None
    else:
        encoding = "utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else "utf-8"
    try:
        text = data.decode(encoding)
    except UnicodeError:
        return None
    newline = "\r\n" if "\r\n" in text else "\n"
    return text.replace("\r\n", "\n"), encoding, newline


def write_text(path, text, encoding, newline):
    path = Path(path)
    part = path.with_name(path.name + ".cbpart")
    try:
        part.write_bytes(text.replace("\n", newline).encode(encoding))
        os.replace(part, path)
    finally:
        if part.exists():
            part.unlink()


def prune_logs(folder, days) -> int:
    if days <= 0:
        return 0
    limit = time.time() - days * 86400
    removed = 0
    for file in Path(folder).glob("*.log"):
        try:
            if file.stat().st_mtime < limit:
                file.unlink()
                removed += 1
        except OSError:
            pass
    return removed


def prune_versions(root, days) -> int:
    """Removes dated folders in _versions that are older than the limit."""
    base = Path(root) / VERSIONS_DIR
    if days <= 0 or not base.is_dir() or is_link(base):
        return 0
    limit = datetime.now() - timedelta(days=days)
    removed = 0
    for folder in base.iterdir():
        try:
            when = datetime.strptime(folder.name, "%Y-%m-%d_%H-%M-%S")
        except ValueError:
            continue
        if when < limit and folder.is_dir() and not is_link(folder):
            shutil.rmtree(folder, ignore_errors=True)
            removed += 1
    return removed
