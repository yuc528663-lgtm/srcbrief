# srcbrief

Generate a structured brief of a source tree.

`srcbrief` walks a project directory and prints a readable summary: the project
root and name, languages with file and line counts, a directory overview,
detected manifests and entry points, whether a README and license are present,
and a short list of tests, docs, and CI workflows. Version-control, dependency,
and build directories are skipped. The tool reads files as data. It does not
execute them, and it does not follow symbolic links.

## Install

Python 3.11 or newer. The tool has no runtime dependencies.

From a checkout of this repository:

```bash
python -m pip install .
srcbrief --help
```

Without installing, from the repository root:

```bash
PYTHONPATH=src python -m srcbrief .
```

An editable install is useful while developing:

```bash
python -m pip install -e ".[dev]"
```

## Usage

```bash
srcbrief
srcbrief ./my-project
srcbrief --path ./my-project --format json --output brief.json
srcbrief --max-depth 2 /path/to/repo
srcbrief --ignore scratch --ignore tmp
```

`PATH` defaults to the current working directory. `--path` is the same choice;
if both are set they must be the same directory. `--format` is `markdown`
(the default) or `json`. `--max-depth 0` scans only the root directory, `1`
also scans its child directories, and so on. Omit it to walk the full tree.
`--ignore NAME` skips an extra directory name and can be repeated. `-o FILE`
writes UTF-8 output to a file instead of stdout.

Exit codes are `0` when the brief is written, `1` when the tree or the output
file cannot be read or written, and `2` when the path or the arguments are
invalid.

## What the brief contains

- Project root, directory name, and declared name when a root manifest has one.
  `pyproject.toml` wins over `package.json`, then `Cargo.toml`, then `go.mod`,
  then `composer.json`, `pubspec.yaml`, and `mix.exs`. A nearer manifest wins
  over a deeper one.
- Language breakdown with file counts, line counts, and bytes.
- A directory overview. Small directories list their files. Large directories
  and wide trees are summarized: at most 12 child directories are expanded, and
  a long file list shows 8 paths plus a count of the rest.
- Manifests such as `pyproject.toml`, `package.json`, `go.mod`, `Cargo.toml`,
  `Makefile`, and `Dockerfile`, with name and version when the file says them.
- Entry points, including console scripts, Node `main` and `bin`, Rust binaries
  and libraries, Go `package main`, and conventional files such as `__main__.py`.
- README and license presence. Common license text is labeled (for example MIT).
- Up to 8 tests, 6 docs, and 4 CI workflows.

Line counts treat a last line without a trailing newline as a line. A file with
a NUL byte in the first 8 KiB counts as binary and contributes no lines. A file
larger than 10 MiB contributes a partial line count and a warning. The same
facts are printed by `srcbrief --help`.

## Skipped directories

These directory names are skipped exactly, along with any name ending in
`.egg-info` or `.dist-info`:

`.bzr`, `.cache`, `.cargo`, `.eggs`, `.git`, `.gradle`, `.hg`, `.mypy_cache`,
`.next`, `.nox`, `.nuxt`, `.parcel-cache`, `.pytest_cache`, `.ruff_cache`,
`.svn`, `.tox`, `.venv`, `__pycache__`, `_build`, `bower_components`, `build`,
`cover`, `coverage`, `deps`, `dist`, `env`, `htmlcov`, `jspm_packages`,
`node_modules`, `out`, `site-packages`, `target`, `vendor`, `venv`

Symbolic links are not followed. The contents of a skipped directory are not
walked, so nested skip-names inside one are not counted separately.

## Sample

This is the Markdown brief from running `srcbrief` on this repository. The root
path is the absolute path of that checkout. `.git` is skipped and is not part
of the file counts.

<!-- BEGIN SAMPLE -->
```text
# srcbrief

- **Root:** `/workspace`
- **Directory:** `workspace`
- **Declared name:** `srcbrief` (from `pyproject.toml`)

## Summary

- Files: 13
- Lines: 2624
- Bytes: 86477
- Directories walked: 4
- Directories skipped: 1

## Languages

| Language | Files | Lines | Bytes |
| --- | ---: | ---: | ---: |
| Python | 9 | 2357 | 78648 |
| Markdown | 1 | 190 | 5415 |
| TOML | 1 | 44 | 1228 |
| Text | 1 | 21 | 1071 |
| Ignore file | 1 | 12 | 115 |

## Directory overview

### `./`

13 files, 2624 lines including subdirectories — Python (9), Markdown (1), TOML (1), Text (1), Ignore file (1)

- `.gitignore`
- `LICENSE`
- `README.md`
- `pyproject.toml`

#### `src/`

6 files, 1710 lines — Python (6)

- `src/srcbrief/__init__.py`
- `src/srcbrief/__main__.py`
- `src/srcbrief/classify.py`
- `src/srcbrief/cli.py`
- `src/srcbrief/render.py`
- `src/srcbrief/scan.py`

#### `tests/`

3 files, 647 lines — Python (3)

- `tests/fixture_tree.py`
- `tests/test_cli.py`
- `tests/test_scan.py`

## Manifests

| Path | Kind | Detail |
| --- | --- | --- |
| `pyproject.toml` | Python project | srcbrief 0.1.0 |

## Entry points

| Path | Kind | Detail |
| --- | --- | --- |
| `src/srcbrief/__main__.py` | Python module | — |
| `src/srcbrief/cli.py` | console script | srcbrief = srcbrief.cli:main |

## README and license

- README: `README.md`
- License: `LICENSE` (MIT)

## Notable files

| Path | Role |
| --- | --- |
| `tests/test_cli.py` | test |
| `tests/test_scan.py` | test |
```
<!-- END SAMPLE -->

## Development

```bash
python -m pip install -e ".[dev]"
pytest
```

## License

MIT. See [LICENSE](LICENSE).
