import argparse
from .config import load_config
from .transport import HTTP
from .scenarios import Auditor
from .reports import report,write_reports


def main():
    parser=argparse.ArgumentParser(description="BankScope: аудит своего локального стенда")
    parser.add_argument("--config",default="config.json")
    parser.add_argument("--output",default="results/manual")
    parser.add_argument("--profile",choices=["full","contract"],default="full")
    parser.add_argument("--timeout",type=float)
    parser.add_argument("--parallel",type=int,choices=range(5,11))
    parser.add_argument("--confirm-disposable-db",action="store_true")
    args=parser.parse_args()
    cfg=load_config(args.config)
    if args.timeout is not None:
        if not 0 < args.timeout <=30:
            parser.error("timeout: 0 < t <= 30")
        cfg["timeout"]=args.timeout
    if args.parallel is not None:
        cfg["parallel"]=args.parallel
    http=HTTP(cfg)
    try:
        auditor=Auditor(http,cfg,args.confirm_disposable_db)
        auditor.run(args.profile=="full")
        auditor.skip("consistency.deadline-near","Ожидание deadline_near","Выполняется в experiments.py с интервалом сканирования 1 с")
        auditor.skip("consistency.outage","Изолированный эксперимент","Запустите experiments.py для остановки отдельного контейнера")
        data=report(auditor.results,{"profile":args.profile,"metrics":auditor.metrics})
        write_reports(data,args.output)
        print(data["summary"])
        return 2 if data["summary"].get("ERROR") else 1 if data["summary"].get("FAIL") else 0
    finally:
        http.close()
