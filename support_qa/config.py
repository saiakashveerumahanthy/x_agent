import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
X_BEARER_TOKEN = os.getenv("X_BEARER_TOKEN", "").strip()
# Support staff are shown as "Agent 1" unless this is 1.
SHOW_NAMES = os.getenv("SHOW_NAMES", "").strip() == "1"
# The public demo: made-up replies only, and nothing can be changed.
DEMO = os.getenv("DEMO", "").strip() == "1"
LLM_MODEL = os.getenv("LLM_MODEL") or "qwen/qwen3.8-27b"
# Kept outside OneDrive, because syncing can lock or damage a live database file.
DB_PATH = Path(os.getenv("QA_DB_PATH") or Path.home() / ".x_agent" / "qa.db")
# Groq's free plan allows 1,000 output tokens per minute for this model and refuses any single call above that.
# With a paid plan, raise these three in .env to go faster.
MAX_OUTPUT_TOKENS = int(os.getenv("MAX_OUTPUT_TOKENS") or 950)
READ_BATCH = int(os.getenv("READ_BATCH") or 5)
REVIEW_BATCH = int(os.getenv("REVIEW_BATCH") or 2)
