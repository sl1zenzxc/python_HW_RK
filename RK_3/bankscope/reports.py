import json
import re
from collections import Counter
from dataclasses import asdict
from html import escape
from pathlib import Path
from datetime import datetime, timezone

SECRET = re.compile(r"password|passwd|secret|token|authorization|credential", re.I)


def redact(value):
    if isinstance(value, dict):
        return {k: "[REDACTED]" if SECRET.search(k) else redact(v) for k,v in value.items()}
    if isinstance(value, (tuple,list)):
        return [redact(v) for v in value]
    if isinstance(value, str):
        return re.sub(r"(?i)bearer\s+[^\s,;]+|eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", "[REDACTED]", value)
    return value


def report(results, meta):
    return redact({"created_at": datetime.now(timezone.utc).isoformat(), "meta": meta,
                   "summary": dict(Counter(r.verdict for r in results)), "results": [asdict(r) for r in results]})


def write_reports(data, directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    (directory/"report.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    def esc(x):
        return escape(x if isinstance(x,str) else json.dumps(x, ensure_ascii=False))
    rows = "".join(f'<tr><td>{esc(r["name"])}</td><td class="{esc(r["verdict"])}">{esc(r["verdict"])}</td><td>{esc(r["expected"])}</td><td>{esc(r["actual"])}</td></tr>' for r in data["results"])
    page = f"""<!DOCTYPE html><html lang="ru"><meta charset="utf-8"><title>BankScope — РК-3</title>
<style>body{{font:15px system-ui;margin:32px;color:#17233a}}h1{{margin-bottom:8px}}table{{border-collapse:collapse;width:100%;table-layout:fixed}}th,td{{border:1px solid #d5dce7;padding:9px;text-align:left;overflow-wrap:anywhere;vertical-align:top}}th{{background:#edf1f8}}.PASS{{color:#127342;background:#e6f4ea}}.FAIL,.POLICY_FAIL{{color:#a41424;background:#ffe8e8}}.ERROR{{color:#995200;background:#fff2cd}}.SKIP{{color:#586174;background:#eee}}pre{{white-space:pre-wrap}}</style>
<h1>BankScope — внешний аудит</h1><p>{esc(data["created_at"])}</p><p><b>{esc(data["summary"])}</b></p><pre>{esc(data["meta"])}</pre>
<table><thead><tr><th>Проверка</th><th style="width:85px">Вердикт</th><th>Ожидалось</th><th>Получено</th></tr></thead><tbody>{rows}</tbody></table></html>"""
    (directory/"report.html").write_text(page, encoding="utf-8")
