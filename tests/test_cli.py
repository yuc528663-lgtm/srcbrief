"""Tests for the srcbrief command."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from srcbrief import __version__
from srcbrief.classify import SKIP_DIR_NAMES
from srcbrief.cli import main
from fixture_tree import build_demo_tree

REPO = Path(__file__).resolve().parents[1]


def test_help_is_complete(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--help"]) == 0
    captured = capsys.readouterr()
    out = captured.out
    assert captured.err == ""
    for phrase in (
        "PATH",
        "--path",
        "--format",
        "markdown",
        "json",
        "--max-depth",
        "--ignore",
        "--output",
        "--version",
        "exit codes",
        ".egg-info",
        ".dist-info",
        "symbolic",
    ):
        assert phrase in out
    for name in SKIP_DIR_NAMES:
        assert name in out


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--version"]) == 0
    assert capsys.readouterr().out.strip() == f"srcbrief {__version__}"


def test_missing_path(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    missing = tmp_path / "no-such-dir"
    assert main([str(missing)]) == 2
    err = capsys.readouterr().err
    assert "no such file or directory" in err
    assert str(missing) in err
    assert capsys.readouterr().out == ""


def test_path_is_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    target = tmp_path / "notes.txt"
    target.write_text("x\n", encoding="utf-8")
    assert main([str(target)]) == 2
    assert "not a directory" in capsys.readouterr().err


def test_path_flag_and_conflict(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    other = tmp_path / "other"
    other.mkdir()
    assert main([str(tmp_path), "--path", str(other)]) == 2
    assert "must be the same" in capsys.readouterr().err

    assert main([str(tmp_path), "--path", str(tmp_path), "-f", "json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["summary"]["files"] == 1
    assert data["project"]["root"] == str(tmp_path.resolve())


def test_default_path_is_cwd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert main(["--format", "json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["summary"]["files"] == 1
    assert data["summary"]["lines"] == 1
    assert data["project"]["root"] == str(tmp_path.resolve())


def test_markdown_and_json_on_fixture(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = tmp_path / "proj"
    info = build_demo_tree(root)
    assert main([str(root)]) == 0
    markdown = capsys.readouterr().out
    assert markdown.startswith("# demo\n")
    assert f"Files: {info['files']}" in markdown
    assert f"Lines: {info['lines']}" in markdown
    assert "## Languages" in markdown
    assert "## Directory overview" in markdown
    assert "## Manifests" in markdown
    assert "## Entry points" in markdown
    assert "## README and license" in markdown
    assert "## Notable files" in markdown
    assert "node_modules" not in markdown

    assert main([str(root), "--format", "json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["summary"]["files"] == info["files"]
    assert payload["summary"]["lines"] == info["lines"]
    assert payload["summary"]["bytes"] == info["bytes"]
    assert payload["project"]["name"] == "demo"
    assert payload["project"]["name_source"] == "pyproject.toml"
    assert payload["readme"] == ["README.md"]
    assert payload["license"] == [{"path": "LICENSE", "kind": "MIT"}]
    assert "node_modules" not in json.dumps(payload)


def test_max_depth_flag(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "top.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "deep.py").write_text("y = 2\n", encoding="utf-8")
    assert main([str(tmp_path), "--max-depth", "0", "-f", "json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["summary"]["files"] == 1
    assert data["options"]["max_depth"] == 0


def test_negative_max_depth_and_bad_ignore(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--max-depth", "-1"]) == 2
    assert "--max-depth must be 0 or greater" in capsys.readouterr().err
    assert main(["--ignore", "a/b"]) == 2
    assert "directory name" in capsys.readouterr().err
    assert main(["--format", "xml"]) == 2
    assert "invalid choice" in capsys.readouterr().err


def test_output_file_and_missing_parent(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    project = tmp_path / "proj"
    project.mkdir()
    (project / "a.py").write_text("x = 1\n", encoding="utf-8")
    dest = tmp_path / "brief.json"
    assert main([str(project), "-f", "json", "-o", str(dest)]) == 0
    assert capsys.readouterr().out == ""
    data = json.loads(dest.read_text(encoding="utf-8"))
    assert data["summary"]["files"] == 1
    assert data["languages"][0]["language"] == "Python"
    assert data["languages"][0]["lines"] == 1

    missing = tmp_path / "missing" / "out.md"
    assert main([str(project), "-o", str(missing)]) == 1
    assert "cannot write output" in capsys.readouterr().err


def test_module_invocation(tmp_path: Path) -> None:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO / "src")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    completed = subprocess.run(
        [sys.executable, "-m", "srcbrief", "--format", "json", str(tmp_path)],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["summary"]["files"] == 0
    assert payload["project"]["directory"] == tmp_path.name

    help_run = subprocess.run(
        [sys.executable, "-m", "srcbrief", "--help"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    assert help_run.returncode == 0
    assert "--max-depth" in help_run.stdout
    assert help_run.stderr == ""


def test_package_metadata_and_readme() -> None:
    project = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["name"] == "srcbrief"
    assert project["version"] == __version__
    assert project["requires-python"] == ">=3.11"
    assert project["scripts"]["srcbrief"] == "srcbrief.cli:main"
    license_field = project["license"]
    if isinstance(license_field, dict):
        assert license_field.get("text") == "MIT"
    else:
        assert license_field == "MIT"
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    for name in SKIP_DIR_NAMES:
        assert f"`{name}`" in readme
    start = readme.index("<!-- BEGIN SAMPLE -->")
    end = readme.index("<!-- END SAMPLE -->")
    sample = readme[start:end]
    assert "placeholder" not in sample
    assert "# srcbrief" in sample
    assert "pyproject.toml" in sample
