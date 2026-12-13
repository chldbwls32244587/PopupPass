"""Check the saved observations offline with Python 3.9+."""
import json
import re
from pathlib import Path

logs = Path(__file__).resolve().parents[1] / "evidence/logs"
k6 = logs / "popup-k6"


def check(condition, label):
    if not condition:
        raise ValueError(label)


def read(path):
    return path.read_text(encoding="utf-8")


def first_run():
    rows = [line.split() for line in read(logs / "s1-final-health.log").splitlines()]
    failed = [r for r in rows if r[2] == "000"]
    ok = sum(r[2] == "200" for r in rows)
    check((ok, len(rows), len(failed)) == (322, 331, 9), "S1 HTTP")
    print(f"S1 {ok}/{len(rows)}, HTTP 000 x {len(failed)}, {failed[0][0]} ~ {failed[-1][0]}")
    states = re.split(r"(?m)^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ)\n", read(logs / "s1-final-state.log"))
    steps = ["NotReady", "replacement Ready", "worker Ready", "1+1"]
    i = 0
    for stamp, block in zip(states[1::2], states[2::2]):
        rows = [line.split() for line in block.splitlines() if line.strip()]
        status = next((r[1] for r in rows if r[0] == "worker-a"), None)
        pods = {r[0]: r[6] for r in rows if r[0].startswith("popup-qr-")
                and r[1:3] == ["1/1", "Running"]}
        conditions = [status == "NotReady",
                      any(p.endswith("-42xc5") and w == "worker-b" for p, w in pods.items()),
                      status == "Ready", sorted(pods.values()) == ["worker-a", "worker-b"]]
        if conditions[i]:
            print(stamp, steps[i])
            i += 1
            if i == len(steps):
                break
    check(i == 4, "S1 state transitions")


def retest():
    events = [json.loads(line) for line in read(next(k6.glob("s1-retest-*.jsonl"))).splitlines()]
    for route in ("service", "health_checked"):
        rows = [e for e in events if e.get("route") == route]
        health = [e for e in rows if e["event"] == "health"]
        check(sorted(e["number"] for e in health) == list(range(1, 332)), route)
        ok = sum(e["status"] == 200 for e in health)
        summary, = [e for e in rows if e["event"] == "summary"]
        check((summary["ok"], summary["total"], summary["failures"]) ==
              (ok, len(health), len(health) - ok), "summary " + route)
        posts = [e for e in rows if e["event"] == "post"]
        redeemed = sum(e["status"] == 200 and e["result"] == "redeemed" for e in posts)
        print(route, f"health {ok}/{len(health)}, redeemed {redeemed}/{len(posts)}")
    dup, = [e for e in events if e["event"] == "duplicate"]
    check(any(e["event"] == "post" and e["code"] == dup["code"] and e["result"] == "redeemed"
              and e["time"] < dup["time"] for e in events), "first redemption")
    check(dup["result"] == "already_redeemed", "duplicate")
    print(dup["code"], dup["result"])


def load_tests():
    for path in sorted(logs.rglob("*-result.log")):
        text = read(path)
        data = json.loads(text[text.index("{"):])
        print(path.parent.name, path.name, "dropped", data["dropped_iterations"])
        for stage in data["stages"]:
            rate = stage["requests"] / stage["window_seconds"]
            check(abs(rate - stage["observed_rps"]) < 0.001, path.name)
            print(stage["stage"], stage["requests"], f'{rate:.3f} req/s',
                  stage["p95_ms"], "ms p95,", stage["failed_pct"], "% failed")
    last = None
    for line in read(next(k6.glob("150-hpa/*-cpu.log"))).splitlines():
        if line.startswith("2026-"):
            stamp = line
        if "Deployment/popup-qr" in line:
            count = line.split()[-2]
            if count != last:
                print(stamp, "HPA replicas", count)
                last = count


if __name__ == "__main__":
    first_run()
    retest()
    load_tests()
