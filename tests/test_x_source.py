import time

import httpx
import pytest

from support_qa import __main__ as cli
from support_qa import config, x_source
from support_qa.store import Store


def post(number, text, parent=None, **more):
    refs = {"referenced_posts": [{"type": "replied_to", "id": str(parent)}]} if parent else {}
    return {"id": str(number), "text": text, "conversation_id": "1"} | refs | more


def server(*answers):
    """A pretend X. No real request is made and nothing is bought."""
    seen, left = [], list(answers)

    def answer(request):
        seen.append(request)
        reply = left.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply if isinstance(reply, httpx.Response) else httpx.Response(200, json=reply)
    return httpx.Client(transport=httpx.MockTransport(answer)), seen


def page(data, linked=(), next_token=None, **extra):
    return {"data": data, "includes": {"posts": list(linked)} | extra, "meta": {"next_token": next_token} if next_token else {}}


def test_reply_is_matched_with_the_customer_post():
    client, seen = server(page([post(2, "@bob Sorry &amp; thanks ^RC", 1)], [post(1, "@AppleSupport My phone\u200b broke")]))
    got = x_source.fetch("@AppleSupport", 5, "secret", 1, client=client)
    pair, = got.exchanges
    assert (pair.id, pair.company, pair.agent) == ("x-2", "AppleSupport", "RC")
    assert (pair.customer_text, pair.reply_text) == ("My phone broke", "Sorry & thanks ^RC")
    assert (got.replies, got.cost, got.stopped) == (1, pytest.approx(0.01), "")
    sent = seen[0].url.params
    assert (sent["query"], sent["max_results"], sent["expansions"]) == ("from:AppleSupport is:reply lang:en", "10", "referenced_posts")
    assert seen[0].headers["authorization"] == "Bearer secret" and "since_id" not in sent


def test_long_posts_use_the_full_text():
    client, _ = server(page([post(2, "short…", 1, note_post={"text": "the whole reply"})], [post(1, "Help")]))
    assert x_source.fetch("A", 10, "t", 1, client=client).exchanges[0].reply_text == "the whole reply"


def test_continued_reply_is_joined_and_history_is_built():
    client, _ = server(page(
        [post(6, "And restart it. ^RC", 5, conversation_id="2"), post(5, "@bob Update it. ^RC", 4, conversation_id="2"),
         post(3, "@bob Which phone? ^AB", 2, conversation_id="2")],
        [post(4, "@A iPhone 12", 3), post(2, "@A Broken")]))
    got = x_source.fetch("A", 10, "t", 1, client=client)  # nothing is missing, so nothing more is bought
    first, second = got.exchanges
    assert got.incomplete == 0
    assert (first.id, first.history) == ("x-3", "")
    assert (second.id, second.reply_text) == ("x-6", "Update it. ^RC\nAnd restart it. ^RC")
    assert second.history == "Customer: Broken\nSupport: Which phone? ^AB"


def test_earlier_messages_are_bought_and_labelled():
    newest = page([post(6, "As I said, wait. -Rizwan", 5)], [post(5, "@A Still nothing", 4)])
    older = page([post(4, "@bob Sorry, wait. -Iris", 3), post(2, "@bob Hello?", 1)],
                 [post(3, "@A Late!", 2), post(1, "@A Where is it")])
    client, seen = server(newest, older)
    got = x_source.fetch("A", 10, "t", 1, client=client)
    pair, = got.exchanges  # older replies are only used as history
    assert pair.history == "Customer: Where is it\nSupport: Hello?\nCustomer: Late!\nSupport: Sorry, wait. -Iris"
    asked = seen[1].url.params
    assert (asked["query"], asked["until_id"]) == ("from:A (conversation_id:1)", "6")
    assert (got.incomplete, got.replies, got.cost) == (0, 1, pytest.approx(0.03))


def test_missing_earlier_messages_are_counted_and_stay_inside_the_limit():
    newest = page([post(6, "Wait.", 5)], [post(5, "Still nothing", 4)])
    client, seen = server(newest, page([]))
    got = x_source.fetch("A", 10, "t", 1, client=client)
    assert (len(seen), got.incomplete, len(got.exchanges)) == (2, 1, 1)
    client, seen = server(newest)
    got = x_source.fetch("A", 10, "t", 0.105, client=client)  # $0.01 spent; ten more could reach $0.11
    assert len(seen) == 1 and got.incomplete == 1 and "limit" in got.stopped


