-- Jedno wspólne hasło pracowników, więc najwyżej jeden wiersz.
CREATE TABLE staff_account (
    only_row        boolean PRIMARY KEY DEFAULT true CHECK (only_row),
    salt            bytea NOT NULL CHECK (length(salt) = 16),
    password_hash   bytea NOT NULL CHECK (length(password_hash) = 64)
);

-- Skrót zamiast tokenu: odczyt bazy nie wystarczy, żeby wejść do panelu.
CREATE TABLE staff_sessions (
    token_hash      bytea PRIMARY KEY CHECK (length(token_hash) = 32),
    expires_at      timestamptz NOT NULL
);
