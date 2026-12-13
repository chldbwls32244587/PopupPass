#!/usr/bin/env python3
"""Compare the current Service and a local health-checked route in a test cluster."""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
from pathlib import Path
import subprocess
import threading
import time


def command(*args):
    return subprocess.check_output(
        ["kubectl", "-n", "default", *args], timeout=12, text=True
    ).strip()


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def request(host, port, method, path, timeout, body=None, headers=None):
    conn = http.client.HTTPConnection(host, port, timeout=timeout)
    try:
        conn.connect()
    except OSError:
        conn.close()
        return "connect_failed", 0, b""
    try:
        conn.request(method, path, body=body, headers=headers or {})
        response = conn.getresponse()
        return "response", response.status, response.read(32768)
    except (OSError, http.client.HTTPException):
        return "response_uncertain", 0, b""
    finally:
        conn.close()


class Backends:
    def __init__(self, log):
        self.log = log
        self.lock = threading.Lock()
        self.state = ()
        self.previous = ()
        self.offset = 0
        self.stop = threading.Event()

    def current(self):
        with self.lock:
            return self.state

    def candidates(self):
        with self.lock:
            if not self.state:
                return ()
            i = self.offset % len(self.state)
            self.offset += 1
            return self.state[i:] + self.state[:i]

    def update(self, ports):
        raw = json.loads(command("get", "endpointslice", "-l",
                                 "kubernetes.io/service-name=popup-qr", "-o", "json"))
        ends = {}
        for item in raw["items"]:
            for ep in item.get("endpoints", []):
                if ep.get("conditions", {}).get("ready") is not True:
                    continue
                for addr in ep.get("addresses", []):
                    ip = ipaddress.ip_address(addr)
                    if ip.version == 4:
                        pod = ep.get("targetRef", {}).get("name", "unknown")
                        ends[pod] = (pod, str(ip), ports)
        with ThreadPoolExecutor(max_workers=8) as checks:
            jobs = {
                pod: checks.submit(request, ip, port, "GET", "/healthz", 0.45)
                for pod, ip, port in ends.values()
            }
            up = tuple(sorted(ends[pod] for pod, job in jobs.items() if job.result()[1] == 200))
        with self.lock:
            self.state = up
        names = tuple(pod for pod, _, _ in up)
        if names != self.previous:
            self.log("routes", healthy=list(names))
            self.previous = names

    def monitor(self, port):
        while not self.stop.is_set():
            try:
                self.update(port)
            except (subprocess.SubprocessError, ValueError, KeyError):
                self.log("discovery_error")
                with self.lock:
                    self.state = ()
            self.stop.wait(0.65)


