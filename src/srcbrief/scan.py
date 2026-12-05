"""Walk a source tree and build a brief."""

from __future__ import annotations

import json
import os
import re
import tomllib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from srcbrief.classify import (
    NAME_SOURCE_PRIORITY,
    detect_license_kind,
    is_license_name,
    is_readme_name,
    is_skipped_dirname,
    language_for,
    looks_like_go_main,
    manifest_kind,
    notable_role,
)

# Line counts above this size cover only the leading bytes and produce a warning.
LINE_COUNT_LIMIT = 10 * 1024 * 1024
PARSE_LIMIT = 2 * 1024 * 1024

# Overview shape: list files in small directories, and otherwise sample.
LIST_FILE_LIMIT = 15
FILE_SAMPLE = 8
MAX_CHILD_DIRECTORIES = 12
OVERVIEW_DEPTH = 2

MAX_MANIFESTS = 40
MAX_ENTRIES = 40
MAX_READMES = 20
MAX_LICENSES = 20
NOTABLE_LIMITS = {"test": 8, "docs": 6, "ci": 4}

_NODE_INDEXES = (
    "index.js",
    "index.mjs",
    "index.cjs",
    "index.ts",
    "index.tsx",
    "index.jsx",
)
_CONVENTIONAL = {
    "__main__.py": "Python module",
    "main.py": "Python script",
    "manage.py": "Django",
    "main.rs": "Rust binary",
    "main.c": "C program",
    "main.cc": "C++ program",
    "main.cpp": "C++ program",
}


@dataclass(frozen=True, slots=True)
class LanguageStat:
    language: str
    files: int
    lines: int
    byte_count: int


@dataclass(frozen=True, slots=True)
class OverviewNode:
    path: str
    depth: int
    files: int
    lines: int
    languages: tuple[tuple[str, int, int], ...]
    listed_files: tuple[str, ...]
    omitted_files: int
    extra_child_directories: int
    children_summarized: bool


@dataclass(frozen=True, slots=True)
class Manifest:
    path: str
    kind: str
    detail: str | None
    declared_name: str | None


@dataclass(frozen=True, slots=True)
class EntryPoint:
    path: str
    kind: str
    detail: str | None


@dataclass(frozen=True, slots=True)
class LicenseInfo:
    path: str
    kind: str | None


@dataclass(frozen=True, slots=True)
class NotableFile:
    path: str
    role: str


@dataclass(frozen=True, slots=True)
class FileRecord:
    rel_posix: str
    language: str
    lines: int
    size: int
    binary: bool


@dataclass(frozen=True, slots=True)
class Brief:
    root: str
    directory_name: str
    project_name: str
    name_source: str | None
    max_depth: int | None
    extra_ignores: tuple[str, ...]
    file_count: int
    line_count: int
    byte_count: int
    directory_count: int
    skipped_directories: int
    skipped_symlinks: int
    languages: tuple[LanguageStat, ...]
    overview: tuple[OverviewNode, ...]
    manifests: tuple[Manifest, ...]
    entry_points: tuple[EntryPoint, ...]
    readmes: tuple[str, ...]
    licenses: tuple[LicenseInfo, ...]
    notable: tuple[NotableFile, ...]
    warnings: tuple[str, ...]


def normalize_ignores(ignore: Iterable[str]) -> tuple[str, ...]:
    """Return unique directory names to skip in addition to the built-in list."""
    names: list[str] = []
    for raw in ignore:
        name = raw.strip()
        if not name or name in {".", ".."}:
            continue
        if "/" in name or "\\" in name or name in {".", ".."}:
            raise ValueError(f"--ignore expects a directory name, not a path: {raw}")
        if name not in names:
            names.append(name)
    return tuple(sorted(names))


