import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import httpx
from bankscope.analysis import classify, latency, accepted, rejected, invariant, poll
from bankscope.config import load_config
from bankscope.generators import pairs, fuzz, payload
from bankscope.transport import HTTP, AuditError
from bankscope.reports import redact, report, write_reports
from bankscope.scenarios import Auditor

ROOT=Path(__file__).resolve().parents[1]


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.cfg=load_config(ROOT/"config.json")

    def test_config(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"config.json"
            for key, value in (("urls",{"task":"https://example.com"}),("routes",{"tasks":"//abc"}),("parallel",99)):
                cfg=dict(self.cfg,**{key:value})
                f.write_text(json.dumps(cfg))
                with self.assertRaises(ValueError):
                    load_config(f)

    def test_fuzz(self):
        base=payload(self.cfg["identity"])
        cases={name:(body,valid) for name,body,valid in fuzz(base)}
        self.assertEqual(len(cases["title.max"][0]["title"]),200)
        self.assertFalse(cases["title.over"][1])
        self.assertIsNone(cases["deadline.past-observation"][1])
        self.assertNotIn("title",cases["missing-title"][0])
        self.assertNotIn("description",cases["optional-omitted"][0])
        self.assertEqual(base["title"],"Проверка BankScope")
        self.assertEqual(len(pairs()),25)
        self.assertEqual(sum(ok for _,_,ok in pairs()),5)

    def test_statistics(self):
        self.assertEqual(latency(list(range(1,51))),{"n":50,"median_ms":25.5,"p95_ms":48})
        self.assertEqual(latency([8])["p95_ms"],8)
        with self.assertRaises(ValueError):
            latency([])

    def test_verdicts(self):
        self.assertEqual(classify("a","b",lambda:(True,200)).verdict,"PASS")
        self.assertEqual(classify("a","b",lambda:(False,500)).verdict,"FAIL")
        self.assertEqual(classify("a","b",lambda:1/0,False).verdict,"SKIP")
        for exc in (AuditError("timeout"),KeyError("secret"),TypeError(),ValueError(),IndexError()):
            def bad():
                raise exc
            self.assertEqual(classify("a","b",bad).verdict,"ERROR")
        self.assertTrue(accepted(201))
        self.assertFalse(accepted(500))
        self.assertTrue(rejected(403))
        self.assertFalse(rejected(500))
        self.assertEqual(invariant({"status":"new"},{"status":"done"}),{"status":["new","done"]})
        self.assertEqual(invariant({"id":1},{"id":1}),{})

    def test_poll(self):
        items=iter([[],[1]])
        self.assertEqual(poll(lambda:next(items),bool,.3,.001),[1])
        self.assertEqual(poll(lambda:[],bool,0),[])

    def test_report_secret_and_html(self):
        r=classify("<script>","x",lambda:(False,{"password":"secret-value","nested":[{"access_token":"ABC"}],"header":"Bearer abc123","jwt":"eyJabc.def.ghi"}))
        data=report([r],{"backend":"test"})
        with tempfile.TemporaryDirectory() as d:
            write_reports(data,d)
            output=(Path(d)/"report.html").read_text(encoding="utf-8")
            self.assertIn("&lt;script&gt;",output)
            self.assertNotIn("secret-value",output)
            self.assertNotIn("abc123",output)
            self.assertNotIn("eyJabc.def.ghi",output)
            j=json.loads((Path(d)/"report.json").read_text(encoding="utf-8"))
            self.assertEqual(j["summary"],{"FAIL":1})
            self.assertEqual(j["results"][0]["actual"]["password"],"[REDACTED]")
        self.assertEqual(redact(3),3)

    def test_http_json_and_path(self):
        def handler(req):
            self.assertEqual(req.url.path,"/tasks/a/b")
            self.assertIn(b"a%2Fb",req.url.raw_path)
            return httpx.Response(200,json={"ok":True})
        h=HTTP(self.cfg,httpx.MockTransport(handler))
        try:
            self.assertEqual(h.call("task","task",id="a/b").json(),{"ok":True})
        finally:
            h.close()
        h=HTTP(self.cfg,httpx.MockTransport(lambda r:httpx.Response(500,text="bad")))
        try:
            r=h.call("task","tasks")
            self.assertEqual(r.status,500)
            with self.assertRaises(AuditError):
                r.json()
        finally:
            h.close()

    def test_http_errors(self):
        for exc in (httpx.ReadTimeout,httpx.ConnectError):
            def handler(req):
                raise exc("private credential")
            h=HTTP(self.cfg,httpx.MockTransport(handler))
            try:
                r=classify("network","200",lambda:(True,h.call("task","health")))
                self.assertEqual(r.verdict,"ERROR")
                self.assertIn(exc.__name__,r.actual)
                self.assertNotIn("private credential",r.actual)
            finally:
                h.close()

    def test_mutation_gate(self):
        methods=[]
        def handler(req):
            methods.append(req.method)
            if req.url.path=="/openapi.json":
                return httpx.Response(200,json={"paths":{}})
            return httpx.Response(200,json={"status":"ok"})
        h=HTTP(self.cfg,httpx.MockTransport(handler))
        try:
            a=Auditor(h,self.cfg,False)
            a.run()
            a.outage(lambda:self.fail("stop called"),lambda:self.fail("start called"))
            self.assertEqual(set(methods),{"GET"})
            self.assertEqual(next(r.verdict for r in a.results if r.name=="race.01"),"SKIP")
            self.assertEqual(next(r.verdict for r in a.results if r.name=="auth.no-token"),"FAIL")
            self.assertEqual(a.metrics["race"]["rounds_executed"],0)
        finally:
            h.close()


if __name__=="__main__":
    unittest.main()
