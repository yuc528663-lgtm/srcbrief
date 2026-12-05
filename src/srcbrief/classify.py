"""Names, languages, and other classifications used while scanning."""

from __future__ import annotations

import re

# Directory names skipped by default. Match is exact and case-sensitive.
# Suffixes .egg-info and .dist-info are skipped separately.
SKIP_DIR_NAMES = frozenset(
    {
        ".bzr",
        ".cache",
        ".cargo",
        ".eggs",
        ".git",
        ".gradle",
        ".hg",
        ".mypy_cache",
        ".next",
        ".nox",
        ".nuxt",
        ".parcel-cache",
        ".pytest_cache",
        ".ruff_cache",
        ".svn",
        ".tox",
        ".venv",
        "__pycache__",
        "_build",
        "bower_components",
        "build",
        "cover",
        "coverage",
        "deps",
        "dist",
        "env",
        "htmlcov",
        "jspm_packages",
        "node_modules",
        "out",
        "site-packages",
        "target",
        "vendor",
        "venv",
    }
)

_MANIFEST_KINDS = {
    "pyproject.toml": "Python project",
    "setup.py": "Python setup",
    "setup.cfg": "Python setup",
    "requirements.txt": "Python requirements",
    "pipfile": "Python Pipenv",
    "package.json": "Node.js package",
    "go.mod": "Go module",
    "go.work": "Go workspace",
    "cargo.toml": "Rust package",
    "makefile": "Make build",
    "gnumakefile": "Make build",
    "dockerfile": "Container image",
    "containerfile": "Container image",
    "pom.xml": "Maven project",
    "build.gradle": "Gradle build",
    "build.gradle.kts": "Gradle build",
    "settings.gradle": "Gradle build",
    "settings.gradle.kts": "Gradle build",
    "composer.json": "PHP Composer",
    "gemfile": "Ruby Bundler",
    "cmakelists.txt": "CMake project",
    "mix.exs": "Elixir mix",
    "pubspec.yaml": "Dart package",
    "package.swift": "Swift package",
    "build.sbt": "sbt build",
    "stack.yaml": "Haskell Stack",
}

# Lower is better when several root manifests declare a name.
NAME_SOURCE_PRIORITY = {
    "pyproject.toml": 0,
    "package.json": 1,
    "cargo.toml": 2,
    "go.mod": 3,
    "composer.json": 4,
    "pubspec.yaml": 5,
    "mix.exs": 6,
}

_SPECIAL_BASENAMES = {
    "dockerfile": "Dockerfile",
    "containerfile": "Dockerfile",
    "makefile": "Makefile",
    "gnumakefile": "Makefile",
    "jenkinsfile": "Groovy",
    "gemfile": "Ruby",
    "rakefile": "Ruby",
    "cmakelists.txt": "CMake",
    "go.mod": "Go",
    "go.sum": "Go",
    "go.work": "Go",
}

_DOTFILES = {
    ".dockerignore": "Ignore file",
    ".editorconfig": "EditorConfig",
    ".env": "Config",
    ".env.example": "Config",
    ".env.sample": "Config",
    ".gitattributes": "Git attributes",
    ".gitignore": "Ignore file",
    ".gitmodules": "Git config",
    ".npmrc": "Config",
    ".nvmrc": "Config",
    ".python-version": "Config",
    ".tool-versions": "Config",
}

