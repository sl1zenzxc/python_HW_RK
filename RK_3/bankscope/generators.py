from datetime import datetime, timedelta, timezone

GRAPH = {"new": {"in_progress"}, "in_progress": {"on_review", "rejected"},
         "on_review": {"done", "rejected"}, "done": set(), "rejected": set()}
PATHS = {"new": [], "in_progress": ["in_progress"], "on_review": ["in_progress", "on_review"],
         "done": ["in_progress", "on_review", "done"], "rejected": ["in_progress", "rejected"]}
ROLE_MATRIX = {
    "admin": {"create": None, "read": None, "take": None, "close": None, "transfer": None},
    "author": {"create": True, "read": True, "take": None, "close": True, "transfer": None},
    "assignee": {"create": None, "read": True, "take": True, "close": False, "transfer": None},
    "outsider": {"create": None, "read": False, "take": False, "close": False, "transfer": False}
}


def pairs():
    return [(a, b, b in GRAPH[a]) for a in GRAPH for b in GRAPH]


def payload(identity, **changes):
    return dict({"title": "Проверка BankScope", "description": "Учебная задача",
                 "from_department": identity["from_department"], "to_department": identity["to_department"],
                 "author": identity["author"], "assignee": identity["assignee"], "priority": "medium"}, **changes)


def fuzz(base, limit=200):
    cases = {
        "title": [("min", "А", True), ("max", "Ж"*limit, True), ("over", "Ж"*(limit+1), False),
                  ("empty", "", False), ("spaces", "  ", False), ("null", None, False), ("number", 7, False), ("large", "a"*10000, False)],
        "priority": [(v, v, True) for v in ("low","medium","high","critical")] + [
            ("upper", "HIGH", False), ("spaces", " high ", False), ("unknown", "urgent", False), ("empty", "", False), ("number", 1, False)],
        "deadline": [("future", (datetime.now(timezone.utc)+timedelta(days=10)).isoformat(), True),
                     ("leap", "2032-02-29T12:00:00Z", True), ("invalid", "2026-13-45", False),
                     ("object", {"x": 1}, False), ("naive", "2032-01-01T10:00:00", False),
                     ("past-observation", "2000-01-01T00:00:00Z", None)],
        "to_department": [("empty", "", False), ("unknown-observation", "Неизвестный отдел", None),
                          ("same-observation", base["from_department"], None), ("sql-like-observation", "Отдел ' OR '1'='1", None),
                          ("unicode-observation", "Отдел Ω", None), ("control-observation", "Отдел\u0001", None)],
    }
    for field, variants in cases.items():
        for label, value, valid in variants:
            yield f"{field}.{label}", dict(base, **{field:value}), valid
    yield "missing-title", {k:v for k,v in base.items() if k != "title"}, False
    yield "optional-omitted", {k:v for k,v in base.items() if k not in ("description","assignee","priority")}, True
    yield "extra", dict(base, unknown_field=True), False
    yield "deep", dict(base, title={"nested":[[[[[1]]]]]}), False
