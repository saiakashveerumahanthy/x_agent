"""Made-up replies for the public, view-only demo. No real customer, company or AI score is in here."""

from functools import lru_cache

import pandas as pd

from support_qa.models import WEIGHTS, Exchange, Facts, Review
from support_qa.store import Store

# agent, customer, reply, category, mood, urgency, summary, (score, quote, reason) for each point, feedback, better reply
_ROWS = [
    ("Sam", "My parcel is 5 days late and nobody answers me!", "Sorry about that. Please send us a private message.",
     "delivery", "angry", "high", "Parcel is 5 days late and nobody has answered.",
     [(2, "Sorry about that.", "It never mentions the late parcel."),
      (3, "Please send us a private message.", "There is a next step, but no reason or time is given."),
      (2, "Sorry about that.", "Too short for a customer who is this upset."),
      (4, "Please send us a private message.", "Easy to follow."), (4, "Sorry about that.", "Polite.")],
     "Mention the late parcel, and say when the customer will hear back.",
     "I'm sorry your parcel is 5 days late and that nobody answered. Please message us your postcode and I'll check with the driver today."),
    ("Priya", "I was charged twice for the same order. Please help.",
     "I'm sorry you were charged twice. I've asked our billing team to return the second payment. You'll see it in 3 to 5 days.",
     "billing", "upset", "high", "Customer was charged twice for one order.",
     [(5, "you were charged twice", "It names the exact problem."),
      (5, "asked our billing team to return the second payment", "The problem is being fixed."),
      (4, "I'm sorry you were charged twice.", "A clear apology for the right thing."),
      (5, "You'll see it in 3 to 5 days.", "Short, with a clear time."), (5, "I'm sorry you were charged twice.", "Polite and professional.")],
     "Excellent. You named the problem, fixed it and gave a clear time.",
     "I'm sorry you were charged twice. The second payment is on its way back, and you'll see it in 3 to 5 days."),
    ("Sam", "Third time I'm asking. Where is my refund?", "We understand your concern. Kindly contact our team using the link.",
     "billing", "angry", "high", "Customer has asked three times about a refund.",
     [(2, "We understand your concern.", "It does not mention the refund."),
      (2, "Kindly contact our team using the link.", "No link is in the message."),
      (1, "We understand your concern.", "It ignores that this is the third time."),
      (3, "Kindly contact our team using the link.", "Short, but the customer can't follow it without a link."),
      (3, "Kindly contact our team", "Polite, but it sounds copied.")],
     "This sounds like a copied message. Say sorry for the repeated wait, and include the link.",
     "I'm sorry you've had to ask three times. I'm checking your refund now and will reply here today."),
    ("Priya", "The app closes every time I open my basket.",
     "Thanks for telling us. Please update the app and restart your phone. If it still closes, tell us your phone model.",
     "technical_fault", "neutral", "medium", "App closes when the basket is opened.",
     [(4, "If it still closes", "It answers the problem described."),
      (4, "Please update the app and restart your phone.", "Two useful steps to try."),
      (3, "Thanks for telling us.", "Friendly, but there is no apology."),
      (5, "Please update the app and restart your phone.", "Clear steps in the right order."), (5, "Thanks for telling us.", "Polite.")],
     "Clear steps and a good follow-up. Add a short apology for the trouble.",
     "Sorry about the trouble with your basket. Please update the app and restart your phone. If it still closes, tell us your phone model."),
    ("Sam", "The blue jacket I ordered came with a torn sleeve.", "Sorry to hear this. You can return it from the Orders page within 30 days.",
     "product_quality", "upset", "medium", "Jacket arrived with a torn sleeve.",
     [(3, "You can return it", "It offers a return, but does not mention the damage."),
      (4, "You can return it from the Orders page within 30 days.", "A real answer with a time limit."),
      (3, "Sorry to hear this.", "An apology, but a general one."),
      (5, "from the Orders page within 30 days", "Says where to go and by when."), (4, "Sorry to hear this.", "Polite.")],
     "Good answer. Mention the torn sleeve and offer a replacement too.",
     "I'm sorry your jacket arrived with a torn sleeve. You can return it free from the Orders page within 30 days, or I can send a new one."),
    ("Priya", "Your driver left my parcel in the rain. Everything is wet.",
     "I'm sorry your parcel was left in the rain. Please send me a photo by private message and I'll arrange a new one today.",
     "delivery", "angry", "high", "Parcel was left in the rain and got wet.",
     [(5, "your parcel was left in the rain", "It names the exact problem."),
      (5, "I'll arrange a new one today", "A real fix with a clear time."),
      (4, "I'm sorry your parcel was left in the rain.", "A sincere apology."),
      (5, "Please send me a photo by private message", "One clear thing to do."), (5, "I'm sorry", "Polite and professional.")],
     "Very good. You could add that you will tell the delivery team.",
     "I'm sorry your parcel was left in the rain. Please send me a photo by private message. I'll arrange a new one today and tell our delivery team."),
    ("Sam", "I can't log in, and the reset email never comes.", "Please try resetting your password.",
     "account_access", "upset", "medium", "Customer can't log in and gets no reset email.",
     [(1, "Please try resetting your password.", "The customer already said the reset does not work."),
      (1, "Please try resetting your password.", "It repeats the step that failed."),
      (1, "", "There is no apology."), (4, "Please try resetting your password.", "Short and clear."),
      (3, "Please", "Polite, but cold.")],
     "Read the whole message first. The customer has already tried this, so offer another way.",
     "I'm sorry the reset email isn't arriving. Please check your spam folder. If it isn't there, send us a private message and we'll help you log in."),
    ("Priya", "I waited 40 minutes on the phone and then the call dropped.",
     "I'm sorry about the long wait and the dropped call. Send me your number by private message and I'll ask a manager to call you.",
     "staff_service", "angry", "medium", "Customer waited 40 minutes and the call dropped.",
     [(5, "the long wait and the dropped call", "It names both problems."),
      (4, "I'll ask a manager to call you", "A good next step, but no time is given."),
      (4, "I'm sorry about the long wait", "A clear apology."),
      (4, "Send me your number by private message", "Easy to follow."), (5, "I'm sorry", "Polite and professional.")],
     "Good reply. Say when the manager will call.",
     "I'm sorry about the long wait and the dropped call. Send me your number by private message and a manager will call you before 5 pm today."),
    ("Sam", "My order was cancelled without any reason. Why?", "Sorry for the trouble. Orders are cancelled when an item is out of stock.",
     "delay_or_cancellation", "upset", "medium", "Order was cancelled without a reason.",
     [(4, "Orders are cancelled when an item is out of stock.", "It answers the question asked."),
      (3, "when an item is out of stock", "Gives a reason, but not what to do next."),
      (2, "Sorry for the trouble.", "A very general apology."),
      (4, "Orders are cancelled when an item is out of stock.", "Easy to understand."), (4, "Sorry for the trouble.", "Polite.")],
     "You explained why. Also say when the money comes back, and what the customer can do now.",
     "I'm sorry we cancelled your order. The item went out of stock. Your money will be back in 3 to 5 days, and I can tell you when the item returns."),
    ("Priya", "The website says free delivery, but I had to pay for it.",
     "Thanks for pointing this out. Free delivery starts at 50 dollars, and I can see that the page doesn't make this clear. I've told our web team.",
     "billing", "neutral", "low", "Customer paid for delivery that was shown as free.",
     [(5, "the page doesn't make this clear", "It understands why the customer was confused."),
      (3, "Free delivery starts at 50 dollars", "Explains the rule, but offers nothing for this order."),
      (3, "Thanks for pointing this out.", "Friendly, but there is no apology."),
      (4, "Free delivery starts at 50 dollars", "Clear explanation."), (5, "Thanks for pointing this out.", "Polite and honest.")],
     "Honest and clear. Consider giving the delivery cost back, because the page was confusing.",
     "Sorry about the confusion. Free delivery starts at 50 dollars, and our page should say so. I've returned your delivery cost and told our web team."),
]


@lru_cache(maxsize=1)
def table() -> pd.DataFrame:
    store = Store(":memory:")
    store.add([Exchange(id=f"demo-{i}", conversation_id=f"demo-{i}", company="ExampleShop", agent=row[0], customer_text=row[1],
                        reply_text=row[2]) for i, row in enumerate(_ROWS, 1)])
    for i, (*_, category, mood, urgency, summary, points, feedback, better) in enumerate(_ROWS, 1):
        store.save_facts(Facts(id=f"demo-{i}", is_complaint=True, category=category, sentiment=mood, urgency=urgency, summary=summary))
        scores = {name: {"score": s, "quote": q, "reason": why} for name, (s, q, why) in zip(WEIGHTS, points, strict=True)}
        store.save_review(Review(id=f"demo-{i}", feedback=feedback, better_reply=better, **scores), [], "made-up example")
    made = store.table()
    store.close()
    return made