def gateway_for(backends):
    class Gateway(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def respond(self, code, body, pod=""):
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            if pod:
                self.send_header("X-S1-Backend", pod)
            self.end_headers()
            self.wfile.write(body)

        def call(self, method):
            allowed = ("GET", "/healthz"), ("POST", "/api/redeem")
            if (method, self.path) not in allowed:
                self.respond(404, b"{}")
                return
            body = None
            headers = {}
            if method == "POST":
                length = int(self.headers.get("Content-Length", "0"))
                if not 1 <= length <= 2048:
                    self.respond(400, b"{}")
                    return
                body = self.rfile.read(length)
                headers = {"Authorization": self.headers.get("Authorization", ""),
                           "Content-Type": "application/json"}
            for pod, ip, port in backends.candidates():
                timeout = 0.55 if method == "GET" else 0.8
                state, status, result = request(ip, port, method, self.path, timeout, body, headers)
                if method == "POST" and state == "response_uncertain":
                    self.respond(502, b'{"result":"outcome_unknown"}', pod)
                    return
                if state != "response":
                    continue
                if method == "GET" and status != 200:
                    continue
                self.respond(status, result, pod)
                return
            self.respond(503, b'{"result":"no_healthy_backend"}')

        def do_GET(self):
            self.call("GET")

        def do_POST(self):
            self.call("POST")

    return ThreadingHTTPServer(("127.0.0.1", 0), Gateway)


def get_test_codes():
    script = """
from app import connect
with connect() as db, db.cursor() as cur:
    cur.execute("SELECT code FROM vouchers WHERE code LIKE %s AND redeemed_at IS NULL ORDER BY code DESC LIMIT 10", ("fault-%",))
    for (code,) in cur.fetchall():
        print(code)
"""
    codes = command("exec", "deployment/popup-qr", "--", "python", "-c", script).splitlines()
    if len(codes) != 10 or not all(code.startswith("fault-") for code in codes):
        raise SystemExit("미사용 fault- 테스트 코드 10개가 필요합니다.")
    return codes


def post(route, code, auth):
    headers = {"Authorization": auth, "Content-Type": "application/json"}
    payload = json.dumps({"code": code}).encode()
    phase, status, data = request(*route, "POST", "/api/redeem", 2.0, payload, headers)
    try:
        result = json.loads(data).get("result")
    except (ValueError, AttributeError):
        result = None
    recognized = {"redeemed", "already_redeemed", "invalid_code", "database_unavailable",
                  "outcome_unknown", "no_healthy_backend", "staff_auth_required"}
    return {"status": status, "result": result if result in recognized else phase}


def pair(route_a, route_b, executor):
    jobs = [executor.submit(request, *route, "GET", "/healthz", 2.0)
            for route in (route_a, route_b)]
    return [job.result()[1] for job in jobs]


def redemption_during_outage(routes, auth, codes, log):
    jobs = []
    with ThreadPoolExecutor(max_workers=4) as executor:
        for i, code in enumerate(codes):
            label = "service" if i % 2 == 0 else "health_checked"
            jobs.append((label, code, executor.submit(post, routes[label], code, auth)))
        outcomes = [(label, code, job.result()) for label, code, job in jobs]
    for label, code, result in outcomes:
        log("post", route=label, code=code, **result)
    approved = next(((label, code) for label, code, result in outcomes
                     if label == "health_checked" and result["result"] == "redeemed"), None)
    if approved:
        label, code = approved
        log("duplicate", route=label, code=code, **post(routes[label], code, auth))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pairs", type=int, default=331)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.pairs < 200:
        parser.error("at least 200 sample pairs are required")
    service = json.loads(command("get", "svc", "popup-qr", "-o", "json"))
    ip = str(ipaddress.IPv4Address(service["spec"]["clusterIP"]))
    test_port = next(p for p in service["spec"]["ports"] if p["port"] == 8000)["port"]
    secret = command("get", "secret", "popup-credentials", "-o", "jsonpath={.data.STAFF_PASSWORD}")
    password = base64.b64decode(secret, validate=True)
    if not password:
        raise SystemExit("직원 테스트 인증 구성이 비어 있습니다.")
    auth = "Basic " + base64.b64encode(b"staff:" + password).decode()
    codes = get_test_codes()

    with args.output.open("x", encoding="utf-8") as evidence:
        lock = threading.Lock()
        def log(kind, **data):
            row = {"time": timestamp(), "event": kind, **data}
            with lock:
                print(json.dumps(row, ensure_ascii=False), file=evidence, flush=True)
                if kind != "health":
                    print(json.dumps(row, ensure_ascii=False), flush=True)

        backends = Backends(log)
        backends.update(8000)
        starting = {pod for pod, _, _ in backends.current()}
        pods = json.loads(command("get", "pods", "-l", "app=popup-qr", "-o", "json"))
        placement = {p["metadata"]["name"]: p["spec"].get("nodeName") for p in pods["items"]}
        nodes = {placement.get(pod) for pod in starting}
        if len(starting) != 2 or None in nodes or len(nodes) != 2:
            raise SystemExit("서로 다른 워커의 건강한 앱 Pod 두 개가 필요합니다.")
        log("initial_placement", pods={pod: placement[pod] for pod in sorted(starting)})
        server = gateway_for(backends)
        routes = {"service": (ip, test_port),
                  "health_checked": ("127.0.0.1", server.server_port)}
        monitor = threading.Thread(target=backends.monitor, args=(8000,), daemon=True)
        serving = threading.Thread(target=server.serve_forever, daemon=True)
        monitor.start()
        serving.start()
        outcomes = [[], []]
        post_run = None
        try:
            with ThreadPoolExecutor(max_workers=16) as executor:
                if pair(*routes.values(), executor) != [200, 200]:
                    raise SystemExit("두 경로의 사전 상태 확인이 실패했습니다.")
                input("CloudStack에서 대상 테스트 워커 화면을 열고 Enter를 누르세요. ")
                begin = time.monotonic()
                scheduled = []
                log("start", sample_pairs=args.pairs, nominal_interval_s=1)
                for i in range(args.pairs):
                    delay = begin + i - time.monotonic()
                    if delay > 0:
                        time.sleep(delay)
                    if i == 10:
                        print("지금 CloudStack에서 대상 워커 한 대를 중지하세요.", flush=True)
                    now = timestamp()
                    futures = [executor.submit(request, *route, "GET", "/healthz", 2.0)
                               for route in routes.values()]
                    scheduled.append((now, futures))
                    healthy = {pod for pod, _, _ in backends.current()}
                    if i > 10 and post_run is None and healthy and starting - healthy:
                        log("outage_detected", healthy_count=len(healthy))
                        post_run = executor.submit(redemption_during_outage, routes, auth, codes, log)
                for index, (started, jobs) in enumerate(scheduled):
                    for j, (label, job) in enumerate(zip(routes, jobs)):
                        phase, status, body = job.result()
                        backend = None
                        if status == 200:
                            try:
                                backend = json.loads(body).get("server")
                            except (ValueError, AttributeError):
                                pass
                        outcomes[j].append(status)
                        log("health", start=started, number=index + 1, route=label,
                            status=status, phase=phase, backend=backend)
                if post_run is not None:
                    post_run.result()
                for label, statuses in zip(routes, outcomes):
                    passed = statuses.count(200)
                    rate = passed / len(statuses)
                    log("summary", route=label, total=len(statuses), ok=passed,
                        failures=len(statuses) - passed, success_pct=round(rate * 100, 4),
                        slo_99_5=("PASS" if rate >= .995 else "FAIL") if post_run else "UNVERIFIED")
                print("CloudStack에서 중지한 워커를 다시 시작하세요.", flush=True)
                if post_run is None:
                    raise SystemExit("장애 상태를 포착하지 못했습니다. 이 결과는 장애 개선 증빙으로 사용할 수 없습니다.")
        finally:
            backends.stop.set()
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    main()
