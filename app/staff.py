"""PIN i sesje panelu pracownika. Ustawienie PIN-u: uv run python -m app.staff set-pin"""

import argparse
import getpass
import hashlib
import hmac
import re
import secrets
import sys
import warnings
from contextlib import AbstractContextManager
from datetime import datetime, timedelta

import psycopg
from psycopg_pool import ConnectionPool

from app.cars import create_pool
from app.db import private_transaction
from voice_agent.config import ConfigError, load_database_url

PIN = re.compile("[0-9]{4}")
SESSION_LIFETIME = timedelta(hours=12)
MAX_FAILURES = 5
BLOCKED_FOR = timedelta(minutes=15)
MAX_ADDRESSES = 1000


class StaffUnavailable(Exception):
    """Baza nie odpowiada."""


class PinNotSet(Exception):
    """Nikt nie ustawił jeszcze PIN-u, więc nie można się zalogować."""


class PinRefused(ValueError):
    """PIN nie nadaje się do użycia. Komunikat mówi, co poprawić."""


class StaffStore:
    """PIN i sesje w bazie. Korzysta z otwartej puli."""

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def _transaction(self) -> AbstractContextManager[psycopg.Connection]:
        return private_transaction(self._pool, "Baza panelu", StaffUnavailable)

    def set_pin(self, pin: str) -> None:
        """Zmienia PIN i kończy wszystkie sesje."""
        if not PIN.fullmatch(pin):
            raise PinRefused("PIN musi mieć dokładnie 4 cyfry")
        salt = secrets.token_bytes(16)
        password_hash = hash_pin(pin, salt)
        with self._transaction() as connection:
            connection.execute(
                "INSERT INTO staff_account (salt, password_hash) VALUES (%s, %s)"
                " ON CONFLICT (only_row) DO UPDATE"
                " SET salt = EXCLUDED.salt, password_hash = EXCLUDED.password_hash",
                [salt, password_hash],
            )
            connection.execute("DELETE FROM staff_sessions")

    def log_in(self, pin: str, now: datetime) -> str | None:
        """Zwraca token nowej sesji, a przy złym PIN-ie nic."""
        with self._transaction() as connection:
            account = connection.execute("SELECT salt, password_hash FROM staff_account").fetchone()
        if account is None:
            raise PinNotSet
        salt, expected = account
        # Taki wpis nie może być dobry, więc szkoda na niego czasu.
        if not PIN.fullmatch(pin):
            return None
        if not hmac.compare_digest(hash_pin(pin, salt), expected):
            return None
        token = secrets.token_urlsafe(32)
        with self._transaction() as connection:
            # Liczenie skrótu trwa. PIN zmieniony w tym czasie nie otwiera już sesji.
            same = connection.execute(
                "SELECT 1 FROM staff_account WHERE password_hash = %s FOR SHARE", [expected]
            ).fetchone()
            if same is None:
                return None
            connection.execute(
                "INSERT INTO staff_sessions (token_hash, expires_at) VALUES (%s, %s)",
                [hash_token(token), now + SESSION_LIFETIME],
            )
        return token

    def is_logged_in(self, token: str, now: datetime) -> bool:
        with self._transaction() as connection:
            found = connection.execute(
                "SELECT 1 FROM staff_sessions WHERE token_hash = %s AND expires_at > %s",
                [hash_token(token), now],
            ).fetchone()
        return found is not None

    def log_out(self, token: str) -> None:
        with self._transaction() as connection:
            connection.execute(
                "DELETE FROM staff_sessions WHERE token_hash = %s", [hash_token(token)]
            )

    def delete_expired(self, now: datetime) -> int:
        with self._transaction() as connection:
            return connection.execute(
                "DELETE FROM staff_sessions WHERE expires_at <= %s", [now]
            ).rowcount


def hash_pin(pin: str, salt: bytes) -> bytes:
    """Celowo wolny skrót: ponad 100 MB pamięci i około sekundy na jedną próbę."""
    return hashlib.scrypt(pin.encode(), salt=salt, n=2**17, r=8, p=1, maxmem=2**28, dklen=64)


def hash_token(token: str) -> bytes:
    """Token jest losowy i długi, więc wystarcza zwykły, szybki skrót."""
    return hashlib.sha256(token.encode("utf-8", "surrogatepass")).digest()


class FailedLogins:
    """Błędne próby według adresu klienta. Ponowne uruchomienie strony zeruje licznik."""

    def __init__(self) -> None:
        self._failures: dict[str, tuple[int, datetime]] = {}

    def __len__(self) -> int:
        return len(self._failures)

    def is_blocked(self, address: str, now: datetime) -> bool:
        return self._count(address, now) >= MAX_FAILURES

    def add(self, address: str, now: datetime) -> None:
        count = self._count(address, now) + 1
        # Ostatni błąd idzie na koniec, więc przy pełnym liczniku wypada najdawniejszy.
        self.forget(address)
        self._failures[address] = (count, now)
        if len(self._failures) > MAX_ADDRESSES:
            del self._failures[next(iter(self._failures))]

    def forget(self, address: str) -> None:
        self._failures.pop(address, None)

    def _count(self, address: str, now: datetime) -> int:
        count, last = self._failures.get(address, (0, now))
        return count if now - last < BLOCKED_FOR else 0


def ask_pin() -> str:
    with warnings.catch_warnings():
        # Terminal, który nie umie ukryć znaków, tylko ostrzega. Wolimy nie pytać.
        warnings.simplefilter("error", getpass.GetPassWarning)
        pin = getpass.getpass("Nowy PIN, 4 cyfry (nie pokażą się): ")
        if pin != getpass.getpass("Powtórz PIN: "):
            raise PinRefused("Wpisane PIN-y się różnią")
    return pin


def main() -> int:
    parser = argparse.ArgumentParser(description="Panel pracownika")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("set-pin", help="ustawia PIN i wylogowuje wszystkich")
    parser.parse_args()
    try:
        url = load_database_url()
        pin = ask_pin()
        with create_pool(url) as pool:
            StaffStore(pool).set_pin(pin)
    except StaffUnavailable:
        print(
            "BŁĄD  Baza nie zapisała PIN-u. Uruchom: docker compose up -d --wait, "
            "a potem: uv run python -m app.db migrate"
        )
        return 1
    except getpass.GetPassWarning:
        print("BŁĄD  Ten terminal nie ukrywa znaków. Użyj PowerShell")
        return 1
    except (ConfigError, PinRefused) as error:
        print(f"BŁĄD  {error}")
        return 1
    print("OK    PIN ustawiony. Wszyscy zostali wylogowani")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
