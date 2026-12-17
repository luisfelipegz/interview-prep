"""Single boundary for application-owned files, independent of the launch directory."""

import os
import stat
import sys
from pathlib import Path
from uuid import uuid4

from bank.model import check

SOURCE = Path(__file__).resolve().parents[1]
LOCATION_ERROR = "Choose a dedicated absolute data directory outside the application and all Git checkouts."
FILE_ERROR = (
    "Unsafe private file. Use regular, unlinked files in the private data directory."
)


def data_home() -> Path:
    override = os.environ.get("INTERVIEW_PREP_HOME")
    if override is not None:
        return Path(override).expanduser()
    home = Path.home()
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / "Interview Prep"
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or home / "AppData" / "Local"
        return Path(base) / "Interview Prep"
    base = Path(os.environ.get("XDG_DATA_HOME", ""))
    return (
        base if base.is_absolute() else home / ".local" / "share"
    ) / "interview-prep"


def _outside(path: Path) -> None:
    check(path.is_absolute() and not path.is_relative_to(SOURCE), LOCATION_ERROR)
    for parent in (path, *path.parents):
        check(not os.path.lexists(parent / ".git"), LOCATION_ERROR)
        check(
            not (parent / "HEAD").is_file() or not (parent / "objects").is_dir(),
            LOCATION_ERROR,
        )
        if parent.exists():
            check(not parent.samefile(SOURCE), LOCATION_ERROR)


def private_directory(path: Path) -> Path:
    """Check before mkdir, including lexical and physical paths and Git worktrees."""
    _outside(path)
    root = path.resolve()
    _outside(root)
    check(root != Path.home().resolve() and root.parent != root, LOCATION_ERROR)
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name == "posix":
        info = root.stat()
        check(
            info.st_uid == os.getuid() and not info.st_mode & 0o077,
            "Use an owner-only data directory (mode 700). Existing permissions were not changed.",
        )
    return root


def _regular(path: Path) -> None:
    if os.path.lexists(path):
        info = path.lstat()
        check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, FILE_ERROR)
        if os.name == "posix":
            check(info.st_uid == os.getuid(), FILE_ERROR)


def database_path(
    root: Path, name: str, *, create: bool = False, exclusive: bool = False
) -> Path:
    """Check SQLite-managed siblings too. Never follow a linked database or journal."""
    check(name == Path(name).name and name.endswith(".sqlite3"), FILE_ERROR)
    check(private_directory(root) == root, LOCATION_ERROR)
    path = root / name
    for suffix in ("", "-wal", "-journal", "-shm"):
        _regular(root / (name + suffix))
    if create:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            check(not exclusive, FILE_ERROR)
        else:
            os.close(fd)
    _regular(path)
    check(path.is_file(), FILE_ERROR)
    return path


def save_export(root: Path, kind: str, data: bytes) -> Path:
    """Write a new private file. No user-provided filenames or uploaded paths."""
    names = {"bank": "json", "questions": "md", "history-audit": "json"}
    check(kind in names and private_directory(root) == root, FILE_ERROR)
    folder = root / "exports"
    check(not folder.is_symlink() and folder.resolve() == folder, FILE_ERROR)
    private_directory(folder)
    path = folder / f"{kind}-{uuid4().hex}.{names[kind]}"
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
    return path


def timezone_preference(root: Path, value: str | None = None) -> str:
    """Read or atomically replace the local calendar preference, independently of backups."""
    from zoneinfo import available_timezones

    folder = private_directory(root)
    path = folder / "study-zone.txt"
    _regular(path)
    if value is None:
        return path.read_text(encoding="utf-8").strip() if path.exists() else ""
    check(not value or value in available_timezones(), "Choose a supported time zone.")
    temp = folder / f".zone-{uuid4().hex}"
    fd = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(value)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)
    return value
