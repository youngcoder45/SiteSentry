"""Local file storage with traversal-safe keys.

Phase 5 keeps uploads on the local filesystem under ``STORAGE_DIR`` using the
relative ``storage_key`` recorded on each artifact. The interface is deliberately
small so an object-store backend can replace it later without touching callers.
"""

from pathlib import Path


class UnsafeStorageKeyError(ValueError):
    """Raised when a storage key would escape the configured storage root."""


class FileStorage:
    """Filesystem-backed storage rooted at a single directory."""

    def __init__(self, root: str | Path) -> None:
        self._root = Path(root).expanduser().resolve()

    @property
    def root(self) -> Path:
        return self._root

    def resolve(self, storage_key: str) -> Path:
        """Resolve a relative key to a path inside the storage root."""
        if not storage_key or storage_key.startswith(("/", "\\")) or ".." in storage_key:
            raise UnsafeStorageKeyError("Storage key must be a safe relative path.")
        candidate = (self._root / storage_key).resolve()
        if not candidate.is_relative_to(self._root):
            raise UnsafeStorageKeyError("Storage key resolves outside the storage root.")
        return candidate

    def save_bytes(self, storage_key: str, data: bytes) -> Path:
        """Write bytes to the key's path, creating parent directories."""
        path = self.resolve(storage_key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def read_bytes(self, storage_key: str) -> bytes:
        """Read bytes for a key, raising ``FileNotFoundError`` when absent."""
        return self.resolve(storage_key).read_bytes()

    def exists(self, storage_key: str) -> bool:
        return self.resolve(storage_key).is_file()
