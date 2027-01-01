"""The clean table, in SQLite."""

import json
import sqlite3
from pathlib import Path

import pandas as pd

from support_qa.models import WEIGHTS, Exchange, Facts, Review

_SCHEMA = f"""
create table if not exists replies (
  id text primary key, conversation_id text not null, company text not null, agent text not null,
  history text not null, customer_text text not null, reply_text text not null,
  is_complaint integer, category text, sentiment text, urgency text, summary text,
  {", ".join(f"{name} integer" for name in WEIGHTS)},
  overall real, feedback text, better_reply text, proof text, problems text, model text, human_score integer
)"""
_ADDED = {"attempts": "integer not null default 0", "checked": "integer not null default 0", "version": "text"}
MAX_ATTEMPTS = 3


class Store:
    def __init__(self, path: Path | str):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=30)
        self.db.row_factory = sqlite3.Row
        with self.db:
            self.db.execute(_SCHEMA)
            existing = {row["name"] for row in self.db.execute("pragma table_info(replies)")}
            for name, kind in _ADDED.items():
                if name not in existing:
                    self.db.execute(f"alter table replies add column {name} {kind}")

    def close(self) -> None:
        self.db.close()

    def add(self, exchanges: list[Exchange]) -> int:
        before = self.db.total_changes
        with self.db:
            self.db.executemany(
                "insert or ignore into replies (id, conversation_id, company, agent, history, customer_text, reply_text) "
                "values (:id, :conversation_id, :company, :agent, :history, :customer_text, :reply_text)",
                [e.model_dump() for e in exchanges])
        return self.db.total_changes - before

    def known_company(self, name: str) -> str:
        """The spelling already in the table, so AppleSupport and applesupport stay one company."""
        row = self.db.execute("select company from replies where company=? collate nocase limit 1", (name,)).fetchone()
        return row[0] if row else name

    def newest_x_reply(self, company: str) -> str | None:
        rows = self.db.execute("select id from replies where company=? and id like 'x-%'", (company,))
        return max((row[0][2:] for row in rows), key=int, default=None)

    def clear_x(self) -> int:
        """Delete every live X post with its scores and ratings, and leave no trace in the file."""
        with self.db:
            gone = self.db.execute("delete from replies where id like 'x-%'").rowcount
        self.db.execute("vacuum")
        return gone

    def _exchanges(self, where: str, limit: int, *values) -> list[Exchange]:
        rows = self.db.execute(f"select * from replies where {where} and attempts < {MAX_ATTEMPTS} "
                               "order by attempts, rowid limit ?", (*values, limit))
        return [Exchange(**{k: row[k] for k in Exchange.model_fields}) for row in rows]

    def to_read(self, limit: int) -> list[Exchange]:
        return self._exchanges("is_complaint is null", limit)

    def to_review(self, limit: int) -> list[Exchange]:
        return self._exchanges("is_complaint = 1 and overall is null", limit)

    def to_review_again(self, limit: int, version: str) -> list[Exchange]:
        """Hand-rated replies whose score came from older instructions or another model."""
        return self._exchanges("human_score is not null and version is not ?", limit, version)

    def save_failed(self, ids: list[str]) -> None:
        with self.db:
            self.db.executemany("update replies set attempts = attempts + 1 where id=?", [(i,) for i in ids])

    def given_up(self) -> int:
        return self.db.execute(f"select count(*) from replies where attempts >= {MAX_ATTEMPTS}").fetchone()[0]

    def mark_checked(self, reply_id: str) -> bool:
        with self.db:
            return self.db.execute("update replies set checked=1 where id=?", (reply_id,)).rowcount == 1

    def save_facts(self, facts: Facts) -> None:
        with self.db:
            self.db.execute("update replies set is_complaint=:is_complaint, category=:category, sentiment=:sentiment, "
                            "urgency=:urgency, summary=:summary, attempts=0 where id=:id", facts.model_dump())

    def save_review(self, review: Review, problems: list[str], model: str, version: str = "") -> None:
        points = {name: getattr(review, name) for name in WEIGHTS}
        values = {name: point.score for name, point in points.items()} | {
            "id": review.id, "overall": review.overall, "feedback": review.feedback, "better_reply": review.better_reply,
            "proof": json.dumps({n: {"quote": p.quote, "reason": p.reason} for n, p in points.items()}, ensure_ascii=False),
            "problems": "; ".join(problems), "model": model, "version": version, "attempts": 0, "checked": 0}
        with self.db:
            self.db.execute(f"update replies set {', '.join(f'{k}=:{k}' for k in values if k != 'id')} where id=:id", values)

    def save_human(self, reply_id: str, score: int) -> bool:
        """Save a person's score. Returns False when there is no such scored reply."""
        if type(score) is not int or score not in range(1, 6):
            raise ValueError("The score must be from 1 to 5")
        with self.db:
            return self.db.execute("update replies set human_score=? where id=? and overall is not null",
                                   (score, reply_id)).rowcount == 1

    def clear_human(self, reply_id: str) -> bool:
        with self.db:
            return self.db.execute("update replies set human_score=null where id=?", (reply_id,)).rowcount == 1

    def table(self) -> pd.DataFrame:
        return pd.read_sql_query("select * from replies order by rowid", self.db)
