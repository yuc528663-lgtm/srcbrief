"""Command-line interface for srcbrief."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from srcbrief import __version__
from srcbrief.classify import SKIP_DIR_NAMES
from srcbrief.render import render
from srcbrief.scan import normalize_ignores, scan


def build_parser() -> argparse.ArgumentParser:
    """Return the argument parser used by ``srcbrief`` and ``--help``."""
    parser = argparse.ArgumentParser(
        prog="srcbrief",
        description=(
            "Generate a structured brief of a source tree.\n"
            "\n"
            "Walk PATH, skip VCS, dependency, and build directories, and print "
            "the project name, a language and line-count breakdown, a directory "
            "overview, detected manifests and entry points, README and license "
            "presence, and a short list of tests, docs, and CI workflows. "
            "The printed root is the resolved directory path. "
            "Manifests are read as data and are never executed."
        ),
        epilog=_epilog(),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "path",
        nargs="?",
        metavar="PATH",
        help=(
            "Directory to brief. Defaults to the current working directory "
            "when omitted. If PATH and --path are both set, they must refer "
            "to the same directory."
        ),
    )
    parser.add_argument(
        "--path",
        dest="path_flag",
        metavar="DIR",
        help="Directory to brief. Equivalent to the positional PATH.",
    )
    parser.add_argument(
        "-f",
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="Output format. markdown is the default. json prints one JSON document.",
    )
    parser.add_argument(
        "--max-depth",
        type=int,
        default=None,
        metavar="N",
        help=(
            "Do not enter directories deeper than N levels below the root. "
            "0 scans only the root directory, 1 also scans its child "
            "directories, and so on. Default: unlimited. Skipped directory "
            "names that are visible at the walked depth are still counted."
        ),
    )
    parser.add_argument(
        "--ignore",
        action="append",
        default=None,
        metavar="NAME",
        help=(
            "Additional directory name to skip, matched exactly. Repeat the "
            "flag to skip more names. This does not replace the built-in "
            "skip list. NAME is a single path segment, not a path."
        ),
    )
    parser.add_argument(
        "-o",
        "--output",
        metavar="FILE",
        help="Write the brief to FILE instead of stdout. The file is UTF-8.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"srcbrief {__version__}",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the CLI. Return a process exit code and do not call ``sys.exit``."""
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        code = exc.code
        if code is None:
            return 0
        return code if isinstance(code, int) else 1

    try:
        if args.max_depth is not None and args.max_depth < 0:
            raise ValueError("--max-depth must be 0 or greater")
        ignores = normalize_ignores(args.ignore or [])
        target = _target_from_args(args.path, args.path_flag)
    except ValueError as exc:
        print(f"srcbrief: {exc}", file=sys.stderr)
        return 2

    if not target.exists():
        print(
            f"srcbrief: cannot brief {target}: no such file or directory",
            file=sys.stderr,
        )
        return 2
    if not target.is_dir():
        print(f"srcbrief: cannot brief {target}: not a directory", file=sys.stderr)
        return 2

    try:
        brief = scan(target, max_depth=args.max_depth, ignore=ignores)
        text = render(brief, args.format)
    except OSError as exc:
        detail = exc.strerror or str(exc)
        print(f"srcbrief: cannot brief {target}: {detail}", file=sys.stderr)
        return 1

    try:
        if args.output:
            Path(args.output).write_text(text, encoding="utf-8")
        else:
            sys.stdout.write(text)
    except OSError as exc:
        detail = exc.strerror or str(exc)
        print(f"srcbrief: cannot write output: {detail}", file=sys.stderr)
        return 1
    return 0


def _target_from_args(positional: str | None, flag: str | None) -> Path:
    chosen: list[str] = []
    if positional is not None:
        chosen.append(positional)
    if flag is not None:
        chosen.append(flag)
    if not chosen:
        return Path.cwd()
    if len(chosen) == 2 and not _same_path(chosen[0], chosen[1]):
        raise ValueError("positional path and --path must be the same directory")
    return Path(chosen[0])


def _same_path(left: str, right: str) -> bool:
    left_path = Path(left)
    right_path = Path(right)
    if left_path.exists() and right_path.exists():
        try:
            return left_path.resolve() == right_path.resolve()
        except OSError:
            return False
    return left_path.absolute() == right_path.absolute()


def _epilog() -> str:
    names = _wrapped_names(sorted(SKIP_DIR_NAMES))
    return f"""\
examples:
  srcbrief
  srcbrief ./my-project
  srcbrief --path ./my-project --format json --output brief.json
  srcbrief --max-depth 2 /path/to/repo
  srcbrief --ignore scratch --ignore tmp

what is counted:
  Text files contribute a line count. A final line without a trailing
  newline is counted. Files with a NUL byte in the first 8 KiB count as
  binary and contribute 0 lines. Files larger than 10 MiB contribute a
  partial line count and a warning.

skipped directory names:
{names}

  Also skipped: names ending in .egg-info or .dist-info, and symbolic
  links (they are not followed). Contents of a skipped directory are not
  walked.

exit codes:
  0  the brief was written
  1  the tree or the output file could not be read or written
  2  PATH or the arguments are invalid
"""


def _wrapped_names(names: list[str], width: int = 76) -> str:
    indent = "  "
    lines: list[str] = []
    current = indent
    for name in names:
        addition = name if current == indent else ", " + name
        if len(current) + len(addition) > width and current != indent:
            lines.append(current + ",")
            current = indent + name
        else:
            current += addition
    if current != indent:
        lines.append(current)
    return "\n".join(lines)
