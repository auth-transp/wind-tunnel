#!/usr/bin/env python3
"""Extract only experiment summary files listed on the workbook's second sheet.

Usage (from the repository root):
    python wind-tunnel/scripts/extract_summary_results.py "D:/data/project.zip"
    python wind-tunnel/scripts/extract_summary_results.py "D:/data/project.zip" --dry-run

Requires openpyxl: python -m pip install openpyxl
The workbook is read only. ZIP contents are indexed without extracting them.
"""

from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
from pathlib import Path, PureWindowsPath
import shutil
import sys
import tempfile
from zipfile import BadZipFile, ZipFile


PATH_COLUMN = "source_summary_results_path_relative"
SOURCE_COLUMN = "source_summary_results_path"
DEFAULT_WORKBOOK = Path(__file__).resolve().parents[2] / "excels/results_summary_ALL_kk.xlsx"
REPORT_NAME = "extraction_report.csv"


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
            record = dict(sheet_row=row_number, experiment_id=experiment or "",
                          relative_path="", path_source=PATH_COLUMN,
                          archive_member="", status="", detail="")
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


def extract(zip_path: Path, workbook: Path, output: Path, *, dry_run=False, overwrite=False) -> int:
    requests = read_requests(workbook)
    output = output.resolve()
    with ZipFile(zip_path) as archive:
        # Index names only. A containing folder such as Camera/Processed/ is allowed.
        by_filename = defaultdict(list)
        for member in archive.infolist():
            if member.is_dir():
                continue
            try:
                normalized = relative_path(member.filename).casefold()
            except ValueError:
                continue
            by_filename[normalized.rsplit("/", 1)[-1]].append((normalized, member))

        handled = {}
        for record in requests:
            if record["status"]:
                continue
            path = record["relative_path"]
            key = path.casefold()
            candidates = [member for name, member in by_filename[key.rsplit("/", 1)[-1]]
                          if name == key or name.endswith("/" + key)]
            if len(candidates) != 1:
                record.update(status="missing" if not candidates else "ambiguous",
                              detail="No matching archive member" if not candidates else
                              "Multiple matching members: " + "; ".join(m.filename for m in candidates))
                continue
            member = candidates[0]
            record["archive_member"] = member.filename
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
            if dry_run:
                record["status"] = "would_extract"
                continue
            temporary = None
            try:
                destination.parent.mkdir(parents=True, exist_ok=True)
                # Stream just this member; a temporary file avoids partial CSV outputs.
                with archive.open(member) as source, tempfile.NamedTemporaryFile(
                    dir=destination.parent, prefix=".extract-", delete=False
                ) as target:
                    temporary = Path(target.name)
                    shutil.copyfileobj(source, target, length=1024 * 1024)
                temporary.replace(destination)
                record["status"] = "extracted"
            except (OSError, RuntimeError, BadZipFile, NotImplementedError) as exc:
                record.update(status="error", detail=str(exc))
            finally:
                if temporary is not None and temporary.exists():
                    temporary.unlink()

    counts = Counter(r["status"] for r in requests)
    print("; ".join(f"{status}: {count}" for status, count in sorted(counts.items())))
    for record in requests:
        if record["status"] in {"missing", "ambiguous", "invalid_path", "error"}:
            print(f"Row {record['sheet_row']} ({record['experiment_id']}): "
                  f"{record['status']}: {record['relative_path']} {record['detail']}", file=sys.stderr)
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
    parser.add_argument("archive", type=Path, help="Project ZIP file (not a .7z archive)")
    parser.add_argument("--workbook", type=Path, default=DEFAULT_WORKBOOK,
                        help="Excel workbook; defaults to excels/results_summary_ALL_kk.xlsx in this repository")
    parser.add_argument("--output", type=Path, default=Path("summary_results_extracted"),
                        help="Destination folder (default: summary_results_extracted)")
    parser.add_argument("--dry-run", action="store_true", help="Check matches without writing files")
    parser.add_argument("--overwrite", action="store_true", help="Replace existing selected files")
    args = parser.parse_args()
    if args.archive.resolve() == args.workbook.resolve():
        parser.error("The archive and workbook must be different files")
    try:
        return extract(args.archive, args.workbook, args.output,
                       dry_run=args.dry_run, overwrite=args.overwrite)
    except (OSError, ValueError, BadZipFile) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
