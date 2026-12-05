"""Tests for tree walking and brief contents."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from srcbrief.classify import (
    SKIP_DIR_NAMES,
    detect_license_kind,
    is_license_name,
    is_readme_name,
)
from srcbrief.render import render_json, render_markdown
from srcbrief.scan import (
    FILE_SAMPLE,
    LINE_COUNT_LIMIT,
    LIST_FILE_LIMIT,
    MAX_CHILD_DIRECTORIES,
    scan,
)
from fixture_tree import build_demo_tree, line_count

REPO = Path(__file__).resolve().parents[1]


def listed(brief) -> list[str]:
    return [path for node in brief.overview for path in node.listed_files]


def test_line_count_helper_matches_editor_rules() -> None:
    assert line_count("") == 0
    assert line_count("a") == 1
    assert line_count("a\n") == 1
    assert line_count("a\nb\n") == 2


def test_line_counts_binary_files_and_missing_newlines(tmp_path: Path) -> None:
    (tmp_path / "nonewline.py").write_text("a", encoding="utf-8")
    (tmp_path / "newline.py").write_text("a\n", encoding="utf-8")
    (tmp_path / "two.py").write_text("a\nb\n", encoding="utf-8")
    (tmp_path / "empty.py").write_text("", encoding="utf-8")
    (tmp_path / "bin.py").write_bytes(b"a\0b\n")
    brief = scan(tmp_path)
    assert brief.file_count == 5
    assert brief.line_count == 4
    binary = next(item for item in brief.languages if item.language == "Python")
    assert binary.files == 5
    assert binary.lines == 4


def test_fixture_tree_summary_ignores_vendor_and_build_dirs(tmp_path: Path) -> None:
    info = build_demo_tree(tmp_path)
    brief = scan(tmp_path)
    markdown = render_markdown(brief)
    payload = json.loads(render_json(brief))

    assert brief.file_count == info["files"]
    assert brief.line_count == info["lines"]
    assert brief.byte_count == info["bytes"]
    assert brief.directory_count == info["directories"]
    assert brief.skipped_directories == info["skipped_directories"]
    assert sorted(listed(brief)) == info["paths"]
    assert brief.project_name == "demo"
    assert brief.directory_name == tmp_path.name
    assert brief.name_source == "pyproject.toml"
    assert brief.readmes == ("README.md",)
    assert [(item.path, item.kind) for item in brief.licenses] == [("LICENSE", "MIT")]
    assert any(
        item.path == "pyproject.toml" and item.detail == "demo 1.2.3" for item in brief.manifests
    )
    assert ("src/demo/cli.py", "console script", "demo = demo.cli:main") in {
        (item.path, item.kind, item.detail) for item in brief.entry_points
    }
    assert ("src/demo/__main__.py", "Python module") in {
        (item.path, item.kind) for item in brief.entry_points
    }
    assert ("tests/test_demo.py", "test") in {(item.path, item.role) for item in brief.notable}
    assert "tests/support.py" not in {item.path for item in brief.notable}
    assert ("docs/guide.md", "docs") in {(item.path, item.role) for item in brief.notable}

    assert markdown.startswith("# demo\n")
    assert f"Files: {info['files']}" in markdown
    assert "src/demo/cli.py" in markdown
    assert "node_modules" not in markdown
    assert "leftpad" not in markdown
    assert "PKG-INFO" not in markdown
    assert "(MIT)" in markdown
    assert "not found" not in markdown

    assert payload["summary"]["files"] == info["files"]
    assert payload["summary"]["lines"] == info["lines"]
    assert payload["summary"]["skipped_directories"] == info["skipped_directories"]
    assert payload["project"]["name"] == "demo"
    assert payload["readme"] == ["README.md"]
    assert payload["license"] == [{"path": "LICENSE", "kind": "MIT"}]
    assert "node_modules" not in render_json(brief)


@pytest.mark.parametrize("dirname", sorted(SKIP_DIR_NAMES))
def test_each_default_skip_directory(tmp_path: Path, dirname: str) -> None:
    (tmp_path / "keep.py").write_text("x = 1\n", encoding="utf-8")
    hidden = tmp_path / dirname / "hidden.py"
    hidden.parent.mkdir()
    hidden.write_text("y = 2\n" * 10, encoding="utf-8")
    brief = scan(tmp_path)
    assert brief.file_count == 1
    assert brief.line_count == 1
    assert brief.skipped_directories == 1
    assert all(dirname not in path for path in listed(brief))


def test_egg_info_and_dist_info_are_skipped(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")
    for dirname in ("srcbrief.egg-info", "demo.dist-info"):
        metadata = tmp_path / dirname / "METADATA"
        metadata.parent.mkdir()
        metadata.write_text("Name: demo\n", encoding="utf-8")
    brief = scan(tmp_path)
    assert brief.file_count == 1
    assert brief.skipped_directories == 2


def test_max_depth_limits_the_walk(tmp_path: Path) -> None:
    (tmp_path / "top.txt").write_text("top\n", encoding="utf-8")
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "mid.txt").write_text("mid\n", encoding="utf-8")
    (tmp_path / "a" / "b").mkdir()
    (tmp_path / "a" / "b" / "deep.txt").write_text("deep\n", encoding="utf-8")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "x.js").write_text("nope\n", encoding="utf-8")

    shallow = scan(tmp_path, max_depth=0)
    assert sorted(listed(shallow)) == ["top.txt"]
    assert shallow.skipped_directories == 1
    assert shallow.max_depth == 0

    middle = scan(tmp_path, max_depth=1)
    assert sorted(listed(middle)) == ["a/mid.txt", "top.txt"]

    full = scan(tmp_path)
    assert sorted(listed(full)) == ["a/b/deep.txt", "a/mid.txt", "top.txt"]


def test_extra_ignore(tmp_path: Path) -> None:
    (tmp_path / "keep.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "scratch").mkdir()
    (tmp_path / "scratch" / "note.py").write_text("y = 2\n", encoding="utf-8")
    assert scan(tmp_path).file_count == 2
    brief = scan(tmp_path, ignore=["scratch"])
    assert brief.file_count == 1
    assert brief.line_count == 1
    assert brief.extra_ignores == ("scratch",)
    assert brief.skipped_directories == 1


def test_large_flat_directory_is_summarized(tmp_path: Path) -> None:
    count = LIST_FILE_LIMIT + 5
    for index in range(count):
        (tmp_path / f"f{index:02d}.py").write_text("x = 1\n", encoding="utf-8")
    brief = scan(tmp_path)
    node = brief.overview[0]
    assert brief.file_count == count
    assert len(node.listed_files) == FILE_SAMPLE
    assert node.omitted_files == count - FILE_SAMPLE
    assert "not listed" in render_markdown(brief)


def test_wide_tree_hides_extra_directories(tmp_path: Path) -> None:
    count = MAX_CHILD_DIRECTORIES + 3
    for index in range(count):
        directory = tmp_path / f"d{index:02d}"
        directory.mkdir()
        (directory / "a.py").write_text("x = 1\n", encoding="utf-8")
    brief = scan(tmp_path)
    assert brief.file_count == count
    assert brief.overview[0].extra_child_directories == 3
    assert len(listed(brief)) == MAX_CHILD_DIRECTORIES
    assert "not shown" in render_markdown(brief)


def test_symlinks_are_not_followed(tmp_path: Path) -> None:
    root = tmp_path / "proj"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.py").write_text("token = 'nope'\n", encoding="utf-8")
    (root / "linked").symlink_to(outside, target_is_directory=True)
    (root / "alias.py").symlink_to(outside / "secret.py")
    (root / "real.py").write_text("x = 1\n", encoding="utf-8")
    brief = scan(root)
    assert listed(brief) == ["real.py"]
    assert brief.skipped_symlinks == 2
    assert brief.line_count == 1
    markdown = render_markdown(brief)
    assert "secret.py" not in markdown
    assert "Symlinks skipped: 2" in markdown


def test_unicode_filename(tmp_path: Path) -> None:
    (tmp_path / "café.py").write_text("x = 1\n", encoding="utf-8")
    brief = scan(tmp_path)
    assert "café.py" in listed(brief)
    assert "café.py" in render_markdown(brief)
    assert json.loads(render_json(brief))["overview"][0]["files_listed"] == ["café.py"]


def test_setup_py_is_not_executed(tmp_path: Path) -> None:
    (tmp_path / "setup.py").write_text("raise SystemExit('executed')\n", encoding="utf-8")
    brief = scan(tmp_path)
    assert any(item.path == "setup.py" and item.kind == "Python setup" for item in brief.manifests)


def test_malformed_manifest_does_not_abort(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text("[\n", encoding="utf-8")
    (tmp_path / "ok.py").write_text("x = 1\n", encoding="utf-8")
    brief = scan(tmp_path)
    assert brief.file_count == 2
    assert any(item.path == "pyproject.toml" and item.detail is None for item in brief.manifests)
    assert any("pyproject.toml" in warning for warning in brief.warnings)


def test_common_manifests_and_entry_points(tmp_path: Path) -> None:
    (tmp_path / "package.json").write_text(
        json.dumps({"name": "web", "version": "0.0.1", "bin": {"web": "cli.js"}}),
        encoding="utf-8",
    )
    (tmp_path / "cli.js").write_text("console.log(1)\n", encoding="utf-8")
    (tmp_path / "go.mod").write_text("module example.com/demo // root\n\ngo 1.22\n", encoding="utf-8")
    (tmp_path / "main.go").write_text("package main\n\nfunc main() {}\n", encoding="utf-8")
    (tmp_path / "util").mkdir()
    (tmp_path / "util" / "main.go").write_text("package util\n", encoding="utf-8")
    (tmp_path / "Cargo.toml").write_text(
        '[package]\nname = "crate"\nversion = "0.1.0"\n',
        encoding="utf-8",
    )
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.rs").write_text("fn main() {}\n", encoding="utf-8")
    (tmp_path / "src" / "lib.rs").write_text("pub fn add() {}\n", encoding="utf-8")
    (tmp_path / "Makefile").write_text("all:\n\t@true\n", encoding="utf-8")
    (tmp_path / "Dockerfile").write_text("FROM scratch\n", encoding="utf-8")

    brief = scan(tmp_path)
    kinds = {item.kind for item in brief.manifests}
    assert {
        "Node.js package",
        "Go module",
        "Rust package",
        "Make build",
        "Container image",
    } <= kinds
    assert brief.project_name == "web"
    assert brief.name_source == "package.json"
    found = {(item.path, item.kind) for item in brief.entry_points}
    assert ("cli.js", "Node bin") in found
    assert ("main.go", "Go command") in found
    assert ("src/main.rs", "Rust binary") in found
    assert ("src/lib.rs", "Rust library") in found
    assert ("util/main.go", "Go command") not in found
    go_mod = next(item for item in brief.manifests if item.path == "go.mod")
    assert go_mod.detail == "example.com/demo"


def test_root_manifest_name_beats_a_nested_package(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "rootpkg"\nversion = "0.1.0"\n',
        encoding="utf-8",
    )
    nested = tmp_path / "packages" / "other"
    nested.mkdir(parents=True)
    (nested / "package.json").write_text(
        '{"name": "other", "version": "1.0.0"}\n',
        encoding="utf-8",
    )
    brief = scan(tmp_path)
    assert brief.project_name == "rootpkg"
    assert brief.name_source == "pyproject.toml"
    assert any(item.path == "packages/other/package.json" for item in brief.manifests)


def test_empty_directory(tmp_path: Path) -> None:
    brief = scan(tmp_path)
    markdown = render_markdown(brief)
    payload = json.loads(render_json(brief))
    assert brief.file_count == 0
    assert brief.line_count == 0
    assert brief.directory_count == 1
    assert brief.project_name == tmp_path.name
    assert brief.name_source is None
    assert "README: not found" in markdown
    assert "License: not found" in markdown
    assert "No files counted." in markdown
    assert "None detected." in markdown
    assert "No files." in markdown
    assert payload["summary"] == {
        "files": 0,
        "lines": 0,
        "bytes": 0,
        "directories": 1,
        "skipped_directories": 0,
        "skipped_symlinks": 0,
    }
    assert payload["readme"] == []
    assert payload["license"] == []
    assert payload["warnings"] == []


def test_partial_line_count_warns(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("srcbrief.scan.LINE_COUNT_LIMIT", 4)
    (tmp_path / "big.txt").write_text("hello\nworld\n", encoding="utf-8")
    brief = scan(tmp_path)
    assert brief.line_count == 1
    assert any("big.txt" in warning and "4 bytes" in warning for warning in brief.warnings)
    assert LINE_COUNT_LIMIT == 10 * 1024 * 1024


def test_unreadable_directory_is_reported(tmp_path: Path) -> None:
    locked = tmp_path / "locked"
    locked.mkdir()
    (locked / "secret.py").write_text("x = 1\n", encoding="utf-8")
    locked.chmod(0)
    try:
        try:
            readable = any(locked.iterdir())
        except PermissionError:
            readable = False
        if readable:
            pytest.skip("this user can read mode 000 directories")
        brief = scan(tmp_path)
        assert brief.file_count == 0
        assert any("Unreadable path" in warning for warning in brief.warnings)
    finally:
        locked.chmod(0o755)


def test_ignore_rejects_paths() -> None:
    with pytest.raises(ValueError, match="directory name"):
        scan(Path("."), ignore=["a/b"])


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("MIT License\n\nPermission is hereby granted, free of charge\n", "MIT"),
        ("Apache License\nVersion 2.0, January 2004\n", "Apache-2.0"),
        ("GNU GENERAL PUBLIC LICENSE\nVersion 3, 29 June 2007\n", "GPL-3.0"),
        (
            "BSD 2-Clause License\n\nRedistribution and use in source and binary forms\n",
            "BSD-2-Clause",
        ),
        ("just a note\n", None),
    ],
)
def test_license_kinds(text: str, kind: str | None) -> None:
    assert detect_license_kind(text) == kind


def test_readme_and_license_filenames() -> None:
    assert is_readme_name("README.md")
    assert is_readme_name("readme.rst")
    assert not is_readme_name("readme.py")
    assert is_license_name("LICENSE")
    assert is_license_name("LICENSE.md")
    assert is_license_name("COPYING")
    assert is_license_name("LICENSE-MIT")
    assert not is_license_name("license.py")


def test_negative_max_depth(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="max_depth"):
        scan(tmp_path, max_depth=-1)
