"""Codex paths and local, atomic writes for the skill manager."""
from __future__ import annotations

import os
import stat
import tempfile
from contextlib import contextmanager
from pathlib import Path


def codex_home_from(value: str | None = None) -> Path:
    raw = value or os.environ.get("CODEX_HOME") or str(Path.home() / ".codex")
    return Path(os.path.abspath(os.path.expandvars(os.path.expanduser(raw))))


def codex_skills_path(home: Path) -> Path:
    return home / "skills"


def _decode_utf8_preserving_bom(data: bytes) -> tuple[str, bool]:
    return data.decode("utf-8-sig"), data.startswith(b"\xef\xbb\xbf")


def _is_reparse_point(path: Path) -> bool:
    try:
        info = path.lstat()
    except (FileNotFoundError, NotADirectoryError):
        return False
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _assert_no_reparse_target(path: Path, label: str) -> None:
    for component in (path, *path.parents):
        if _is_reparse_point(component):
            raise RuntimeError(f"{label}包含符号链接或 Windows 重解析点：{component}")


def atomic_text_write(path: Path, text: str) -> None:
    _assert_no_reparse_target(path, "写入路径")
    with tempfile.NamedTemporaryFile(mode="wb", prefix=f".{path.name}.", suffix=".tmp",
                                     dir=path.parent, delete=False) as stream:
        name = Path(stream.name)
        try:
            stream.write(text.encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            _assert_no_reparse_target(path, "写入路径")
            name.replace(path)
        finally:
            stream.close()
            name.unlink(missing_ok=True)


@contextmanager
def codex_transaction_lock(home: Path):
    """Serialize manager writes; the OS releases the lock when a process exits."""
    _assert_no_reparse_target(home, "Codex 目录")
    home.mkdir(parents=True, exist_ok=True)
    lock = home / ".skill-manager.lock"
    _assert_no_reparse_target(lock, "Skill 管理锁")
    # Keep the lock file in place so concurrent processes always lock the same file.
    with lock.open("a+b") as stream:
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("已有 Skill 管理操作正在进行，请稍后重试。") from exc
        yield
