# Support Reply Reviewer

**[Try the online demo](https://x-agent-wtzf.onrender.com/)**. It shows made-up replies and is view-only. The first visit can take
about a minute, because the free server sleeps when nobody uses it.

Reads customer complaints and support replies, puts them in a clean table, scores each reply and
gives feedback. See [PLAN.md](PLAN.md) for how it works and what comes next.
New here? Download [HOW_IT_WORKS.html](HOW_IT_WORKS.html) and open it in your browser for a simple picture guide.

![The results page: a list of scored replies, with the score, reasons, highlighted proof and feedback for one reply](docs/results-page.png)

*The messages and scores in this picture are made up. No real customer is shown.*

## Test results

One person scored replies by hand, and we compared those scores with the AI's (January 2027, `qwen/qwen3.8-27b`).

| Test | Result |
|---|---|
| AI within 1 point of the person | 43 of 52 replies (83%) |
| The same, on replies not used to improve the AI's instructions | 12 of 13 (92%) |
| Average gap between the two scores | 0.65 points |
| Two replies the person scored differently, put in the right order | about 70% (guessing gives 50%) |

What to keep in mind:

- This is a small test against one person's opinion. 4 more rated replies were left out, because that person
  already knew the AI's score or had heard another opinion on them, or the wording was nearly the same as one they knew.
- Most scores were 2, 3 or 4, so always answering 3 would also be within 1 point on 51 of 52. The order
  test is the better sign of skill.
- The AI is sometimes too kind: 8 of its 9 bigger misses were too high. Use it to find replies worth a look,
  and let a person decide.

## Set up (PowerShell)

You need Python 3.12 or newer.

```powershell
python -m venv $HOME\.venvs\x_agent
& $HOME\.venvs\x_agent\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env    # then add your free Groq key
```

## Use

```powershell
python -m support_qa fetch --count 20                # or add: --company AmericanAir
python -m support_qa fetch-x --company AppleSupport --count 50   # live X, paid
python -m support_qa review --limit 20               # run the AI agents
python -m support_qa review --again                  # re-score hand-rated replies after changing the instructions
python -m support_qa open                            # open the results page
python -m support_qa clear-x                         # delete all live X replies, with their scores and ratings
python -m pytest -q                                  # run the tests
```

You can stop a review and run it again. Saved work is kept. A reply that fails 3 times is skipped.
If the free Groq limit is reached, the run stops safely. Run the same command later.
The free plan is slow: expect about 2 reviews a minute. With a paid plan, set `MAX_OUTPUT_TOKENS`,
`READ_BATCH` and `REVIEW_BATCH` higher in `.env`.

### Live X (paid)

Add `X_BEARER_TOKEN` to `.env` and set a spending limit in the X Developer Console. `fetch-x` shows the
highest expected cost, waits for you to type `yes`, and stops before `--max-cost` ($1 unless you change it).
The cost is an estimate from X's listed prices; the console shows the real one. X only searches the last
7 days. Later runs only ask for replies newer than the ones you have. Only English replies are collected.
Earlier messages of each conversation are bought too, inside the same limit; the command says how many
conversations are still incomplete.

X's rules say stored posts must be removed when they are deleted on X. This tool does not do that yet, so
use live posts for short tests only. Run `clear-x` when the test is over.

### Public demo

Set `DEMO=1` to show 10 made-up replies that nobody can change. The demo never opens your table and needs no
keys, so it is safe to put online. Do not put the normal page online: it has no login. On a host such as Render:

- Build command: `pip install -r requirements.txt`
- Start command: `python -m uvicorn support_qa.web:app --host 0.0.0.0 --port $PORT`
- Settings: `DEMO` = `1` and `PYTHON_VERSION` = `3.12.10`

The page and the CSV show support staff as "Agent 1", "Agent 2", and customers' order and phone numbers as
"[number]". Set `SHOW_NAMES=1` in `.env` and restart the page to see both. The saved table always keeps them.

The table is saved in `~/.x_agent/qa.db`. The post text is sent to Groq for scoring.
