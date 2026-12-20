from dataclasses import dataclass, asdict
from math import ceil
from statistics import median
from time import monotonic, sleep
from .transport import AuditError


@dataclass
class Result:
    name: str
    expected: str
    verdict: str
    actual: object


def classify(name, expected, fn, enabled=True):
    if not enabled:
        return Result(name, expected, "SKIP", "Не применимо или нет разрешения")
    try:
        success, actual = fn()
        return Result(name, expected, "PASS" if success else "FAIL", actual)
    except (AuditError, KeyError, TypeError, ValueError, IndexError) as exc:
        return Result(name, expected, "ERROR", type(exc).__name__ + (": " + str(exc) if isinstance(exc, AuditError) else ""))


def latency(values):
    if not values:
        raise ValueError("Нет замеров")
    ordered = sorted(values)
    return {"n": len(values), "median_ms": round(median(values), 3),
            "p95_ms": round(ordered[ceil(.95 * len(values)) - 1], 3)}


def poll(fetch, ready, seconds, interval=.1):
    end = monotonic() + seconds
    while True:
        value = fetch()
        if ready(value) or monotonic() >= end:
            return value
        sleep(min(interval, max(0, end - monotonic())))


def accepted(code):
    return 200 <= code < 300


def rejected(code):
    return 400 <= code < 500


def invariant(before, after):
    return {k: [before.get(k), after.get(k)] for k in before.keys() | after.keys()
            if before.get(k) != after.get(k)}
