import hmac
import os
import re
from contextlib import closing
from html import escape
from socket import gethostname

from contextlib import contextmanager
from threading import Lock

import psycopg2
from psycopg2.pool import ThreadedConnectionPool
from flask import Flask, Response, jsonify, request
from prometheus_client import Counter, Histogram, generate_latest
from redis import Redis, RedisError
from redis.backoff import NoBackoff
from redis.retry import Retry

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 2048
requests = Counter("popup_http_requests", "Completed HTTP requests", ["route", "status"])
latency = Histogram("popup_redeem_seconds", "QR redemption response time")
cache_requests = Counter("popup_cache_requests", "Public event cache outcomes", ["result"])
default_event = ("캐릭터 팝업 사은품 교환 안내", "11:00–19:00")
event_cache_key = "popup:public-event-page:v1"
redis_url = os.getenv("REDIS_URL")
cache = Redis.from_url(
    redis_url,
    decode_responses=True,
    socket_connect_timeout=0.2,
    socket_timeout=0.2,
    retry=Retry(NoBackoff(), 0),
) if redis_url else None

# Demo fixture links are opt-in and refer only to seeded test vouchers.
DEMO_VOUCHERS = {
    "guest-a": ("smoke-000001", "iVBORw0KGgoAAAANSUhEUgAAAOgAAADoAQAAAADN0pXVAAAA/klEQVR4nO2XQQ7DIAwEZ6v+/8vbgwmBSs0FEhAlp1hzYB3bxCtz8byu4KabbjqYvgEU70ZGztGsmpvzxQCKdHM0UNXd+SIwWPYZDVT1EJWP1n723FHUqE54ClVdaernaF+BlaOBqu7O9yhq3M1niefU3EJV75MqijtQ1c35CnInC8tyfIc5Nfepb1zOlkGxesyquUN9Xa5V8tHWc2pup5aF7WJ6F92v8vw6DbG19P+oup+L+dXKfuEc3VifF57fyh9ZSpFW9QuVPxJGwjJL93PxxPj+iR/k2LL0g45S1Z3a2SGlzp5B1Q30yx8RQ5zWyUk1d/RHj5276aabttMPHbxU0BIPBNMAAAAASUVORK5CYII="),
    "guest-b": ("smoke-000002", "iVBORw0KGgoAAAANSUhEUgAAAOgAAADoAQAAAADN0pXVAAABCElEQVR4nO2YwQ7EIAhEZzb7/788ewC0XnpYaSVGkyYl7+BQAaEUbtbnDh566KGL6RcAaO8CBapZVTVP+wsBAM3dZi1U9bS/ICBAlLq1UNVLlIrQfnffVVTg6HAJVanU49nCl4DYrIWqnvY3DtVqcz/imppnKMd+kpfDXajqYX8JtEgmRFH2HWpqnqcSFDevoMjj0pr/ox7PFAh5OFMR1jU1p/ST7nFb3LOfpDdUgjfP4tb30VCfKX8g7jwvXOcj7J2/dh8pXqN8bTsvDPORxTLUaldNzQn++rI+o7fQNTXnUSvPiF8cRVRl0mE+8vTteVxTc958FF1HVOqamhPno9f2PfTQQ+fpDzJsV9JTqS6NAAAAAElFTkSuQmCC"),
}

