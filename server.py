#!/usr/bin/env python3
"""
SnapSTL Web Server — Interactive Parametric 3D STL Generator + Live XunhuPay WeChat Pay.
Pure Python 3 stdlib, listening on 127.0.0.1:8891, mounted at https://stylefuse.top/stl/.
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import sqlite3
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Optional, Tuple

import stl_engine

PORT = int(os.environ.get("STL_PORT", "8891"))
DB_PATH = os.environ.get("STL_DB_PATH", "/opt/snapstl-studio/stl.db")
PUBLIC_BASE_URL = os.environ.get("STL_PUBLIC_BASE_URL", "https://stylefuse.top/stl")
XUNHU_APP_ID = os.environ.get("XUNHU_APP_ID", "")
XUNHU_APP_SECRET = os.environ.get("XUNHU_APP_SECRET", "")
XUNHU_GATEWAY = "https://api.xunhupay.com/payment/do.html"
NOTIFIER_URL = os.environ.get("NOTIFIER_URL", "")
NOTIFIER_TOKEN = os.environ.get("NOTIFIER_TOKEN", "")
STATIC_DIR = os.path.dirname(os.path.abspath(__file__))

PLANS: Dict[str, Dict[str, Any]] = {
    "stl_day": {"name": "SnapSTL 24小时自定义STL极速导出卡", "price_cents": 299, "days": 1},
    "stl_week": {"name": "SnapSTL 7天无限次自定义STL导出卡", "price_cents": 990, "days": 7},
    "stl_month": {"name": "SnapSTL 30天创客无限导出Pro", "price_cents": 2990, "days": 30},
    "stl_year": {"name": "SnapSTL 永久开源生成器+365天在线Pro", "price_cents": 6900, "days": 365},
}

_db_lock = threading.Lock()


def init_db(db_path: str = DB_PATH) -> None:
    os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS orders (
                trade_no TEXT PRIMARY KEY,
                plan TEXT NOT NULL,
                amount_cents INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                xunhu_trade_no TEXT DEFAULT '',
                license_key TEXT DEFAULT '',
                expires_at INTEGER DEFAULT 0,
                created_at INTEGER NOT NULL,
                paid_at INTEGER DEFAULT 0
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS licenses (
                license_key TEXT PRIMARY KEY,
                plan TEXT NOT NULL,
                trade_no TEXT NOT NULL,
                expires_at INTEGER NOT NULL,
                created_at INTEGER NOT NULL
            )
            """
        )
        conn.commit()


def xunhu_sign(params: Dict[str, str], app_secret: str) -> str:
    pairs = [f"{k}={params[k]}" for k in sorted(params.keys()) if k != "hash" and params[k] != ""]
    return hashlib.md5(("&".join(pairs) + app_secret).encode("utf-8")).hexdigest()


def call_xunhupay(params: Dict[str, str]) -> Tuple[str, str]:
    req = urllib.request.Request(
        XUNHU_GATEWAY,
        data=urllib.parse.urlencode(params).encode("utf-8"),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    with urllib.request.urlopen(req, timeout=12) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if int(data.get("errcode", -1)) != 0:
        raise RuntimeError(f"xunhupay err={data.get('errcode')} {data.get('errmsg')}")
    return str(data.get("url_qrcode") or ""), str(data.get("url") or "")


def notify_telegram(title: str, body: str) -> None:
    if not NOTIFIER_URL:
        return
    try:
        headers = {"Content-Type": "application/json"}
        if NOTIFIER_TOKEN:
            headers["Authorization"] = f"Bearer {NOTIFIER_TOKEN}"
        req = urllib.request.Request(
            NOTIFIER_URL,
            data=json.dumps({"source": "SnapSTL", "title": title, "message": body, "level": "ok"}).encode("utf-8"),
            headers=headers,
        )
        urllib.request.urlopen(req, timeout=5).read()
    except Exception:
        pass


def verify_license(key: str, db_path: str = DB_PATH) -> Optional[Dict[str, Any]]:
    if not key:
        return None
    now = int(time.time())
    with _db_lock, sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "SELECT license_key, plan, expires_at FROM licenses WHERE license_key = ?",
            (key.strip(),),
        ).fetchone()
    if not row or int(row[2]) < now:
        return None
    return {"license_key": row[0], "plan": row[1], "expires_at": int(row[2])}


