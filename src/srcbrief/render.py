"""Render a brief as Markdown or JSON."""

from __future__ import annotations

import json

from srcbrief.scan import Brief, OverviewNode


def render(brief: Brief, fmt: str) -> str:
    """Render ``brief`` as ``markdown`` or ``json``."""
    if fmt == "json":
        return render_json(brief)
    if fmt == "markdown":
        return render_markdown(brief)
    raise ValueError(f"unknown format: {fmt}")


def render_json(brief: Brief) -> str:
    return json.dumps(as_dict(brief), indent=2, ensure_ascii=False) + "\n"


def render_markdown(brief: Brief) -> str:
    lines: list[str] = [f"# {_single_line(brief.project_name)}", ""]
    lines.append(f"- **Root:** `{brief.root}`")
    lines.append(f"- **Directory:** `{brief.directory_name}`")
    if brief.name_source:
        lines.append(
            f"- **Declared name:** `{brief.project_name}` (from `{brief.name_source}`)"
        )
    if brief.max_depth is not None:
        lines.append(f"- **Max depth:** {brief.max_depth}")
    if brief.extra_ignores:
        joined = ", ".join(f"`{name}`" for name in brief.extra_ignores)
        lines.append(f"- **Extra ignored names:** {joined}")
    lines.append("")
    lines.extend(_summary(brief))
    lines.extend(_languages(brief))
    lines.extend(_overview(brief))
    lines.extend(_table_section("Manifests", brief.manifests, ("Path", "Kind", "Detail"), _manifest_row))
    lines.extend(
        _table_section(
            "Entry points",
            brief.entry_points,
            ("Path", "Kind", "Detail"),
            _entry_row,
        )
    )
    lines.extend(_docs(brief))
    lines.extend(_notable(brief))
    if brief.warnings:
        lines.append("## Warnings")
        lines.append("")
        for warning in brief.warnings:
            lines.append(f"- {_single_line(warning)}")
        lines.append("")
    return "\n".join(lines).rstrip("\n") + "\n"


def as_dict(brief: Brief) -> dict[str, object]:
    """Return the JSON-compatible form of ``brief``."""
    return {
        "project": {
            "name": brief.project_name,
            "directory": brief.directory_name,
            "root": brief.root,
            "name_source": brief.name_source,
        },
        "options": {
            "max_depth": brief.max_depth,
            "extra_ignores": list(brief.extra_ignores),
        },
        "summary": {
            "files": brief.file_count,
            "lines": brief.line_count,
            "bytes": brief.byte_count,
            "directories": brief.directory_count,
            "skipped_directories": brief.skipped_directories,
            "skipped_symlinks": brief.skipped_symlinks,
        },
        "languages": [
            {
                "language": item.language,
                "files": item.files,
                "lines": item.lines,
                "bytes": item.byte_count,
            }
            for item in brief.languages
        ],
        "overview": [_overview_dict(node) for node in brief.overview],
        "manifests": [
            {"path": item.path, "kind": item.kind, "detail": item.detail}
            for item in brief.manifests
        ],
        "entry_points": [
            {"path": item.path, "kind": item.kind, "detail": item.detail}
            for item in brief.entry_points
        ],
        "readme": list(brief.readmes),
        "license": [{"path": item.path, "kind": item.kind} for item in brief.licenses],
        "notable": [{"path": item.path, "role": item.role} for item in brief.notable],
        "warnings": list(brief.warnings),
    }


def _summary(brief: Brief) -> list[str]:
    lines = [
        "## Summary",
        "",
        f"- Files: {brief.file_count}",
        f"- Lines: {brief.line_count}",
        f"- Bytes: {brief.byte_count}",
        f"- Directories walked: {brief.directory_count}",
        f"- Directories skipped: {brief.skipped_directories}",
    ]
    if brief.skipped_symlinks:
        lines.append(f"- Symlinks skipped: {brief.skipped_symlinks}")
    lines.append("")
    return lines


def _languages(brief: Brief) -> list[str]:
    lines = ["## Languages", ""]
    if not brief.languages:
        lines.append("No files counted.")
        lines.append("")
        return lines
    lines.append("| Language | Files | Lines | Bytes |")
    lines.append("| --- | ---: | ---: | ---: |")
    for item in brief.languages:
        lines.append(
            f"| {_cell(item.language)} | {item.files} | {item.lines} | {item.byte_count} |"
        )
    lines.append("")
    return lines


