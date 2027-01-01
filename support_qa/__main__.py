import argparse
import sys

import httpx

from support_qa import config, pipeline, source, x_source
from support_qa.agents import GroqAI
from support_qa.store import Store


def positive(text: str) -> int:
    number = int(text)
    if number < 1:
        raise argparse.ArgumentTypeError("use a number above 0")
    return number


def dollars(text: str) -> float:
    amount = float(text)
    if not 0 < amount <= 1000:
        raise argparse.ArgumentTypeError("use an amount above 0, for example 2")
    return amount


def fetch_x(store: Store, company: str, count: int, max_cost: float, yes: bool) -> int:
    if not config.X_BEARER_TOKEN:
        print("No X key found. Add X_BEARER_TOKEN to .env.")
        return 1
    try:
        company = store.known_company(x_source.company_name(company))
    except ValueError as error:
        print(error)
        return 1
    print(f"This reads up to {count} live English replies from @{company} on X, for about "
          f"${min(max_cost, x_source.highest_cost(count)):.2f}, plus earlier messages. The limit is ${max_cost:.2f}.")
    if not yes:
        try:
            answer = input("Type yes to spend this: ")
        except EOFError:
            answer = ""
        if answer.strip().lower() not in ("y", "yes"):
            print("Nothing was bought.")
            return 1
    got = x_source.fetch(company, count, config.X_BEARER_TOKEN, max_cost, store.newest_x_reply(company))
    added = store.add(got.exchanges)
    print(f"X returned {got.replies} replies. Added {added} new ones to the table. Estimated cost: ${got.cost:.2f}")
    if got.incomplete:
        print(f"{got.incomplete} of them have earlier messages that could not be collected. Their scores may be less fair.")
    if got.stopped:
        print(got.stopped)
        return 1
    if not got.replies:
        print("There are no new English replies from the last 7 days. Check the company's X name if this looks wrong.")
    return 0


def clear_x(store: Store, yes: bool) -> int:
    live = store.db.execute("select count(*), count(human_score) from replies where id like 'x-%'").fetchone()
    if not live[0]:
        print("There are no live X replies in the table.")
        return 0
    print(f"This deletes {live[0]} live X replies with their scores, and {live[1]} of your ratings. It cannot be undone.")
    if not yes:
        try:
            answer = input("Type yes to delete them: ")
        except EOFError:
            answer = ""
        if answer.strip().lower() not in ("y", "yes"):
            print("Nothing was deleted.")
            return 1
    print(f"Deleted {store.clear_x()} live X replies. Other replies were kept. Copies of the table that you made are not changed.")
    return 0


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="support_qa")
    commands = parser.add_subparsers(dest="command", required=True)
    fetch = commands.add_parser("fetch", help="download conversations into the table")
    fetch.add_argument("--count", type=positive, default=50)
    fetch.add_argument("--company", help="for example AmericanAir")
    fetch.add_argument("--seed", type=int, default=0, help="change it to get different conversations")
    live = commands.add_parser("fetch-x", help="buy live replies from X (paid)")
    live.add_argument("--company", required=True, help="the company's X name, for example AppleSupport")
    live.add_argument("--count", type=positive, default=50)
    live.add_argument("--max-cost", type=dollars, default=1.0, help="never spend more than this many dollars in one run")
    live.add_argument("--yes", action="store_true", help="do not ask before spending")
    clear = commands.add_parser("clear-x", help="delete all live X replies from the table")
    clear.add_argument("--yes", action="store_true", help="do not ask before deleting")
    review = commands.add_parser("review", help="run the AI agents on waiting replies")
    review.add_argument("--limit", type=positive, default=50)
    review.add_argument("--again", action="store_true",
                        help="score your hand-rated replies again after changing the instructions")
    show = commands.add_parser("open", help="show the results in your browser")
    show.add_argument("--port", type=positive, default=8501)
    args = parser.parse_args()

    if args.command == "open":
        import uvicorn
        print(f"Open http://127.0.0.1:{args.port} in your browser. Press Ctrl+C to stop.")
        uvicorn.run("support_qa.web:app", host="127.0.0.1", port=args.port, log_level="warning")
        return 0

    if args.command == "review" and not config.GROQ_API_KEY:
        print("No Groq key found. Copy .env.example to .env and add GROQ_API_KEY.")
        return 1
    store = Store(config.DB_PATH)
    try:
        if args.command == "fetch-x":
            return fetch_x(store, args.company, args.count, args.max_cost, args.yes)
        if args.command == "clear-x":
            return clear_x(store, args.yes)
        if args.command == "fetch":
            try:
                rows = source.fetch(args.count, args.company, args.seed)
            except httpx.HTTPError as error:
                print(f"Could not download the dataset. Wait a few minutes and try again. ({type(error).__name__})")
                return 1
            if not rows:
                print("No conversations found. Company names must match exactly, for example AmericanAir.")
                return 1
            added = store.add([e for row in rows for e in source.split(row)])
            print(f"Fetched {len(rows)} conversations and added {added} new replies to {config.DB_PATH}")
        else:
            done = pipeline.run(store, GroqAI(config.GROQ_API_KEY, config.LLM_MODEL), config.LLM_MODEL, args.limit,
                                again=args.again)
            print(f"Done: read {done['read']}, reviewed {done['reviewed']}, needs a person {done['needs_person']}, "
                  f"no valid answer {done['unfinished']}")
            if given_up := store.given_up():
                print(f"{given_up} replies failed 3 times and are now skipped.")
            if done["stopped"]:
                print(done["stopped"])
                return 1
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
