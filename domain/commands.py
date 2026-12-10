"""CLI and HTTP command table for 谱调 · 乐团分谱借阅口令解释."""
from domain import venues, dictionaries, rehearsals, requests, dispatches, reconciliation

ALL = ("viewer", "operator", "admin")
TEAM = ("operator", "admin")
ADMIN = ("admin",)

OPERATIONS = {
    'venue': (venues.apply, TEAM),
    'inspect-venue': (venues.inspect, ALL),
    'history-venue': (venues.history, TEAM),
    'withdraw-venue': (venues.withdraw, ADMIN),
    'list-venue': (venues.available, ALL),
    'dictionary': (dictionaries.apply, TEAM),
    'inspect-dictionary': (dictionaries.inspect, ALL),
    'history-dictionary': (dictionaries.history, TEAM),
    'withdraw-dictionary': (dictionaries.withdraw, ADMIN),
    'list-dictionary': (dictionaries.available, ALL),
    'rehearsal': (rehearsals.apply, TEAM),
    'inspect-rehearsal': (rehearsals.inspect, ALL),
    'history-rehearsal': (rehearsals.history, TEAM),
    'withdraw-rehearsal': (rehearsals.withdraw, ADMIN),
    'list-rehearsal': (rehearsals.available, ALL),
    'request': (requests.apply, TEAM),
    'inspect-request': (requests.inspect, ALL),
    'history-request': (requests.history, TEAM),
    'withdraw-request': (requests.withdraw, ADMIN),
    'list-request': (requests.available, ALL),
    'dispatch': (dispatches.apply, TEAM),
    'inspect-dispatch': (dispatches.inspect, ALL),
    'history-dispatch': (dispatches.history, TEAM),
    'withdraw-dispatch': (dispatches.withdraw, ADMIN),
    'list-dispatch': (dispatches.available, ALL),
    # 交班对账台账：登记/核实/存疑/认领为操作类写操作，查询对所有角色开放。
    'register-receipt': (reconciliation.register, TEAM),
    'verify-receipt': (reconciliation.verify, TEAM),
    'dispute-receipt': (reconciliation.dispute, TEAM),
    'claim-receipt': (reconciliation.claim, TEAM),
    'locate-receipt': (reconciliation.locate, ALL),
    'recon-ledger': (reconciliation.ledger, ALL),
    'recon-handoff': (reconciliation.handoff, TEAM),
    'recon-handoff-report': (reconciliation.handoff_report, ALL),
    'recon-handoffs': (reconciliation.handoffs, ALL),
}

# Reads and policy-sensitive outcomes observe the newest upstream versions.
NO_REPLAY = frozenset({
    'inspect-venue',
    'history-venue',
    'withdraw-venue',
    'list-venue',
    'dictionary',
    'inspect-dictionary',
    'history-dictionary',
    'withdraw-dictionary',
    'list-dictionary',
    'rehearsal',
    'inspect-rehearsal',
    'history-rehearsal',
    'withdraw-rehearsal',
    'list-rehearsal',
    'request',
    'inspect-request',
    'history-request',
    'withdraw-request',
    'list-request',
    'dispatch',
    'inspect-dispatch',
    'history-dispatch',
    'withdraw-dispatch',
    'list-dispatch',
    'register-receipt',
    'verify-receipt',
    'dispute-receipt',
    'claim-receipt',
    'locate-receipt',
    'recon-ledger',
    'recon-handoff',
    'recon-handoff-report',
    'recon-handoffs',
})


from domain import interpretation
OPERATIONS['interpret-score-call'] = (interpretation.interpret, ('viewer', 'operator', 'admin'))
NO_REPLAY = NO_REPLAY | {'interpret-score-call'}
