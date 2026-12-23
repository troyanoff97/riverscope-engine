"""Evidence from the compact public exports, without the local database stack."""

import json
import re
from pathlib import Path

VARIANTS = {
    "Razz": "Разз",
    "Seven-card stud": "Семикарточный стад",
    "Stud Hi-Lo": "Стад хай-лоу",
    "Omaha Hi-Lo": "Омаха хай-лоу",
    "Pot-limit Omaha": "Пот-лимитная омаха",
    "No-limit Texas Hold’em": "Безлимитный холдем",
    "Limit Texas Hold’em": "Лимитный холдем",
    "2-7 triple draw": "2-7 трипл-дро",
    "2-7 single draw": "2-7 сингл-дро",
}
REASONS = {
    "bomb_exploded": ("взрыв бомбы", "bomb exploded"),
    "bomb_defused": ("бомба обезврежена", "bomb defused"),
    "ct_killed": ("все CT выбыли", "CT eliminated"),
    "t_killed": ("все T выбыли", "T eliminated"),
    "time_ran_out": ("время вышло", "time ran out"),
}


def _hand(h, source, ru):
    variant = h["variant"]
    if ru:
        title = h["title"].replace("Event #", "Турнир №").replace("Hand ", "Раздача №")
        text = f"{VARIANTS.get(variant, variant)}. Банк — {h['pot']:,} фишек.".replace(",", " ")
        text += (
            f" Банк забрали — {h['winner']}."
            if " / " in h["winner"]
            else f" Победитель — {h['winner']}."
        )
    else:
        title = h["title"]
        text = f"{variant}. Pot: {h['pot']:,} chips. Winner: {h['winner']}."
    if h["winning_low"]:
        low = sorted(h["winning_low"], key=lambda c: "A23456789TJQK".index(c[0]), reverse=True)
        text += (" Младшая комбинация — " if ru else " Winning low: ") + " ".join(low) + "."
    text += (" За столом — " if ru else " Players: ") + ", ".join(h["players"]) + "."
    return {
        "id": h["id"],
        "title": title,
        "text": text,
        "source": source,
        "route": f"#poker/{h['number']}",
    }


def _round(row, source, ru):
    frame = row["frames"][row["start"]]
    reason = REASONS[row["reason"]][0 if ru else 1]
    sides = f"CT {len(frame['ct'])} vs T {len(frame['t'])}"
    if ru:
        title = f"{row['map']} · Матч {row['match']} · Раунд {row['round']}"
        text = f"{frame['s']} с · {sides}. Победитель — {row['winner']}. Исход — {reason}."
    else:
        title = f"{row['map']} · Match {row['match']} · Round {row['round']}"
        text = f"{frame['s']}s · {sides}. Winner: {row['winner']}. Reason: {reason}."
    return {
        "id": row["id"],
        "title": title,
        "text": text,
        "source": source,
        "route": "#cs2/" + row["id"],
    }


def _month(row, ru):
    labels = ("Всего", "Слоты", "Столы", "Покер") if ru else ("Total", "Slots", "Tables", "Poker")
    values = (row[key] for key in ("total", "slots", "table", "poker"))
    month = row["month"]
    return {
        "id": month,
        "title": ("Пенсильвания" if ru else "Pennsylvania") + " · " + month,
        "text": " · ".join(
            f"{label} — ${value:,.2f}" for label, value in zip(labels, values, strict=True)
        ),
        "source": row["xlsx"],
        "route": "#casino/" + month,
    }


def search(data: Path, question: str, locale: str = "ru") -> list[dict]:
    """Resolve explicit identifiers before general names, never substituting absent records."""
    ru = locale == "ru"
    q = question.casefold().strip().replace("мираж", "mirage").replace("один против троих", "1v3")
    q = re.sub(r"\b1\s*(?:против|vs?\.?)\s*([1-5])\b", r"1v\1", q)
    if period := re.search(r"\b20\d\d-\d\d\b", q):
        rows = json.loads((data / "casino.json").read_bytes())["months"]
        return [_month(row, ru) for row in rows if row["month"] == period[0]]

    cs2 = json.loads((data / "cs2.json").read_bytes())
    key = re.sub(r"\b(?:1v3|cs2|clutch|клатч|на|покажи|show)\b", "", q).strip(" ?!.")
    rounds = [
        r
        for r in cs2["examples"]
        if key in (r["id"], r["map"].casefold()) or not key and ("1v3" in q or "cs2" in q)
    ]
    if rounds:
        return [_round(row, cs2["url"], ru) for row in rounds[:3]]

    poker = json.loads((data / "poker.json").read_bytes())
    hands = poker["hands"]
    number = re.search(r"\b(?:hand|раздач[аиу]|wsop)\s*[№#-]?\s*(?!2023\b)(\d+)\b", q)
    if number:
        matches = [h for h in hands if h["number"] == int(number[1])]
    else:
        q = re.sub(r"\bраст[ау]?\b", "rast", q).replace("брайан", "brian")
        words = set(re.findall(r"\w+", q))
        players = {name.casefold() for h in hands for name in h["players"]}
        names = {name for name in players if words.intersection(name.split())}
        if (
            not names
            and q not in {"wsop", "wsop 2023"}
            and not ("wsop" in words and re.search(r"\b(last|final|последн|финальн)", q))
        ):
            return []
        matches = [h for h in hands if names.issubset({n.casefold() for n in h["players"]})]
        if re.search(r"\b(last|final|последн|финальн)", q):
            final = max(h["number"] for h in hands)
            matches = [h for h in matches if h["number"] == final]
    return [_hand(h, poker["source"], ru) for h in matches[:3]]
