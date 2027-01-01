"""Collect conversations and split them into customer message + reply pairs."""

import html
import random
import re

import httpx

from support_qa.models import Exchange

DATASET = "TNE-AI/customer-support-on-twitter-conversation"
API = "https://datasets-server.huggingface.co"
PAGE = 100  # the most rows the API returns at once

_CARET = re.compile(r"[\^*]\s?([A-Za-z]{1,20})\s*(?:https?://\S+)?\s*$")
_DASH = re.compile(r"(?:^|\s)[-–]\s?([A-Z][a-z]{1,14}|[A-Z]{2})\s*(?:https?://\S+)?\s*$")
# A part number such as 2/3 or (2/3), perhaps followed by a signature and a link.
_PART = re.compile(r"(?<![\d/])\(?([1-9])/([1-9])\)?(?![\d/])\s*(?:[\^*-]\s?[A-Za-z]{1,20})?\s*(?:https?://\S+)?\s*$")
_LAST_PART = re.compile(r"\(?(?<![\d/])[1-9]/[1-9]\)?\s*(?:https?://\S+)?\s*$")
_SIGNATURE = re.compile(r"[ \t]*(?:[\^*]|(?:(?<=\s)|^)[-–])[ \t]?((?<=[\^*])[A-Za-z]{1,20}|(?<=[\^*] )[A-Za-z]{1,20}|[A-Z][a-z]{1,14}|[A-Z]{2})"
                        r"(?=[ \t]*(?:\(?[1-9]/[1-9]\)?)?[ \t]*(?:https?://\S+)?[ \t]*$)", re.MULTILINE)
_NOT_NAMES = {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "today", "tomorrow", "thanks"}


def fetch(count: int, company: str | None = None, seed: int = 0, client: httpx.Client | None = None) -> list[dict]:
    """Return `count` conversations, taken at random; the same seed gives the same ones."""
    client = client or httpx.Client(timeout=60)
    params = {"dataset": DATASET, "config": "default", "split": "train"}
    path = "/rows"
    if company:
        path, params["where"] = "/filter", f"\"company\"='{company.replace(chr(39), chr(39) * 2)}'"

    def page(offset: int, length: int) -> dict:
        response = client.get(API + path, params={**params, "offset": offset, "length": length})
        response.raise_for_status()
        return response.json()

    total = page(0, 1)["num_rows_total"]
    chooser = random.Random(seed)
    starts = list(range(0, total, PAGE))
    chooser.shuffle(starts)
    # Take a few rows from several places, so one part of the dataset does not dominate.
    rows, spare = [], []
    for start in starts:
        if len(rows) >= count:
            break
        found = [item["row"] for item in page(start, PAGE)["rows"]]
        chooser.shuffle(found)
        rows += found[:20]
        spare += found[20:]
    return (rows + spare)[:count]


def clean(text: str) -> str:
    text = re.sub("[\u200b\u2060\ufeff]", "", html.unescape(text))  # invisible characters
    text = re.sub(r"(?<=\w)\ufffd(?=\w)", "'", text).replace("\ufffd", "")
    return re.sub(r"[ \t]+", " ", text).strip()


def agent_name(reply: str) -> str:
    reply = _LAST_PART.sub("", reply.strip())
    match = _CARET.search(reply) or _DASH.search(reply)
    if not match or match[1].lower() in _NOT_NAMES:
        return ""
    # Initials such as ^fd and ^FD are the same person; names such as Joe stay as written.
    return match[1].upper() if match.re is _CARET and len(match[1]) <= 3 else match[1]


def without_signature(text: str) -> str:
    """Remove the name support staff sign with, at the end of any line."""
    return _SIGNATURE.sub(lambda m: m[0] if m[1].lower() in _NOT_NAMES else "", text)


def _only_name(parts: list[str]) -> str:
    """Leave the name empty when several people wrote the reply, so nobody is scored for another's words."""
    names = {name for part in parts if (name := agent_name(part))}
    return names.pop() if len(names) == 1 else ""


def _join_parts(parts: list[str]) -> str:
    """The dataset often lists a reply marked 1/3, 2/3, 3/3 backwards. Put it in order."""
    marks = [_PART.search(p) for p in parts]
    if len(parts) > 1 and all(marks) and len({m[2] for m in marks}) == 1:
        parts = [p for _, p in sorted(zip([int(m[1]) for m in marks], parts), key=lambda pair: pair[0])]
    return "\n".join(parts)


def split(row: dict) -> list[Exchange]:
    turns: list[tuple[str, list[str]]] = []
    for line in clean(row["conversation"]).split("\n"):
        match = re.match(r"(Customer|Support):\s*(.*)", line)
        if match and turns and turns[-1][0] == match[1]:
            turns[-1][1].append(match[2])
        elif match:
            turns.append((match[1], [match[2]]))
        elif turns and line.strip():
            turns[-1][1][-1] += "\n" + line.strip()

    texts = [(who, _join_parts(parts) if who == "Support" else "\n".join(parts), parts) for who, parts in turns]
    exchanges = []
    for i in range(1, len(texts)):
        if (texts[i - 1][0], texts[i][0]) != ("Customer", "Support"):
            continue
        if not texts[i - 1][1].strip() or not texts[i][1].strip():
            continue
        exchanges.append(Exchange(
            id=f"{row['conversation_id']}-{len(exchanges) + 1}", conversation_id=row["conversation_id"],
            company=row["company"] or "unknown",
            agent=_only_name(texts[i][2]),
            history="\n".join(f"{who}: {text}" for who, text, _ in texts[:i - 1]),
            customer_text=texts[i - 1][1], reply_text=texts[i][1]))
    return exchanges
