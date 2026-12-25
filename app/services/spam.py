"""Honeypot spam control."""

# Drawn off-screen in the widget. People never see it; bots that fill in every input do.
HONEYPOT_FIELD = "fax_number"


def is_spam(answers: dict[str, str]) -> bool:
    return bool(answers.get(HONEYPOT_FIELD, "").strip())
