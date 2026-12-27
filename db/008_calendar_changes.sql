-- Zmiany pracownika w kalendarzu: usunięcie czeka minutę, a odrzucone przeniesienie widać w panelu.
ALTER TABLE calendar_events
    ADD deleted_seen_at     timestamptz,
    ADD refused_reason      text CHECK (refused_reason IN ('past', 'not_full_hour', 'closed', 'all_day',
                                                           'car_busy', 'client_busy', 'full')),
    ADD refused_starts_at   timestamptz,  -- puste przy wpisie całodniowym
    ADD refused_at          timestamptz,
    ADD CHECK ((refused_reason IS NULL) = (refused_at IS NULL)),
    ADD CHECK (refused_starts_at IS NULL OR refused_reason IS NOT NULL);