def scan(
    root: Path | str,
    *,
    max_depth: int | None = None,
    ignore: Iterable[str] = (),
) -> Brief:
    """Build a brief for the source tree at ``root``.

    ``max_depth`` limits how many directory levels below the root are entered.
    ``0`` scans only the root directory. ``None`` walks the full tree.

    Directory names in the built-in skip list, names passed in ``ignore``,
    names ending in ``.egg-info`` or ``.dist-info``, and symbolic links are
    not followed. Manifest files are read as data and never executed.
    """
    if max_depth is not None and max_depth < 0:
        raise ValueError("max_depth must be 0 or greater")
    extra = normalize_ignores(ignore)
    root_path = Path(root)
    if not root_path.exists():
        raise FileNotFoundError(root_path)
    if not root_path.is_dir():
        raise NotADirectoryError(root_path)
    resolved = root_path.resolve()

    files, directory_count, skipped_directories, skipped_symlinks, warnings = _collect(
        resolved,
        max_depth=max_depth,
        extra=frozenset(extra),
    )
    included = {item.rel_posix for item in files}
    manifests: list[Manifest] = []
    entries: list[EntryPoint] = []
    for record in files:
        if manifest_kind(PurePosixPath(record.rel_posix).name) is None:
            continue
        manifest, found, parse_warnings = _inspect_manifest(resolved, record, included)
        manifests.append(manifest)
        entries.extend(found)
        warnings.extend(parse_warnings)

    declared_paths = {(item.path, item.kind) for item in entries}
    for record in files:
        kind = _conventional_kind(resolved / record.rel_posix, record.rel_posix)
        if kind is None or (record.rel_posix, kind) in declared_paths:
            continue
        entries.append(EntryPoint(record.rel_posix, kind, None))
        declared_paths.add((record.rel_posix, kind))

    project_name, name_source = _project_name(resolved.name, manifests)
    manifests, manifest_notes = _cap_manifests(manifests)
    entries, entry_notes = _cap_entries(entries)
    warnings.extend(manifest_notes)
    warnings.extend(entry_notes)

    readmes, licenses, doc_notes = _project_docs(resolved, files)
    notable = _notable(files)
    warnings.extend(doc_notes)

    return Brief(
        root=str(resolved),
        directory_name=resolved.name,
        project_name=project_name,
        name_source=name_source,
        max_depth=max_depth,
        extra_ignores=extra,
        file_count=len(files),
        line_count=sum(item.lines for item in files),
        byte_count=sum(item.size for item in files),
        directory_count=directory_count,
        skipped_directories=skipped_directories,
        skipped_symlinks=skipped_symlinks,
        languages=_languages(files),
        overview=_overview(files),
        manifests=manifests,
        entry_points=entries,
        readmes=readmes,
        licenses=licenses,
        notable=notable,
        warnings=tuple(warnings),
    )


def _collect(
    root: Path,
    *,
    max_depth: int | None,
    extra: frozenset[str],
) -> tuple[tuple[FileRecord, ...], int, int, int, list[str]]:
    records: list[FileRecord] = []
    warnings: list[str] = []
    skipped_directories = 0
    skipped_symlinks = 0
    directory_count = 0

    def onerror(err: OSError) -> None:
        location = err.filename or str(root)
        reason = err.strerror or err.__class__.__name__
        warnings.append(f"Unreadable path: {location} ({reason})")

    for dirpath, dirnames, filenames in os.walk(root, followlinks=False, onerror=onerror):
        directory_count += 1
        current = Path(dirpath)
        try:
            depth = len(current.relative_to(root).parts)
        except ValueError:
            depth = 0
        kept: list[str] = []
        for name in sorted(dirnames):
            child = current / name
            if is_skipped_dirname(name, extra):
                skipped_directories += 1
                continue
            if child.is_symlink():
                skipped_symlinks += 1
                continue
            if max_depth is not None and depth >= max_depth:
                continue
            kept.append(name)
        dirnames[:] = kept

        for name in sorted(filenames):
            path = current / name
            if path.is_symlink():
                skipped_symlinks += 1
                continue
            if not path.is_file():
                continue
            rel = path.relative_to(root).as_posix()
            try:
                inspected = _inspect_file(path)
            except OSError as exc:
                reason = exc.strerror or exc.__class__.__name__
                warnings.append(f"Unreadable file: {rel} ({reason})")
                continue
            if inspected.truncated:
                warnings.append(
                    f"{rel}: line count covers the first {_limit_label(LINE_COUNT_LIMIT)} only"
                )
            records.append(
                FileRecord(
                    rel_posix=rel,
                    language=language_for(name),
                    lines=inspected.lines,
                    size=inspected.size,
                    binary=inspected.binary,
                )
            )

    records.sort(key=lambda item: item.rel_posix)
    return tuple(records), directory_count, skipped_directories, skipped_symlinks, warnings


