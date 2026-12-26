"""The checks on what the AI model says and does, tested without a model."""

import json

from agent.gemini_agent import (
    IN_FULL,
    ONLY_ENGLISH_LETTERS,
    ONLY_REAL_DISHES,
    _asked_about_large_order,
    _has_made_up_price,
    _must_ask_first,
    _reply_language,
    _what_is_wrong,
)
from agent.reply_style import finished_part, to_conversational

SEARCH = {
    "role": "tool",
    "content": json.dumps({"dishes": [{"id": "D0001", "price": 180}, {"id": "D0320", "price": 95}]}),
}


def step(name, error=None):
    return {"name": name, "isError": bool(error), "data": {"error": error} if error else {}}


def test_made_up_prices_are_noticed():
    asked = [{"role": "user", "content": "something nice"}]

    assert _has_made_up_price("Try the Chicken Dum Biryani for ₹320!", asked)
    assert _has_made_up_price("Try the dosa for ₹175.", [*asked, SEARCH])
    # 320 is only part of a dish id here.
    assert _has_made_up_price("Try the biryani for Rs. 320.", [*asked, SEARCH])


def test_real_prices_are_fine():
    asked = [{"role": "user", "content": "dosa under 300 please"}, SEARCH]

    for text in (
        "What are you in the mood for?",
        "The masala dosa is ₹180.",
        "Two of them come to ₹360.",
        "Both together are ₹275.",
        "Nothing under ₹300, sorry.",
    ):
        assert not _has_made_up_price(text, asked), text


def test_the_reply_language_is_recognised():
    def language(*messages):
        return _reply_language([{"role": "user", "content": text} for text in messages])

    assert language("ನನಗೆ ದೋಸೆ ಬೇಕು") == language("nanage dose beku") == "Kannada"
    assert language("எனக்கு தோசை வேண்டும்") == language("enakku dosai venum!") == "Tamil"
    assert language("मुझे डोसा चाहिए") == language("Mujhe dosa chahiye") == "Hindi"
    assert language("मला डोसा पाहिजे") == "Marathi"

    # English needs no reminder, also after another language. Short answers keep it.
    assert language("order something spicy under 300") == ""
    assert language("nanage dose beku", "show me something else please") == ""
    assert language("nanage dose beku", "ok", "yes please") == "Kannada"


def test_replies_that_cannot_be_shown():
    asked = [{"role": "user", "content": "dosa"}, SEARCH]

    assert _what_is_wrong("Masala dosa ₹180. Cart ge haakla?", asked) == ""
    assert _what_is_wrong("Enjoy your dosa 😊", asked) == ""
    assert _what_is_wrong("The dosa is ₹175.", asked) == ONLY_REAL_DISHES
    assert _what_is_wrong("ಮಸಾಲ ದೋಸೆ ₹180.", asked) == ONLY_ENGLISH_LETTERS
    assert _what_is_wrong("Biryani ikkada le", asked) == IN_FULL
    assert _what_is_wrong("", asked) == IN_FULL


def test_ordering_waits_for_the_next_message():
    assert not _must_ask_first("place_order", {}, [])
    assert _must_ask_first("place_order", {}, [step("preview_order")])
    assert _must_ask_first("place_order", {}, [step("place_order", "NEEDS_BUDGET_CONFIRMATION")])
    assert _must_ask_first("place_order", {}, [step("place_order", "ALREADY_ORDERED")])


def test_replacing_the_cart_waits_for_the_next_message():
    refused = [step("add_to_cart", "DIFFERENT_RESTAURANT")]

    assert _must_ask_first("add_to_cart", {"replace_cart": True}, refused)
    assert not _must_ask_first("add_to_cart", {}, refused)


def test_the_second_yes_counts_only_after_it_was_asked_for():
    preview = {"role": "tool", "content": '{"confirmation_id": "conf_1", "total": 2860}'}
    refused = {"role": "tool", "content": '{"error": "NEEDS_BUDGET_CONFIRMATION"}'}

    assert not _asked_about_large_order([preview])
    assert _asked_about_large_order([preview, refused])
    # A new preview is a new question.
    assert not _asked_about_large_order([preview, refused, preview])


def test_replies_are_plain_sentences():
    text = to_conversational("## Picks\n\n**Masala Dosa** (ID: D0001) is ₹180.")

    assert "#" not in text and "*" not in text and "D0001" not in text
    assert "Masala Dosa" in text and "₹180" in text


def test_unfinished_parts_of_a_reply_are_not_shown():
    assert finished_part("Try the **Masala Do") == "Try the "
    assert finished_part("It costs ₹1") == "It costs "
    assert finished_part("Masala Dosa (ID: D00") == "Masala Dosa "
