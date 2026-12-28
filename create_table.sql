CREATE TABLE IF NOT EXISTS raw_contributions (
    sub_id                      BIGINT PRIMARY KEY,
    race_id                     TEXT,
    candidate_id                TEXT,
    committee_id                TEXT,
    contributor_name            TEXT,
    contributor_employer        TEXT,
    contributor_occupation      TEXT,
    contribution_receipt_amount NUMERIC(12, 2),
    contribution_receipt_date   DATE
);
 
 