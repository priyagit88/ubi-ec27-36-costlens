"""Storage adapter: one small interface the pipeline uses for every file read/write.

Keys look like S3 object keys, relative to a root: "bronze/provider=aws/period=2026-09-01_2026-11-29/x.csv".
Today only LocalStorage exists (folders under DATA_ROOT, default "data"). An S3 adapter could implement
the same methods later without changing any pipeline code (assignment 6.8, decisions.md D-026).
"""

import os
from abc import ABC, abstractmethod
from pathlib import Path, PurePosixPath


class StorageAdapter(ABC):
    @abstractmethod
    def read_bytes(self, key: str) -> bytes: ...

    @abstractmethod
    def write_bytes(self, key: str, data: bytes) -> None: ...

    @abstractmethod
    def exists(self, key: str) -> bool: ...

    @abstractmethod
    def list(self, prefix: str) -> list[str]:
        """All keys under prefix (recursive), sorted."""

    @abstractmethod
    def delete_prefix(self, prefix: str) -> int:
        """Delete every key under prefix; returns how many were deleted."""


class LocalStorage(StorageAdapter):
    def __init__(self, root: Path | str):
        self.root = Path(root).resolve()

    def _path(self, key: str) -> Path:
        # Refuse keys that try to escape the root, e.g. "../../etc/passwd".
        parts = PurePosixPath(key).parts
        if not key or PurePosixPath(key).is_absolute() or ".." in parts:
            raise ValueError(f"invalid storage key: {key!r}")
        return self.root.joinpath(*parts)

    def read_bytes(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def write_bytes(self, key: str, data: bytes) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(path)          # write-then-rename, so a crash never leaves a half-written file

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()

    def list(self, prefix: str) -> list[str]:
        base = self._path(prefix)
        if not base.exists():
            return []
        return sorted(p.relative_to(self.root).as_posix() for p in base.rglob("*") if p.is_file())

    def delete_prefix(self, prefix: str) -> int:
        keys = self.list(prefix)
        for key in keys:
            self._path(key).unlink()
        return len(keys)


def get_storage() -> StorageAdapter:
    """Storage chosen by environment variables (12-factor): PIPELINE_STORAGE=local, DATA_ROOT=data."""
    kind = os.getenv("PIPELINE_STORAGE", "local")
    if kind == "local":
        return LocalStorage(os.getenv("DATA_ROOT", "data"))
    raise ValueError(f"unsupported PIPELINE_STORAGE={kind!r} (only 'local' is implemented)")