PAGE_STYLE = """
:root {
    color-scheme: light;
    font-family: system-ui, -apple-system, "Apple SD Gothic Neo", "Malgun Gothic", sans-serif;
    color: #152d2b;
    background: #f1f4eb;
    line-height: 1.6;
}
* { box-sizing: border-box; }
body { margin: 0; padding: clamp(24px, 7vw, 85px) 16px; }
main {
    max-width: 720px;
    margin: 0 auto;
    overflow: hidden;
    background: #fffefa;
    border: 1px solid #cfd8ce;
    border-radius: 28px;
    box-shadow: 0 20px 65px #173f3521;
}
main.staff { max-width: 520px; }
header {
    padding: clamp(28px, 6vw, 54px);
    background: #173f35;
    color: #fffefa;
    border-bottom: 6px solid #e6b15b;
}
h1 { font-size: clamp(1.9rem, 5vw, 3.1rem); margin: 0; line-height: 1.18; letter-spacing: -.045em; }
h2 { font-size: 1rem; margin: 0 0 6px; }
p { margin: 0; }
.content { padding: clamp(24px, 6vw, 48px); }
.details { margin: 0; display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 12px; }
.details > div { background: #eef3ed; padding: 16px; border-radius: 14px; }
dt { color: #405951; font-size: .9rem; }
dd { margin: 4px 0 0; font-weight: 700; }
.instructions { margin-top: 24px; }
label { display: block; font-weight: 700; margin-bottom: 8px; }
input, button, .button { font: inherit; border-radius: 12px; }
input {
    width: 100%; min-height: 52px; padding: 12px 14px;
    border: 1px solid #81968d; background: #fff; color: #152d2b;
}
.hint { margin-top: 8px; color: #405951; font-size: .9rem; }
button, .button {
    display: block; width: 100%; min-height: 48px; margin-top: 24px;
    padding: 12px 16px; text-align: center; font-weight: 700;
    border: 0; background: #173f35; color: #fff; cursor: pointer; text-decoration: none;
}
button:hover, .button:hover { background: #285e4e; }
:focus-visible { outline: 3px solid #ba7200; outline-offset: 3px; }
.result { padding: 16px; border-radius: 14px; background: #eef3ed; }
.result.notice { background: #fff1d6; color: #613d09; }
.result.error { background: #fbeae5; color: #6f2a26; }

.voucher { margin-top: 24px; }
.voucher summary { cursor: pointer; background: #173f35; color: #fff; border-radius: 12px;
    font-weight: 700; padding: 12px 16px; }
.voucher .ticket { margin-top: 12px; text-align: center; padding: 18px;
    background: #eef3ed; border-radius: 14px; }
.voucher img { display: block; width: min(100%, 232px); height: auto; margin: 0 auto 12px; }
.voucher code { display: block; font-size: 1.06rem; font-weight: 700; }
@media (max-width: 420px) {
    main { border-radius: 18px; }
    .details { grid-template-columns: 1fr; }
}
"""

def page(title, content, *, staff_view=False):
    heading = escape(title)
    card = ' class="staff"' if staff_view else ""
    return f"""<!doctype html>
<html lang="ko">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{heading}</title>
    <style>{PAGE_STYLE}</style>
</head>
<body><main{card}>
    <header><h1>{heading}</h1></header>
    <div class="content">{content}</div>
</main></body>
</html>"""

def db_options():
    return {
        "host": os.environ["DB_HOST"],
        "dbname": "popup",
        "user": "popup",
        "password": os.environ["DB_PASSWORD"],
        "connect_timeout": 3,
        "options": "-c statement_timeout=5000",
    }


def connect():
    return psycopg2.connect(**db_options())


_redeem_pool = None
_pool_lock = Lock()


@contextmanager
def redeem_connection():
    global _redeem_pool
    with _pool_lock:
        if _redeem_pool is None:
            _redeem_pool = ThreadedConnectionPool(8, 8, **db_options())

    pool = _redeem_pool
    db = pool.getconn()
    discard = False
    try:
        with db:
            yield db
    except (psycopg2.InterfaceError, psycopg2.OperationalError):
        discard = True
        raise
    finally:
        pool.putconn(db, close=discard)

def staff():
    auth = request.authorization
    return (auth is not None and auth.type == "basic"
            and auth.username == "staff"
            and hmac.compare_digest((auth.password or "").encode(), os.environ["STAFF_PASSWORD"].encode()))

def status_response(result, status=200):
    response = jsonify(result=result, server=gethostname())
    response.status_code = status
    return response

@app.after_request
def record(response):
    if request.path != "/metrics":
        requests.labels(request.endpoint or "unknown", str(response.status_code)).inc()
    if request.path != "/":
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Served-By"] = gethostname()
    return response

def render_event(title, opening_hours, ticket=""):
    return page(title, f"""
        <dl class="details">
            <div><dt>운영 시간</dt><dd>{escape(opening_hours)}</dd></div>
            <div><dt>교환 수량</dt><dd>교환권당 사은품 1개</dd></div>
        </dl>
        <section class="instructions">
            <h2>교환 방법</h2>
            <p>교환 창구에서 QR 교환권을 보여주세요.</p>
        </section>
        {ticket}
    """)


def event_response(html, result):
    cache_requests.labels(result).inc()
    return Response(html, mimetype="text/html", headers={"X-Cache": result})

def load_event():
    if os.getenv("PUBLIC_EVENT_DB") != "1":
        return default_event
    with closing(connect()) as db, db.cursor() as cursor:
        cursor.execute("SELECT title, opening_hours FROM popup_event WHERE id = 1")
        return cursor.fetchone()

