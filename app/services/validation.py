"""Checks a visitor's answers against the fields the widget's owner defined."""
import re

from ..errors import Invalid

EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
PHONE = re.compile(r"\+?[0-9 ().-]{5,30}")
URL = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)

FORMATS = {
    "email": (EMAIL, "Enter a valid email address."),
    "tel": (PHONE, "Enter a valid phone number."),
    "url": (URL, "Enter a full web address, starting with http:// or https://."),
}


def clean_answers(fields: list[dict], answers: dict[str, str]) -> dict[str, str]:
    """Return the trimmed answers, or raise Invalid with one message per bad field."""
    problems = {name[:60]: "This form has no such field." for name in answers.keys() - {f["name"] for f in fields}}
    clean = {}
    for field in fields:
        value = answers.get(field["name"], "").strip()
        problem = _problem(field, value)
        if problem:
            problems[field["name"]] = problem
        elif value:
            clean[field["name"]] = value
    if problems:
        raise Invalid("Please check the form.", problems)
    if not clean:
        raise Invalid("The form is empty.")
    return clean


def _problem(field: dict, value: str) -> str | None:
    if not value:
        return "This field is required." if field["required"] else None
    # Length first: the patterns below never run on a huge string.
    if len(value) > field["max_length"]:
        return f"Use at most {field['max_length']} characters."
    if field["type"] != "textarea" and not value.isprintable():
        return "Use a single line of plain text."
    if field["type"] in FORMATS:
        pattern, message = FORMATS[field["type"]]
        if not pattern.fullmatch(value):
            return message
    return None
