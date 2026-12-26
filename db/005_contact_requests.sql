CREATE TABLE contact_requests (
    id              integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    -- Klucz podsumowania, na które zgodził się klient. Powtórzony zapis nie tworzy drugiej prośby.
    request_key     uuid NOT NULL UNIQUE,
    client_name     text NOT NULL CHECK (client_name <> ''),
    phone           text NOT NULL CHECK (phone ~ '^[0-9]{9}$'),
    matter          text NOT NULL CHECK (char_length(matter) BETWEEN 3 AND 120 AND matter !~ '[\n\r]'),
    created_at      timestamptz NOT NULL,
    handled_at      timestamptz,  -- puste, dopóki pracownik nie załatwi prośby
    -- Rozmowa zapisuje się dopiero po zakończeniu, więc prośba bywa chwilę bez niej.
    conversation_id integer REFERENCES conversations (id) ON DELETE SET NULL,
    -- Zmyślona prośba na pokaz. Nie znika po 7 dniach.
    is_example      boolean NOT NULL DEFAULT false
);

CREATE INDEX contact_requests_created_at ON contact_requests (created_at);
CREATE INDEX contact_requests_conversation_id ON contact_requests (conversation_id);
