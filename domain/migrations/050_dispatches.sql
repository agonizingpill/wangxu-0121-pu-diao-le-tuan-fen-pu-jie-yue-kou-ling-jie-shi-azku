CREATE TABLE dispatches_revisions (
    ref TEXT NOT NULL CHECK(length(ref) BETWEEN 1 AND 80),
    revision INTEGER NOT NULL CHECK(revision > 0),
    withdrawn INTEGER NOT NULL DEFAULT 0 CHECK(withdrawn IN (0,1)),
    source TEXT NOT NULL CHECK(length(source) BETWEEN 1 AND 80),
    prior INTEGER,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    request_key TEXT NOT NULL CHECK(length(request_key) BETWEEN 1 AND 400),
locker TEXT NOT NULL CHECK(length(locker) BETWEEN 1 AND 400),
delivered INTEGER NOT NULL CHECK (delivered IN (0,1)),
rank INTEGER NOT NULL,
score INTEGER NOT NULL CHECK (score BETWEEN 0 AND 100),
requests_ref TEXT NOT NULL,
requests_revision INTEGER NOT NULL,
    PRIMARY KEY (ref, revision),
    CHECK (prior IS NULL OR prior = revision - 1),
    FOREIGN KEY (ref, prior) REFERENCES dispatches_revisions (ref, revision),
FOREIGN KEY (requests_ref,requests_revision) REFERENCES requests_revisions (ref, revision)
);
CREATE INDEX dispatches_unwithdrawn_reference ON dispatches_revisions (ref, revision DESC)
    WHERE withdrawn=0;
CREATE INDEX dispatches_by_timestamp ON dispatches_revisions (recorded_at, ref, revision);
CREATE VIEW dispatches_current AS
    SELECT r.* FROM dispatches_revisions AS r
    WHERE r.revision = (
        SELECT MAX(v.revision) FROM dispatches_revisions AS v WHERE v.ref=r.ref
    );
