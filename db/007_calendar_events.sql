-- Wpis jazdy w Kalendarzu Google. Bez danych klienta i bez klucza obcego, bo wiersz
-- zostaje po usuniętej jeździe, dopóki jej dane nie znikną też z kalendarza.
CREATE TABLE calendar_events (
    drive_id        integer PRIMARY KEY,
    event_id        text NOT NULL UNIQUE CHECK (event_id ~ '^[0-9a-v]{5,64}$'),
    added_at        timestamptz  -- puste, dopóki Google nie potwierdzi wpisu
);
