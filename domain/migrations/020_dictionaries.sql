CREATE TABLE dictionaries_revisions (
    ref TEXT NOT NULL CHECK(length(ref) BETWEEN 1 AND 80),
    revision INTEGER NOT NULL CHECK(revision > 0),
    withdrawn INTEGER NOT NULL DEFAULT 0 CHECK(withdrawn IN (0,1)),
    source TEXT NOT NULL CHECK(length(source) BETWEEN 1 AND 80),
    prior INTEGER,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    surface TEXT NOT NULL CHECK(length(surface) BETWEEN 1 AND 400),
transposition INTEGER NOT NULL CHECK (transposition BETWEEN -24 AND 24),
venue_key TEXT NOT NULL CHECK(length(venue_key) BETWEEN 1 AND 400),
rank INTEGER NOT NULL,
score INTEGER NOT NULL CHECK (score BETWEEN 0 AND 100),
venues_ref TEXT NOT NULL,
venues_revision INTEGER NOT NULL,
    PRIMARY KEY (ref, revision),
    CHECK (prior IS NULL OR prior = revision - 1),
    FOREIGN KEY (ref, prior) REFERENCES dictionaries_revisions (ref, revision),
FOREIGN KEY (venues_ref,venues_revision) REFERENCES venues_revisions (ref, revision)
);
CREATE INDEX dictionaries_unwithdrawn_reference ON dictionaries_revisions (ref, revision DESC)
    WHERE withdrawn=0;
CREATE INDEX dictionaries_by_timestamp ON dictionaries_revisions (recorded_at, ref, revision);
CREATE VIEW dictionaries_current AS
    SELECT r.* FROM dictionaries_revisions AS r
    WHERE r.revision = (
        SELECT MAX(v.revision) FROM dictionaries_revisions AS v WHERE v.ref=r.ref
    );
