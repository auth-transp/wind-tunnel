#!/usr/bin/env python3
"""Extract only experiment summary files listed on the workbook's second sheet.

Usage (from the repository root):
    python wind-tunnel/scripts/extract_summary_results.py "processed/Processed.7z"
    python wind-tunnel/scripts/extract_summary_results.py "processed/Processed.7z" --dry-run

Requires:
    - openpyxl: python -m pip install openpyxl
    - 7-Zip CLI (7z/7za/7zz on PATH or installed in Program Files), or py7zr
      as a Python fallback: python -m pip install py7zr

The workbook is read-only. Archive contents are indexed without extracting, and
all selected files are extracted in a single pass (important for solid .7z archives).
"""

from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
from pathlib import Path, PureWindowsPath
import shutil
import subprocess
import sys
import tempfile


PATH_COLUMN = "source_summary_results_path_relative"
SOURCE_COLUMN = "source_summary_results_path"
REPORT_NAME = "extraction_report.csv"


class ArchiveError(RuntimeError):
    """Raised when a .7z archive cannot be listed or extracted."""


def _default_workbook() -> Path:
    """Locate excels/results_summary_ALL_kk.xlsx upward from this script."""
    relative = Path("excels") / "results_summary_ALL_kk.xlsx"
    script_dir = Path(__file__).resolve().parent
    for parent in (script_dir, *script_dir.parents):
        candidate = parent / relative
        if candidate.is_file():
            return candidate
    return script_dir.parent / relative


DEFAULT_WORKBOOK = _default_workbook()


def relative_path(value: object) -> str:
    """Normalize separators and reject absolute or unsafe destinations."""
    text = str(value).strip().replace("\\", "/")
    if text.startswith("/") or PureWindowsPath(text).drive:
        raise ValueError("Expected a relative path")
    parts = [part for part in text.split("/") if part not in ("", ".")]
    if not parts or any(part == ".." or ":" in part for part in parts):
        raise ValueError("Empty path, parent traversal, or invalid path component")
    return "/".join(parts)


def fallback_path(value: object) -> str:
    """Recover the same results_<experiment>/... suffix from a full source path."""
    parts = str(value).strip().replace("\\", "/").split("/")
    starts = [i for i, part in enumerate(parts) if part.casefold().startswith("results_exp_")]
    if len(starts) != 1:
        raise ValueError("Cannot identify a unique results_exp_ folder in the source path")
    return relative_path("/".join(parts[starts[0]:]))


def find_7z_executable(override: Path | None = None) -> str | None:
    """Locate a 7-Zip CLI executable if available."""
    if override is not None:
        resolved = shutil.which(str(override)) or (str(override) if override.is_file() else None)
        if not resolved:
            raise ArchiveError(f"7-Zip executable not found: {override}")
        return resolved
    for name in ("7z", "7zz", "7za"):
        found = shutil.which(name)
        if found:
            return found
    for candidate in (
        Path(r"C:\Program Files\7-Zip\7z.exe"),
        Path(r"C:\Program Files (x86)\7-Zip\7z.exe"),
    ):
        if candidate.is_file():
            return str(candidate)
    return None


def _is_directory_entry(entry: dict[str, str]) -> bool:
    if entry.get("Folder") == "+":
        return True
    attrs = entry.get("Attributes", "")
    if not attrs:
        return False
    tokens = attrs.split()
    return "D" in tokens[0] or any(len(tok) == 10 and tok.startswith("d") for tok in tokens)


def _parse_slt_block(lines: list[str]) -> dict[str, str]:
    entry: dict[str, str] = {}
    for line in lines:
        key, sep, value = line.partition(" = ")
        if sep:
            entry[key] = value
        elif line.endswith(" ="):
            entry[line[:-2]] = ""
    return entry