def test_conversation_searches_fit_the_query_limit():
    data = [post(10**18 + n * 2, "Hi", 10**18 + n * 2 - 1, conversation_id=str(10**17 + n)) for n in range(1, 26)]
    client, seen = server(page(data, [post(10**18 + n * 2 - 1, "Help") for n in range(1, 26)]), page([]), page([]), page([]))
    x_source.fetch("A" * 15, 100, "t", 5, client=client)
    assert len(seen) == 4 and max(len(r.url.params["query"]) for r in seen) <= 512


def test_replies_without_a_usable_customer_post_are_left_out():
    client, _ = server(page(
        [post(9, "Deleted parent", 8), post(7, "Only a name", 6), post(5, "Own older post", 4, author_id="1")],
        [post(6, "@A"), post(4, "Part one", author_id="1")]), page([]))
    assert x_source.fetch("A", 10, "t", 1, client=client).exchanges == []


def test_never_asks_for_more_than_the_limit_allows():
    client, seen = server(*[page([post(n * 2, "Hi", n * 2 - 1)], [post(n * 2 - 1, "Help")], "more") for n in (1, 2, 3)])
    got = x_source.fetch("A", 300, "t", 1.005, client=client)
    assert len(seen) == 1 and "limit" in got.stopped and len(got.exchanges) == 1  # a second page could reach $1.01
    client, seen = server()
    assert x_source.fetch("A", 100, "t", 0.5, client=client).cost == 0 and not seen


def test_next_page_is_followed_and_shared_posts_or_users_are_priced():
    client, seen = server(page([post(4, "Hi", 1), post(3, "Hi", 1)], [post(1, "Help")], "abc", users=[{"id": "9"}]), page([]))
    got = x_source.fetch("A", 150, "t", 5, client=client)
    assert [r.url.params["max_results"] for r in seen] == ["100", "50"] and seen[1].url.params["next_token"] == "abc"
    assert got.cost == pytest.approx(3 * 0.005 + 0.01)


@pytest.mark.parametrize("answer,words", [
    (httpx.Response(401, json={}), "X_BEARER_TOKEN"), (httpx.Response(402, json={}), "credits"),
    (httpx.Response(403, json=[]), "not allowed"), (httpx.Response(429, text="busy"), "15 minutes"),
    (httpx.Response(429, json={"type": "https://api.x.com/2/problems/spend-cap-reached"}), "spending limit"),
    (httpx.Response(503), "503"), (httpx.Response(200, text="<html>"), "could not be read"),
    (httpx.ReadTimeout("slow"), "Could not reach X")])
def test_paid_replies_are_kept_when_a_later_request_fails(answer, words):
    client, _ = server(page([post(2, "Hi", 1)], [post(1, "Help")], "more"), answer)
    got = x_source.fetch("A", 200, "t", 5, client=client)
    assert len(got.exchanges) == 1 and words in got.stopped


def test_later_runs_only_ask_for_newer_replies():
    recent = str(int((time.time() - 86400) * 1000 - 1288834974657) << 22)
    for since, sent in ((recent, recent), ("5", None)):  # X refuses one that is too old
        client, seen = server(page([]))
        x_source.fetch("A", 10, "t", 1, since, client)
        assert seen[0].url.params.get("since_id") == sent


@pytest.mark.parametrize("name", ["", "a b", "A OR from:B", "x" * 16, "é"])
def test_bad_company_names_are_refused(name):
    with pytest.raises(ValueError):
        x_source.company_name(name)


def test_command_asks_before_spending_and_does_not_buy_twice(monkeypatch, capsys):
    store, calls = Store(":memory:"), []

    def fetch(company, count, token, max_cost, since):
        calls.append((company, since))
        client, _ = server(page([post(2, "Hi", 1)], [post(1, "Help")]))
        return x_source.Fetched(x_source.fetch(company, count, token, max_cost, client=client).exchanges, 1, 0.01)

    monkeypatch.setattr(cli, "x_source", type("Fake", (), {**vars(x_source), "fetch": staticmethod(fetch)}))
    monkeypatch.setattr(config, "X_BEARER_TOKEN", "")
    assert cli.fetch_x(store, "A", 10, 1, True) == 1 and not calls
    monkeypatch.setattr(config, "X_BEARER_TOKEN", "secret")
    monkeypatch.setattr("builtins.input", lambda _: "no")
    assert cli.fetch_x(store, "Apple", 10, 1, False) == 1 and not calls
    monkeypatch.setattr("builtins.input", lambda _: "yes")
    assert cli.fetch_x(store, "Apple", 10, 1, False) == 0
    assert cli.fetch_x(store, "@apple", 10, 1, True) == 0
    assert calls == [("Apple", None), ("Apple", "2")]
    shown = capsys.readouterr().out
    assert "$0.10" in shown and "$1.00" in shown and "Added 1 new" in shown and "Added 0 new" in shown and "secret" not in shown
