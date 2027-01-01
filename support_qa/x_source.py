"""Collect live support replies from X. Every post X returns costs money, so spending is capped here."""

import re
import time
from dataclasses import dataclass, field

import httpx

from support_qa.models import Exchange
from support_qa.source import _join_parts, _only_name, clean

SEARCH = "https://api.x.com/2/tweets/search/recent"
POST_PRICE, USER_PRICE = 0.005, 0.010  # dollars, from docs.x.com/x-api/getting-started/pricing on 2026-12-31
REPLY_PRICE = 2 * POST_PRICE  # the reply and the customer's post
SMALLEST_PAGE, LARGEST_PAGE = 10, 100  # X's own limits
_CONVERSATIONS = 10  # in one search, because X allows 512 characters
_SEARCH_DAYS = 6.9  # X only searches the last 7 days
_X_EPOCH_MS = 1288834974657  # post ids contain the time, counted from here


@dataclass
class Fetched:
    exchanges: list[Exchange] = field(default_factory=list)
    replies: int = 0  # replies X returned, usable or not
    cost: float = 0.0  # our estimate in dollars; X's console has the real figure
    incomplete: int = 0  # conversations whose earlier messages are partly missing
    stopped: str = ""  # why it ended early, in words for the user


def company_name(text: str) -> str:
    name = text.strip().removeprefix("@")
    if not re.fullmatch(r"[A-Za-z0-9_]{1,15}", name):
        raise ValueError("Use the company's X name, for example AppleSupport.")
    return name