def fulfill_order(trade_no: str, xunhu_tid: str = "", db_path: str = DB_PATH) -> Optional[Dict[str, Any]]:
    now = int(time.time())
    with _db_lock, sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "SELECT trade_no, plan, amount_cents, status, license_key, expires_at FROM orders WHERE trade_no = ?",
            (trade_no,),
        ).fetchone()
        if not row:
            return None
        if row[3] == "paid":
            return {"trade_no": row[0], "plan": row[1], "amount_cents": row[2], "license_key": row[4], "expires_at": row[5]}
        plan = PLANS.get(row[1], PLANS["stl_week"])
        lic = f"SSTL-{secrets.token_hex(4).upper()}-{secrets.token_hex(4).upper()}"
        exp = now + int(plan["days"]) * 86400
        conn.execute(
            "UPDATE orders SET status='paid', xunhu_trade_no=?, license_key=?, expires_at=?, paid_at=? WHERE trade_no=?",
            (xunhu_tid, lic, exp, now, trade_no),
        )
        conn.execute(
            "INSERT OR REPLACE INTO licenses (license_key, plan, trade_no, expires_at, created_at) VALUES (?, ?, ?, ?, ?)",
            (lic, row[1], trade_no, exp, now),
        )
        conn.commit()
        return {"trade_no": row[0], "plan": row[1], "amount_cents": row[2], "license_key": lic, "expires_at": exp}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: Any) -> None:
        print(f"[stl] {self.address_string()} - {fmt % args}", flush=True)

    def _send_json(self, code: int, obj: Any) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_text(self, code: int, text: str, ctype: str = "text/plain; charset=utf-8") -> None:
        body = text.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_HEAD(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)
        if path.startswith("/stl"):
            path = path[4:] or "/"

        if path in ("/", "/index.html"):
            with open(os.path.join(STATIC_DIR, "index.html"), "r", encoding="utf-8") as f:
                self._send_text(200, f.read(), "text/html; charset=utf-8")
            return

        if path in ("/moonbit", "/moonbit/", "/moonbit/index.html"):
            with open(os.path.join(STATIC_DIR, "moonbit", "index.html"), "r", encoding="utf-8") as f:
                self._send_text(200, f.read(), "text/html; charset=utf-8")
            return

        if path == "/moonbit/web.js":
            with open(os.path.join(STATIC_DIR, "moonbit", "web.js"), "r", encoding="utf-8") as f:
                self._send_text(200, f.read(), "application/javascript; charset=utf-8")
            return

        if path == "/api/health":
            self._send_json(200, {"ok": True, "models": list(stl_engine.GENERATORS.keys()), "pay_ready": bool(XUNHU_APP_ID)})
            return

        if path == "/api/sample.stl":
            # Free 1x1 Gridfinity sample so any user can verify watertight Bambu Studio slicing before paying!
            tris, meta = stl_engine.build_model("gridfinity", {"gx": 1, "gy": 1, "height": 28, "div_x": 1, "div_y": 1, "magnets": 1})
            stl_bytes = stl_engine.write_binary_stl(tris, "SnapSTL Free 1x1 Gridfinity Sample")
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Disposition", f'attachment; filename="{meta["name"]}"')
            self.send_header("Content-Length", str(len(stl_bytes)))
            self.end_headers()
            self.wfile.write(stl_bytes)
            return

        if path.startswith("/api/order/"):
            trade_no = path.split("/api/order/", 1)[1].strip("/")
            with _db_lock, sqlite3.connect(DB_PATH) as conn:
                row = conn.execute(
                    "SELECT trade_no, plan, amount_cents, status, license_key, expires_at FROM orders WHERE trade_no = ?",
                    (trade_no,),
                ).fetchone()
            if not row:
                self._send_json(404, {"error": "订单不存在"})
                return
            self._send_json(200, {
                "trade_no": row[0],
                "plan": row[1],
                "amount_yuan": f"{row[2]/100:.2f}",
                "status": row[3],
                "license_key": row[4] if row[3] == "paid" else "",
                "expires_at": row[5],
            })
            return

        self._send_json(404, {"error": "not found"})

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        if path.startswith("/stl"):
            path = path[4:] or "/"
        length = int(self.headers.get("Content-Length", "0") or "0")
        raw = self.rfile.read(min(length, 1024 * 64))

        if path == "/api/preview":
            try:
                body = json.loads(raw.decode("utf-8") or "{}")
                mtype = str(body.get("model_type", "gridfinity"))
                params = body.get("params") or {}
                tris, meta = stl_engine.build_model(mtype, params)
                ok, stats = stl_engine.check_watertight_manifold(tris)
                vol_cm3 = stl_engine.estimate_volume_cm3(tris)
                # PLA ~1.24 g/cm^3 at ~45% effective solid/infill ratio -> realistic print weight estimate
                est_grams = round(vol_cm3 * 0.62, 1)
                prev = stl_engine.triangles_to_preview_json(tris)
                self._send_json(200, {"ok": True, "watertight": ok, "stats": stats, "meta": {**meta, "vol_cm3": vol_cm3, "est_grams": est_grams}, "preview": prev})
            except Exception as exc:
                self._send_json(400, {"error": str(exc)})
            return

        if path == "/api/export":
            try:
                body = json.loads(raw.decode("utf-8") or "{}")
                key = str(body.get("license_key") or self.headers.get("X-API-Key", "")).strip()
                if not verify_license(key):
                    self._send_json(402, {"error": "自定义尺寸 .STL 导出需 Pro 通行证（¥9.9 / 7天无限导出）"})
                    return
                mtype = str(body.get("model_type", "gridfinity"))
                params = body.get("params") or {}
                tris, meta = stl_engine.build_model(mtype, params)
                stl_bytes = stl_engine.write_binary_stl(tris, f"SnapSTL {meta['name']}")
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Disposition", f'attachment; filename="{meta["name"]}"')
                self.send_header("Content-Length", str(len(stl_bytes)))
                self.end_headers()
                self.wfile.write(stl_bytes)
            except Exception as exc:
                self._send_json(400, {"error": str(exc)})
            return

        if path == "/api/order":
            try:
                body = json.loads(raw.decode("utf-8") or "{}")
            except Exception:
                self._send_json(400, {"error": "JSON 错误"})
                return
            plan_id = str(body.get("plan") or "")
            if plan_id not in PLANS:
                self._send_json(400, {"error": "无效套餐"})
                return
            if not XUNHU_APP_ID or not XUNHU_APP_SECRET:
                self._send_json(503, {"error": "支付通道未配置"})
                return
            plan = PLANS[plan_id]
            now = int(time.time())
            trade_no = f"STL{time.strftime('%Y%m%d%H%M%S', time.gmtime(now))}{secrets.token_hex(4).upper()}"
            with _db_lock, sqlite3.connect(DB_PATH) as conn:
                conn.execute(
                    "INSERT INTO orders (trade_no, plan, amount_cents, status, created_at) VALUES (?, ?, ?, 'pending', ?)",
                    (trade_no, plan_id, plan["price_cents"], now),
                )
                conn.commit()
            amt = f"{plan['price_cents']/100:.2f}"
            params = {
                "version": "1.1",
                "appid": XUNHU_APP_ID,
                "trade_order_id": trade_no,
                "total_fee": amt,
                "title": plan["name"],
                "time": str(now),
                "notify_url": f"{PUBLIC_BASE_URL.rstrip('/')}/api/notify",
                "nonce_str": secrets.token_hex(8),
                "type": "WAP",
                "wap_url": PUBLIC_BASE_URL,
                "wap_name": "SnapSTL",
            }
            params["hash"] = xunhu_sign(params, XUNHU_APP_SECRET)
            try:
                qr, pay_url = call_xunhupay(params)
            except Exception as exc:
                self._send_json(502, {"error": str(exc)})
                return
            self._send_json(200, {"trade_no": trade_no, "plan": plan_id, "title": plan["name"], "amount": amt, "qr_code": qr, "pay_url": pay_url})
            return

        if path == "/api/notify":
            form = urllib.parse.parse_qs(raw.decode("utf-8", errors="replace"))
            params = {k: v[0] for k, v in form.items() if v}
            if not params.get("hash") or params["hash"] != xunhu_sign(params, XUNHU_APP_SECRET):
                self._send_text(400, "fail")
                return
            if params.get("status") == "OD":
                res = fulfill_order(params.get("trade_order_id", ""), params.get("transaction_id", ""))
                if res:
                    notify_telegram(f"SnapSTL 新收款 +¥{res['amount_cents']/100:.2f}", f"plan={res['plan']}\nlic={res['license_key']}")
            self._send_text(200, "success")
            return

        self._send_json(404, {"error": "not found"})


def main() -> None:
    init_db()
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"[stl] SnapSTL listening on http://127.0.0.1:{PORT}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
