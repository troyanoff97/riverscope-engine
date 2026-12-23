"""Reconcile Pennsylvania's monthly online gaming receipts from XLSX and PDF."""

import argparse
import hashlib
import json
import re
import subprocess
import time
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

import openpyxl
import pdfplumber

HOST = "https://gamingcontrolboard.pa.gov"
INDEX = HOST + "/taxonomy/term/55"
REPORT = HOST + "/news-and-transparency/revenue/interactive-gaming-revenue"
CATEGORIES = ("slots", "table", "poker")
MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]
DATE = re.compile(r"(" + "|".join(MONTHS) + r")\s+(20\d\d)\b")


class Links(HTMLParser):
    def __init__(self, url):
        super().__init__()
        self.base = url
        self.urls = set()

    def handle_starttag(self, tag, attrs):
        if tag == "a" and (href := dict(attrs).get("href")):
            url = urljoin(self.base, href)
            if url.startswith(HOST + "/"):
                self.urls.add(url)


def discover(fetch):
    def links(url):
        parser = Links(url)
        parser.feed(fetch(url, "html").read_text(encoding="utf-8"))
        return sorted(parser.urls)

    pages = [url for url in links(INDEX) if re.fullmatch(re.escape(REPORT) + r"(-fy-\d{8})?", url)]
    if not pages:
        raise ValueError("No interactive gaming reports found in the PGCB index")
    for page in pages:
        files = [
            url
            for url in links(page)
            if "/sites/default/files/" in url and "interactive" in url.lower()
        ]
        pdf = [url for url in files if url.lower().endswith(".pdf")]
        xlsx = [url for url in files if url.lower().endswith(".xlsx")]
        if len(pdf) != 1 or len(xlsx) != 1:
            raise ValueError(f"Expected one PDF and one XLSX at {page}")
        yield page, pdf[0], xlsx[0]


def month_key(month, year):
    return f"{year}-{MONTHS.index(month) + 1:02d}"


def category(label):
    if label == "Interactive Slots":
        return "slots"
    if label.startswith("Banking Tables"):
        return "table"
    if label.startswith("Non-Banking Tables"):
        return "poker"
    return None


def revenue(label, section):
    if section == "poker":
        return label.startswith("Revenue (Rake")
    return label == "Gross Revenue"


def parse_workbook(path):
    """Use the date headers, as older reports have incorrect worksheet names."""
    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        columns = {}
        totals = {}
        in_total = False
        section = None
        for row in book.worksheets[0].values:
            if not columns:
                for i, cell in enumerate(row):
                    if match := DATE.fullmatch(str(cell).strip()):
                        columns[i] = month_key(*match.groups())
            label = str(row[0]).strip()
            if label == "GRAND TOTAL":
                in_total = True
            if not in_total:
                continue
            section = category(label) or section
            if section and revenue(label, section):
                if section in totals:
                    raise ValueError(f"Duplicate {section} totals in {path}")
                totals[section] = {
                    month: Decimal(str(row[i])).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                    for i, month in columns.items()
                }
    finally:
        book.close()
    if len(columns) != 12 or len(set(columns.values())) != 12 or set(totals) != set(CATEGORIES):
        raise ValueError(f"Unexpected PGCB worksheet layout in {path}")
    return {month: {k: totals[k][month] for k in CATEGORIES} for month in columns.values()}


def parse_pages(pages):
    """Older fiscal years split the twelve months horizontally and across pages."""
    results = {}
    active = None
    section = None
    for page, text in enumerate(pages, 1):
        months = [month_key(*m) for m in DATE.findall(text)]
        if not months:
            continue
        if months != active:
            active = None
        for line in text.splitlines():
            label = line.split("$", 1)[0].strip()
            if label == "GRAND TOTAL":
                active = months
                section = None
            if not active:
                continue
            section = category(label) or section
            if not (section and revenue(label, section)):
                continue
            values = re.findall(r"\$([\d,]+)", line)
            if len(values) != len(months) + int(bool(re.search(r"FY \d{4}/\d{4} Total", text))):
                raise ValueError(f"Unexpected number of {section} amounts on PDF page {page}")
            for month, value in zip(months, values[: len(months)], strict=True):
                record = results.setdefault(month, {})
                if section in record:
                    raise ValueError(f"Duplicate {section} value in PDF for {month}")
                record[section] = int(value.replace(",", ""))
    return results


