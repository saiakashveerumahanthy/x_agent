from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field

WEIGHTS = {"understanding": 0.25, "helpfulness": 0.30, "empathy": 0.20, "clarity": 0.15, "professionalism": 0.10}


class Exchange(BaseModel):
    """One customer message and the support reply it got."""
    id: str
    conversation_id: str
    company: str
    agent: str = ""
    history: str = ""
    customer_text: str
    reply_text: str


class Facts(BaseModel):
    id: str
    is_complaint: bool
    category: Literal["billing", "delivery", "delay_or_cancellation", "technical_fault", "account_access",
                      "product_quality", "staff_service", "other"]
    sentiment: Literal["angry", "upset", "neutral", "positive"]
    urgency: Literal["low", "medium", "high"]
    summary: str = Field(min_length=1)


class Point(BaseModel):
    score: int = Field(ge=1, le=5)
    quote: Annotated[str, BeforeValidator(lambda value: "" if value is None else value)]
    reason: str


class Review(BaseModel):
    id: str
    understanding: Point
    helpfulness: Point
    empathy: Point
    clarity: Point
    professionalism: Point
    feedback: str = Field(min_length=1)
    better_reply: str = Field(min_length=1)

    @property
    def overall(self) -> float:
        return round(sum(getattr(self, name).score * w for name, w in WEIGHTS.items()), 2)
