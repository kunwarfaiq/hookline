"""Owner accounts: signup, login, and turning a bearer token back into a tenant."""
import hashlib
import hmac
import secrets

from ..data import tenants
from ..data.db import Database, timestamp
from ..errors import Conflict, Forbidden, Unauthorized


# Slow on purpose, so a stolen database is expensive to crack. The cost is stored inside each
# hash, so it can be raised later without locking out existing accounts.
SCRYPT_COST = 2**14


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"{SCRYPT_COST}${salt.hex()}${_scrypt(password, salt, SCRYPT_COST)}"


def _scrypt(password: str, salt: bytes, cost: int) -> str:
    return hashlib.scrypt(password.encode(), salt=salt, n=cost, r=8, p=1).hex()


def _password_matches(password: str, stored: str) -> bool:
    cost, salt, expected = stored.split("$")
    return hmac.compare_digest(_scrypt(password, bytes.fromhex(salt), int(cost)), expected)


def _hash_token(token: str) -> str:
    # Tokens are long and random, so a plain hash is enough. A stolen database holds no usable token.
    return hashlib.sha256(token.encode()).hexdigest()


# Checked when the email is unknown, so a wrong email takes as long as a wrong password.
_DUMMY_HASH = hash_password("nobody")


class Accounts:
    def __init__(self, db: Database, session_hours: int, signups_open: bool = True):
        self.db = db
        self.signups_open = signups_open
        self.session_seconds = session_hours * 3600

    def signup(self, name: str, email: str, password: str) -> dict:
        if not self.signups_open:
            raise Forbidden("New accounts are closed on this server.")
        password_hash = hash_password(password)
        with self.db.write() as conn:
            tenant = tenants.insert(conn, name, email.lower(), password_hash)
            if tenant is None:
                raise Conflict("An account with this email already exists.")
            return self._start_session(conn, tenant["id"])

    def login(self, email: str, password: str) -> dict:
        with self.db.read() as conn:
            tenant = tenants.by_email(conn, email.lower())
        matches = _password_matches(password, tenant["password_hash"] if tenant else _DUMMY_HASH)
        if not (tenant and matches):
            raise Unauthorized("Wrong email or password.")
        with self.db.write() as conn:
            return self._start_session(conn, tenant["id"])

    def logout(self, token: str) -> None:
        with self.db.write() as conn:
            tenants.delete_session(conn, _hash_token(token))

    def tenant_for(self, token: str) -> dict:
        with self.db.read() as conn:
            tenant = tenants.by_session(conn, _hash_token(token))
        if tenant is None:
            raise Unauthorized("Your session is invalid or has expired. Log in again.")
        return dict(tenant)

    def _start_session(self, conn, tenant_id: str) -> dict:
        token = secrets.token_urlsafe(32)
        expires_at = timestamp(self.session_seconds)
        tenants.insert_session(conn, _hash_token(token), tenant_id, expires_at)
        return {"token": token, "expires_at": expires_at}
