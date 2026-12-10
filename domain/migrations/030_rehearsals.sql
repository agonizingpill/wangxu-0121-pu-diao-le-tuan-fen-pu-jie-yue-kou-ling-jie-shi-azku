CREATE TABLE rehearsals_revisions (
    ref TEXT NOT NULL CHECK(length(ref) BETWEEN 1 AND 80),
    revision INTEGER NOT NULL CHECK(revision > 0),
    withdrawn INTEGER NOT NULL DEFAULT 0 CHECK(withdrawn IN (0,1)),
    source TEXT NOT NULL CHECK(length(source) BETWEEN 1 AND 80),
    prior INTEGER,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    day TEXT NOT NULL CHECK(length(day) BETWEEN 1 AND 400),
section TEXT NOT NULL CHECK(length(section) BETWEEN 1 AND 400),
request TEXT NOT NULL CHECK(length(request) BETWEEN 1 AND 400),
rank INTEGER NOT NULL,
score INTEGER NOT NULL CHECK (score BETWEEN 0 AND 100),
dictionaries_ref TEXT NOT NULL,
dictionaries_revision INTEGER NOT NULL,
    PRIMARY KEY (ref, revision),
    CHECK (prior IS NULL OR prior = revision - 1),
    FOREIGN KEY (ref, prior) REFERENCES rehearsals_revisions (ref, revision),
FOREIGN KEY (dictionaries_ref,dictionaries_revision) REFERENCES dictionaries_revisions (ref, revision)
);
CREATE INDEX rehearsals_unwithdrawn_reference ON rehearsals_revisions (ref, revision DESC)
    WHERE withdrawn=0;
CREATE INDEX rehearsals_by_timestamp ON rehearsals_revisions (recorded_at, ref, revision);
CREATE VIEW rehearsals_current AS
    SELECT r.* FROM rehearsals_revisions AS r
    WHERE r.revision = (
        SELECT MAX(v.revision) FROM rehearsals_revisions AS v WHERE v.ref=r.ref
    );
