"""Orchestrator only: copies/starts the lab; BankScope itself uses only HTTP."""
import argparse
import copy
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from uuid import uuid4
import httpx
from bankscope.config import load_config
from bankscope.transport import HTTP
from bankscope.scenarios import Auditor
from bankscope.reports import report,write_reports

ROOT=Path(__file__).resolve().parent
SERVICES=("notification","audit","task")
MUTANTS={
    "mutant_role":("if data.status == 'done' and data.actor not in (task['author'], self.managers.get(task['from_department'])):", "if False:  # RK3 mutant: role guard disabled"),
    "mutant_final":("            self.active(task)\n            return dict(task, **fields)", "            # RK3 mutant: final-state guard disabled\n            return dict(task, **fields)")
}


def ports():
    with socket.socket() as a,socket.socket() as b,socket.socket() as c:
        for s in (a,b,c):
            s.bind(("127.0.0.1",0))
        return dict(zip(SERVICES,(s.getsockname()[1] for s in (a,b,c))))


class Stand:
    def __init__(self, path, backend, name, cfg):
        self.path,self.backend,self.name=path,backend,name
        self.cfg=copy.deepcopy(cfg)
        self.ports=ports()
        self.processes={}
        self.project="rk3_"+uuid4().hex[:12]
        shutil.copytree(ROOT/"stand",path,dirs_exist_ok=True)
        if name in MUTANTS:
            f=path/"task_service"/"services.py"
            source=f.read_text(encoding="utf-8")
            old,new=MUTANTS[name]
            if source.count(old)!=1:
                raise RuntimeError("Не найден единственный участок мутанта")
            f.write_text(source.replace(old,new),encoding="utf-8")
        for s,p in self.ports.items():
            self.cfg["urls"][s]=f"http://127.0.0.1:{p}"
        self.cfg["urls"]["directory"]=None
        env={"BIND_ADDRESS":"127.0.0.1","EVENT_TIMEOUT_SECONDS":"2","DEADLINE_WINDOW_HOURS":"24",
             "DEADLINE_SCAN_SECONDS":"1","DEPARTMENT_MANAGERS_JSON":json.dumps({cfg["identity"]["from_department"]:cfg["identity"]["manager"]},ensure_ascii=False)}
        for s,p in self.ports.items():
            env[s.upper()+"_PORT"]=str(p)
            ext="http://"+(s if backend=="docker" else "127.0.0.1")+":"+str(p)
            if s!="task":
                env[s.upper()+"_URL"]=ext
            env[s.upper()+"_DATA_PATH"]="/data/"+s+".json" if backend=="docker" else str(path/(s+".json"))
        self.env=env
        if backend=="docker":
            (path/".env").write_text("\n".join(f"{k}='{v}'" for k,v in env.items())+"\n",encoding="utf-8")

    def compose(self,*args):
        subprocess.run(["docker","compose","--project-name",self.project,*args],cwd=self.path,check=True)

    def wait(self,s):
        end=time.monotonic()+45
        while time.monotonic()<end:
            try:
                if httpx.get(self.cfg["urls"][s]+self.cfg["routes"]["health"],timeout=1,trust_env=False).status_code==200:
                    return
            except httpx.RequestError:
                pass
            if s in self.processes and self.processes[s].poll() is not None:
                raise RuntimeError(s+" завершился до готовности")
            time.sleep(.15)
        raise RuntimeError(s+" не запустился")

    def start(self,s):
        if self.backend=="docker":
            self.compose("start",s)
        else:
            with (self.path/(s+".log")).open("ab") as log:
                self.processes[s]=subprocess.Popen([sys.executable,"-m","uvicorn",s+"_service.api:app","--host","127.0.0.1","--port",str(self.ports[s]),"--no-access-log"],cwd=self.path,env=dict({k:v for k,v in os.environ.items() if not k.lower().endswith("_proxy")},**self.env),stdout=log,stderr=log)
        self.wait(s)

    def up(self):
        started=time.perf_counter()
        if self.backend=="docker":
            self.compose("up","--build","-d","--wait")
            for s in SERVICES:
                self.wait(s)
        else:
            for s in SERVICES:
                self.start(s)
        return round(time.perf_counter()-started,3)

    def stop(self,s):
        if self.backend=="docker":
            self.compose("stop",s)
        elif s in self.processes:
            p=self.processes.pop(s)
            p.terminate()
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()

    def down(self):
        if self.backend=="docker":
            self.compose("down","-v","--remove-orphans")
        else:
            for s in reversed(SERVICES):
                self.stop(s)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--backend",choices=["local","docker"],default="local")
    parser.add_argument("--confirm-disposable-db",action="store_true",required=True)
    parser.add_argument("--output",default="results")
    args=parser.parse_args()
    cfg=load_config(ROOT/"config.json")
    output=Path(args.output).resolve()
    all_reports={}
    for name in ("baseline",*MUTANTS):
        print("Запуск",name,flush=True)
        with tempfile.TemporaryDirectory(prefix="bankscope-") as directory:
            stand=Stand(Path(directory),args.backend,name,cfg)
            try:
                startup=stand.up()
                h=HTTP(stand.cfg)
                try:
                    a=Auditor(h,stand.cfg,True)
                    a.run()
                    a.deadline()
                    a.outage(lambda:stand.stop("notification"),lambda:stand.start("notification"))
                    data=report(a.results,{"variant":name,"backend":args.backend,"startup_seconds":startup,"metrics":a.metrics})
                    write_reports(data,output/name)
                    all_reports[name]=data
                    print(name,data["summary"],flush=True)
                finally:
                    h.close()
            finally:
                stand.down()
    baseline={r["name"]:r["verdict"] for r in all_reports["baseline"]["results"]}
    comparison={}
    expected={"mutant_role":["business.close.assignee","business.close.outsider"],"mutant_final":["integrity.final-edit.done","integrity.final-edit.rejected"]}
    for name,targets in expected.items():
        new=[r["name"] for r in all_reports[name]["results"] if r["verdict"]=="FAIL" and baseline.get(r["name"])=="PASS"]
        comparison[name]={"new_failures":new,"targeted_failures":[r for r in new if r in targets],"detected":any(r in new for r in targets)}
    comparison["mutation_score"]=sum(v["detected"] for v in comparison.values())/len(expected)
    (output/"comparison.json").write_text(json.dumps(comparison,ensure_ascii=False,indent=2),encoding="utf-8")
    print(comparison,flush=True)


if __name__=="__main__":
    main()
