-- Linki dla klientów. Kod z linku nie trafia do bazy, jest tu tylko jego skrót.
CREATE TABLE access_links (
    id              integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    label           text NOT NULL CHECK (char_length(label) BETWEEN 1 AND 60),
    code_hash       bytea NOT NULL UNIQUE CHECK (length(code_hash) = 32),
    created_at      timestamptz NOT NULL,
    expires_at      timestamptz NOT NULL CHECK (expires_at > created_at),
    disabled_at     timestamptz
);

-- Miejsce zajęte przez rozmowę: najpierw zarezerwowane, potem zaliczone.
CREATE TABLE conversation_entries (
    room            text PRIMARY KEY CHECK (room <> ''),
    link_id         integer REFERENCES access_links (id) ON DELETE CASCADE,  -- puste: rozmowa próbna
    reserved_until  timestamptz NOT NULL,
    counted_at      timestamptz
);

CREATE INDEX conversation_entries_link ON conversation_entries (link_id);
