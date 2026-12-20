"""Contract-based HTTP doubles: exercise scenario orchestration without live services."""
from copy import deepcopy
from threading import Lock
from pathlib import Path
import json
import unittest
import tempfile
from unittest.mock import patch
import httpx
from bankscope.config import load_config
from bankscope.scenarios import Auditor
from bankscope.transport import HTTP

ROOT=Path(__file__).resolve().parents[1]


class FakeStand:
    def __init__(self,cfg,variant="normal"):
        self.cfg,self.variant=cfg,variant
        self.tasks,self.audit,self.notes={},[],[]
        self.lock=Lock()
        self.offline=False
        self.number=0

    def event(self,action,old,new,actor):
        self.number+=1
        e={"event_id":str(self.number),"task_id":new["id"],"action":action,"old_value":old,"new_value":deepcopy(new),"actor":actor,"timestamp":"2030-01-01T00:00:00Z"}
        self.audit.append(e)
        if not self.offline and action in ("task_created","status_changed","task_transferred"):
            self.notes.append({"id":e["event_id"],"task_id":new["id"],"department":new["to_department"],"is_read":False})

    def handler(self,request):
        with self.lock:
            return self.answer(request)

    def answer(self,r):
        def reply(code,value=None):
            return httpx.Response(code,json=value if value is not None else {})
        service=next(s for s,u in self.cfg["urls"].items() if u and u==str(r.url.copy_with(path="",query=None)).rstrip("/"))
        path=r.url.path
        method=r.method
        q=dict(r.url.params)
        if path=="/health":
            return reply(200,{"status":"ok"})
        if path=="/openapi.json":
            paths={"task":{"/tasks":{"get":{},"post":{}},"/tasks/{task_id}":{"get":{},"patch":{}},"/tasks/{task_id}/status":{"patch":{}},"/tasks/{task_id}/transfer":{"post":{}},"/tasks/{task_id}/comments":{"get":{},"post":{}}},
                   "audit":{"/audit":{"get":{}},"/events":{"post":{}}},
                   "notification":{"/notifications":{"get":{}},"/notifications/{notification_id}/read":{"post":{}},"/events":{"post":{}}}}[service]
            return reply(200,{"paths":paths})
        if path=="/audit":
            return reply(200,[x for x in self.audit if all(x.get(k)==v for k,v in q.items())])
        if path=="/notifications":
            return reply(200,[x for x in self.notes if all(x.get(k)==v for k,v in q.items())])
        if path.startswith("/notifications/"):
            n=next(n for n in self.notes if n["id"]==path.split("/")[2])
            n["is_read"]=True
            return reply(200,n)
        if method!="GET":
            try:
                b=json.loads(r.content)
            except ValueError:
                return reply(422)
        if path=="/tasks":
            if method=="GET":
                return reply(200,[x for x in self.tasks.values() if all(v in (x["from_department"],x["to_department"]) if k=="department" else x.get(k)==v for k,v in q.items())])
            title=b.get("title")
            if not isinstance(title,str) or not 1<=len(title.strip())<=200 or b.get("priority","medium") not in ("low","medium","high","critical") or not b.get("to_department") or "unknown_field" in b:
                return reply(422)
            due=b.get("deadline")
            if due and (not isinstance(due,str) or not due.endswith("Z") and "+" not in due or "13-45" in due):
                return reply(422)
            id=str(len(self.tasks)+1)
            t=dict({"description":"","assignee":None,"priority":"medium"},**b,id=id,status="new",updated_at="0")
            self.tasks[id]=t
            self.event("task_created",None,t,t["author"])
            return reply(201,t)
        parts=path.split("/")
        t=self.tasks[parts[2]]
        if method=="GET":
            return reply(200,t)
        old=deepcopy(t)
        if len(parts)==3:
            if t["status"] in ("done","rejected") and self.variant!="final":
                return reply(409)
            t["description"]=b["description"]
            action="task_updated"
        elif parts[3]=="transfer":
            if t["status"] in ("done","rejected"):
                return reply(409)
            t.update(status="new",assignee=None,to_department=b["to_department"])
            action="task_transferred"
        else:
            allowed={"new":["in_progress"],"in_progress":["on_review","rejected"],"on_review":["done","rejected"],"done":[],"rejected":[]}
            if b["status"] not in allowed[t["status"]]:
                return reply(409)
            if b["status"]=="done" and b["actor"] not in (t["author"],self.cfg["identity"]["manager"]) and self.variant!="role":
                return reply(403)
            if b["status"]=="rejected" and not b["comment"]:
                return reply(422)
            t["status"]=b["status"]
            action="status_changed"
        t["updated_at"]=str(self.number+1)
        self.event(action,old,t,b["actor"])
        return reply(200,t)


class ScenarioTests(unittest.TestCase):
    def run_variant(self,variant):
        cfg=load_config(ROOT/"config.json")
        cfg["poll_seconds"]=.001
        stand=FakeStand(cfg,variant)
        h=HTTP(cfg,httpx.MockTransport(stand.handler))
        try:
            a=Auditor(h,cfg,True)
            a.run()
            a.outage(lambda:setattr(stand,"offline",True),lambda:setattr(stand,"offline",False))
            return {r.name:r.verdict for r in a.results}
        finally:
            h.close()

    def test_baseline(self):
        r=self.run_variant("normal")
        self.assertNotIn("ERROR",r.values())
        self.assertEqual({name for name,v in r.items() if v=="FAIL"},{"auth.login-contract","auth.no-token","auth.malformed","auth.public-object"})
        self.assertEqual(r["consistency.outage"],"PASS")
        self.assertEqual(r["race.20"],"PASS")

    def test_detection(self):
        r=self.run_variant("role")
        self.assertEqual(r["business.close.outsider"],"FAIL")
        self.assertEqual(r["integrity.final-edit.done"],"PASS")
        r=self.run_variant("final")
        self.assertEqual(r["integrity.final-edit.done"],"FAIL")
        self.assertEqual(r["business.close.outsider"],"PASS")

    def test_cli(self):
        from bankscope.cli import main
        cfg=load_config(ROOT/"config.json")
        fake=FakeStand(cfg)
        http=HTTP(cfg,httpx.MockTransport(fake.handler))
        with tempfile.TemporaryDirectory() as d, patch("bankscope.cli.HTTP",return_value=http), patch("sys.argv",["bankscope","--config",str(ROOT/"config.json"),"--output",d,"--profile","contract","--timeout","3","--parallel","5"]):
            self.assertEqual(main(),1)
            self.assertTrue((Path(d)/"report.html").exists())
