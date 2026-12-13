"""Real-browser test harness for FAYO.

Serves the project over local HTTP and mocks the Supabase endpoints with
page.route(). The mock implements single-use refresh-token rotation with a
10 s reuse window and "revoke all sessions on reuse" like real Supabase, so
session-loss bugs can be reproduced.
"""
import json, threading, time, http.server, socketserver, functools, uuid, base64
from playwright.sync_api import sync_playwright

SB = "https://jxuznfuwfyyczcwzztpd.supabase.co"


def b64(d):
    return base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")


def make_jwt(email, uid, exp):
    return f"{b64({'alg':'HS256','typ':'JWT'})}.{b64({'sub':uid,'email':email,'exp':exp})}.sig"


class MockSupabase:
    def __init__(self, reuse_window=10):
        self.users = {}            # email -> {id,password,meta}
        self.refresh = {}          # token -> {email, used_at, child, revoked}
        self.reuse_window = reuse_window
        self.calls = []
        self.revoked_users = set()
        self.timer_state = {}
        self.sessions_rows = {}
        self.expires_in = 3600
        self.rpc_status = {}       # name -> forced http status
        self.offline = False
        self.pro = {}              # email -> iso expiry or None
        self.codes = {'GOODCODE': True}
        self.admin_email = 'abwalfzls2@gmail.com'
        self.presence_hits = 0

    def add_user(self, email, password="secret12", meta=None):
        self.users[email] = {"id": str(uuid.uuid4()), "password": password, "meta": meta or {}}

    def _issue(self, email, parent=None):
        u = self.users[email]
        rt = "rt_" + uuid.uuid4().hex[:16]
        self.refresh[rt] = {"email": email, "used_at": None, "child": None, "revoked": False}
        if parent:
            parent["child"] = rt
        at = make_jwt(email, u["id"], int(time.time()) + self.expires_in)
        return {
            "access_token": at, "token_type": "bearer", "expires_in": self.expires_in,
            "refresh_token": rt,
            "user": {"id": u["id"], "email": email, "user_metadata": dict(u["meta"])},
        }

    def handle(self, route, request):
        url = request.url
        path = url[len(SB):]
        method = request.method
        self.calls.append((method, path))
        if self.offline:
            return route.abort('internetdisconnected')
        hdr = {"access-control-allow-origin": "*", "access-control-allow-headers": "*",
               "access-control-allow-methods": "*", "content-type": "application/json"}
        if method == "OPTIONS":
            return route.fulfill(status=204, headers=hdr)
        body = {}
        try:
            body = json.loads(request.post_data or "{}")
        except Exception:
            pass

        def ok(data, status=200):
            route.fulfill(status=status, headers=hdr, body=json.dumps(data))

        if path.startswith("/auth/v1/token?grant_type=password"):
            u = self.users.get((body.get("email") or "").lower())
            if not u or u["password"] != body.get("password"):
                return ok({"error": "invalid_grant", "error_description": "Invalid login credentials"}, 400)
            return ok(self._issue(body["email"].lower()))
        if path.startswith("/auth/v1/token?grant_type=refresh_token"):
            rt = body.get("refresh_token")
            rec = self.refresh.get(rt)
            if not rec or rec["revoked"] or rec["email"] in self.revoked_users:
                return ok({"error": "invalid_grant", "error_description": "Invalid Refresh Token: Refresh Token Not Found"}, 400)
            now = time.time()
            if rec["used_at"] is not None:
                if now - rec["used_at"] <= self.reuse_window and rec["child"]:
                    pass  # within reuse interval: hand back a session built on the same child
                else:
                    # reuse detection: revoke every session of the user
                    self.revoked_users.add(rec["email"])
                    return ok({"error": "invalid_grant", "error_description": "Invalid Refresh Token: Already Used"}, 400)
            else:
                rec["used_at"] = now
            data = self._issue(rec["email"], parent=rec)
            return ok(data)
        if path.startswith("/auth/v1/logout"):
            return route.fulfill(status=204, headers=hdr)
        if path.startswith("/auth/v1/user") and method == "PUT":
            auth = request.headers.get("authorization", "")
            email = None
            try:
                claims = json.loads(base64.urlsafe_b64decode(auth.split(".")[1] + "=="))
                email = claims["email"]
            except Exception:
                pass
            if email in self.users and body.get("data"):
                self.users[email]["meta"].update(body["data"])
            u = self.users.get(email) or {"id": "x", "meta": {}}
            return ok({"id": u["id"], "email": email, "user_metadata": u["meta"]})
        if path.startswith("/rest/v1/rpc/"):
            name = path.split("/rest/v1/rpc/")[1].split("?")[0]
            if name in self.rpc_status:
                return ok({"message": "forced"}, self.rpc_status[name])
            caller = None
            try:
                caller = json.loads(base64.urlsafe_b64decode(request.headers.get("authorization", "").split(".")[1] + "=="))["email"]
            except Exception:
                pass
            if name == "fayo_is_admin":
                return ok(caller == self.admin_email)
            if name == "fayo_redeem_pro_code":
                code = (body.get("p_code") or "").upper()
                if code not in self.codes:
                    return ok({"ok": False, "error": "invalid_code"})
                if self.codes[code] is not True:
                    return ok({"ok": False, "error": "already_used"})
                self.codes[code] = caller
                self.pro[caller] = None
                return ok({"ok": True})
            if name == "fayo_get_timer_state":
                return ok({})
            if name == "fayo_save_timer_state":
                return ok({"ok": True})
            if name == "fayo_save_study_session":
                cid = body.get("p_client_session_id")
                dup = cid in self.sessions_rows
                self.sessions_rows[cid] = body
                return ok({"success": True, "duplicate": dup})
            if name == "fayo_get_leaderboard":
                return ok([])
            if name == "fayo_v3_app_status":
                self.presence_hits += 1
                return ok({"online_count": 3})
            if name == "fayo_get_install_count":
                return ok(7)
            return ok({"ok": True})
        if path.startswith("/rest/v1/fayo_profiles"):
            try:
                caller = json.loads(base64.urlsafe_b64decode(request.headers.get("authorization", "").split(".")[1] + "=="))["email"]
            except Exception:
                caller = None
            if caller in self.pro:
                return ok([{"is_pro": True, "pro_expires_at": self.pro[caller]}])
            return ok([])
        if path.startswith("/rest/v1/"):
            return ok([])
        return ok({})


