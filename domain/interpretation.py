"""Interpret spoken score requests against the hall's active dictionary."""
from dataclasses import dataclass
from datetime import date
import re
import unicodedata

from domain import dictionaries, venues, rehearsals, requests
from domain.contract import require_text
from runtime.errors import BusinessError

NOTE_NAMES = {"c": 0, "d": 2, "e": 4, "f": 5, "g": 7, "a": 9, "b": 11}
SPELLINGS = ("C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B")
NOTE = re.compile(r"([a-g])([#b]?)(-?\d)", re.IGNORECASE)


@dataclass(frozen=True)
class Candidate:
    key: str
    revision: int
    label: str
    offset: int


def normalize(value):
    value = unicodedata.normalize("NFKC", value).casefold()
    return " ".join(value.split())


def shifted(note, steps):
    match = NOTE.fullmatch(note)
    if not match:
        return None
    pitch, accidental, octave = match.groups()
    delta = {"#": 1, "b": -1, "": 0}[accidental.casefold()]
    midi = (int(octave) + 1) * 12 + NOTE_NAMES[pitch.casefold()] + delta + steps
    if not 0 <= midi <= 127:
        return None
    return f"{SPELLINGS[midi % 12]}{midi // 12 - 1}"


def matching_terms(conn, hall, words):
    matchers = []
    for row in conn.execute("SELECT ref FROM dictionaries_current WHERE venues_ref=?", (hall,)):
        entry = dictionaries.read_live(conn, row['ref'])
        if entry is None:
            continue
        label = normalize(entry['surface'])
        ascii_phrase = label.isascii() and label.replace(' ', '').isalnum()
        if ascii_phrase:
            found = re.search(r"(?<!\w)" + re.escape(label) + r"(?!\w)", words) is not None
        else:
            found = label in words
        if found:
            matchers.append(Candidate(entry['ref'], entry['revision'], label, entry['transposition']))
    return sorted(matchers, key=lambda item: (-len(item.label), item.key))


def resolve_rehearsal(conn, rehearsal_key, selected, show_date):
    slot = rehearsals.read_live(conn, rehearsal_key)
    if slot is None or slot['dictionaries_ref'] != selected.key:
        return 'inactive_rehearsal', None
    try:
        schedule = date.fromisoformat(slot['day'])
        requested = date.fromisoformat(show_date)
    except ValueError:
        return 'invalid_rehearsal_date', None
    if schedule != requested:
        return 'rehearsal_date_mismatch', None
    return None, slot


def interpret(conn, body, role):
    hall = require_text(body, 'hall', limit=80)
    rehearsal_key = require_text(body, 'rehearsal', limit=80)
    words = normalize(require_text(body, 'words'))
    note = normalize(require_text(body, 'reference_note', default='C4'))
    show_date = require_text(body, 'date', limit=10)
    venue = venues.read_live(conn, hall)
    if venue is None:
        return {'status': 'unavailable', 'reason': 'hall_not_active', 'hall': hall}
    if re.search(r"\b(?:no|not|without)\b", words) or any(term in words for term in ('不要', '不借', '取消')):
        return {'status': 'clarify', 'reason': 'negated_request'}
    terms = matching_terms(conn, hall, words)
    if not terms:
        return {'status': 'clarify', 'reason': 'term_unknown'}
    longest = [entry for entry in terms if len(entry.label) == len(terms[0].label)]
    if len(longest) != 1:
        return {'status': 'clarify', 'reason': 'dictionary_ambiguity', 'choices': [entry.key for entry in longest]}
    best = longest[0]
    warning, slot = resolve_rehearsal(conn, rehearsal_key, best, show_date)
    if warning:
        return {'status': 'clarify', 'reason': warning, 'dictionary': best.key}
    sounding = shifted(note, best.offset)
    if sounding is None:
        return {'status': 'clarify', 'reason': 'invalid_reference_note', 'dictionary': best.key}
    for row in conn.execute('SELECT ref FROM requests_current WHERE rehearsals_ref=? ORDER BY ref', (rehearsal_key,)):
        item = requests.read_live(conn, row['ref'])
        if item is not None:
            open_request = item['ref']
            break
    else:
        open_request = None
    return {
        'status': 'resolved', 'dictionary': best.key, 'dictionary_version': best.revision,
        'hall_version': venue['revision'], 'rehearsal_version': slot['revision'], 'section': slot['section'],
        'sounding_note': sounding, 'request': open_request,
    }