def reconcile(workbook, pdf):
    if set(workbook) != set(pdf):
        raise ValueError("PDF and XLSX month headers differ")
    for month, values in workbook.items():
        if set(pdf[month]) != set(CATEGORIES):
            raise ValueError(f"Missing PDF category for {month}")
        # Future columns contain zeroes. Genuine zero poker receipts are retained.
        if not any(values.values()) and not any(pdf[month].values()):
            continue
        differences = {
            key: pdf[month][key]
            for key, value in values.items()
            if value.quantize(Decimal(1), rounding=ROUND_HALF_UP) != pdf[month][key]
        }
        yield {
            "month": month,
            **{k: float(v) for k, v in values.items()},
            "total": float(sum(values.values())),
            "verified": not differences,
            "pdf_differences": differences,
        }


def revisions(previous, current):
    history = previous.get("revisions", []).copy()
    for old in previous.get("months", []):
        if old["month"] not in current:
            raise ValueError(f"Missing previously published month: {old['month']}")
        new = current[old["month"]]
        for key in CATEGORIES:
            if old[key] != new[key]:
                history.append(
                    {
                        "month": old["month"],
                        "category": key,
                        "before": old[key],
                        "after": new[key],
                        "previous_file": old["xlsx"],
                        "file": new["xlsx"],
                    }
                )
    return history


def collect(cache, collector, offline, previous):
    sources = {}

    def fetch(url, suffix):
        path = cache / f"{hashlib.sha256(url.encode()).hexdigest()[:16]}.{suffix}"
        if not offline:
            subprocess.run(
                [collector, "fetch", "-source", "pgcb", "-url", url, "-out", str(path)],
                check=True,
            )
        manifest = json.loads(Path(f"{path}.json").read_text())
        if (
            manifest["url"] != url
            or hashlib.sha256(path.read_bytes()).hexdigest() != manifest["sha256"]
        ):
            raise ValueError(f"Invalid cached report for {url}")
        sources[url] = {k: manifest[k] for k in ("sha256", "bytes", "fetched_at")}
        return path

    reports = [
        (url, pdf, xlsx, fetch(pdf, "pdf"), fetch(xlsx, "xlsx")) for url, pdf, xlsx in discover(fetch)
    ]
    start = time.perf_counter()
    current = {}
    rows = 0
    for url, pdf, xlsx, document, spreadsheet in reports:
        with pdfplumber.open(document) as file:
            printed = parse_pages(page.extract_text() for page in file.pages)
        for record in reconcile(parse_workbook(spreadsheet), printed):
            rows += 1
            month = record["month"]
            if month in current:
                raise ValueError(f"Multiple fiscal reports contain {month}")
            current[month] = {**record, "page": url, "pdf": pdf, "xlsx": xlsx}
    months = [current[key] for key in sorted(current, reverse=True)]
    if not months:
        raise ValueError("PGCB reports contain no revenue")
    # No missing periods between July 2019 and the latest populated column.
    last_year, last_month = map(int, months[0]["month"].split("-"))
    if len(months) != (last_year - 2019) * 12 + last_month - 6 or months[-1]["month"] != "2019-07":
        raise ValueError("The PGCB monthly series is incomplete")
    return {
        "source": "Pennsylvania Gaming Control Board",
        "url": INDEX,
        "currency": "USD",
        "months": months,
        "revisions": revisions(previous, current),
        "sources": sources,
        "stats": {
            "rows": rows,
            "unique": len(current),
            "duplicates": rows - len(current),
            "rejected": 0,
            "verified": sum(row["verified"] for row in months),
            "reports": len(reports),
            "bytes": sum(s["bytes"] for s in sources.values()),
            "seconds": round(time.perf_counter() - start, 3),
            "processed_at": datetime.now(UTC).isoformat(),
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collector", default="collector")
    parser.add_argument("--cache", type=Path, default=Path("data/pgcb"))
    parser.add_argument("--offline", action="store_true", help="Reuse a complete collector cache")
    parser.add_argument("--output", type=Path, default=Path("web/data/casino.json"))
    args = parser.parse_args()
    out = args.output
    previous = json.loads(out.read_text()) if out.exists() else {}
    result = collect(args.cache, args.collector, args.offline, previous)
    out.parent.mkdir(parents=True, exist_ok=True)
    temp = out.with_suffix(".tmp")
    temp.write_text(json.dumps(result, separators=(",", ":"), allow_nan=False) + "\n")
    temp.replace(out)
    print(json.dumps(result["stats"]))


if __name__ == "__main__":
    main()
