"""Fallback line-coverage measurement using the Python standard-library tracer.
For standard coverage.py metrics use the command in README.
"""
from pathlib import Path
import trace
import unittest

ROOT=Path(__file__).resolve().parent


def main():
    tracer=trace.Trace(count=True,trace=False)
    def run():
        return unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.discover(str(ROOT/"tests")))
    result=tracer.runfunc(run)
    counts=tracer.results().counts
    # trace's executable-line discovery is the same one used by its --summary mode.
    rows=[]
    for f in sorted((ROOT/"bankscope").glob("*.py")):
        # CLI entry point is not intended to run in-process in unittest.
        if f.name=="__main__.py":
            continue
        lines=trace._find_executable_linenos(str(f))
        hit=sum(bool(counts.get((str(f),line))) for line in lines)
        rows.append((f.name,len(lines),hit))
    total=sum(n for _,n,_ in rows)
    hit=sum(n for _,_,n in rows)
    print("Line coverage (stdlib trace; Python modules, excluding __main__.py)")
    for name,n,h in rows:
        print(f"{name:20} {n:4} {h:4} {(100*h/n if n else 100):6.1f}%")
    print(f"TOTAL {total} {hit} {100*hit/total:.1f}%")
    return 0 if result.wasSuccessful() and hit/total>=.8 else 1


if __name__=="__main__":
    raise SystemExit(main())
