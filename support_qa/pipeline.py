from support_qa import agents
from support_qa.agents import AI, StopRun
from support_qa.config import READ_BATCH, REVIEW_BATCH
from support_qa.store import Store


def _batches(items: list, size: int):
    return (items[i:i + size] for i in range(0, len(items), size))


def run(store: Store, ai: AI, model: str, limit: int, say=print, again: bool = False) -> dict:
    """Process up to `limit` waiting replies per step. Results are saved at once, so a stopped run can continue.

    With `again`, only score hand-rated replies again after the instructions changed."""
    read, reviewed, needs_person, unfinished = set(), set(), set(), set()
    version, stopped = agents.version(model), ""

    def save(review, problems):
        store.save_review(review, problems, model, version)
        reviewed.add(review.id)
        (needs_person.add if problems else needs_person.discard)(review.id)

    def missed(batch, found):
        ids = [e.id for e in batch if e.id not in found]
        store.save_failed(ids)
        unfinished.update(ids)

    try:
        waiting = [] if again else store.to_read(limit)
        for batch in _batches(waiting, READ_BATCH):
            found = agents.read(ai, batch)
            for facts in found.values():
                store.save_facts(facts)
            read.update(found)
            missed(batch, found)
            say(f"Read {len(read)} of {len(waiting)}")

        waiting = store.to_review_again(limit, version) if again else store.to_review(limit)
        for batch in _batches(waiting, REVIEW_BATCH):
            missed(batch, agents.review(ai, batch, save))
            say(f"Reviewed {len(reviewed)} of {len(waiting)} complaint replies")
    except StopRun as reason:
        stopped = str(reason)
    return {"read": len(read), "reviewed": len(reviewed), "needs_person": len(needs_person),
            "unfinished": len(unfinished), "stopped": stopped}
