import sys, json
sys.path.insert(0, "/home/claude/tests")
from harness import *

ROOT = sys.argv[1] if len(sys.argv) > 1 else "/home/claude/v2"
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 8780
R = Results()
srv = Server(ROOT, PORT)


def auth_display(page):
    return page.evaluate("getComputedStyle(document.getElementById('authScreen')).display")


def login(page, email="stud@example.com", pw="secret12"):
    page.goto(srv.base + "index.html")
    page.wait_for_selector("#authEmail")
    page.fill("#authEmail", email)
    page.fill("#authPassword", pw)
    page.click("#authSubmitBtn")
    page.wait_for_timeout(1500)


def dismiss_overlays(page):
    page.evaluate("""document.querySelectorAll('.modal-backdrop.open').forEach(m=>m.classList.remove('open'))""")


# ---------------------------------------------------------------- 1. lost rotation response
mock = MockSupabase(reuse_window=0)  # strict: any re-use of a rotated token => revoke
mock.add_user("stud@example.com", meta={"grade": "دوازدهم", "preferred_system": "student"})
with sync_playwright() as pw:
    b, ctx = new_context(pw, mock)
    page = ctx.new_page()
    login(page)
    dismiss_overlays(page)
    R.check("login ok", auth_display(page) == "none")

    state = {"drop": False}

    def flaky(route, request):
        if state["drop"] and "grant_type=refresh_token" in request.url:
            # the server rotates the token, but the response never reaches the page
            mock.handle(route.__class__ and _NullRoute(), request) if False else None
            # run the mock logic without answering the browser
            class Sink:
                def fulfill(self, **kw): pass
            mock.handle(Sink(), request)
            return route.abort()
        return mock.handle(route, request)

    class _NullRoute:  # placeholder (unused)
        pass

    ctx.unroute(SB + "/**")
    ctx.route(SB + "/**", flaky)

    state["drop"] = True
    page.reload()            # boot may rotate; response is lost
    page.wait_for_timeout(1800)
    state["drop"] = False
    page.reload()            # reopen the app afterwards
    page.wait_for_timeout(2000)
    R.check("session survives a lost token-rotation response",
            auth_display(page) == "none", f"auth display={auth_display(page)}, revoked={sorted(mock.revoked_users)}")
    b.close()

# ---------------------------------------------------------------- 2. general space must not flip to student
mock2 = MockSupabase()
mock2.add_user("stud@example.com", meta={"grade": "دوازدهم", "preferred_system": "student"})
with sync_playwright() as pw:
    b, ctx = new_context(pw, mock2)
    page = ctx.new_page()
    errs = []
    collect_errors(page, errs)
    login(page)
    dismiss_overlays(page)
    # open general login from the system menu
    page.click("#systemPickerBtn")
    page.click("#generalModeBtn")
    page.wait_for_selector("#sysAuthEmail")
    page.fill("#sysAuthEmail", "stud@example.com")
    page.fill("#sysAuthPassword", "secret12")
    page.click("#systemAuthModal .btn-primary")
    page.wait_for_timeout(1800)
    cls = page.evaluate("document.body.className")
    R.check("general login enters general space", "general-space" in cls, cls)

    # Pro user with a custom start page (the common cause of the flip)
    page.evaluate("state.isPro=true; state.startPage='PLAN'; saveState();")
    page.evaluate("initAppUI()")
    page.wait_for_timeout(300)
    cls = page.evaluate("document.body.className")
    R.check("initAppUI() does not yank a Pro user out of general space", "general-space" in cls, cls)

    page.reload()
    page.wait_for_timeout(2500)
    cls = page.evaluate("document.body.className")
    R.check("refresh in general space stays in general space", "general-space" in cls, cls)
    active = page.evaluate("state.activeSystem")
    R.check("state.activeSystem remains 'general' after refresh", active == "general", active)
    R.check("no JS page errors", not [e for e in errs if e.startswith("pageerror")], "; ".join(errs[:3]))
    b.close()

srv.stop()
sys.exit(0 if R.summary() else 1)
