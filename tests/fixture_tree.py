"""Small project tree shared by the brief tests."""

from __future__ import annotations

from pathlib import Path


def line_count(text: str) -> int:
    """Count lines the way a brief should for a small text file."""
    if text == "":
        return 0
    count = text.count("\n")
    if not text.endswith("\n"):
        count += 1
    return count


def build_demo_tree(root: Path) -> dict[str, object]:
    """Create a tiny project with skipped dependency and build directories.

    The returned dict describes the files that should be included.
    """
    included = {
        "README.md": "# Demo\n\nHello.\n",
        "LICENSE": (
            "MIT License\n\n"
            "Copyright (c) 2026 Test Fixture\n\n"
            "Permission is hereby granted, free of charge, to any person obtaining a copy\n"
            "of this software.\n"
        ),
        "pyproject.toml": (
            "[project]\n"
            'name = "demo"\n'
            'version = "1.2.3"\n'
            "\n"
            "[project.scripts]\n"
            'demo = "demo.cli:main"\n'
        ),
        "src/demo/cli.py": "def main() -> None:\n    return None\n",
        "src/demo/__main__.py": "from demo.cli import main\n\nraise SystemExit(main())\n",
        "tests/test_demo.py": "def test_demo() -> None:\n    assert True\n",
        "tests/support.py": "def helper() -> int:\n    return 1\n",
        "docs/guide.md": "# Guide\n\nUse the demo.\n",
    }
    for rel, text in included.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    skipped = {
        "node_modules/pkg/index.js": "module.exports = {}\n" * 30,
        "node_modules/pkg/package.json": '{"name": "leftpad"}\n',
        ".git/config": "[core]\n\trepositoryformatversion = 0\n",
        "build/output.js": "console.log('built')\n",
        "demo.egg-info/PKG-INFO": "Name: demo\n",
        "vendor/lib/go.mod": "module example.com/lib\n",
    }
    for rel, text in skipped.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    return {
        "files": len(included),
        "lines": sum(line_count(text) for text in included.values()),
        "bytes": sum((root / rel).stat().st_size for rel in included),
        "paths": sorted(included),
        "skipped_directories": 5,
        "directories": 5,
    }
