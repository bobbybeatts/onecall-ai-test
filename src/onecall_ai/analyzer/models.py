from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ValidatedProject:
    path: Path
    build_files: tuple[str, ...]