_EXTENSIONS = {
    ".adoc": "AsciiDoc",
    ".bash": "Shell",
    ".c": "C",
    ".cc": "C++",
    ".cfg": "INI",
    ".cjs": "JavaScript",
    ".clj": "Clojure",
    ".conf": "Config",
    ".cpp": "C++",
    ".cs": "C#",
    ".css": "CSS",
    ".cxx": "C++",
    ".dart": "Dart",
    ".erl": "Erlang",
    ".ex": "Elixir",
    ".exs": "Elixir",
    ".fish": "Shell",
    ".fs": "F#",
    ".gif": "Image",
    ".go": "Go",
    ".gql": "GraphQL",
    ".graphql": "GraphQL",
    ".gz": "Archive",
    ".h": "C",
    ".hh": "C++",
    ".hpp": "C++",
    ".hs": "Haskell",
    ".htm": "HTML",
    ".html": "HTML",
    ".hxx": "C++",
    ".ico": "Image",
    ".ini": "INI",
    ".java": "Java",
    ".jl": "Julia",
    ".jpeg": "Image",
    ".jpg": "Image",
    ".js": "JavaScript",
    ".json": "JSON",
    ".jsonc": "JSON",
    ".jsx": "JavaScript",
    ".kt": "Kotlin",
    ".kts": "Kotlin",
    ".less": "Less",
    ".lock": "Lockfile",
    ".lua": "Lua",
    ".m": "Objective-C",
    ".markdown": "Markdown",
    ".md": "Markdown",
    ".mjs": "JavaScript",
    ".ml": "OCaml",
    ".mli": "OCaml",
    ".mm": "Objective-C++",
    ".mts": "TypeScript",
    ".nim": "Nim",
    ".otf": "Font",
    ".pdf": "PDF",
    ".php": "PHP",
    ".pl": "Perl",
    ".pm": "Perl",
    ".png": "Image",
    ".proto": "Protobuf",
    ".ps1": "PowerShell",
    ".psm1": "PowerShell",
    ".py": "Python",
    ".pyi": "Python",
    ".pyw": "Python",
    ".r": "R",
    ".rb": "Ruby",
    ".rs": "Rust",
    ".rst": "reStructuredText",
    ".sass": "Sass",
    ".scala": "Scala",
    ".scss": "SCSS",
    ".sh": "Shell",
    ".sql": "SQL",
    ".svelte": "Svelte",
    ".svg": "SVG",
    ".swift": "Swift",
    ".tar": "Archive",
    ".tf": "Terraform",
    ".tfvars": "Terraform",
    ".tgz": "Archive",
    ".toml": "TOML",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".ttf": "Font",
    ".txt": "Text",
    ".vue": "Vue",
    ".wasm": "WebAssembly",
    ".webp": "Image",
    ".whl": "Archive",
    ".woff": "Font",
    ".woff2": "Font",
    ".xml": "XML",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".zig": "Zig",
    ".zip": "Archive",
    ".zsh": "Shell",
}

_README_RE = re.compile(
    r"^readme(?:\.(?:md|markdown|rst|txt|adoc))?$",
    re.IGNORECASE,
)
_LICENSE_RE = re.compile(
    r"^(?:license|licence|copying|unlicense)"
    r"(?:[-.](?:mit|apache|bsd|gpl|lgpl|agpl|mpl|isc|lesser))?"
    r"(?:\.(?:md|markdown|rst|txt))?$",
    re.IGNORECASE,
)
_DOC_DIRS = {"doc", "docs", "documentation"}
_DOC_FILENAMES = {
    "authors",
    "authors.md",
    "changelog",
    "changelog.md",
    "changelog.rst",
    "changes.md",
    "code_of_conduct.md",
    "contributing.md",
    "contributing.rst",
    "history.md",
}
_GO_MAIN_RE = re.compile(r"(?m)^\s*package\s+main\b")


def is_skipped_dirname(name: str, extra: frozenset[str] = frozenset()) -> bool:
    """Return True when a directory should not be walked."""
    if name in SKIP_DIR_NAMES or name in extra:
        return True
    lower = name.lower()
    return lower.endswith(".egg-info") or lower.endswith(".dist-info")


def language_for(filename: str) -> str:
    """Classify a file by its name."""
    lower = filename.lower()
    if lower in _DOTFILES:
        return _DOTFILES[lower]
    if lower in _SPECIAL_BASENAMES:
        return _SPECIAL_BASENAMES[lower]
    if lower.startswith("dockerfile.") or lower.startswith("containerfile."):
        return "Dockerfile"
    suffix = _suffix(lower)
    if suffix in _EXTENSIONS:
        return _EXTENSIONS[suffix]
    if lower in {"license", "licence", "copying", "readme", "changelog", "authors", "notice"}:
        return "Text"
    if suffix:
        return f"Other ({suffix})"
    return "Other"