@dataclass(frozen=True, slots=True)
class _Inspect:
    lines: int
    size: int
    binary: bool
    truncated: bool


def _limit_label(limit: int) -> str:
    mib = 1024 * 1024
    if limit >= mib and limit % mib == 0:
        return f"{limit // mib} MiB"
    return f"{limit} bytes"


def _inspect_file(path: Path) -> _Inspect:
    size = path.stat().st_size
    lines = 0
    read = 0
    ends_nl = True
    saw_any = False
    with path.open("rb") as handle:
        prefix = handle.read(min(8192, LINE_COUNT_LIMIT))
        if b"\0" in prefix:
            return _Inspect(0, size, True, False)
        if prefix:
            saw_any = True
            lines += prefix.count(b"\n")
            ends_nl = prefix.endswith(b"\n")
            read += len(prefix)
        while read < LINE_COUNT_LIMIT:
            chunk = handle.read(min(1024 * 1024, LINE_COUNT_LIMIT - read))
            if not chunk:
                break
            saw_any = True
            lines += chunk.count(b"\n")
            ends_nl = chunk.endswith(b"\n")
            read += len(chunk)
        truncated = False
        if read >= LINE_COUNT_LIMIT and handle.read(1):
            truncated = True
    if not saw_any:
        return _Inspect(0, size, False, False)
    if not ends_nl:
        lines += 1
    return _Inspect(lines, size, False, truncated)


def _languages(files: Sequence[FileRecord]) -> tuple[LanguageStat, ...]:
    totals: dict[str, list[int]] = {}
    for item in files:
        slot = totals.setdefault(item.language, [0, 0, 0])
        slot[0] += 1
        slot[1] += item.lines
        slot[2] += item.size
    stats = [
        LanguageStat(name, counts[0], counts[1], counts[2]) for name, counts in totals.items()
    ]
    stats.sort(key=lambda item: (-item.lines, -item.files, item.language.lower()))
    return tuple(stats)


def _parent(rel: str) -> str:
    if "/" not in rel:
        return ""
    return rel.rsplit("/", 1)[0]


