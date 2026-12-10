"""features/history.py  (Person 3)

Time helpers + one generic feature calculator.
No dependency on Person 1/2/4. Missing value = None.

Assumptions (confirm with team):
  - `history` = list of earlier processed events, in seq order.
  - each item = full event payload dict (has seq, ts, type, ...).
  - the current event is NOT in history (we skip it if it is, to be safe).
"""
from datetime import date, datetime, timedelta, timezone

DHAKA = timezone(timedelta(hours=6))


# ---------- time helpers ----------
def parse_ts(s):
    """'2026-12-10T23:20:00+06:00' -> aware datetime."""
    if isinstance(s, datetime):
        return s
    return datetime.fromisoformat(s)


def mins_between(a, b):
    """Whole minutes from a to b, rounded down."""
    return int((parse_ts(b) - parse_ts(a)).total_seconds() // 60)


def dhaka_hour(ts):
    return parse_ts(ts).astimezone(DHAKA).hour


def dhaka_date(ts):
    return parse_ts(ts).astimezone(DHAKA).date()


def days_since_dhaka(first_seen, ts):
    """Calendar days (Dhaka) from 'YYYY-MM-DD' first_seen to ts."""
    return (dhaka_date(ts) - date.fromisoformat(first_seen)).days


# ---------- field access ----------
def get_path(obj, path):
    """get_path(event, 'customer.id') -> value, or None if absent/null."""
    cur = obj
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


# ---------- generic feature ----------
def compute_feature(spec, event, history):
    """
    spec = {
      "types": ["TRANSFER", ...],     # event types that count
      "key": "account_id",            # shared key (dotted path) or None
      "window": 10,                   # minutes, or None for no window
      "include_current": False,       # does the current event count?
      "agg": "count",                 # count|sum|max|distinct|latest|mins_since
      "field": "amount",              # for sum|max|distinct|latest
      "filter": lambda e: ...,        # optional extra condition
    }
    Returns a number, or None when the value is missing.
    """
    key = spec.get("key")
    key_val = None
    if key:
        key_val = get_path(event, key)
        if key_val is None:  # current event has no value at the key
            return None

    t = parse_ts(event["ts"])
    window = spec.get("window")
    lo = t - timedelta(minutes=window) if window is not None else None
    flt = spec.get("filter")
    types = spec["types"]

    def qualifies(e):
        if e.get("type") not in types:
            return False
        if key and get_path(e, key) != key_val:
            return False
        if flt and not flt(e):
            return False
        return True

    matches = []
    for h in sorted(history, key=lambda e: e.get("seq", 0)):
        if h.get("seq") == event.get("seq"):  # never count the current event twice
            continue
        if not qualifies(h):
            continue
        ht = parse_ts(h["ts"])
        if ht > t:
            continue
        if lo is not None and ht < lo:  # window is [t-W, t], both ends included
            continue
        matches.append(h)

    if spec.get("include_current") and qualifies(event):
        matches.append(event)

    return _aggregate(spec, matches, t)


def _values(matches, field):
    vals = (get_path(m, field) for m in matches)
    return [v for v in vals if v is not None]


def _aggregate(spec, matches, t):
    agg = spec["agg"]
    field = spec.get("field")

    if agg == "count":
        return len(matches)
    if agg == "sum":
        return sum(_values(matches, field))  # 0 if none
    if agg == "max":
        vals = _values(matches, field)
        return max(vals) if vals else None
    if agg == "distinct":
        # values of different types differ -> include the type in the set
        return len({(type(v).__name__, v) for v in _values(matches, field)})
    if agg == "latest":
        if not matches:
            return None
        return get_path(matches[-1], field)  # latest event first, then its field
    if agg == "mins_since":
        if not matches:
            return None
        return int((t - parse_ts(matches[-1]["ts"])).total_seconds() // 60)
    raise ValueError(f"unknown agg: {agg}")