def manifest_kind(filename: str) -> str | None:
    """Return a manifest kind for ``filename``, or None."""
    lower = filename.lower()
    if lower in _MANIFEST_KINDS:
        return _MANIFEST_KINDS[lower]
    if lower.startswith("dockerfile.") or lower.startswith("containerfile."):
        return "Container image"
    if lower.endswith(".csproj"):
        return ".NET project"
    if lower.endswith(".sln"):
        return ".NET solution"
    if lower.endswith(".cabal"):
        return "Haskell Cabal"
    return None


def is_readme_name(filename: str) -> bool:
    return _README_RE.match(filename) is not None


def is_license_name(filename: str) -> bool:
    return _LICENSE_RE.match(filename) is not None


def notable_role(rel_posix: str) -> str | None:
    """Return ``test``, ``docs``, or ``ci`` when a path is worth calling out.

    README and license files have their own section, so they are not repeated
    here unless the filename itself is a test.
    """
    parts = rel_posix.split("/")
    name = parts[-1]
    lower = name.lower()
    parents = {part.lower() for part in parts[:-1]}
    if _looks_like_test(lower):
        return "test"
    if is_readme_name(name) or is_license_name(name):
        return None
    if parents & _DOC_DIRS:
        return "docs"
    if lower in _DOC_FILENAMES:
        return "docs"
    if ".github" in parents and "workflows" in parents and lower.endswith((".yml", ".yaml")):
        return "ci"
    return None


def detect_license_kind(text: str) -> str | None:
    """Identify a common OSI license from the start of a license file.

    The first matching family wins. Ambiguous text returns None rather than a guess.
    """
    head = text[:8000]
    upper = head.upper()
    if "GNU AFFERO GENERAL PUBLIC LICENSE" in upper:
        return "AGPL-3.0" if "VERSION 3" in upper else "AGPL"
    if "GNU LESSER GENERAL PUBLIC LICENSE" in upper or "GNU LGPL" in upper:
        if "VERSION 3" in upper:
            return "LGPL-3.0"
        if "VERSION 2.1" in upper or "VERSION 2" in upper:
            return "LGPL-2.1"
        return "LGPL"
    if "GNU GENERAL PUBLIC LICENSE" in upper:
        if "VERSION 3" in upper:
            return "GPL-3.0"
        if "VERSION 2" in upper:
            return "GPL-2.0"
        return "GPL"
    if "APACHE LICENSE" in upper:
        return "Apache-2.0" if "2.0" in head else "Apache"
    if "MOZILLA PUBLIC LICENSE" in upper:
        return "MPL-2.0" if "2.0" in head else "MPL"
    if "THIS IS FREE AND UNENCUMBERED SOFTWARE" in upper:
        return "Unlicense"
    if "ISC LICENSE" in upper or "PERMISSION TO USE, COPY, MODIFY, AND/OR DISTRIBUTE" in upper:
        return "ISC"
    if "REDISTRIBUTION AND USE IN SOURCE AND BINARY FORMS" in upper:
        if "3-CLAUSE" in upper or "NEITHER THE NAME" in upper:
            return "BSD-3-Clause"
        if "2-CLAUSE" in upper:
            return "BSD-2-Clause"
        return "BSD"
    if "MIT LICENSE" in upper or "PERMISSION IS HEREBY GRANTED, FREE OF CHARGE" in upper:
        return "MIT"
    return None


def _looks_like_test(filename: str) -> bool:
    stem = filename.rsplit(".", 1)[0] if "." in filename else filename
    return (
        stem in {"test", "tests", "spec", "specs"}
        or stem.startswith(("test_", "test-", "spec_", "spec-"))
        or stem.endswith(("_test", "-test", "_spec", "-spec"))
        or filename.endswith(("test.java", "test.kt", "tests.py"))
        or ".test." in filename
        or ".spec." in filename
    )


def looks_like_go_main(blob: bytes) -> bool:
    if b"\0" in blob:
        return False
    text = blob.decode("utf-8", errors="replace")
    return _GO_MAIN_RE.search(text) is not None


def _suffix(lower_name: str) -> str:
    if lower_name.startswith(".") and "." not in lower_name[1:]:
        return lower_name
    dot = lower_name.rfind(".")
    if dot <= 0:
        return ""
    return lower_name[dot:]