def _overview(brief: Brief) -> list[str]:
    lines = ["## Directory overview", ""]
    if brief.file_count == 0:
        lines.append("No files.")
        lines.append("")
        return lines
    for node in brief.overview:
        level = min(3 + node.depth, 6)
        label = "`./`" if node.path == "." else f"`{node.path}/`"
        lines.append(f"{'#' * level} {label}")
        lines.append("")
        lines.append(_overview_stats(node))
        lines.append("")
        for rel in node.listed_files:
            lines.append(f"- `{_tick(rel)}`")
        if node.listed_files:
            lines.append("")
        if node.omitted_files:
            noun = "file" if node.omitted_files == 1 else "files"
            lines.append(f"{node.omitted_files} more {noun} not listed.")
            lines.append("")
        if node.extra_child_directories:
            noun = "directory" if node.extra_child_directories == 1 else "directories"
            lines.append(f"{node.extra_child_directories} more {noun} not shown.")
            lines.append("")
    return lines


def _overview_stats(node: OverviewNode) -> str:
    files = "1 file" if node.files == 1 else f"{node.files} files"
    counted = "1 line" if node.lines == 1 else f"{node.lines} lines"
    text = f"{files}, {counted}"
    if node.children_summarized:
        text += " including subdirectories"
    if not node.languages:
        return text
    shown = node.languages[:8]
    parts = [f"{name} ({count})" for name, count, _lines in shown]
    extra = len(node.languages) - len(shown)
    if extra:
        parts.append(f"+{extra} more")
    return text + " — " + ", ".join(parts)


def _docs(brief: Brief) -> list[str]:
    lines = ["## README and license", ""]
    if brief.readmes:
        for path in brief.readmes:
            lines.append(f"- README: `{path}`")
    else:
        lines.append("- README: not found")
    if brief.licenses:
        for item in brief.licenses:
            if item.kind:
                lines.append(f"- License: `{item.path}` ({item.kind})")
            else:
                lines.append(f"- License: `{item.path}` (type not identified)")
    else:
        lines.append("- License: not found")
    lines.append("")
    return lines


def _notable(brief: Brief) -> list[str]:
    lines = ["## Notable files", ""]
    if not brief.notable:
        lines.append("None.")
        lines.append("")
        return lines
    lines.append("| Path | Role |")
    lines.append("| --- | --- |")
    for item in brief.notable:
        lines.append(f"| `{_tick(item.path)}` | {_cell(item.role)} |")
    lines.append("")
    return lines


def _table_section(title: str, rows: tuple, headers: tuple[str, str, str], render_row) -> list[str]:
    lines = [f"## {title}", ""]
    if not rows:
        lines.append("None detected.")
        lines.append("")
        return lines
    lines.append(f"| {headers[0]} | {headers[1]} | {headers[2]} |")
    lines.append("| --- | --- | --- |")
    for row in rows:
        lines.append(render_row(row))
    lines.append("")
    return lines


def _manifest_row(item) -> str:
    return f"| `{_tick(item.path)}` | {_cell(item.kind)} | {_cell(item.detail) or '—'} |"


def _entry_row(item) -> str:
    return f"| `{_tick(item.path)}` | {_cell(item.kind)} | {_cell(item.detail) or '—'} |"


def _overview_dict(node: OverviewNode) -> dict[str, object]:
    return {
        "path": node.path,
        "depth": node.depth,
        "files": node.files,
        "lines": node.lines,
        "languages": [
            {"language": name, "files": files, "lines": lines}
            for name, files, lines in node.languages
        ],
        "files_listed": list(node.listed_files),
        "omitted_files": node.omitted_files,
        "extra_child_directories": node.extra_child_directories,
        "children_summarized": node.children_summarized,
    }


def _cell(value: str | None) -> str:
    if not value:
        return ""
    cleaned = value.replace("\\", "\\\\").replace("|", "\\|").replace("`", "'")
    return _single_line(cleaned)


def _tick(value: str) -> str:
    return value.replace("`", "'")


def _single_line(value: str) -> str:
    return value.replace("\r", " ").replace("\n", " ")
