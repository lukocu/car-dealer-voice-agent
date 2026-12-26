CREATE TABLE conversations (
    id              integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    started_at      timestamptz NOT NULL,
    ended_at        timestamptz NOT NULL CHECK (ended_at >= started_at),
    messages        jsonb NOT NULL CHECK (jsonb_typeof(messages) = 'array' AND messages <> '[]'),
    -- Kopia danych z chwili zapisu jazdy. Znika razem z rozmową.
    drives          jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(drives) = 'array'),
    -- Zmyślona rozmowa na pokaz. Nie znika po 7 dniach.
    is_example      boolean NOT NULL DEFAULT false
);

CREATE INDEX conversations_ended_at ON conversations (ended_at);
