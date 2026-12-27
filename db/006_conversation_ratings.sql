-- Ocena AI rozmowy bez umówionej jazdy. Znika razem z rozmową.
CREATE TABLE conversation_ratings (
    conversation_id integer PRIMARY KEY REFERENCES conversations (id) ON DELETE CASCADE,
    attempts        smallint NOT NULL CHECK (attempts BETWEEN 1 AND 5),
    next_try_at     timestamptz,  -- puste po ostatniej próbie
    level           text CHECK (level IN ('hot', 'warm', 'cold', 'unclear')),
    basis           text CHECK (char_length(basis) BETWEEN 3 AND 200 AND basis !~ '[\n\r]'),
    reason          text CHECK (reason IN ('price', 'no_car', 'no_slot', 'thinking', 'wants_person',
                                           'only_asking', 'cut_off', 'not_said', 'other')),
    reason_detail   text CHECK (char_length(reason_detail) BETWEEN 3 AND 200
                                AND reason_detail !~ '[\n\r]'),
    rated_at        timestamptz,
    -- Albo cała ocena, albo żadnej. Przy „za mało danych” nie ma zdań ani powodu.
    CHECK (CASE
        WHEN level IS NULL THEN num_nonnulls(basis, reason, reason_detail, rated_at) = 0
        WHEN level = 'unclear' THEN
            rated_at IS NOT NULL AND num_nonnulls(basis, reason, reason_detail) = 0
        ELSE num_nonnulls(basis, reason, rated_at) = 3
            AND (reason_detail IS NULL) = (reason = 'not_said')
    END)
);
