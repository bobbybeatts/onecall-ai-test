from __future__ import annotations

import heapq
import os
import stat
from pathlib import Path

from onecall_ai.analyzer.models import JavaSourceInfo, ValidatedProject

JAVA_SOURCE_ROOTS = (Path("src/main/java"),)
EXCLUDED_DIRECTORIES = frozenset(
    {
        ".git",
        ".gradle",
        "build",
        "generated",
        "target",
    }
)


def scan_java_sources(project: ValidatedProject) -> JavaSourceInfo:
    source_roots: set[Path] = set()
    source_files: set[Path] = set()
    warnings: list[str] = []
    seen_candidates: set[Path] = set()

    for relative_root in JAVA_SOURCE_ROOTS:
        source_root = project.path / relative_root
        if source_root in seen_candidates:
            continue
        seen_candidates.add(source_root)

        if not _accept_source_root(project.path, source_root, warnings):
            continue

        source_roots.add(source_root)
        _scan_source_root(
            project.path,
            source_root,
            source_files,
            warnings,
        )

    def sort_key(path: Path) -> str:
        return _relative_path(project.path, path)

    return JavaSourceInfo(
        source_roots=tuple(sorted(source_roots, key=sort_key)),
        source_files=tuple(sorted(source_files, key=sort_key)),
        warnings=tuple(warnings),
    )


def _accept_source_root(
    project_root: Path,
    source_root: Path,
    warnings: list[str],
) -> bool:
    relative_path = _relative_path(project_root, source_root)

    try:
        mode = source_root.lstat().st_mode
    except FileNotFoundError:
        return False
    except OSError:
        warnings.append(f"Could not inspect Java source path: {relative_path}.")
        return False

    if stat.S_ISLNK(mode):
        warnings.append(
            f"Java source root is a symbolic link and was skipped: {relative_path}."
        )
        return False

    if not stat.S_ISDIR(mode):
        warnings.append(f"Java source root is not a directory: {relative_path}.")
        return False

    if not os.access(source_root, os.R_OK | os.X_OK):
        warnings.append(f"Java source path is not readable: {relative_path}.")
        return False

    return True


def _scan_source_root(
    project_root: Path,
    source_root: Path,
    source_files: set[Path],
    warnings: list[str],
) -> None:
    paths_to_scan: list[tuple[str, Path]] = [
        (_relative_path(project_root, source_root), source_root)
    ]
    seen_paths: set[Path] = set()

    while paths_to_scan:
        _, path = heapq.heappop(paths_to_scan)
        if path in seen_paths:
            continue
        seen_paths.add(path)

        relative_path = _relative_path(project_root, path)
        if path == source_root:
            mode = stat.S_IFDIR
        else:
            try:
                mode = path.lstat().st_mode
            except OSError:
                warnings.append(
                    f"Could not inspect Java source path: {relative_path}."
                )
                continue

            if stat.S_ISLNK(mode):
                continue

        if stat.S_ISDIR(mode):
            if path != source_root and path.name in EXCLUDED_DIRECTORIES:
                continue
            if not os.access(path, os.R_OK | os.X_OK):
                warnings.append(
                    f"Java source path is not readable: {relative_path}."
                )
                continue

            try:
                children = tuple(path.iterdir())
            except OSError:
                warnings.append(f"Could not scan Java source path: {relative_path}.")
                continue

            for child in children:
                heapq.heappush(
                    paths_to_scan,
                    (_relative_path(project_root, child), child),
                )
            continue

        if stat.S_ISREG(mode) and path.suffix == ".java":
            if not os.access(path, os.R_OK):
                warnings.append(
                    f"Java source path is not readable: {relative_path}."
                )
                continue
            source_files.add(path)


def _relative_path(project_root: Path, path: Path) -> str:
    try:
        return path.relative_to(project_root).as_posix()
    except ValueError:
        return path.as_posix()