def _overview(files: Sequence[FileRecord]) -> tuple[OverviewNode, ...]:
    ordered = tuple(sorted(files, key=lambda item: item.rel_posix))

    def contained(dirpath: str) -> tuple[FileRecord, ...]:
        if not dirpath:
            return ordered
        prefix = dirpath + "/"
        return tuple(
            item for item in ordered if item.rel_posix == dirpath or item.rel_posix.startswith(prefix)
        )

    def child_directories(dirpath: str) -> tuple[str, ...]:
        prefix = f"{dirpath}/" if dirpath else ""
        children: set[str] = set()
        for item in ordered:
            rel = item.rel_posix
            if prefix and not rel.startswith(prefix):
                continue
            rest = rel[len(prefix) :]
            if "/" not in rest:
                continue
            children.add(prefix + rest.split("/", 1)[0])
        return tuple(sorted(children))

    def language_rows(group: Sequence[FileRecord]) -> tuple[tuple[str, int, int], ...]:
        counts: dict[str, list[int]] = {}
        for item in group:
            slot = counts.setdefault(item.language, [0, 0])
            slot[0] += 1
            slot[1] += item.lines
        rows = [(name, slot[0], slot[1]) for name, slot in counts.items()]
        rows.sort(key=lambda row: (-row[1], -row[2], row[0].lower()))
        return tuple(rows)

    nodes: list[OverviewNode] = []

    def emit(dirpath: str) -> None:
        group = contained(dirpath)
        kids = child_directories(dirpath)
        depth = 0 if not dirpath else dirpath.count("/") + 1
        direct = tuple(item for item in group if _parent(item.rel_posix) == dirpath)
        expand = bool(kids) and (
            depth == 0 or (depth < OVERVIEW_DEPTH and len(group) > LIST_FILE_LIMIT)
        )
        shown_kids: tuple[str, ...] = ()
        extra = 0
        if expand:
            if len(kids) > MAX_CHILD_DIRECTORIES:
                ranked = sorted(
                    kids,
                    key=lambda kid: (
                        -len(contained(kid)),
                        -sum(item.lines for item in contained(kid)),
                        kid,
                    ),
                )
                chosen = set(ranked[:MAX_CHILD_DIRECTORIES])
                shown_kids = tuple(kid for kid in kids if kid in chosen)
                extra = len(kids) - len(shown_kids)
            else:
                shown_kids = kids
            pool = direct
        else:
            pool = group
        if len(pool) <= LIST_FILE_LIMIT:
            listed = tuple(item.rel_posix for item in pool)
            omitted = 0
        else:
            listed = tuple(item.rel_posix for item in pool[:FILE_SAMPLE])
            omitted = len(pool) - len(listed)
        nodes.append(
            OverviewNode(
                path="." if dirpath == "" else dirpath,
                depth=depth,
                files=len(group),
                lines=sum(item.lines for item in group),
                languages=language_rows(group),
                listed_files=listed,
                omitted_files=omitted,
                extra_child_directories=extra,
                children_summarized=bool(shown_kids),
            )
        )
        for kid in shown_kids:
            emit(kid)

    emit("")
    return tuple(nodes)


def _project_name(directory_name: str, manifests: Sequence[Manifest]) -> tuple[str, str | None]:
    candidates: list[tuple[int, int, str, str]] = []
    for manifest in manifests:
        if not manifest.declared_name:
            continue
        depth = 0 if "/" not in manifest.path else manifest.path.count("/")
        priority = NAME_SOURCE_PRIORITY.get(PurePosixPath(manifest.path).name.lower(), 50)
        candidates.append((depth, priority, manifest.path, manifest.declared_name))
    if not candidates:
        return directory_name, None
    candidates.sort()
    _depth, _priority, source, name = candidates[0]
    return name, source


def _cap_manifests(manifests: list[Manifest]) -> tuple[tuple[Manifest, ...], list[str]]:
    ordered = sorted(manifests, key=lambda item: (item.path.count("/"), item.path.lower()))
    if len(ordered) <= MAX_MANIFESTS:
        shown = sorted(ordered, key=lambda item: item.path.lower())
        return tuple(shown), []
    kept = ordered[:MAX_MANIFESTS]
    note = f"{len(ordered) - MAX_MANIFESTS} more manifests not listed."
    shown = sorted(kept, key=lambda item: item.path.lower())
    return tuple(shown), [note]


def _cap_entries(entries: list[EntryPoint]) -> tuple[tuple[EntryPoint, ...], list[str]]:
    def sort_key(item: EntryPoint) -> tuple[int, str, str, str]:
        return (item.path.count("/"), item.path.lower(), item.kind, item.detail or "")

    ordered = sorted(entries, key=sort_key)
    unique: list[EntryPoint] = []
    seen: set[tuple[int, str, str, str]] = set()
    for item in ordered:
        key = sort_key(item)
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    ordered = unique
    notes: list[str] = []
    if len(ordered) > MAX_ENTRIES:
        notes.append(f"{len(ordered) - MAX_ENTRIES} more entry points not listed.")
        ordered = ordered[:MAX_ENTRIES]
    shown = sorted(ordered, key=lambda item: (item.path.lower(), item.kind, item.detail or ""))
    return tuple(shown), notes


