"""Request bodies. Anything that does not match is turned away with a 422 before any logic runs."""
import re
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, field_validator

from ..services.spam import HONEYPOT_FIELD

EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def _storable(value: str) -> str:
    """Refuse text that would fail later: broken unicode and NUL characters."""
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError("contains invalid unicode") from None
    if "\x00" in value:
        raise ValueError("contains a NUL character")
    return value


def _one_line(value: str) -> str:
    if not value.isprintable():
        raise ValueError("must be a single line of plain text")
    return value


def _email(value: str) -> str:
    if not EMAIL.fullmatch(value):
        raise ValueError("is not a valid email address")
    return value


def text(max_length: int, min_length: int = 0, one_line: bool = True):
    checks = [AfterValidator(_storable)] + ([AfterValidator(_one_line)] if one_line else [])
    rule = StringConstraints(strip_whitespace=True, min_length=min_length, max_length=max_length)
    return Annotated[(str, rule, *checks)]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(Body):
    email: Annotated[text(254, 3), AfterValidator(_email)]
    # Not stripped or cleaned: a password is kept exactly as typed.
    password: Annotated[str, Field(min_length=10, max_length=128), AfterValidator(_storable)]


class Signup(Login):
    name: text(100, 1)


class WidgetField(Body):
    name: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,39}$")]
    label: text(80, 1)
    type: Literal["text", "email", "tel", "url", "textarea"] = "text"
    required: bool = False
    max_length: Annotated[int, Field(ge=1, le=5000)] = 200


class Display(Body):
    # Strictly a hex colour, because it ends up in CSS on somebody else's website.
    color: Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")] = "#2f5bea"
    position: Literal["bottom-right", "bottom-left"] = "bottom-right"
    launcher_text: text(40, 1) = "Contact us"
    success_message: text(200, 1) = "Thanks! We got your message."


class WidgetBody(Body):
    type: Literal["signup_form", "contact_form", "popover"]
    title: text(120, 1)
    description: text(500, one_line=False) = ""
    fields: Annotated[list[WidgetField], Field(min_length=1, max_length=10)]
    button_text: text(40, 1) = "Send"
    display: Display = Field(default_factory=Display)

    @field_validator("fields")
    @classmethod
    def names_are_unique_and_allowed(cls, value: list[WidgetField]) -> list[WidgetField]:
        names = [field.name for field in value]
        if len(set(names)) != len(names):
            raise ValueError("field names must be unique")
        if HONEYPOT_FIELD in names:
            raise ValueError(f"'{HONEYPOT_FIELD}' is reserved for the spam filter")
        return value
