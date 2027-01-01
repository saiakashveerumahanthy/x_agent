# Support Reply Reviewer: build plan

**Goal:** read public customer complaints and support replies, turn them into a clean table,
score every reply, and give each support person useful feedback.

## How it works

1. **Collect:** fetch conversations from the free dataset (live X comes later).
2. **Split:** pair each customer message with the reply it got. Plain code, no AI.
3. **Reader agent:** fills the columns: is it a complaint, topic, mood, urgency, summary.
4. **Reviewer agent:** scores complaint replies from 1 to 5 on five points, with a quote as proof,
   feedback and a better reply.
5. **Proof check:** plain code confirms each quote is really in the reply. If not, the Reviewer
   gets one more try. If it still fails, a person must look at it, and its scores do not count until then.
6. **Dashboard:** team averages, every reply, coaching per person, and a page for hand rating.

## Scoring

| Point | Question | Weight |
|---|---|---|
| understanding | Did it address the real problem? | 25% |
| helpfulness | Does it give an answer or a clear next step? | 30% |
| empathy | Does it fit how the customer feels? | 20% |
| clarity | Is it easy to follow? | 15% |
| professionalism | Is it polite and suitable in public? | 10% |

Code works out the total, not the AI. Asking for a private message is fine when account details
are needed, so it does not lose points by itself.

## Schedule

| Day | Work | Done when |
|---|---|---|
| 1 | Collect, split, both agents, table | 20 real conversations are scored |
| 2 | Dashboard; rate 30 replies by hand | AI is within 1 point of you on at least 80% |
| 3 | Fix the scoring instructions where the AI disagrees; add live X if you want to pay | Demo runs start to finish |

## Limits to know about

- The dataset has no dates, so there is no response-time score. Live X would add this.
- Its licence is reportedly non-commercial. Use live X or a company's own data for a paid product.
- A signature such as `^CC` is only unique inside one company, and two people could share it.
- Use the scores for coaching. Do not use them alone for pay or job decisions.
- Not in version 1: logins, automatic posting to X, live alerts.