def _project_docs(
    root: Path, files: Sequence[FileRecord]
) -> tuple[tuple[str, ...], tuple[LicenseInfo, ...], list[str]]:
    readmes = [item.rel_posix for item in files if is_readme_name(PurePosixPath(item.rel_posix).name)]
    licenses: list[LicenseInfo] = []
    warnings: list[str] = []
    for item in files:
        filename = PurePosixPath(item.rel_posix).name
        if not is_license_name(filename):
            continue
        kind = None
        if not item.binary:
            try:
                text = _read_text(root / item.rel_posix, 8192)
            except OSError as exc:
                reason = exc.strerror or exc.__class__.__name__
                warnings.append(f"Unreadable license file: {item.rel_posix} ({reason})")
            else:
                kind = detect_license_kind(text)
        licenses.append(LicenseInfo(item.rel_posix, kind))
    notes: list[str] = []
    readme_tuple = tuple(sorted(readmes))
    if len(readme_tuple) > MAX_READMES:
        notes.append(f"{len(readme_tuple) - MAX_READMES} more README files not listed.")
        readme_tuple = readme_tuple[:MAX_READMES]
    if len(licenses) > MAX_LICENSES:
        notes.append(f"{len(licenses) - MAX_LICENSES} more license files not listed.")
        licenses = licenses[:MAX_LICENSES]
    warnings.extend(notes)
    return readme_tuple, tuple(licenses), warnings


def _notable(files: Sequence[FileRecord]) -> tuple[NotableFile, ...]:
    grouped: dict[str, list[str]] = {"test": [], "docs": [], "ci": []}
    for item in files:
        role = notable_role(item.rel_posix)
        if role is not None:
            grouped[role].append(item.rel_posix)
    chosen: list[NotableFile] = []
    for role in ("test", "docs", "ci"):
        limit = NOTABLE_LIMITS[role]
        for path in sorted(set(grouped[role]))[:limit]:
            chosen.append(NotableFile(path, role))
    return tuple(chosen)


def _conventional_kind(path: Path, rel: str) -> str | None:
    name = PurePosixPath(rel).name
    if name in _CONVENTIONAL:
        return _CONVENTIONAL[name]
    if name.lower() == "program.cs":
        return ".NET program"
    if name != "main.go":
        return None
    try:
        with path.open("rb") as handle:
            blob = handle.read(4096)
    except OSError:
        return None
    if looks_like_go_main(blob):
        return "Go command"
    return None


def _inspect_manifest(
    root: Path, record: FileRecord, included: set[str]
) -> tuple[Manifest, list[EntryPoint], list[str]]:
    path = root / record.rel_posix
    filename = path.name
    kind = manifest_kind(filename)
    assert kind is not None
    lower = filename.lower()
    declared_name: str | None = None
    declared_version: str | None = None
    entries: list[EntryPoint] = []
    warnings: list[str] = []
    try:
        if lower == "pyproject.toml":
            declared_name, declared_version, entries = _parse_pyproject(
                root, path, record.rel_posix, included
            )
        elif lower == "package.json":
            declared_name, declared_version, entries = _parse_package_json(
                root, path, record.rel_posix, included
            )
        elif lower == "composer.json":
            declared_name, declared_version = _parse_composer(path)
        elif lower == "cargo.toml":
            declared_name, declared_version, entries = _parse_cargo(
                root, path, record.rel_posix, included
            )
        elif lower == "go.mod":
            declared_name = _parse_go_mod(path)
        elif lower == "pubspec.yaml":
            declared_name, declared_version = _parse_pubspec(path)
        elif lower == "mix.exs":
            declared_name = _parse_mix(path)
    except (OSError, UnicodeError, ValueError, json.JSONDecodeError, tomllib.TOMLDecodeError) as exc:
        message = str(exc).splitlines()[0] if str(exc) else exc.__class__.__name__
        warnings.append(f"{record.rel_posix}: could not parse: {message}")
    manifest = Manifest(
        path=record.rel_posix,
        kind=kind,
        detail=_detail(declared_name, declared_version),
        declared_name=declared_name,
    )
    return manifest, entries, warnings


