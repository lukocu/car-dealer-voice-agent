CREATE TABLE trial_drives (
    id              integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    -- Bez klucza obcego: wczytanie nowej oferty usuwa auta, a jazdy mają zostać.
    car_id          integer NOT NULL,
    car_name        text NOT NULL,
    starts_at       timestamptz NOT NULL,
    place           integer NOT NULL CHECK (place IN (1, 2)),  -- o jednej godzinie są dwa miejsca
    client_name     text NOT NULL CHECK (client_name <> ''),
    phone           text NOT NULL CHECK (phone ~ '^[0-9]{9}$'),
    created_at      timestamptz NOT NULL DEFAULT now(),
    UNIQUE (car_id, starts_at),
    UNIQUE (starts_at, place),
    UNIQUE (phone, starts_at)
);
