"""Install stable fixtures and replay the actual command handlers."""
import json
from pathlib import Path

from domain import venues, dictionaries, rehearsals, requests, dispatches
from runtime.errors import BusinessError

DATA = Path(__file__).resolve().parents[1] / "fixtures" / "desk.json"
MODULES = {
    'venues': venues,
    'dictionaries': dictionaries,
    'rehearsals': rehearsals,
    'requests': requests,
    'dispatches': dispatches,
}


def samples():
    return json.loads(DATA.read_text(encoding="utf-8"))


def seed(conn):
    source = samples()
    for key, module in MODULES.items():
        record = source[key]
        if module.current(conn, record["ref"]) is None:
            module.apply(conn, record, "operator")
    return {"examples": len(source), "desk": 'dispatch-001'}


def demo(conn):
    source = samples()
    target = source['dispatches']["ref"]
    clean = dispatches.inspect(conn, {"ref": target}, "viewer")
    changed = {**source['dispatches'], **{'delivered': False}, "ref": "correction-example"}
    dirty = dispatches.apply(conn, changed, "operator")
    reference = source['venues']["ref"]
    stop = venues.withdraw(conn, {"ref": reference, "expected_revision": 1, "reason": "source change"}, "admin")
    now = dispatches.inspect(conn, {"ref": target}, "viewer")
    return {"result": clean, "dirty": dirty, "source_revision": stop, "current_view": now}