def _detail(name: str | None, version: str | None) -> str | None:
    parts = [part for part in (name, version) if part]
    if not parts:
        return None
    return " ".join(parts)


def _read_bytes_limited(path: Path) -> bytes:
    data = path.read_bytes()
    if len(data) > PARSE_LIMIT:
        raise ValueError(f"file is larger than {PARSE_LIMIT} bytes")
    return data


def _read_text(path: Path, limit: int) -> str:
    with path.open("rb") as handle:
        data = handle.read(limit)
    return data.decode("utf-8-sig", errors="replace")


def _parse_pyproject(
    root: Path, path: Path, rel: str, included: set[str]
) -> tuple[str | None, str | None, list[EntryPoint]]:
    data = tomllib.loads(_read_bytes_limited(path).decode("utf-8"))
    project = data.get("project") if isinstance(data.get("project"), dict) else {}
    poetry = {}
    tool = data.get("tool")
    if isinstance(tool, dict) and isinstance(tool.get("poetry"), dict):
        poetry = tool["poetry"]
    name = _string(project.get("name")) or _string(poetry.get("name"))
    version = _string(project.get("version")) or _string(poetry.get("version"))
    entries: list[EntryPoint] = []
    entries.extend(
        _script_entries(root, rel, project.get("scripts"), "console script", included)
    )
    entries.extend(_script_entries(root, rel, project.get("gui-scripts"), "GUI script", included))
    entries.extend(_script_entries(root, rel, poetry.get("scripts"), "console script", included))
    return name, version, entries


def _script_entries(
    root: Path,
    rel: str,
    table: object,
    kind: str,
    included: set[str],
) -> list[EntryPoint]:
    if not isinstance(table, dict):
        return []
    entries: list[EntryPoint] = []
    for script_name, target in table.items():
        if not isinstance(script_name, str) or not isinstance(target, str):
            continue
        module = target.split(":", 1)[0].strip()
        resolved = _resolve_python_module(root, module, included)
        entries.append(EntryPoint(resolved or rel, kind, f"{script_name} = {target}"))
    return entries


def _resolve_python_module(root: Path, module: str, included: set[str]) -> str | None:
    if not module:
        return None
    parts = module.split(".")
    if not all(part.isidentifier() for part in parts):
        return None
    candidates: list[str] = []
    for prefix in ((), ("src",)):
        body = Path(*prefix, *parts)
        candidates.append(body.with_suffix(".py").as_posix())
        candidates.append((body / "__init__.py").as_posix())
    for rel in candidates:
        if rel in included:
            return rel
    return None


def _parse_package_json(
    root: Path, path: Path, rel: str, included: set[str]
) -> tuple[str | None, str | None, list[EntryPoint]]:
    payload = json.loads(_read_bytes_limited(path).decode("utf-8-sig"))
    if not isinstance(payload, dict):
        raise ValueError("expected a JSON object")
    name = _string(payload.get("name"))
    version = _string(payload.get("version"))
    entries: list[EntryPoint] = []
    main = payload.get("main")
    resolved_main: str | None = None
    if isinstance(main, str) and main.strip():
        resolved_main = _resolve_declared(root, path.parent, main.strip(), included)
        entries.append(EntryPoint(resolved_main or rel, "Node main", f"main: {main.strip()}"))
    bin_field = payload.get("bin")
    if isinstance(bin_field, str) and bin_field.strip():
        resolved = _resolve_declared(root, path.parent, bin_field.strip(), included)
        entries.append(EntryPoint(resolved or rel, "Node bin", f"bin: {bin_field.strip()}"))
    elif isinstance(bin_field, dict):
        for bin_name, bin_path in bin_field.items():
            if not isinstance(bin_name, str) or not isinstance(bin_path, str):
                continue
            resolved = _resolve_declared(root, path.parent, bin_path.strip(), included)
            detail = f"{bin_name}: {bin_path.strip()}"
            entries.append(EntryPoint(resolved or rel, "Node bin", detail))
    if not isinstance(main, str):
        for index_name in _NODE_INDEXES:
            candidate = (path.parent / index_name).relative_to(root).as_posix()
            if candidate in included:
                entries.append(EntryPoint(candidate, "Node index", None))
                break
    return name, version, entries


