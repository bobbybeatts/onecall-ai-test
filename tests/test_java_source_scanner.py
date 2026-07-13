from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from onecall_ai.analyzer import JavaSourceInfo, scan_java_sources
from onecall_ai.analyzer.models import ValidatedProject


def validated_project(tmp_path: Path) -> ValidatedProject:
    project_path = tmp_path / "sample-project"
    project_path.mkdir()
    return ValidatedProject(
        path=project_path.resolve(),
        build_files=("build.gradle",),
    )


def create_source_root(project: ValidatedProject) -> Path:
    source_root = project.path / "src/main/java"
    source_root.mkdir(parents=True)
    return source_root


def test_finds_source_root_and_sorted_nested_java_files(tmp_path: Path) -> None:
    project = validated_project(tmp_path)
    source_root = create_source_root(project)
    package = source_root / "com/example"
    package.mkdir(parents=True)
    (package / "Zulu.java").touch()
    (source_root / "Alpha.java").touch()
    (package / "Ignored.txt").touch()
    (package / "Upper.JAVA").touch()

    result = scan_java_sources(project)

    assert result.source_roots == (source_root,)
    assert result.source_files == (
        source_root / "Alpha.java",
        package / "Zulu.java",
    )
    assert result.warnings == ()


def test_returns_empty_result_when_source_root_is_missing(tmp_path: Path) -> None:
    project = validated_project(tmp_path)

    result = scan_java_sources(project)

    assert result == JavaSourceInfo(source_roots=(), source_files=())


def test_returns_source_root_when_no_java_file_exists(tmp_path: Path) -> None:
    project = validated_project(tmp_path)
    source_root = create_source_root(project)
    (source_root / "README.md").touch()

    result = scan_java_sources(project)

    assert result.source_roots == (source_root,)
    assert result.source_files == ()


def test_prunes_excluded_directories_but_scans_similar_name(tmp_path: Path) -> None:
    project = validated_project(tmp_path)
    source_root = create_source_root(project)

    for directory_name in ("build", "target", "generated", ".gradle", ".git"):
        directory = source_root / directory_name
        directory.mkdir()
        (directory / "Excluded.java").touch()

    included_directory = source_root / "generated-api"
    included_directory.mkdir()
    included_file = included_directory / "Included.java"
    included_file.touch()

    result = scan_java_sources(project)

    assert result.source_files == (included_file,)
    assert result.warnings == ()


def test_does_not_scan_test_or_nested_module_source_roots(tmp_path: Path) -> None:
    project = validated_project(tmp_path)
    source_root = create_source_root(project)
    main_file = source_root / "Main.java"
    main_file.touch()

    test_file = project.path / "src/test/java/Test.java"
    test_file.parent.mkdir(parents=True)
    test_file.touch()
    module_file = project.path / "module/src/main/java/Module.java"
    module_file.parent.mkdir(parents=True)
    module_file.touch()

    result = scan_java_sources(project)

    assert result.source_files == (main_file,)


