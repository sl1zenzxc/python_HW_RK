from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4
from time import sleep
from datetime import datetime, timedelta, timezone
from .analysis import classify, Result, accepted, rejected, invariant, poll, latency
from .generators import GRAPH, PATHS, ROLE_MATRIX, pairs, payload, fuzz
from .transport import AuditError


class Auditor:
    def __init__(self, http, cfg, confirmed):
        self.http, self.cfg, self.confirmed = http, cfg, confirmed
        self.ids, self.results, self.specs = cfg["identity"], [], {}
        self.base = payload(self.ids)
        self.metrics = {}

    def case(self, name, expected, fn, mutate=False):
        r = classify(name, expected, fn, self.confirmed or not mutate)
        self.results.append(r)
        return r

    def skip(self, name, expected, why):
        self.results.append(Result(name, expected, "SKIP", why))

    def call(self, service, route, method="GET", **kw):
        return self.http.call(service, route, method, **kw)

    def task(self, route, method="GET", **kw):
        return self.call("task", route, method, **kw)

    def require(self, reply):
        if not accepted(reply.status):
            raise AuditError("Не удалось подготовить данные: HTTP " + str(reply.status))
        return reply.json()

    def create(self, **kw):
        return self.require(self.task("tasks", "POST", json=dict(self.base, **kw)))

    def read(self, task_id):
        return self.require(self.task("task", id=task_id))

    def change(self, task_id, status, actor=None, comment="Причина РК"):
        return self.task("status", "PATCH", id=task_id,
                         json={"status":status, "actor":actor or self.ids["author"], "comment":comment})

    def fixture(self, status):
        t = self.create()
        for target in PATHS[status]:
            t = self.require(self.change(t["id"], target))
        return t

    def boot(self):
        for service, routes in {
            "task": {"tasks": ["get","post"], "task":["get","patch"], "status":["patch"], "transfer":["post"], "comments":["get","post"]},
            "notification":{"notifications":["get"],"read":["post"],"events":["post"]},
            "audit":{"audit":["get"],"events":["post"]},
        }.items():
            for route in ("health","openapi"):
                def check():
                    r = self.call(service, route)
                    if not accepted(r.status):
                        return False, {"http":r.status}
                    data = r.json()
                    if route == "openapi":
                        self.specs[service] = data
                        return isinstance(data.get("paths"),dict), {"http":r.status,"ms":round(r.ms,2)}
                    return data.get("status") == "ok", {"http":r.status,"ms":round(r.ms,2)}
                self.case(f"contract.{service}.{route}", "200, корректный JSON", check)
            def contract():
                paths = self.specs.get(service, {}).get("paths", {})
                # Actual OpenAPI placeholder names may differ from config {id}.
                import re
                normalized = {re.sub(r"\{[^}]+\}", "{id}", p): m for p,m in paths.items()}
                missing = [f"{method.upper()} {self.cfg['routes'][route]}" for route, methods in routes.items()
                           for method in methods if method not in normalized.get(self.cfg["routes"][route], {})]
                return not missing, {"missing":missing}
            self.case("contract."+service+".routes", "Все маршруты опубликованы", contract)

    def auth(self):
        # This supplied HW6 exposes public HTTP and no Directory. Never invent authenticated identities.
        self.case("auth.login-contract", "Directory и POST /auth/login доступны",
                  lambda: (False, "Directory отсутствует в конфигурации и составе ДЗ6")
                  if not self.cfg["urls"].get("directory") else
                  (self.call("directory","openapi").json().get("paths",{}).get(self.cfg["routes"]["login"],{}).get("post") is not None, "OpenAPI Directory"))
        for name, headers in (("no-token", {}), ("malformed", {"Authorization":"Bearer invalid"})):
            def check():
                r = self.task("tasks", headers=headers)
                return r.status == 401, {"http":r.status}
            self.case("auth."+name, "HTTP 401", check)
        for name in ("valid-login","wrong-password","expired-token"):
            self.skip("auth."+name, "Проверка JWT", "В предоставленном стенде нет JWT/Directory")
        for role, operations in ROLE_MATRIX.items():
            for op, allowed in operations.items():
                self.skip(f"rbac.{role}.{op}", "Уточнить" if allowed is None else ("Разрешено" if allowed else "403/404"),
                          "Не определено в задании" if allowed is None else "Нет аутентифицированных ролей")
        def public_object():
            t = self.create()
            r = self.task("task", id=t["id"])
            return r.status in (401,403,404), {"http":r.status, "object_returned":accepted(r.status)}
        self.case("auth.public-object", "Чужой объект без токена недоступен", public_object, True)
        self.skip("rbac.idor", "Два аутентифицированных сотрудника разных отделов", "Нет JWT; public-object отдельно")
        self.skip("policy.revoked-token", "Отзыв токена деактивированного сотрудника (POLICY)", "Нет Directory и токенов")

    def validation(self):
        limit = self.specs.get("task",{}).get("components",{}).get("schemas",{}).get("TaskCreate",{}).get("properties",{}).get("title",{}).get("maxLength",200)
        for name, body, valid in fuzz(self.base, limit):
            def check():
                r = self.task("tasks","POST",json=body)
                ok = accepted(r.status) if valid is True else rejected(r.status) if valid is False else accepted(r.status) or rejected(r.status)
                return ok, {"http":r.status,"observation":valid is None}
            self.case("fuzz."+name,"2xx" if valid is True else "4xx" if valid is False else "Не 5xx; семантика не определена",check,True)
        for name, content, ctype in (("broken-json","{","application/json"),("empty","","application/json"),("wrong-type","hello","text/plain")):
            def check():
                r = self.task("tasks","POST",content=content,headers={"Content-Type":ctype})
                return rejected(r.status), {"http":r.status}
            self.case("fuzz."+name,"4xx",check,True)

    def state(self):
        for start, target, allowed in pairs():
            def check():
                t = self.fixture(start)
                r = self.change(t["id"],target)
                after = self.read(t["id"])
                changes = invariant(t, after)
                return (accepted(r.status) and after["status"] == target if allowed else rejected(r.status) and not changes), {"http":r.status,"status":after["status"],"changes":list(changes)}
            self.case(f"state.{start}.{target}","2xx и новый статус" if allowed else "4xx и неизменный объект",check,True)
        def forbidden(start, operation):
            t = self.fixture(start)
            r = operation(t["id"])
            changes = invariant(t,self.read(t["id"]))
            return rejected(r.status) and not changes, {"http":r.status,"changed_fields":list(changes)}
        for start in ("in_progress","on_review"):
            self.case("integrity.reject-without-comment."+start,"4xx, без изменений",
                      lambda:forbidden(start,lambda id:self.change(id,"rejected",comment=None)),True)
        for start in ("done","rejected"):
            self.case("integrity.final-edit."+start,"4xx, без изменений",
                      lambda:forbidden(start,lambda id:self.task("task","PATCH",id=id,json={"actor":self.ids["author"],"description":"Другое описание"})),True)
            self.case("integrity.final-transfer."+start,"4xx, без изменений",
                      lambda:forbidden(start,lambda id:self.task("transfer","POST",id=id,json={"actor":self.ids["author"],"to_department":self.ids["other_department"]})),True)
        for start in ("new","in_progress","on_review"):
            def transfer():
                t = self.fixture(start)
                r = self.task("transfer","POST",id=t["id"],json={"actor":self.ids["author"],"to_department":self.ids["other_department"]})
                after = self.read(t["id"])
                return accepted(r.status) and after["status"]=="new" and after["assignee"] is None and after["to_department"]==self.ids["other_department"], {"http":r.status,"status":after["status"],"assignee":after["assignee"]}
            self.case("state.transfer."+start,"2xx, new, исполнитель сброшен",transfer,True)
        for role in ("author","manager","assignee","outsider"):
            allowed = role in ("author","manager")
            def close():
                t = self.fixture("on_review")
                r = self.change(t["id"],"done",actor=self.ids[role])
                after = self.read(t["id"])
                return (accepted(r.status) and after["status"]=="done" if allowed else r.status==403 and not invariant(t,after)), {"http":r.status,"status":after["status"],"changed_fields":list(invariant(t,after))}
            self.case("business.close."+role, "2xx, done" if allowed else "403, без изменений",close,True)
        def filters():
            t=self.create(title="Фильтр "+uuid4().hex,priority="critical")
            for key, value in (("department",self.ids["to_department"]),("status","new"),("priority","critical"),("assignee",self.ids["assignee"])):
                items=self.require(self.task("tasks",params={key:value}))
                if not any(x["id"]==t["id"] for x in items):
                    return False, {"missing":key}
                if any(value not in (x["from_department"],x["to_department"]) if key=="department" else x[key]!=value for x in items):
                    return False, {"unexpected":key}
            return True, "4 фильтра"
        self.case("business.filters","Четыре фильтра включают нужные задачи и исключают неподходящие",filters,True)

    def events(self, task_id, action):
        rows=self.require(self.call("audit","audit",params={"task_id":task_id}))
        return [r for r in rows if r["action"]==action]

    def wait_events(self, task_id, action):
        return poll(lambda:self.events(task_id,action),bool,self.cfg["poll_seconds"])

    def concurrency(self):
        first=len(self.results)
        for i in range(self.cfg["rounds"]):
            def race():
                t=self.create()
                n=self.cfg["parallel"]
                barrier=Barrier(n,timeout=self.cfg["timeout"])
                def take(_):
                    barrier.wait()
                    return self.change(t["id"],"in_progress",actor=self.ids["assignee"],comment=None).status
                with ThreadPoolExecutor(max_workers=n) as pool:
                    codes=list(pool.map(take,range(n)))
                status=self.read(t["id"])["status"]
                events=self.wait_events(t["id"],"status_changed")
                ok=sum(map(accepted,codes))==1 and sum(map(rejected,codes))==n-1 and status=="in_progress" and len(events)==1
                return ok, {"codes":codes,"status":status,"audit_events":len(events)}
            self.case(f"race.{i+1:02}","1 успех, прочие 4xx, in_progress, 1 событие",race,True)
        relevant=self.results[first:]
        tested=sum(r.verdict in ("PASS","FAIL") for r in relevant)
        self.metrics["race"]={"rounds_executed":tested,"failures":sum(r.verdict=="FAIL" for r in relevant),"failure_rate":sum(r.verdict=="FAIL" for r in relevant)/tested if tested else None}

    def consistency(self):
        def delivery():
            t=self.create()
            self.require(self.change(t["id"],"in_progress"))
            audits=[]
            for action in ("task_created","status_changed"):
                audits.extend(self.wait_events(t["id"],action))
            notes=poll(lambda:[n for n in self.require(self.call("notification","notifications",params={"department":self.ids["to_department"]})) if n["task_id"]==t["id"]],lambda rows:len(rows)>=2,self.cfg["poll_seconds"])
            valid=len(audits)==2 and len(notes)==2 and all(r.get("event_id") and r.get("timestamp") and r.get("actor") and r.get("new_value") for r in audits)
            if valid:
                valid=audits[0]["old_value"] is None and audits[0]["new_value"]["status"]=="new" and audits[1]["old_value"]["status"]=="new" and audits[1]["new_value"]["status"]=="in_progress" and {r["event_id"] for r in audits}=={n["id"] for n in notes}
            if notes:
                r=self.call("notification","read","POST",id=notes[0]["id"])
                valid=valid and accepted(r.status) and r.json()["is_read"] is True
                rows=self.require(self.call("notification","notifications"))
                valid=valid and any(x["id"]==notes[0]["id"] and x["is_read"] for x in rows)
            return valid, {"audit":len(audits),"notifications":len(notes),"read_verified":bool(notes) and valid}
        self.case("consistency.delivery","2 записи в каждом сервисе, без дублей, old/new, отметка прочтения",delivery,True)
        def append_only():
            if "audit" not in self.specs:
                raise AuditError("Нет OpenAPI аудита")
            forbidden=[f"{method} {p}" for p,m in self.specs["audit"]["paths"].items() for method in ("put","patch","delete") if method in m]
            return not forbidden, {"mutation_routes":forbidden}
        self.case("consistency.append-only","Нет PUT/PATCH/DELETE",append_only)

    def deadline(self, scan_seconds=1):
        def check():
            t=self.create(deadline=(datetime.now(timezone.utc)+timedelta(minutes=30)).isoformat())
            def fetch():
                events=self.events(t["id"],"deadline_near")
                notes=[n for n in self.require(self.call("notification","notifications")) if n["task_id"]==t["id"]]
                return events,notes
            events,notes=poll(fetch,lambda pair: bool(pair[0]) and len(pair[1])>=2,max(self.cfg["poll_seconds"],3*scan_seconds))
            if not events:
                return False, {"audit_deadline":0,"notifications_total":len(notes)}
            sleep(scan_seconds+0.2)
            events,notes=fetch()
            event_ids={e["event_id"] for e in events}
            matched=[n for n in notes if n["id"] in event_ids]
            return len(events)==1 and len(matched)==1 and events[0]["actor"]=="system", {"audit_deadline":len(events),"notification_deadline":len(matched)}
        self.case("consistency.deadline-near","Один deadline_near в Audit и Notification после повторного сканирования",check,True)

    def outage(self, stop, start):
        if not self.confirmed:
            self.skip("consistency.outage","Task Service работает при отказе Notification","Нет подтверждения одноразовой базы")
            return
        saved={}
        def check():
            stop()
            try:
                try:
                    r=self.task("tasks","POST",json=self.base)
                except AuditError as exc:
                    return False, {"outage_request":str(exc)}
                if not accepted(r.status):
                    return False, {"http":r.status}
                t=r.json()
                saved["id"]=t["id"]
                return self.read(t["id"])["id"]==t["id"] and len(self.wait_events(t["id"],"task_created"))==1, {"http":r.status,"audit_delivered":True}
            finally:
                start()
        self.case("consistency.outage","Создание и чтение задачи, Audit работает при остановке Notification",check,True)
        if saved:
            def replay():
                rows=poll(lambda:[n for n in self.require(self.call("notification","notifications")) if n["task_id"]==saved["id"]],bool,self.cfg["poll_seconds"])
                return True, {"delivered_after_restart":bool(rows),"note":"Повторная доставка не требовалась"}
            self.case("consistency.replay-observation","Наблюдение, не нарушение",replay,True)

    def performance(self):
        for service,route in (("task","health"),("task","tasks"),("notification","notifications"),("audit","audit")):
            def check():
                values=[]
                codes=[]
                for _ in range(self.cfg["samples"]):
                    r=self.call(service,route)
                    values.append(r.ms)
                    codes.append(r.status)
                stats=latency(values)
                self.metrics[service+"."+route]=stats
                return all(map(accepted,codes)), dict(stats,status_codes=sorted(set(codes)))
            self.case("performance."+service+"."+route,"Не менее 50 ответов 2xx, без заданного SLA",check)

    def run(self, full=True):
        self.boot()
        self.auth()
        if full:
            self.validation()
            self.state()
            self.concurrency()
            self.consistency()
            self.performance()