class _ThreadingServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True
    allow_reuse_address = True


class Server:
    delay_html = 0  # seconds to stall index.html (simulates a half-dead connection)

    def __init__(self, root, port=8765):
        outer = self

        class H(http.server.SimpleHTTPRequestHandler):
            def __init__(self, *a, **k):
                super().__init__(*a, directory=root, **k)

            def log_message(self, *a, **k):
                pass

            def do_GET(self):
                if outer.delay_html and (self.path.split("?")[0].endswith("index.html") or self.path.split("?")[0].endswith("/")):
                    time.sleep(outer.delay_html)
                return super().do_GET()

        self.httpd = _ThreadingServer(("127.0.0.1", port), H)
        self.port = port
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    @property
    def base(self):
        return f"http://127.0.0.1:{self.port}/"

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class Results:
    def __init__(self):
        self.rows = []

    def check(self, name, cond, detail=""):
        self.rows.append((name, bool(cond), detail))
        print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))

    def summary(self):
        p = sum(1 for r in self.rows if r[1])
        print(f"\n{p}/{len(self.rows)} passed")
        return p == len(self.rows)


def new_context(pw, mock, viewport=None, sw="block"):
    b = pw.chromium.launch()
    ctx = b.new_context(
        viewport=viewport or {"width": 390, "height": 760},
        is_mobile=True, has_touch=True, service_workers=sw,
        user_agent="Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36",
    )
    ctx.route(SB + "/**", mock.handle)
    # keep font / external noise out
    return b, ctx


def collect_errors(page, bucket):
    page.on("pageerror", lambda e: bucket.append("pageerror: " + str(e)))
    page.on("console", lambda m: bucket.append("console.error: " + m.text) if m.type == "error" and "Failed to load resource" not in m.text else None)


def touch_drag(ctx, page, x=200, y0=600, dy=-300, steps=15):
    """Real touch drag via CDP (synthesizeScrollGesture is unreliable headless)."""
    cdp = ctx.new_cdp_session(page)
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y0}]})
    for i in range(1, steps + 1):
        cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x, "y": y0 + dy * i / steps}]})
        page.wait_for_timeout(16)
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    page.wait_for_timeout(600)
    cdp.detach()
