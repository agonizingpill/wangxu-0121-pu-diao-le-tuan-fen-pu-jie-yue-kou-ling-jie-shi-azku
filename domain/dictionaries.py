"""声部词典 · 谱调 · 乐团分谱借阅口令解释。"""
from math import exp, isfinite, log1p
from hashlib import blake2b
import re
import unicodedata

from domain.contract import require_bool, require_text, require_int
from domain import venues as venues_module
from runtime.errors import BusinessError


def derive(conn, surface, transposition, venue_key, venues):
    if transposition not in (-12, 0, 12):
        raise BusinessError("Unsupported transposition term", code="domain_rejection")
    score = 95 if surface in {"中音谱", "alto score"} else 76
    return {"rank": 1, "score": score}


def current(conn, reference):
    return conn.execute(
        "SELECT * FROM dictionaries_current WHERE ref=?",
        (reference,),
    ).fetchone()


def read_live(conn, reference):
    row = current(conn, reference)
    if row is None or row["withdrawn"]:
        return None
    venues = venues_module.read_live(conn, row["venues_ref"])
    if venues is None or venues["revision"] != row["venues_revision"]:
        return None
    return dict(row)


def apply(conn, body, role):
    reference = require_text(body, "ref", limit=80)
    expect = require_int(body, "expected_revision", 0, 1000000000, default=0)
    source = require_text(body, "source", limit=80, default=role)
    old = current(conn, reference)
    observed = old["revision"] if old else 0
    if expect != observed:
        raise BusinessError("Revision changed since last inspection", code="stale_revision")
    if old and old["withdrawn"]:
        raise BusinessError("Withdrawn references are closed", code="withdrawn")
    surface = require_text(body, 'surface')
    transposition = require_int(body, 'transposition', -24, 24)
    venue_key = require_text(body, 'venue_key')
    venues = venues_module.read_live(conn, require_text(body, 'venues', limit=80))
    if venues is None:
        raise BusinessError("Unavailable venues reference", code="stale_reference")
    outcome = derive(conn, surface, transposition, venue_key, venues)
    record = {
        'surface': surface,
        'transposition': transposition,
        'venue_key': venue_key,
        'venues_ref': venues["ref"],
        'venues_revision': venues["revision"],
        **outcome,
    }
    save(conn, reference, observed + 1, 0, source, observed or None, record)
    return dict(current(conn, reference))


def save(conn, reference, revision, withdrawn, source, prior, record):
    conn.execute(
        "INSERT INTO dictionaries_revisions (ref, revision, withdrawn, source, prior, surface, transposition, venue_key, rank, score, venues_ref, venues_revision) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (reference, revision, withdrawn, source, prior, *(record[k] for k in (
            'surface',
            'transposition',
            'venue_key',
            'rank',
            'score',
            'venues_ref',
            'venues_revision',
        ))),
    )


def inspect(conn, body, role):
    reference = require_text(body, "ref", limit=80)
    row = current(conn, reference)
    if row is None:
        raise BusinessError("Reference does not exist", 404, code="not_found")
    active = read_live(conn, reference)
    if active is None and role == "viewer":
        return {"ref": reference, "revision": row["revision"], "status": "unavailable"}
    return {**dict(row), "status": "current" if active is not None else "unavailable"}


def history(conn, body, role):
    reference = require_text(body, "ref", limit=80)
    prior_to = require_int(body, "before_revision", 1, 1000000001, default=1000000001)
    maximum = require_int(body, "limit", 1, 100, default=25)
    rows = conn.execute(
        "SELECT * FROM dictionaries_revisions WHERE ref=? AND revision<? ORDER BY revision DESC LIMIT ?",
        (reference, prior_to, maximum),
    ).fetchall()
    if not rows and current(conn, reference) is None:
        raise BusinessError("Reference does not exist", 404, code="not_found")
    return {"ref": reference, "revisions": [dict(row) for row in rows]}


def withdraw(conn, body, role):
    reference = require_text(body, "ref", limit=80)
    expect = require_int(body, "expected_revision", 1, 1000000000)
    reason = require_text(body, "reason", limit=80)
    old = current(conn, reference)
    if old is None:
        raise BusinessError("Reference does not exist", 404, code="not_found")
    if old["revision"] != expect:
        raise BusinessError("Revision changed since last inspection", code="stale_revision")
    if old["withdrawn"]:
        return {"ref": reference, "revision": expect, "status": "withdrawn"}
    save(conn, reference, expect + 1, 1, reason, expect, old)
    return {"ref": reference, "revision": expect + 1, "status": "withdrawn"}


def available(conn, body, role):
    cursor = require_text(body, "after", limit=80, default="", allow_empty=True)
    maximum = require_int(body, "limit", 1, 100, default=25)
    candidates = conn.execute(
        "SELECT ref FROM dictionaries_current WHERE ref>? AND withdrawn=0 ORDER BY ref",
        (cursor,),
    )
    entries = []
    for candidate in candidates:
        row = read_live(conn, candidate["ref"])
        if row is not None:
            entries.append(row)
            if len(entries) >= maximum:
                break
    return {"entries": entries, "after": entries[-1]["ref"] if len(entries) == maximum else None}
