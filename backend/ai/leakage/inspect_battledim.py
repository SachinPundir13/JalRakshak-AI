"""Inspect downloaded BattLeDIM files BEFORE any modelling: shapes, time axes, gaps, ranges, label files.

Usage (from backend/):  python -m ai.leakage.inspect_battledim "C:\\path\\to\\battledim_download" [--out report.txt]
Handles ';' or ',' or tab delimiters, decimal commas, CSV/TXT/XLSX. Read-only: never modifies the data.
"""
from __future__ import annotations

import argparse
import io
import sys
from pathlib import Path

import pandas as pd

SUFFIXES = {".csv", ".txt", ".xlsx", ".xls"}


def _sniff(sample: str) -> tuple[str, str]:
    delimiter = max(";\t|,", key=lambda d: sample.count(d))
    decimal = "," if delimiter == ";" else "."
    return delimiter, decimal


def _time_summary(frame: pd.DataFrame) -> list[str]:
    out = []
    for col in frame.columns[:3]:
        if pd.api.types.is_numeric_dtype(frame[col]):
            continue
        parsed = pd.to_datetime(frame[col], errors="coerce")
        if parsed.notna().mean() < 0.9:
            continue
        step = parsed.diff().dt.total_seconds().div(60)
        out.append(f"  time column '{col}': {parsed.min()} -> {parsed.max()} | median step {step.median():.1f} min | "
                   f"steps != median: {(step.dropna() != step.median()).sum()} | duplicate stamps: {int(parsed.duplicated().sum())}")
        break
    return out


def _xlsx_summary(path: Path) -> list[str]:
    """Lazy, read-only scan: never loads a whole workbook into memory (the 2019 file is ~90 MB)."""
    from openpyxl import load_workbook

    out = []
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        for sheet in workbook.worksheets:
            rows, first, last, width = 0, None, None, 0
            head = []
            for row in sheet.iter_rows(values_only=True):
                if rows < 6:
                    head.append(row[:8])
                width = max(width, len(row))
                if row and row[0] is not None:
                    first = row[0] if first is None else first
                    last = row[0]
                rows += 1
            out.append(f"  sheet '{sheet.title}': {rows:,} rows x {width} cols | first cell of col A: {first!r} | last: {last!r}")
            out += ["    " + str(list(r)) for r in head]
    finally:
        workbook.close()
    return out


def describe(path: Path) -> list[str]:
    lines = [f"=== {path.name}"]
    try:
        lines[0] += f" ({path.stat().st_size / 1e6:.2f} MB)"
        if path.suffix.lower() == ".xlsx":
            return lines + _xlsx_summary(path)
        if path.suffix.lower() == ".xls":
            lines.append("  legacy .xls: open it in Excel and save as .xlsx or .csv, then re-run")
            return lines
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        head = text[:4000]
        if len(text.splitlines()) < 40 and path.suffix.lower() == ".txt":
            lines += ["  " + l for l in text.splitlines()[:40]]
            return lines
        delimiter, decimal = _sniff(head)
        frame = pd.read_csv(io.StringIO(text), sep=delimiter, decimal=decimal, low_memory=False)
        lines.append(f"  {frame.shape[0]:,} rows x {frame.shape[1]} columns | delimiter {delimiter!r} decimal {decimal!r}")
        lines.append("  columns: " + ", ".join(map(str, frame.columns[:10])) + (" ..." if frame.shape[1] > 10 else ""))
        lines += _time_summary(frame)
        numeric = frame.select_dtypes("number")
        if not numeric.empty:
            lines.append(f"  numeric columns: {numeric.shape[1]} | missing: {numeric.isna().mean().mean() * 100:.2f}% | "
                         f"all-zero columns: {(numeric.fillna(0) == 0).all().sum()} | constant columns: {(numeric.nunique() <= 1).sum()}")
            for col in numeric.columns[:4]:
                s = numeric[col]
                lines.append(f"    {col}: min {s.min():.4g} | median {s.median():.4g} | max {s.max():.4g}")
        else:
            lines += ["  first rows:"] + ["    " + str(r) for r in frame.head(5).astype(str).values.tolist()]
    except Exception as exc:  # report, never crash the whole inspection
        lines.append(f"  could not parse: {type(exc).__name__}: {exc}")
    return lines


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--out", type=Path, default=Path("battledim_inspection.txt"))
    args = parser.parse_args(argv)
    files = sorted(p for p in args.folder.rglob("*") if p.is_file() and p.suffix.lower() in SUFFIXES)
    if not files:
        raise SystemExit(f"No csv/txt/xlsx files found under {args.folder}")
    report = [f"BattLeDIM inspection of {args.folder} ({len(files)} files)"]
    for path in files:
        report += describe(path)
    text = "\n".join(report)
    args.out.write_text(text, encoding="utf-8")
    print(text)
    print(f"\nSaved to {args.out.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
