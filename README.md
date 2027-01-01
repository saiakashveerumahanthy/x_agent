# Support Reply Reviewer

Reads customer complaints and support replies, puts them in a clean table, scores each reply and
gives feedback. See [PLAN.md](PLAN.md) for how it works and what comes next.
New here? Download [HOW_IT_WORKS.html](HOW_IT_WORKS.html) and open it in your browser for a simple picture guide.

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
use live posts for short tests only.

The page and the CSV show support staff as "Agent 1", "Agent 2", and customers' order and phone numbers as
"[number]". Set `SHOW_NAMES=1` in `.env` and restart the page to see both. The saved table always keeps them.

The table is saved in `~/.x_agent/qa.db`. The post text is sent to Groq for scoring.
