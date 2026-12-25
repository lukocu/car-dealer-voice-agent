CREATE TABLE cars (
    id              integer PRIMARY KEY,
    source_index    integer NOT NULL UNIQUE,  -- numer ogłoszenia w zbiorze źródłowym
    brand           text NOT NULL,
    model           text NOT NULL,
    version         text NOT NULL,
    year            integer NOT NULL CHECK (year BETWEEN 1990 AND 2100),
    price_pln       integer NOT NULL CHECK (price_pln > 0),
    mileage_km      integer NOT NULL CHECK (mileage_km >= 0),
    power_hp        integer NOT NULL CHECK (power_hp > 0),
    engine_cm3      integer,                  -- NULL dla elektrycznych
    fuel            text NOT NULL,
    transmission    text NOT NULL,
    drive           text NOT NULL,
    body_type       text NOT NULL,
    doors           integer NOT NULL,
    colour          text NOT NULL,
    features        jsonb NOT NULL DEFAULT '[]',
    status          text NOT NULL DEFAULT 'available' CHECK (status IN ('available', 'reserved', 'sold'))
);
CREATE INDEX cars_search_idx ON cars (status, body_type, price_pln);