def _parse_composer(path: Path) -> tuple[str | None, str | None]:
    payload = json.loads(_read_bytes_limited(path).decode("utf-8-sig"))
    if not isinstance(payload, dict):
        raise ValueError("expected a JSON object")
    return _string(payload.get("name")), _string(payload.get("version"))


def _parse_cargo(
    root: Path, path: Path, rel: str, included: set[str]
) -> tuple[str | None, str | None, list[EntryPoint]]:
    data = tomllib.loads(_read_bytes_limited(path).decode("utf-8"))
    package = data.get("package") if isinstance(data.get("package"), dict) else {}
    name = _string(package.get("name"))
    version = _string(package.get("version"))
    entries: list[EntryPoint] = []
    bins = data.get("bin")
    saw_bin = False
    if isinstance(bins, list):
        for spec in bins:
            if not isinstance(spec, dict):
                continue
            saw_bin = True
            bin_name = _string(spec.get("name")) or name
            bin_path = _string(spec.get("path")) or "src/main.rs"
            resolved = _resolve_declared(root, path.parent, bin_path, included)
            detail = f"bin: {bin_name}" if bin_name else "bin"
            entries.append(EntryPoint(resolved or rel, "Rust binary", detail))
    if not saw_bin:
        resolved = _resolve_declared(root, path.parent, "src/main.rs", included)
        if resolved:
            detail = f"bin: {name}" if name else None
            entries.append(EntryPoint(resolved, "Rust binary", detail))
    lib = data.get("lib")
    lib_path = "src/lib.rs"
    if isinstance(lib, dict) and isinstance(lib.get("path"), str):
        lib_path = lib["path"]
    resolved_lib = _resolve_declared(root, path.parent, lib_path, included)
    if resolved_lib is not None:
        detail = f"lib: {name}" if name else None
        entries.append(EntryPoint(resolved_lib, "Rust library", detail))
    return name, version, entries


def _parse_go_mod(path: Path) -> str | None:
    text = _read_bytes_limited(path).decode("utf-8")
    for line in text.splitlines():
        stripped = line.split("//", 1)[0].strip()
        if stripped.startswith("module "):
            module = stripped[len("module ") :].strip().strip('"').strip("'")
            return module or None
    return None


def _parse_pubspec(path: Path) -> tuple[str | None, str | None]:
    text = _read_bytes_limited(path).decode("utf-8")
    name = None
    version = None
    for line in text.splitlines():
        if not line or line[0] in {" ", "\t", "#"}:
            continue
        if line.startswith("name:"):
            name = _yaml_scalar(line)
        elif line.startswith("version:"):
            version = _yaml_scalar(line)
    return name, version


def _parse_mix(path: Path) -> str | None:
    text = _read_bytes_limited(path).decode("utf-8")
    match = re.search(r"app:\s*:([A-Za-z0-9_]+)", text)
    if match is None:
        return None
    return match.group(1)


def _yaml_scalar(line: str) -> str | None:
    raw = line.split(":", 1)[1].strip()
    if not raw or raw[0] in {"|", ">"}:
        return None
    if len(raw) >= 2 and raw[0] in {'"', "'"} and raw[-1] == raw[0]:
        raw = raw[1:-1]
    raw = raw.split(" #", 1)[0].strip()
    return raw or None


def _resolve_declared(root: Path, base: Path, spec: str, included: set[str]) -> str | None:
    if not spec or "\x00" in spec:
        return None
    candidate = Path(spec)
    if candidate.is_absolute():
        return None
    try:
        full = (base / candidate).resolve()
        rel = full.relative_to(root).as_posix()
    except (OSError, ValueError):
        return None
    if rel not in included:
        return None
    return rel


def _string(value: object) -> str | None:
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return None