@app.get("/")
def event():
    if cache is not None:
        try:
            cached = cache.get(event_cache_key)
        except RedisError:
            cached = None
        if cached is not None:
            return event_response(cached, "HIT")

    try:
        info = load_event()
    except psycopg2.Error:
        info = None
    if info is None:
        return event_response(render_event(*default_event), "BYPASS")

    html = render_event(*info)
    if cache is not None:
        try:
            cache.set(event_cache_key, html, ex=60)
        except RedisError:
            pass
        else:
            return event_response(html, "MISS")
    return event_response(html, "BYPASS")


@app.get("/demo/vouchers/<guest>")
def demo_voucher(guest):
    voucher = DEMO_VOUCHERS.get(guest)
    if os.getenv("DEMO_VOUCHERS_ENABLED") != "1" or voucher is None:
        return page("교환권을 찾을 수 없습니다", '<p>안내받은 링크를 확인해 주세요.</p>'), 404

    code, png = voucher
    ticket = f"""
        <details class="voucher">
            <summary>내 교환권 보기</summary>
            <div class="ticket">
                <img src="data:image/png;base64,{png}" width="232" height="232"
                    alt="교환권 코드 {code}가 들어 있는 QR">
                <code>{code}</code>
                <p class="hint">시연용 교환권</p>
            </div>
        </details>
    """
    return render_event("캐릭터 팝업 사은품 교환 안내", "11:00–19:00", ticket)

@app.get("/healthz")
def health():
    try:
        with connect() as db, db.cursor() as cur:
            cur.execute("SELECT 1 FROM vouchers LIMIT 1")
    except psycopg2.Error:
        return status_response("database_unavailable", 503)
    finally:
        if "db" in locals():
            db.close()
    return status_response("ok")

@app.get("/metrics")
def metrics():
    return Response(generate_latest(), mimetype="text/plain")

@app.route("/staff", methods=["GET", "POST"])
@app.post("/api/redeem")
def redeem():
    if not staff():
        response = status_response("staff_auth_required", 401)
        response.headers["WWW-Authenticate"] = 'Basic realm="Popup staff"'
        return response

    if request.method == "GET":
        return page("사은품 교환", """
            <form method="post" action="/staff">
                <label for="code">교환권 코드</label>
                <input id="code" name="code" required maxlength="32" autocomplete="off"
                    autocapitalize="off" spellcheck="false" aria-describedby="code-help">
                <p class="hint" id="code-help">예시: smoke-000001</p>
                <button type="submit">교환 처리</button>
            </form>
        """, staff_view=True)

    payload = request.get_json(silent=True) or {} if request.is_json else request.form
    code = payload.get("code") if hasattr(payload, "get") else None
    if not isinstance(code, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", code):
        return status_response("invalid_code", 400)
    try:
        with latency.time(), redeem_connection() as db, db.cursor() as cur:
            cur.execute(
                """UPDATE vouchers SET redeemed_at = clock_timestamp()
                WHERE code = %s AND redeemed_at IS NULL RETURNING code""", (code,),
            )
            if cur.fetchone():
                result = "redeemed"
            else:
                cur.execute("SELECT 1 FROM vouchers WHERE code = %s", (code,))
                result = "already_redeemed" if cur.fetchone() else "invalid_code"
    except psycopg2.Error:
        return status_response("database_unavailable", 503)

    if request.path == "/staff":
        labels = {
            "redeemed": ("교환 완료", "사은품 1개를 지급해 주세요.", "success"),
            "already_redeemed": ("이미 교환됨", "교환 기록이 있는 교환권입니다.", "notice"),
            "invalid_code": ("유효하지 않은 교환권", "교환권 코드를 다시 확인해 주세요.", "error"),
        }
        label, message, style = labels[result]
        return page(label, f"""
            <p class="result {style}">{message}</p>
            <a class="button" href="/staff">다음 교환</a>
        """, staff_view=True)
    return status_response(result, 404 if result == "invalid_code" else 200)

@app.get("/api/summary")
def summary():
    if not staff():
        return status_response("staff_auth_required", 401)
    try:
        with connect() as db, db.cursor() as cur:
            cur.execute("SELECT count(*) FILTER (WHERE redeemed_at IS NOT NULL), count(*) FROM vouchers")
            used, total = cur.fetchone()
    except psycopg2.Error:
        return status_response("database_unavailable", 503)
    finally:
        if "db" in locals():
            db.close()
    return jsonify(redeemed=used, total=total)