def test_removes_duplicate_source_root_candidates(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project = validated_project(tmp_path)
    source_root = create_source_root(project)
    source_file = source_root / "Sample.java"
    source_file.touch()
    duplicate_roots = (Path("src/main/java"), Path("src/main/java"))
    monkeypatch.setattr(
        "onecall_ai.analyzer.source_scanner.JAVA_SOURCE_ROOTS",
        duplicate_roots,
    )

    result = scan_java_sources(project)

    assert result.source_roots == (source_root,)
    assert result.source_files == (source_file,)


def test_ignores_symlinked_files_and_directories(tmp_path: Path) -> None:
    project = validated_project(tmp_path)
    source_root = create_source_root(project)
    external_directory = tmp_path / "external"
    external_directory.mkdir()
    external_file = external_directory / "External.java"
    external_file.touch()
    (source_root / "Linked.java").symlink_to(external_file)
    (source_root / "linked-package").symlink_to(
        external_directory,
        target_is_directory=True,
    )

    result = scan_java_sources(project)

    assert result.source_files == ()
    assert result.warnings == ()


def test_warns_when_source_root_is_a_file(tmp_path: Path) -> None:
    project = validated_project(tmp_path)
    source_root = project.path / "src/main/java"
    source_root.parent.mkdir(parents=True)
    source_root.touch()

    result = scan_java_sources(project)

    assert result.source_roots == ()
    assert result.warnings == (
        "Java source root is not a directory: src/main/java.",
    )


def test_warns_when_source_root_is_a_symlink(tmp_path: Path) -> None:
    project = validated_project(tmp_path)
    external_root = tmp_path / "external-java"
    external_root.mkdir()
    source_root = project.path / "src/main/java"
    source_root.parent.mkdir(parents=True)
    source_root.symlink_to(external_root, target_is_directory=True)

    result = scan_java_sources(project)

    assert result.source_roots == ()
    assert result.warnings == (
        "Java source root is a symbolic link and was skipped: src/main/java.",
    )


def test_warns_and_skips_unreadable_source_root(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project = validated_project(tmp_path)
    source_root = create_source_root(project)
    monkeypatch.setattr(
        "onecall_ai.analyzer.source_scanner.os.access",
        lambda path, mode: path != source_root,
    )

    result = scan_java_sources(project)

    assert result.source_roots == ()
    assert result.warnings == (
        "Java source path is not readable: src/main/java.",
    )


def test_skips_unreadable_paths_and_continues_scanning(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project = validated_project(tmp_path)
    source_root = create_source_root(project)
    unreadable_directory = source_root / "blocked"
    unreadable_directory.mkdir()
    (unreadable_directory / "Blocked.java").touch()
    unreadable_file = source_root / "Unreadable.java"
    unreadable_file.touch()
    readable_file = source_root / "Visible.java"
    readable_file.touch()

    def is_readable(path: Path, mode: int) -> bool:
        return path not in {unreadable_directory, unreadable_file}

    monkeypatch.setattr(
        "onecall_ai.analyzer.source_scanner.os.access",
        is_readable,
    )

    result = scan_java_sources(project)

    assert result.source_files == (readable_file,)
    assert result.warnings == (
        "Java source path is not readable: src/main/java/Unreadable.java.",
        "Java source path is not readable: src/main/java/blocked.",
    )


def test_warns_on_iteration_failure_and_keeps_other_results(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project = validated_project(tmp_path)
    source_root = create_source_root(project)
    broken_directory = source_root / "broken"
    broken_directory.mkdir()
    visible_file = source_root / "Visible.java"
    visible_file.touch()
    original_iterdir = Path.iterdir

    def fail_for_broken_directory(path: Path):
        if path == broken_directory:
            raise OSError("cannot list")
        return original_iterdir(path)

    monkeypatch.setattr(Path, "iterdir", fail_for_broken_directory)

    result = scan_java_sources(project)

    assert result.source_files == (visible_file,)
    assert result.warnings == (
        "Could not scan Java source path: src/main/java/broken.",
    )


def test_does_not_revalidate_project(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project = validated_project(tmp_path)
    source_root = create_source_root(project)
    source_file = source_root / "Sample.java"
    source_file.touch()

    def fail_validation(*args: object, **kwargs: object) -> None:
        raise AssertionError("validator must not be called")

    monkeypatch.setattr(
        "onecall_ai.analyzer.validator.validate_project",
        fail_validation,
    )

    result = scan_java_sources(project)

    assert result.source_files == (source_file,)


def test_java_source_info_is_immutable() -> None:
    info = JavaSourceInfo(
        source_roots=(Path("/sample/src/main/java"),),
        source_files=(Path("/sample/src/main/java/Sample.java"),),
    )

    with pytest.raises(FrozenInstanceError):
        info.source_files = ()