def pages(count: int) -> list[int]:
    """How many replies to ask for in each request. X never returns fewer than 10 at a time."""
    sizes = [LARGEST_PAGE] * (count // LARGEST_PAGE)
    return sizes + ([max(SMALLEST_PAGE, count % LARGEST_PAGE)] if count % LARGEST_PAGE else [])


def highest_cost(count: int) -> float:
    return round(sum(pages(count)) * REPLY_PRICE, 2)


def _problem(response: httpx.Response) -> str:
    try:
        body = response.json()
        kind = str(body.get("type", "")) if isinstance(body, dict) else ""
    except ValueError:
        kind = ""
    if kind.endswith("/spend-cap-reached"):
        return "Your X spending limit is reached. You can change it in the X Developer Console."
    if kind.endswith("/usage-capped"):
        return "Your X plan's monthly limit is reached."
    return {
        400: "X did not accept the request. Its rules may have changed.",
        401: "X did not accept the key. Check X_BEARER_TOKEN in .env.",
        402: "Your X credits are used up. Add credits in the X Developer Console.",
        403: "Your X app is not allowed to search posts. Check its access in the X Developer Console.",
        429: "X's request limit is reached. Wait 15 minutes and try again.",
    }.get(response.status_code, f"X returned error {response.status_code}. Try again later.")


def _text(post: dict) -> str:
    text = clean((post.get("note_post") or {}).get("text") or post.get("text") or "")
    return re.sub(r"^(?:@\w+\s*)+", "", text)  # X puts the names being answered in front


def _parent(post: dict) -> str | None:
    return next((r["id"] for r in post.get("referenced_posts") or [] if r.get("type") == "replied_to"), None)


def _first_held(post_id: str, held: dict[str, dict]) -> str:
    """Walk back through a conversation as far as we have it."""
    while (parent := _parent(held[post_id])) in held:
        post_id = parent
    return post_id


def pair(ours: dict[str, dict], others: dict[str, dict], company: str, wanted: set[str]) -> tuple[list[Exchange], int]:
    """Match each customer post with the company's answer, for the answers in `wanted`.

    `ours` holds the company's own posts. Also returns how many have earlier messages we could not get."""
    answers: dict[str, list[dict]] = {}
    for post in sorted(ours.values(), key=lambda p: int(p["id"])):
        parent = _parent(post)
        while parent in ours:  # the company continued its own reply
            parent = _parent(ours[parent])
        customer = others.get(parent)
        if not customer or (post.get("author_id") and post.get("author_id") == customer.get("author_id")):
            continue
        answers.setdefault(parent, []).append(post)

    exchanges, incomplete = [], 0
    for customer_id, posts in answers.items():
        customer, parts = others[customer_id], [text for p in posts if (text := _text(p))]
        if not wanted & {p["id"] for p in posts} or not _text(customer) or not parts:
            continue
        lines, step = [], _parent(customer)
        while step in ours or step in others:
            post = ours.get(step) or others[step]
            if text := _text(post):
                lines.append(f"{'Support' if step in ours else 'Customer'}: {text}")
            step = _parent(post)
        conversation = posts[0].get("conversation_id") or customer_id
        incomplete += _first_held(customer_id, others | ours) != conversation  # a conversation has the id of its first post
        exchanges.append(Exchange(
            id=f"x-{posts[-1]['id']}", conversation_id=f"x-{conversation}", company=company, agent=_only_name(parts),
            history="\n".join(reversed(lines)), customer_text=_text(customer), reply_text=_join_parts(parts)))
    return exchanges, incomplete


def _searchable(post_id: str | None) -> bool:
    """X refuses a starting post that is older than its search window."""
    return bool(post_id) and time.time() - ((int(post_id) >> 22) + _X_EPOCH_MS) / 1000 < _SEARCH_DAYS * 86400


def fetch(company: str, count: int, token: str, max_cost: float, since_id: str | None = None,
          client: httpx.Client | None = None) -> Fetched:
    """Get up to `count` of the newest English replies, then the earlier messages of those conversations.

    A request that could pass `max_cost` is never sent. What was already paid for is always returned,
    even when a later request fails."""
    company, result = company_name(company), Fetched()
    client = client or httpx.Client(timeout=60)
    ours, others = {}, {}

    def ask(query: str, size: int, **more) -> dict | None:
        if result.cost + size * REPLY_PRICE > max_cost + 1e-9:
            result.stopped = f"Stopped before passing your ${max_cost:.2f} limit."
            return None
        try:
            response = client.get(SEARCH, headers={"Authorization": f"Bearer {token}"}, params={
                "query": query, "max_results": size, "post.fields": "conversation_id,created_at,note_post",
                "expansions": "referenced_posts"} | more)
            if response.status_code != 200:
                result.stopped = _problem(response)
                return None
            body = response.json()
        except httpx.HTTPError:
            result.stopped = "Could not reach X, or it took too long. Check your internet and try again."
            return None
        except ValueError:
            result.stopped = "X sent an answer that could not be read. Try again later."
            return None
        found, extra = body.get("data") or [], body.get("includes") or {}
        linked = extra.get("posts") or []
        result.cost += len({p["id"] for p in found + linked}) * POST_PRICE + len(extra.get("users") or []) * USER_PRICE
        ours.update({p["id"]: p for p in found})
        others.update({p["id"]: p for p in linked})
        return body

    more = {"since_id": since_id} if _searchable(since_id) else {}  # do not pay again for replies we already have
    for size in pages(count):
        body = ask(f"from:{company} is:reply lang:en", size, **more)
        if not body or not (following := (body.get("meta") or {}).get("next_token")):
            break
        more["next_token"] = following
    wanted = set(ours)
    result.replies = len(wanted)

    if wanted and not result.stopped:
        held = others | ours
        # Only the company's older posts are missing; each one brings along the customer post it answers.
        unfinished = sorted({c for p in ours.values() if (c := p.get("conversation_id")) and _first_held(p["id"], held) != c})
        oldest = min(wanted, key=int)
        for i in range(0, len(unfinished), _CONVERSATIONS):
            some = unfinished[i:i + _CONVERSATIONS]
            affordable = int((max_cost - result.cost + 1e-9) / REPLY_PRICE)
            size = max(SMALLEST_PAGE, min(LARGEST_PAGE, 10 * len(some), affordable))
            query = f"from:{company} ({' OR '.join(f'conversation_id:{c}' for c in some)})"
            if not ask(query, size, until_id=oldest):
                break
    result.exchanges, result.incomplete = pair(ours, others, company, wanted)
    return result
