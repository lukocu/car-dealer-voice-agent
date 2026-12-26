"""Hasło i sesje panelu pracownika. Ustawienie hasła: uv run python -m app.staff set-password"""

import argparse
import getpass
import hashlib
import hmac
import secrets
import sys
import unicodedata
import warnings
from contextlib import AbstractContextManager
from datetime import datetime, timedelta

import psycopg
from psycopg_pool import ConnectionPool

from app.cars import create_pool
from app.db import private_transaction
from voice_agent.config import ConfigError, load_database_url

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 200
SESSION_LIFETIME = timedelta(hours=12)
MAX_FAILURES = 5
BLOCKED_FOR = timedelta(minutes=15)
MAX_ADDRESSES = 1000


class StaffUnavailable(Exception):
    """Baza nie odpowiada."""


class PasswordNotSet(Exception):
    """Nikt nie ustawił jeszcze hasła, więc nie można się zalogować."""


class PasswordRefused(ValueError):
    """Hasło nie nadaje się do użycia. Komunikat mówi, co poprawić."""


class StaffStore:
    """Hasło i sesje w bazie. Korzysta z otwartej puli."""

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def _transaction(self) -> AbstractContextManager[psycopg.Connection]:
        return private_transaction(self._pool, "Baza panelu", StaffUnavailable)

    def set_password(self, password: str) -> None:
        """Zmienia hasło i kończy wszystkie sesje."""
        if len(password) < MIN_PASSWORD_LENGTH:
            raise PasswordRefused(f"Hasło musi mieć co najmniej {MIN_PASSWORD_LENGTH} znaków")
        if len(password) > MAX_PASSWORD_LENGTH:
            raise PasswordRefused(f"Hasło może mieć najwyżej {MAX_PASSWORD_LENGTH} znaków")
        salt = secrets.token_bytes(16)
        password_hash = hash_password(password, salt)
        with self._transaction() as connection:
            connection.execute(
                "INSERT INTO staff_account (salt, password_hash) VALUES (%s, %s)"
                " ON CONFLICT (only_row) DO UPDATE"
                " SET salt = EXCLUDED.salt, password_hash = EXCLUDED.password_hash",
                [salt, password_hash],
            )
            connection.execute("DELETE FROM staff_sessions")

    def log_in(self, password: str, now: datetime) -> str | None:
        """Zwraca token nowej sesji, a przy złym haśle nic."""
        with self._transaction() as connection:
            account = connection.execute("SELECT salt, password_hash FROM staff_account").fetchone()
        if account is None:
            raise PasswordNotSet
        salt, expected = account
        # Za długie hasło nie może być dobre, więc szkoda na nie czasu.
        if len(password) > MAX_PASSWORD_LENGTH:
            return None
        if not hmac.compare_digest(hash_password(password, salt), expected):
            return None
        token = secrets.token_urlsafe(32)
        with self._transaction() as connection:
            # Liczenie skrótu trwa. Hasło zmienione w tym czasie nie otwiera już sesji.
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


def hash_password(password: str, salt: bytes) -> bytes:
    """Celowo wolny skrót: ponad 100 MB pamięci i około sekundy na jedną próbę."""
    # Telefon i komputer mogą zapisać „ą” różnymi znakami.
    text = unicodedata.normalize("NFC", password).encode("utf-8", "surrogatepass")
    return hashlib.scrypt(text, salt=salt, n=2**17, r=8, p=1, maxmem=2**28, dklen=64)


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


def ask_password() -> str:
    with warnings.catch_warnings():
        # Terminal, który nie umie ukryć znaków, tylko ostrzega. Wolimy nie pytać.
        warnings.simplefilter("error", getpass.GetPassWarning)
        password = getpass.getpass("Nowe hasło (znaki się nie pokażą): ")
        if password != getpass.getpass("Powtórz hasło: "):
            raise PasswordRefused("Hasła się różnią")
    return password


def main() -> int:
    parser = argparse.ArgumentParser(description="Panel pracownika")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("set-password", help="ustawia hasło i wylogowuje wszystkich")
    parser.parse_args()
    try:
        url = load_database_url()
        password = ask_password()
        with create_pool(url) as pool:
            StaffStore(pool).set_password(password)
    except StaffUnavailable:
        print(
            "BŁĄD  Baza nie zapisała hasła. Uruchom: docker compose up -d --wait, "
            "a potem: uv run python -m app.db migrate"
        )
        return 1
    except getpass.GetPassWarning:
        print("BŁĄD  Ten terminal nie ukrywa znaków. Użyj PowerShell")
        return 1
    except (ConfigError, PasswordRefused) as error:
        print(f"BŁĄD  {error}")
        return 1
    print("OK    Hasło ustawione. Wszyscy zostali wylogowani")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
