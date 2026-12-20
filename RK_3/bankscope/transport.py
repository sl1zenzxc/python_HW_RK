from dataclasses import dataclass
from time import perf_counter
from urllib.parse import quote
import httpx


class AuditError(Exception):
    pass


@dataclass
class Reply:
    status: int
    data: object
    ms: float

    def json(self):
        if self.data is None:
            raise AuditError("Не получен ожидаемый JSON")
        return self.data


class HTTP:
    def __init__(self, cfg, transport=None):
        self.cfg = cfg
        self.client = httpx.Client(timeout=cfg["timeout"], follow_redirects=False,
                                    trust_env=False, transport=transport,
                                    limits=httpx.Limits(max_connections=cfg["parallel"]))

    def call(self, service, route, method="GET", id=None, **kwargs):
        path = self.cfg["routes"][route].format(id=quote(str(id), safe=""))
        start = perf_counter()
        try:
            r = self.client.request(method, self.cfg["urls"][service].rstrip("/") + path, **kwargs)
        except httpx.RequestError as exc:
            # Do not log request URL, headers, credentials, or raw exception.
            raise AuditError(type(exc).__name__) from None
        try:
            data = r.json()
        except ValueError:
            data = None
        return Reply(r.status_code, data, (perf_counter() - start) * 1000)

    def close(self):
        self.client.close()
