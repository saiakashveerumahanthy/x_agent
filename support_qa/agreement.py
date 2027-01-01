import pandas as pd


def agreement(table: pd.DataFrame) -> dict | None:
    """Compare the AI's scores with the ones a person gave."""
    both = table.dropna(subset=["overall", "human_score"])
    if both.empty:
        return None
    ai, human = both["overall"], both["human_score"]
    return {"count": len(both), "within_one": float(((ai - human).abs() <= 1).mean()),
            "average_gap": float((ai - human).abs().mean()), "ai_minus_you": float((ai - human).mean())}
