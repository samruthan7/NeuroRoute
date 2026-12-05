import sys
from pathlib import Path
from types import TracebackType
from typing import BinaryIO, Self

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl


class ProcessGuard:
    """Exclusive dispatcher for an Ollama instance shared by this checkout."""

    def __init__(self, directory: Path = Path(".runtime")) -> None:
        self.directory = directory
        self.marker = directory / "ollama.inflight"
        self.file: BinaryIO

    def __enter__(self) -> Self:
        self.directory.mkdir(exist_ok=True)
        self.file = (self.directory / "ollama.lock").open("a+b")
        try:
            if sys.platform == "win32":
                self.file.seek(0)
                msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(self.file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.file.close()
            raise RuntimeError(
                "An Ollama dispatcher is already active for this checkout"
            ) from None
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.file.close()
