from pathlib import Path

import pytest

from riverscope.preview import search

DATA = Path(__file__).resolve().parents[1] / "web" / "data"


def test_final_wsop_hand_with_sources_and_exact_number():
    [final] = search(DATA, "Как Брайан Раст выиграл последнюю раздачу?")
    assert final["route"] == "#poker/85" and final["id"] == "wsop-85"
    assert final["source"] == "https://zenodo.org/records/13997158"
    assert "Разз" in final["text"] and "5 300 000" in final["text"] and "Brian Rast" in final["text"]
    assert "8d 7h 4h 3d 2s" in final["text"]
    assert search(DATA, "Кто выиграл раздачу WSOP 85?") == [final]
    assert search(DATA, "wsop-85") == [final]
    [en] = search(DATA, "How did Brian Rast win the final hand?", "en")
    assert "Winner: Brian Rast" in en["text"] and "$" not in en["text"]
    assert search(DATA, "WSOP 2023 hand #20")[0]["id"] == "wsop-20"
    results = search(DATA, "James Obst", "en")
    assert len(results) == 3 and all("James Obst" in d["text"] for d in results)


def test_clutch_filters_and_exact_id():
    docs = search(DATA, "Mirage 1v3")
    assert docs == search(DATA, "Покажи клатч 1 против 3 на Мираж")
    assert len(docs) == 3
    assert docs[0]["source"] == "https://doi.org/10.5281/zenodo.22970589"
    assert docs[0]["route"] == "#cs2/mirage-9159-24"
    [doc] = search(DATA, "mirage-9159-24", "en")
    assert "CT 3 vs T 1" in doc["text"] and "Winner: T" in doc["text"]
    assert "bomb exploded" in doc["text"]


def test_month():
    [doc] = search(DATA, "Выручка казино за 2024-12")
    assert "Всего — $223,652,312.35" in doc["text"]
    assert doc["route"] == "#casino/2024-12"
    assert doc["source"].startswith("https://gamingcontrolboard.pa.gov/") and doc["source"].endswith(
        ".xlsx"
    )
    assert "Total" in search(DATA, "2024-12", "en")[0]["text"]


@pytest.mark.parametrize(
    "q",
    [
        "WSOP #19 Rast",
        "wsop-70",
        "wsop-77777",
        "2001-01",
        "Mirage 1v5",
        "mirage-9159-23",
        "geology",
        "",
        "Кто выиграл?",
    ],
)
def test_no_substitution(q):
    assert not search(DATA, q)