def _list_7z_cli(seven_zip: str, archive_path: Path) -> list[str]:
    proc = subprocess.run(
        [seven_zip, "l", "-slt", "-sccUTF-8", "-p", "--", str(archive_path)],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip() or f"7z exited with code {proc.returncode}"
        raise ArchiveError(detail)

    lines = [line.rstrip("\r\n") for line in proc.stdout.splitlines()]
    try:
        sep_index = lines.index("----------")
    except ValueError as exc:
        raise ArchiveError("Unexpected output from 7z while listing archive") from exc

    header_lines = lines[:sep_index]
    header = _parse_slt_block(header_lines)
    archive_type = header.get("Type", "")
    if archive_type and archive_type.casefold() != "7z":
        raise ArchiveError(f"Expected a .7z archive, got {archive_type!r}")

    members: list[str] = []
    block: list[str] = []
    for line in lines[sep_index + 1:]:
        if not line:
            if block:
                entry = _parse_slt_block(block)
                path = entry.get("Path")
                if path and not _is_directory_entry(entry):
                    members.append(path)
                block = []
        else:
            block.append(line)
    if block:
        entry = _parse_slt_block(block)
        path = entry.get("Path")
        if path and not _is_directory_entry(entry):
            members.append(path)
    return members


def _extract_7z_cli(
    seven_zip: str, archive_path: Path, members: list[str], extract_root: Path, listfile: Path
) -> None:
    if any("*" in member or "?" in member for member in members):
        raise ArchiveError("Archive member names containing wildcard characters (* or ?) are not supported by 7z listfiles")
    listfile.write_text("\n".join(members) + "\n", encoding="utf-8")
    proc = subprocess.run(
        [
            seven_zip,
            "x",
            "-y",
            "-bd",
            "-bb0",
            "-scsUTF-8",
            "-sccUTF-8",
            "-p",
            f"-o{extract_root}",
            f"-i@{listfile}",
            "--",
            str(archive_path),
        ],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip() or f"7z exited with code {proc.returncode}"
        raise ArchiveError(detail)


def _import_py7zr():
    try:
        import py7zr
    except ImportError as exc:
        raise ArchiveError(
            "7-Zip CLI (7z) was not found and py7zr is not installed. "
            "Install 7-Zip (or pass --7z-bin), or run: python -m pip install py7zr"
        ) from exc
    return py7zr


def _list_py7zr(archive_path: Path) -> list[str]:
    py7zr = _import_py7zr()
    try:
        with py7zr.SevenZipFile(archive_path, mode="r") as archive:
            return [info.filename for info in archive.list() if not info.is_directory]
    except Exception as exc:
        raise ArchiveError(str(exc)) from exc


def _extract_py7zr(archive_path: Path, members: list[str], extract_root: Path) -> None:
    py7zr = _import_py7zr()
    try:
        with py7zr.SevenZipFile(archive_path, mode="r") as archive:
            archive.extract(path=extract_root, targets=members)
    except Exception as exc:
        raise ArchiveError(str(exc)) from exc


def read_requests(workbook: Path) -> list[dict]:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise ValueError("Install the Excel reader: python -m pip install openpyxl") from exc

    book = load_workbook(workbook, read_only=True, data_only=True)
    try:
        if len(book.worksheets) < 2:
            raise ValueError("The workbook does not have a second sheet")
        sheet = book.worksheets[1]
        rows = sheet.iter_rows(values_only=True)
        headers = [str(v).strip() if v is not None else "" for v in next(rows, ())]
        if headers.count(PATH_COLUMN) != 1:
            raise ValueError(f"Expected exactly one {PATH_COLUMN!r} column on {sheet.title!r}")
        columns = {name: i for i, name in enumerate(headers) if name}
        requests = []
        for row_number, row in enumerate(rows, 2):
            def cell(name):
                i = columns.get(name)
                return row[i] if i is not None and i < len(row) else None

            experiment = cell("experiment_id")
            raw = cell(PATH_COLUMN)
            source = cell(SOURCE_COLUMN)
            if not any(v is not None and str(v).strip() for v in (experiment, raw, source)):
                continue
            record = dict(
                sheet_row=row_number,
                experiment_id="" if experiment is None else str(experiment).strip(),
                relative_path="",
                path_source=PATH_COLUMN,
                archive_member="",
                status="",
                detail="",
            )
            try:
                if raw is not None and str(raw).strip():
                    record["relative_path"] = relative_path(raw)
                elif source is not None and str(source).strip():
                    record["relative_path"] = fallback_path(source)
                    record["path_source"] = SOURCE_COLUMN
                else:
                    raise ValueError("No relative path or full source path; save calculated formulas in Excel")
            except ValueError as exc:
                record.update(status="invalid_path", detail=str(exc))
            requests.append(record)
        if not requests:
            raise ValueError("No experiment paths were found on the second sheet")
        print(f"Sheet: {sheet.title}; experiment rows: {len(requests)}")
        recovered = sum(r["path_source"] == SOURCE_COLUMN for r in requests)
        if recovered:
            print(f"Recovered {recovered} blank relative paths from {SOURCE_COLUMN}.")
        return requests
    finally:
        book.close()


def extract(
    archive_path: Path,
    workbook: Path,
    output: Path,
    *,
    dry_run: bool = False,
    overwrite: bool = False,
    seven_zip_bin: Path | None = None,
) -> int:
    if not archive_path.is_file():
        raise FileNotFoundError(f"Archive not found: {archive_path}")
    requests = read_requests(workbook)
    output = output.resolve()
    seven_zip = find_7z_executable(seven_zip_bin)

    raw_members = _list_7z_cli(seven_zip, archive_path) if seven_zip else _list_py7zr(archive_path)

    # Index names only. A containing folder such as Camera/Processed/ is allowed.
    by_filename: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for member in raw_members:
        try:
            normalized = relative_path(member).casefold()
        except ValueError:
            continue
        by_filename[normalized.rsplit("/", 1)[-1]].append((normalized, member))

    handled: dict[str, int] = {}
    to_extract: list[tuple[dict, Path]] = []
    for record in requests:
        if record["status"]:
            continue
        path = record["relative_path"]
        key = path.casefold()
        candidates = [
            member
            for name, member in by_filename[key.rsplit("/", 1)[-1]]
            if name == key or name.endswith("/" + key)
        ]
        if len(candidates) != 1:
            record.update(
                status="missing" if not candidates else "ambiguous",
                detail=(
                    "No matching archive member"
                    if not candidates
                    else "Multiple matching members: " + "; ".join(candidates)
                ),
            )
            continue
        member = candidates[0]
        record["archive_member"] = member
        if key in handled:
            record.update(status="duplicate", detail=f"Same path as worksheet row {handled[key]}")
            continue
        handled[key] = record["sheet_row"]
        destination = output.joinpath(*path.split("/"))
        resolved = destination.resolve()
        if not resolved.is_relative_to(output) or resolved == output / REPORT_NAME:
            record.update(status="invalid_path", detail="Destination escapes output or conflicts with report")
            continue
        if destination.exists() and not overwrite:
            record.update(status="exists", detail="Left existing file unchanged; use --overwrite to replace")
            continue
        if destination.is_dir():
            record.update(status="error", detail="Destination is an existing directory")
            continue
        if dry_run:
            record["status"] = "would_extract"
            continue
        to_extract.append((record, destination))

    if to_extract:
        output.mkdir(parents=True, exist_ok=True)
        # Extract all selected files in a single pass into a staging directory on the
        # same volume so solid .7z blocks are decompressed once and moves are atomic.
        with tempfile.TemporaryDirectory(dir=output, prefix=".extract-stage-") as staging:
            staging_path = Path(staging)
            extract_root = staging_path / "files"
            extract_root.mkdir()
            members = [record["archive_member"] for record, _ in to_extract]
            try:
                if seven_zip:
                    _extract_7z_cli(
                        seven_zip, archive_path, members, extract_root, staging_path / "members.txt"
                    )
                else:
                    _extract_py7zr(archive_path, members, extract_root)
            except (OSError, ArchiveError) as exc:
                for record, _ in to_extract:
                    record.update(status="error", detail=str(exc))
            else:
                for record, destination in to_extract:
                    staged = extract_root.joinpath(*relative_path(record["archive_member"]).split("/"))
                    if not staged.is_file():
                        record.update(status="error", detail="Archive member was not extracted")
                        continue
                    try:
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        staged.replace(destination)
                        record["status"] = "extracted"
                    except OSError as exc:
                        record.update(status="error", detail=str(exc))

    counts = Counter(r["status"] for r in requests)
    print("; ".join(f"{status}: {count}" for status, count in sorted(counts.items())))
    for record in requests:
        if record["status"] in {"missing", "ambiguous", "invalid_path", "error"}:
            print(
                f"Row {record['sheet_row']} ({record['experiment_id']}): "
                f"{record['status']}: {record['relative_path']} {record['detail']}",
                file=sys.stderr,
            )
    if not dry_run:
        output.mkdir(parents=True, exist_ok=True)
        report = output / REPORT_NAME
        if not report.resolve().is_relative_to(output):
            raise ValueError("Report path points outside the output folder")
        with report.open("w", newline="", encoding="utf-8-sig") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(requests[0]))
            writer.writeheader()
            writer.writerows(requests)
        print(f"Report: {report}")
    else:
        print("Dry run: no files or folders written.")
    return 1 if any(counts[s] for s in ("missing", "ambiguous", "invalid_path", "error")) else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("archive", type=Path, help="Project .7z archive")
    parser.add_argument(
        "--workbook",
        type=Path,
        default=DEFAULT_WORKBOOK,
        help="Excel workbook; defaults to excels/results_summary_ALL_kk.xlsx in this repository",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("summary_results_extracted"),
        help="Destination folder (default: summary_results_extracted)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Check matches without writing files")
    parser.add_argument("--overwrite", action="store_true", help="Replace existing selected files")
    parser.add_argument(
        "--7z-bin",
        dest="seven_zip_bin",
        type=Path,
        default=None,
        help="Path to the 7z executable (auto-detected if omitted)",
    )
    args = parser.parse_args()
    if args.archive.resolve() == args.workbook.resolve():
        parser.error("The archive and workbook must be different files")
    try:
        return extract(
            args.archive,
            args.workbook,
            args.output,
            dry_run=args.dry_run,
            overwrite=args.overwrite,
            seven_zip_bin=args.seven_zip_bin,
        )
    except (OSError, ValueError, ArchiveError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
