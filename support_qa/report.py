"""Everything the page shows, worked out from the table."""

import json
import re

import pandas as pd

from support_qa.agreement import agreement
from support_qa.models import WEIGHTS
from support_qa.source import agent_name, without_signature

POINTS = list(WEIGHTS)
MIN_REPLIES = 5  # fewer replies than this say too little about a person
RATING_GOAL = 30
_ORDER = re.compile(r"(?<!\d)\d{3}-\d{7}-\d{7}(?!\d)")  # the way Amazon writes an order number
_LONG_NUMBER = re.compile(r"(?<![\w@/])[A-Za-z]{0,4}\+?\d(?:[ -]?\d){8,}(?!\w)")  # 9 digits or more: order, phone, tracking


def _customer_numbers(row: dict) -> list[str]:
    """Long numbers the customer typed. A help line that only the company wrote is useful, so it is not included."""
    parts = re.split(r"\n(?=(?:Customer|Support): )", row["history"])
    typed = "\n".join([row["customer_text"], *(part for part in parts if not part.startswith("Support: "))])
    return sorted(set(_LONG_NUMBER.findall(typed)), key=len, reverse=True)


def hide_private(table: pd.DataFrame) -> pd.DataFrame:
    """Show support staff as Agent 1, Agent 2... and hide customers' order and phone numbers.

    The saved table keeps everything, so nothing is lost."""
    labels: dict[tuple, str] = {}
    seen: dict[str, int] = {}
    for company, agent in zip(table["company"], table["agent"]):
        if agent and (company, agent) not in labels:
            seen[company] = seen.get(company, 0) + 1
            labels[company, agent] = f"Agent {seen[company]}"

    def hide(row: dict) -> dict:
        # Everyone who signed in this conversation. Initials are too short to look for inside a sentence.
        signed = {row["agent"], *(agent_name(line) for line in f"{row['history']}\n{row['reply_text']}".split("\n"))}
        names = "|".join(re.escape(name) for name in signed if len(name) > 2)

        numbers = _customer_numbers(row)

        def plain(text: str) -> str:
            text = _ORDER.sub("[number]", without_signature(text))
            for number in numbers:
                text = text.replace(number, "[number]")
            return re.sub(rf"\b(?:{names})\b", "[name]", text) if names else text

        changed = {k: plain(row[k]) for k in ("history", "customer_text", "reply_text", "summary", "feedback", "better_reply")
                   if isinstance(row[k], str)}
        if isinstance(row["proof"], str):
            changed["proof"] = json.dumps({point: {k: plain(v) for k, v in found.items()}
                                           for point, found in json.loads(row["proof"]).items()}, ensure_ascii=False)
        return row | changed | {"agent": labels.get((row["company"], row["agent"]), "")}

    return pd.DataFrame([hide(row) for row in table.to_dict("records")], columns=table.columns) if len(table) else table


def _unproven(scored: pd.DataFrame) -> pd.Series:
    """Scores that failed the proof check do not count until a person has checked them."""
    return (scored["problems"] != "") & (scored["checked"] == 0)


def _weak_point(scores: pd.Series, replies: int) -> str:
    if replies < MIN_REPLIES:
        return ""
    return str(scores.idxmin()) if scores.mean() - scores.min() >= 0.5 else "none"


def _reply(row: dict) -> dict:
    proof = json.loads(row["proof"])
    plain = ("id", "company", "agent", "history", "customer_text", "reply_text", "category", "sentiment", "urgency",
             "summary", "overall", "feedback", "better_reply", "problems")
    return {k: row[k] for k in plain} | {
        "human_score": None if pd.isna(row["human_score"]) else int(row["human_score"]),
        "needs_check": bool(row["problems"]) and not row["checked"],
        "points": [{"name": p, "score": int(row[p]), **proof[p]} for p in POINTS]}


def build(table: pd.DataFrame, company: str = "") -> dict:
    companies = sorted(table["company"].unique())
    if company:
        table = table[table["company"] == company]
    scored = table[table["overall"].notna()]
    unproven = _unproven(scored)
    trusted = scored[~unproven]
    complaints = table[table["is_complaint"] == 1]
    people = [{"company": key[0], "agent": key[1], "replies": len(group), "average": round(float(group["overall"].mean()), 2),
               "points": {p: round(float(group[p].mean()), 2) for p in POINTS},
               "work_on": _weak_point(group[POINTS].astype(float).mean(), len(group))}
              for key, group in trusted[trusted["agent"] != ""].groupby(["company", "agent"])]
    return {
        "companies": companies, "weights": WEIGHTS, "min_replies": MIN_REPLIES, "rating_goal": RATING_GOAL,
        "counts": {"collected": len(table), "unread": int(table["is_complaint"].isna().sum()), "complaints": len(complaints),
                   "scored": len(scored), "needs_check": int(unproven.sum()), "rated": int(scored["human_score"].notna().sum())},
        "average": round(float(trusted["overall"].mean()), 2) if len(trusted) else None,
        "points": {p: round(float(trusted[p].mean()), 2) for p in POINTS} if len(trusted) else {},
        "people": sorted(people, key=lambda p: (-p["replies"], p["average"])),
        "agreement": agreement(trusted),
        "replies": [_reply(row) for row in scored.to_dict("records")],
    }


def safe_csv(table: pd.DataFrame) -> str:
    """Stop Excel from running a post that starts like a formula."""
    risky = ("=", "+", "-", "@", "\t", "\r")
    return table.map(lambda v: "'" + v if isinstance(v, str) and v.startswith(risky) else v).to_csv(index=False)
