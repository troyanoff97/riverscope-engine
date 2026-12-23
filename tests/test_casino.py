from decimal import Decimal

import openpyxl
import pytest

from riverscope import casino


def test_discovery_stays_on_official_site(tmp_path):
    def fetch(url, extension):
        assert extension == "html"
        file = tmp_path / "input.html"
        if url == casino.INDEX:
            file.write_text(
                f'<a href="{casino.REPORT}">FY</a><a href="https://example.org/">ignore</a>'
            )
        else:
            assert url == casino.REPORT
            file.write_text(
                '<a href="/sites/default/files/Interactive.pdf">PDF</a>'
                '<a href="https://example.org/sites/default/files/Interactive.xlsx">XLSX</a>'
                '<a href="/sites/default/files/Interactive.xlsx">XLSX</a>'
            )
        return file

    prefix = casino.HOST + "/sites/default/files/Interactive"
    assert list(casino.discover(fetch)) == [(casino.REPORT, prefix + ".pdf", prefix + ".xlsx")]


def test_read_months_from_cells_and_ignore_operator_rows(tmp_path):
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "FY 2020-21"  # A reused tab can carry the wrong fiscal year.
    sheet.append([None, *[f"{m} 2023" for m in casino.MONTHS]])
    sheet.append(["Interactive Slots"])
    sheet.append(["Gross Revenue", 900])
    sheet.append(["GRAND TOTAL"])
    for label in (
        "Interactive Slots",
        "Banking Tables 2",
        "Non-Banking Tables (Poker) 3",
    ):
        sheet.append([label])
        metric = "Revenue (Rake & Tournament Fees)" if "Poker" in label else "Gross Revenue"
        sheet.append([metric, 15.499999999, *([0] * 11)])
    path = tmp_path / "fy.xlsx"
    book.save(path)
    values = casino.parse_workbook(path)
    assert len(values) == 12
    assert values["2023-01"] == dict.fromkeys(casino.CATEGORIES, Decimal("15.50"))


def test_reconcile_split_pages_rounding_and_zero_columns():
    pages = [
        "July 2025 August 2025\nGRAND TOTAL\nInteractive Slots",
        (
            "July 2025 August 2025\nGross Revenue $1,001 $0\nBanking Tables 2\nGross Revenue $2 $0\n"
            "Non-Banking Tables (Poker) 3\nRevenue (Rake & Tournament Fees) $0 $0"
        ),
    ]
    workbook = {
        "2025-07": {
            "slots": Decimal("1000.50"),
            "table": Decimal("2.22"),
            "poker": Decimal(0),
        },
        "2025-08": dict.fromkeys(casino.CATEGORIES, Decimal(0)),
    }
    pdf = casino.parse_pages(pages)
    (row,) = casino.reconcile(workbook, pdf)
    assert row["verified"] and row["total"] == 1002.72 and row["poker"] == 0
    pdf["2025-07"]["slots"] = 998
    (row,) = casino.reconcile(workbook, pdf)
    assert not row["verified"] and row["pdf_differences"] == {"slots": 998}
    del pdf["2025-07"]["poker"]
    with pytest.raises(ValueError, match="Missing PDF category"):
        list(casino.reconcile(workbook, pdf))


def test_revision_replaces_month_and_records_difference_once():
    old = {"month": "2026-01", "slots": 1, "table": 2, "poker": 3, "xlsx": "old.xlsx"}
    updated = dict(old, slots=5, xlsx="new.xlsx")
    current = {updated["month"]: updated}
    history = casino.revisions({"months": [old]}, current)
    assert history == [
        {
            "month": "2026-01",
            "category": "slots",
            "before": 1,
            "after": 5,
            "previous_file": "old.xlsx",
            "file": "new.xlsx",
        }
    ]
    assert casino.revisions({"months": [updated], "revisions": history}, current) == history
    with pytest.raises(ValueError, match="Missing previously published month"):
        casino.revisions({"months": [old]}, {})
