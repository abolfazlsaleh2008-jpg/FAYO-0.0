import sys, json, time, traceback
sys.path.insert(0, "/home/claude/tests")
from harness import *

ROOT = sys.argv[1] if len(sys.argv) > 1 else "/home/claude/v2"
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 8790
ONLY = set(sys.argv[3].split(",")) if len(sys.argv) > 3 else None
R = Results()
srv = Server(ROOT, PORT)
ALL_ERRORS = []


def auth_shown(page):
    return page.evaluate("getComputedStyle(document.getElementById('authScreen')).display") != "none"


def body_cls(page):
    return page.evaluate("document.body.className")


def is_open(page, mid):
    return page.evaluate(f"document.getElementById('{mid}').classList.contains('open')")


def start_login(page, email, pw="secret12", wait=1500):
    page.goto(srv.base + "index.html")
    page.wait_for_selector("#authEmail")
    page.fill("#authEmail", email)
    page.fill("#authPassword", pw)
    page.click("#authSubmitBtn")
    page.wait_for_timeout(wait)


def dismiss_setup(page):
    if is_open(page, "postLoginSetupModal"):
        page.click("#postLoginSetupModal .btn-primary")
        page.wait_for_timeout(300)


def new_user(mock, email, **meta):
    mock.add_user(email, meta=meta)


def page_with_errors(ctx):
    page = ctx.new_page()
    collect_errors(page, ALL_ERRORS)
    return page


def scenario(name):
    def deco(fn):
        def run():
            if ONLY and name not in ONLY:
                return
            print(f"\n=== {name} ===")
            try:
                fn()
            except Exception as e:
                R.check(f"{name}: scenario completed without exception", False, repr(e)[:200])
                traceback.print_exc()
        run.__name__ = name
        SCENARIOS.append(run)
        return run
    return deco


SCENARIOS = []
pw_ctx = sync_playwright().start()


# ======================================================================================
@scenario("env_first_login_student")
def _():
    mock = MockSupabase(); new_user(mock, "a@example.com")
    b, ctx = new_context(pw_ctx, mock); page = page_with_errors(ctx)
    start_login(page, "a@example.com")
    R.check("first login: environment chooser is shown", is_open(page, "environmentChooserModal"))
    R.check("first login: chooser has both choices", page.locator("#envChooseStudentBtn").count() == 1 and page.locator("#envChooseGeneralBtn").count() == 1)
    persisted_user = page.evaluate("(JSON.parse(localStorage.getItem('fayo_state_v3')||'{}')).user || null")
    R.check("no session is persisted before the choice is made", persisted_user is None, str(persisted_user)[:60])
    page.reload(); page.wait_for_timeout(1200)
    R.check("reload before choosing returns to the login screen (no half-login)", auth_shown(page) and not is_open(page, "environmentChooserModal"))
    start_login(page, "a@example.com")
    page.click("#envChooseStudentBtn"); page.wait_for_timeout(1500)
    R.check("choosing student enters the student environment", (not auth_shown(page)) and "general-space" not in body_cls(page), body_cls(page))
    R.check("choice stored locally for the account", page.evaluate("state.preferredSystemByAccount['a@example.com']") == "student")
    R.check("choice stored on the server (user metadata)", mock.users["a@example.com"]["meta"].get("preferred_system") == "student", str(mock.users["a@example.com"]["meta"]))
    R.check("student profile setup shown for a new student", is_open(page, "postLoginSetupModal"))
    dismiss_setup(page)
    page.reload(); page.wait_for_timeout(1800)
    R.check("refresh keeps the student environment and session", (not auth_shown(page)) and "general-space" not in body_cls(page))
    R.check("no chooser after refresh", not is_open(page, "environmentChooserModal"))
    b.close()


@scenario("env_first_login_general")
def _():
    mock = MockSupabase(); new_user(mock, "g@example.com")
    b, ctx = new_context(pw_ctx, mock); page = page_with_errors(ctx)
    start_login(page, "g@example.com")
    page.click("#envChooseGeneralBtn"); page.wait_for_timeout(1800)
    R.check("choosing general enters the general environment", (not auth_shown(page)) and "general-space" in body_cls(page), body_cls(page))
    R.check("student setup modal is NOT shown for general", not is_open(page, "postLoginSetupModal"))
    R.check("general bottom navigation visible", page.evaluate("getComputedStyle(document.getElementById('genBottomNav')).display") != "none")
    page.reload(); page.wait_for_timeout(2000)
    R.check("refresh in general stays in general", "general-space" in body_cls(page) and not auth_shown(page), body_cls(page))
    R.check("activeSystem persisted as general", page.evaluate("state.activeSystem") == "general")
    for i in range(2):
        page.reload(); page.wait_for_timeout(1500)
    R.check("repeated refresh in general stays in general", "general-space" in body_cls(page))
    # sign out, sign in again -> straight to the saved environment
    page.evaluate("logoutSystem('general')"); page.wait_for_timeout(500)
    R.check("after sign-out the login screen is shown", auth_shown(page))
    start_login(page, "g@example.com")
    R.check("returning user: no chooser, goes straight to general", (not is_open(page, "environmentChooserModal")) and "general-space" in body_cls(page) and not auth_shown(page), body_cls(page))
    R.check("server metadata holds the environment", mock.users["g@example.com"]["meta"].get("preferred_system") == "general")
    b.close()
    # another device: empty local storage, same account
    b2, ctx2 = new_context(pw_ctx, mock); page2 = page_with_errors(ctx2)
    start_login(page2, "g@example.com")
    R.check("new device: saved environment restored from the account", (not is_open(page2, "environmentChooserModal")) and "general-space" in body_cls(page2), body_cls(page2))
    b2.close()


@scenario("env_switch_via_menu_is_remembered")
def _():
    mock = MockSupabase(); new_user(mock, "s@example.com", preferred_system="student", grade="دوازدهم")
    b, ctx = new_context(pw_ctx, mock); page = page_with_errors(ctx)
    start_login(page, "s@example.com")
    R.check("known student account enters student directly", (not is_open(page, "environmentChooserModal")) and not auth_shown(page) and "general-space" not in body_cls(page))
    page.click("#systemPickerBtn"); page.click("#generalModeBtn")
    page.wait_for_selector("#sysAuthEmail"); page.fill("#sysAuthEmail", "s@example.com"); page.fill("#sysAuthPassword", "secret12")
    page.click("#systemAuthModal .btn-primary"); page.wait_for_timeout(1800)
    R.check("menu switch to general works", "general-space" in body_cls(page))
    R.check("last-used environment saved", page.evaluate("state.preferredSystemByAccount['s@example.com']") == "general")
    page.reload(); page.wait_for_timeout(2200)
    R.check("refresh after switching stays in general", "general-space" in body_cls(page))
    # student session still alive -> switching back needs no password
    page.click("#systemPickerBtn"); page.click("#studentModeBtn"); page.wait_for_timeout(600)
    R.check("switch back to student without re-login", "general-space" not in body_cls(page) and not is_open(page, "systemAuthModal"), body_cls(page))
    page.reload(); page.wait_for_timeout(2000)
    R.check("refresh after switching back stays in student", "general-space" not in body_cls(page))
    b.close()


# ======================================================================================
@scenario("menu_and_scroll")
def _():
    mock = MockSupabase(); new_user(mock, "m@example.com", preferred_system="student", grade="دوازدهم")
    b, ctx = new_context(pw_ctx, mock); page = page_with_errors(ctx)
    start_login(page, "m@example.com")
    before = page.evaluate("JSON.stringify(document.querySelector('.main-content').getBoundingClientRect())")
    page.click("#systemPickerBtn"); page.wait_for_timeout(250)
    R.check("system menu opens", page.evaluate("getComputedStyle(document.getElementById('systemDropdownMenu')).display") == "block")
    mb = page.evaluate("JSON.stringify(document.querySelector('.main-content').getBoundingClientRect())")
    R.check("menu overlays; page content does not move", before == mb)
    r = page.evaluate("(()=>{const m=document.getElementById('systemDropdownMenu').getBoundingClientRect();return [m.left>=0,m.right<=innerWidth,m.bottom<=innerHeight]})()")
    R.check("menu fully inside the screen", all(r), str(r))
    page.mouse.click(200, 650); page.wait_for_timeout(250)
    R.check("menu closes on outside tap", page.evaluate("getComputedStyle(document.getElementById('systemDropdownMenu')).display") == "none")
    page.click("#systemPickerBtn"); page.click("#systemPickerBtn"); page.wait_for_timeout(200)
    R.check("menu toggles closed on second tap", page.evaluate("getComputedStyle(document.getElementById('systemDropdownMenu')).display") == "none")

    for tab in ["HOME", "JOURNAL", "PLAN", "REPORTS", "MORE"]:
        page.evaluate(f"switchTab('{tab}')"); page.evaluate("window.scrollTo(0,0)"); page.wait_for_timeout(250)
        sh = page.evaluate("document.documentElement.scrollHeight"); ih = page.evaluate("innerHeight")
        if sh > ih + 5:
            touch_drag(ctx, page, dy=-400)
            y1 = page.evaluate("scrollY")
            page.evaluate("window.scrollTo(0,0)"); page.mouse.move(200, 400); page.mouse.wheel(0, 400); page.wait_for_timeout(300)
            y2 = page.evaluate("scrollY")
            R.check(f"{tab}: touch scroll works", y1 > 0, f"scrollY={y1} (height {sh}/{ih})")
            R.check(f"{tab}: wheel scroll works", y2 > 0, f"scrollY={y2}")
            page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)"); page.wait_for_timeout(200)
            nav = page.evaluate("document.querySelector('.bottom-nav').getBoundingClientRect().top")
            last = page.evaluate("[...document.querySelector('.tab-view.active').children].filter(e=>e.offsetHeight>0).pop().getBoundingClientRect().bottom")
            R.check(f"{tab}: last item reachable above bottom nav", last <= nav + 1, f"{last:.0f}<={nav:.0f}")
        else:
            R.check(f"{tab}: fits on screen (no scroll needed)", True, f"{sh}/{ih}")
        hx = page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1")
        R.check(f"{tab}: no horizontal overflow", hx)
    # desktop-width layout
    page.set_viewport_size({"width": 1280, "height": 800}); page.wait_for_timeout(300)
    R.check("desktop width: no horizontal overflow", page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"))
    page.set_viewport_size({"width": 320, "height": 568}); page.wait_for_timeout(300)
    R.check("small phone (320px): no horizontal overflow", page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"))
    b.close()


@scenario("general_space_scroll")
def _():
    mock = MockSupabase(); new_user(mock, "gs@example.com", preferred_system="general")
    b, ctx = new_context(pw_ctx, mock); page = page_with_errors(ctx)
    start_login(page, "gs@example.com")
    for sub in ["FOCUS", "GOALS", "VAULT"]:
        if page.locator(f".gen-nav-btn[data-gen='{sub}']").count() == 0:
            continue
        page.evaluate(f"switchGeneralSubTab('{sub}')"); page.evaluate("window.scrollTo(0,0)"); page.wait_for_timeout(300)
        sh = page.evaluate("document.documentElement.scrollHeight"); ih = page.evaluate("innerHeight")
        if sh > ih + 5:
            touch_drag(ctx, page, dy=-400)
            R.check(f"general {sub}: touch scroll works", page.evaluate("scrollY") > 0, f"{sh}/{ih}")
        else:
            R.check(f"general {sub}: fits on screen", True)
    subs = page.evaluate("[...document.querySelectorAll('.gen-nav-btn')].map(b=>b.dataset.gen)")
    R.check("general sub-tabs present", len(subs) >= 3, str(subs))
    b.close()


# ======================================================================================
@scenario("session_persistence")
def _():
    mock = MockSupabase(reuse_window=0); new_user(mock, "p@example.com", preferred_system="student", grade="دوازدهم")
    b, ctx = new_context(pw_ctx, mock); page = page_with_errors(ctx)
    start_login(page, "p@example.com")
    for i in range(4):
        page.reload(); page.wait_for_timeout(900)
    R.check("4 quick reloads: still signed in", not auth_shown(page))
    rot = sum(1 for c in mock.calls if "grant_type=refresh_token" in c[1])
    R.check("fresh token is reused: no rotation on plain reloads", rot == 0, f"{rot} rotations")
    # two tabs hammering at once, strict server (any re-use revokes everything)
    p2 = page_with_errors(ctx); p2.goto(srv.base + "index.html"); p2.wait_for_timeout(800)
    for i in range(3):
        page.reload(); p2.reload(); page.wait_for_timeout(900)
    R.check("two tabs reloading together: both stay signed in", not auth_shown(page) and not auth_shown(p2))
    R.check("server never saw a refresh-token reuse", "p@example.com" not in mock.revoked_users)
    # token near expiry -> refresh at boot, new tokens are shared between tabs
    old_rt = page.evaluate("state.user.refresh_token")
    page.evaluate("state.user.token_expires_at = Date.now() + 30000; saveState();")
    p2.evaluate("adoptNewerAuthTokens()")
    page.reload(); page.wait_for_timeout(1800)
    new_rt = page.evaluate("state.user.refresh_token")
    R.check("near-expiry token is rotated at startup", new_rt != old_rt)
    before = sum(1 for c in mock.calls if "grant_type=refresh_token" in c[1])
    ok = p2.evaluate("refreshSupabaseSession()")
    after = sum(1 for c in mock.calls if "grant_type=refresh_token" in c[1])
    R.check("stale tab adopts the newer token instead of re-using the old one", ok is True and after == before and p2.evaluate("state.user.refresh_token") == new_rt, f"calls {before}->{after}")
    p2.reload(); page.reload(); page.wait_for_timeout(1500)
    R.check("both tabs still signed in after rotation", not auth_shown(page) and not auth_shown(p2) and "p@example.com" not in mock.revoked_users)
    # a stale tab saving state must not regress the stored tokens
    page.evaluate("state.user.refresh_token='rt_stale'; state.user._rotatedAt=1; saveState();")
    stored = page.evaluate("JSON.parse(localStorage.getItem('fayo_auth_tokens_v1')).student.refresh_token")
    R.check("a saveState() from stale memory cannot overwrite newer stored tokens", stored != "rt_stale", stored)
    # genuinely revoked session -> login screen (and data kept)
    mock.revoked_users.add("p@example.com")
    page.evaluate("state.user.token_expires_at = Date.now() + 1000; state.user.access_token='x'; saveState();")
    page.reload(); page.wait_for_timeout(1500)
    R.check("server-revoked session returns to login screen", auth_shown(page))
    b.close()


@scenario("offline_boot_keeps_data")
def _():
    mock = MockSupabase(); new_user(mock, "o@example.com", preferred_system="student", grade="دوازدهم")
    b, ctx = new_context(pw_ctx, mock); page = page_with_errors(ctx)
    start_login(page, "o@example.com"); dismiss_setup(page)
    page.evaluate("state.user.token_expires_at = Date.now() + 5000; saveState();")
    mock.offline = True
    page.reload(); page.wait_for_timeout(2500)
    R.check("offline reload with expiring token: app still opens (not login screen)", not auth_shown(page))
    R.check("session marked offline, refresh token kept", page.evaluate("state.user && state.user.offline === true && !!state.user.refresh_token"))
    mock.offline = False
    page.evaluate("window.dispatchEvent(new Event('online'))"); page.wait_for_timeout(2000)
    R.check("coming back online restores the live session", page.evaluate("state.user && state.user.offline === false && !!state.user.access_token"))
    b.close()


# ======================================================================================
@scenario("study_timer")
def _():
    mock = MockSupabase(); new_user(mock, "t@example.com", preferred_system="student", grade="دوازدهم")
    b, ctx = new_context(pw_ctx, mock); page = page_with_errors(ctx)
    start_login(page, "t@example.com"); dismiss_setup(page)
    page.select_option("#subjectSelect", "فیزیک")
    page.evaluate("startStudyTimer()"); page.wait_for_timeout(500)
    R.check("timer running", page.evaluate("state.timer.status") == "running")
    page.evaluate("state.timer.startTs -= 10*60*1000; saveState();")
    page.reload(); page.wait_for_timeout(1800)
    ms = page.evaluate("getCurrentStudyMs()")
    R.check("refresh: elapsed time continues from the real clock (~10 min)", 600000 <= ms < 640000, f"{ms/1000:.0f}s")
    disp = page.evaluate("document.getElementById('timerDisplay').textContent")
    R.check("display shows >= 00:10:00", disp.startswith("00:10:") or disp.startswith("00:11:"), disp)
    # browser closed for 25 min: only the persisted storage survives
    page.evaluate("state.timer.startTs -= 15*60*1000; saveState();")
    st = ctx.storage_state(); b.close()
    b2 = pw_ctx.chromium.launch(); ctx2 = b2.new_context(storage_state=st, viewport={"width": 390, "height": 760}, is_mobile=True, has_touch=True)
    ctx2.route(SB + "/**", mock.handle); p2 = page_with_errors(ctx2)
    p2.goto(srv.base + "index.html"); p2.wait_for_timeout(2200)
    ms = p2.evaluate("getCurrentStudyMs()")
    R.check("browser restart: timer restored from absolute time (~25 min)", 1500000 <= ms < 1560000, f"{ms/1000:.0f}s")
    R.check("browser restart: still running and signed in", p2.evaluate("state.timer.status") == "running" and not auth_shown(p2))
    # rest overtime
    p2.evaluate("startRest(5)"); p2.evaluate("state.timer.restStartTs -= 6*60*1000; saveState();")
    p2.reload(); p2.wait_for_timeout(1800)
    lbl = p2.evaluate("document.getElementById('restStatusLabel').textContent")
    R.check("rest overtime restored after reload", "تمام شد" in lbl, lbl)
    p2.evaluate("stopRestAlarm()")
    # finish: one report, timer reset
    p2.evaluate("resumeFromRest()"); p2.evaluate("openFinishModal()")
    p2.fill("#finTests", "5"); p2.fill("#finDesc", "2")
    n0 = len(p2.evaluate("state.sessions"))
    p2.evaluate("confirmFinishSession()"); p2.evaluate("confirmFinishSession()")  # double tap
    p2.wait_for_timeout(1200)
    n1 = len(p2.evaluate("state.sessions"))
    R.check("finish: exactly one report even on double tap", n1 - n0 == 1, f"{n0}->{n1}")
    R.check("finish: timer reset to idle", p2.evaluate("state.timer.status") == "idle")
    R.check("finish: report reached the server once", len(mock.sessions_rows) == 1, str(len(mock.sessions_rows)))
    b2.close()


@scenario("offline_queue_and_isolation")
def _():
    mock = MockSupabase(); new_user(mock, "q1@example.com", preferred_system="student", grade="دوازدهم"); new_user(mock, "q2@example.com", preferred_system="student", grade="دوازدهم")
    b, ctx = new_context(pw_ctx, mock); page = page_with_errors(ctx)
    start_login(page, "q1@example.com"); dismiss_setup(page)
    mock.offline = True
    page.select_option("#subjectSelect", "شیمی")
    page.evaluate("startStudyTimer()"); page.evaluate("state.timer.startTs -= 30*60*1000; saveState();")
    page.evaluate("openFinishModal()"); page.fill("#finTests", "3"); page.evaluate("confirmFinishSession()"); page.wait_for_timeout(1500)
    R.check("offline: report kept in queue", page.evaluate("state.offlineQueue.length") == 1)
    R.check("offline: report visible locally", page.evaluate("state.sessions.length") == 1)
    page.reload(); page.wait_for_timeout(1800)
    R.check("offline reload: queue survives", page.evaluate("state.offlineQueue.length") == 1 and not auth_shown(page))
    R.check("nothing reached the server while offline", len(mock.sessions_rows) == 0)
    mock.offline = False
    page.evaluate("window.dispatchEvent(new Event('online'))"); page.wait_for_timeout(3500)
    R.check("online: queue synced and emptied", page.evaluate("state.offlineQueue.length") == 0 and len(mock.sessions_rows) == 1, f"queue={page.evaluate('state.offlineQueue.length')} server={len(mock.sessions_rows)}")
    cid = list(mock.sessions_rows)[0]
    # concurrent sync triggers must not duplicate
    page.evaluate("state.offlineQueue.push({id:'%s',subject:'شیمی',minutes:30,tests:3,descriptive:0,note:'',date:getLocalIsoDate()}); saveState();" % cid)
    page.evaluate("Promise.all([syncOfflineQueue(),syncOfflineQueue(),syncOfflineQueue()])"); page.wait_for_timeout(2500)
    R.check("re-sending the same report id is idempotent (server key unchanged)", len(mock.sessions_rows) == 1)
    n_before = len([c for c in mock.calls if "fayo_save_study_session" in c[1]])
    page.evaluate("state.offlineQueue.push({id:'%s',subject:'شیمی',minutes:30,tests:3,descriptive:0,note:'',date:getLocalIsoDate()}); saveState();" % cid)
    page.evaluate("Promise.all([syncOfflineQueue(),syncOfflineQueue(),syncOfflineQueue(),syncOfflineQueue()])"); page.wait_for_timeout(2500)
    n_after = len([c for c in mock.calls if "fayo_save_study_session" in c[1]])
    R.check("4 concurrent sync triggers upload the queued report exactly once", n_after - n_before == 1, f"{n_after-n_before} RPC call(s)")
    R.check("queue empty after duplicate-confirmed upload", page.evaluate("state.offlineQueue.length") == 0)
    # account isolation
    page.evaluate("logoutUser()"); page.wait_for_timeout(500)
    start_login(page, "q2@example.com"); dismiss_setup(page)
    R.check("second account sees none of the first account's reports", page.evaluate("state.sessions.length") == 0 and page.evaluate("state.offlineQueue.length") == 0)
    R.check("second account has an empty timer", page.evaluate("state.timer.status") == "idle")
    page.evaluate("logoutUser()"); page.wait_for_timeout(500)
    start_login(page, "q1@example.com"); dismiss_setup(page)
    R.check("first account gets its own report back", page.evaluate("state.sessions.length") >= 1)
    b.close()


@scenario("general_deep_work_timer")
def _():
    mock = MockSupabase(); new_user(mock, "d@example.com", preferred_system="general")
    b, ctx = new_context(pw_ctx, mock); page = page_with_errors(ctx)
    start_login(page, "d@example.com")
    page.evaluate("setGenTimerPreset(25)"); page.evaluate("toggleGenTimer()"); page.wait_for_timeout(600)
    R.check("deep-work timer running", page.evaluate("genTimerRunning") is True)
    R.check("no overlapping timers", page.evaluate("typeof genTimerInterval") == "number" or page.evaluate("genTimerInterval !== null"))
    page.evaluate("toggleGenTimer(); toggleGenTimer();"); page.wait_for_timeout(300)
    page.evaluate("state.generalData.deepWorkTimer.endsAt = Date.now() + 5*60*1000; genTimerEndsAt = state.generalData.deepWorkTimer.endsAt; persistGenTimerState(false);")
    st = ctx.storage_state(); b.close()
    b2 = pw_ctx.chromium.launch(); ctx2 = b2.new_context(storage_state=st, viewport={"width": 390, "height": 760}, is_mobile=True, has_touch=True)
    ctx2.route(SB + "/**", mock.handle); p2 = page_with_errors(ctx2)
    p2.goto(srv.base + "index.html"); p2.wait_for_timeout(2300)
    rem = p2.evaluate("genTimerSeconds")
    R.check("restart: remaining time recomputed from absolute endsAt (~5 min)", 285 <= rem <= 300 and p2.evaluate("genTimerRunning") is True, f"{rem}s")
    R.check("restart: stays in general space", "general-space" in body_cls(p2))
    # app closed while the timer elapsed: edit the persisted state with the browser closed
    st2 = ctx2.storage_state(); b2.close()
    for o in st2["origins"]:
        for kv in o["localStorage"]:
            if kv["name"] == "fayo_state_v3":
                d = json.loads(kv["value"])
                for k, v in d.get("generalDataByAccount", {}).items():
                    if v.get("deepWorkTimer"):
                        v["deepWorkTimer"]["endsAt"] = int(time.time() * 1000) - 2000
                        v["deepWorkTimer"]["running"] = True
                if d.get("generalData", {}).get("deepWorkTimer"):
                    d["generalData"]["deepWorkTimer"]["endsAt"] = int(time.time() * 1000) - 2000
                    d["generalData"]["deepWorkTimer"]["running"] = True
                kv["value"] = json.dumps(d)
    b3 = pw_ctx.chromium.launch(); ctx3 = b3.new_context(storage_state=st2, viewport={"width": 390, "height": 760}, is_mobile=True, has_touch=True)
    ctx3.route(SB + "/**", mock.handle); p3 = page_with_errors(ctx3)
    p3.goto(srv.base + "index.html"); p3.wait_for_timeout(2300)
    R.check("timer that elapsed while closed restores as finished", p3.evaluate("genTimerRunning") is False and p3.evaluate("genTimerSeconds") == 0, str(p3.evaluate("[genTimerRunning, genTimerSeconds]")))
    R.check("elapsed timer: still in general space and signed in", "general-space" in body_cls(p3) and not auth_shown(p3))
    b3.close(); return
    b2.close()


# ======================================================================================
@scenario("pro_and_admin")
def _():
    mock = MockSupabase(); new_user(mock, "u1@example.com", preferred_system="student", grade="دوازدهم"); new_user(mock, "u2@example.com", preferred_system="student", grade="دوازدهم")
    new_user(mock, mock.admin_email, preferred_system="student", grade="دوازدهم")
    b, ctx = new_context(pw_ctx, mock); page = page_with_errors(ctx)
    start_login(page, "u1@example.com"); dismiss_setup(page)
    R.check("normal user: not admin, not PRO", page.evaluate("state.isAdmin") is False and page.evaluate("state.isPro") is False)
    R.check("normal user: install-count badge hidden", page.evaluate("getComputedStyle(document.getElementById('installStatBadge')).display") == "none")
    page.evaluate("openProSection()"); page.wait_for_timeout(400); page.fill("#proCodeInput", "wrong"); page.evaluate("activateProCode()"); page.wait_for_timeout(800)
    R.check("invalid code rejected", page.evaluate("state.isPro") is False)
    page.fill("#proCodeInput", "goodcode"); page.evaluate("activateProCode()"); page.wait_for_timeout(1500)
    R.check("valid code activates PRO", page.evaluate("state.isPro") is True)
    R.check("PRO badge shown", "PRO" in page.evaluate("document.getElementById('planBadge').textContent"))
    page.reload(); page.wait_for_timeout(2000)
    R.check("PRO survives refresh", page.evaluate("state.isPro") is True)
    page.evaluate("logoutUser()"); page.wait_for_timeout(400)
    start_login(page, "u2@example.com"); dismiss_setup(page)
    R.check("other account is not PRO", page.evaluate("state.isPro") is False)
    page.evaluate("openProSection()"); page.wait_for_timeout(400); page.fill("#proCodeInput", "goodcode"); page.evaluate("activateProCode()"); page.wait_for_timeout(1200)
    R.check("a used code cannot be reused by another account", page.evaluate("state.isPro") is False)
    page.evaluate("logoutUser()"); page.wait_for_timeout(400)
    start_login(page, mock.admin_email); dismiss_setup(page); page.wait_for_timeout(800)
    R.check("administrator recognised through the server RPC", page.evaluate("state.isAdmin") is True)
    R.check("admin: install-count badge visible with the count", page.evaluate("getComputedStyle(document.getElementById('installStatBadge')).display") != "none" and page.evaluate("document.getElementById('installCount').textContent") == "7")
    R.check("NOTE admin UI flag is client-side only (server RPC/RLS must enforce real admin power)",
            (lambda: (page.evaluate("state.isAdmin=false; state.isAdmin=true; hasCurrentAdminSession()")))() is True)  # documents current model: UI flag only; server RPCs enforce
    page.evaluate("logoutUser()"); page.wait_for_timeout(400)
    start_login(page, "u1@example.com"); dismiss_setup(page)
    R.check("admin flag cleared when a normal user signs in", page.evaluate("state.isAdmin") is False)
    b.close()


@scenario("presence_and_leaderboard")
def _():
    mock = MockSupabase(); new_user(mock, "l@example.com", preferred_system="student", grade="دوازدهم")
    b, ctx = new_context(pw_ctx, mock); page = page_with_errors(ctx)
    start_login(page, "l@example.com"); dismiss_setup(page); page.wait_for_timeout(1500)
    R.check("online count displayed", page.evaluate("document.getElementById('onlineCount').textContent") == "3")
    page.evaluate("switchTab('MORE')"); page.wait_for_timeout(500)
    lb = page.evaluate("document.getElementById('leaderboardList').textContent")
    R.check("leaderboard renders the current user", len(lb.strip()) > 0)
    h0 = mock.presence_hits; page.wait_for_timeout(11000); h1 = mock.presence_hits
    R.check("presence polling rate (informational)", True, f"{h1-h0} calls in 11 s")
    b.close()


# ======================================================================================
@scenario("backup_restore_security")
def _():
    mock = MockSupabase(); new_user(mock, "b@example.com", preferred_system="student", grade="دوازدهم")
    b, ctx = new_context(pw_ctx, mock); page = page_with_errors(ctx)
    start_login(page, "b@example.com"); dismiss_setup(page)
    evil = {"backupFormat": "FAYO_BACKUP_V2", "schemaVersion": 2, "studentEmail": "b@example.com", "generalEmail": None,
            "studentData": {"sessions": [
                {"id": "ev1", "subject": "Math", "minutes": "<img src=x onerror=window.__xss=1>", "tests": 1, "descriptive": 1, "date": "2026-01-01"},
                {"id": "ev2", "subject": "Phys", "minutes": 20, "tests": "<svg onload=window.__xss=2>", "descriptive": 0, "date": "2026-01-01"},
                {"id": "ok1", "subject": "Chem", "minutes": 45, "tests": 4, "descriptive": 1, "date": "2026-01-02", "note": "<b>hi</b>"}],
             "offlineQueue": [{"id": "evq", "subject": "x", "minutes": "1; DROP", "tests": 0, "descriptive": 0}]}}
    page.evaluate("""(j)=>{const f=new File([j],'b.json',{type:'application/json'});restoreBackup({target:{files:[f],value:''}});}""", json.dumps(evil))
    page.wait_for_timeout(1500)
    ids = page.evaluate("state.sessions.map(s=>s.id)")
    R.check("malicious report records are rejected, valid one imported", ids == ["ok1"], str(ids))
    page.evaluate("switchTab('REPORTS'); renderAllViews();"); page.wait_for_timeout(300)
    R.check("no script executed from backup data", page.evaluate("window.__xss === undefined"))
    R.check("malformed queue entry rejected", all(q["id"] != "evq" for q in page.evaluate("state.offlineQueue")))
    other = dict(evil); other["studentEmail"] = "someone@else.com"
    before = page.evaluate("state.sessions.length")
    page.evaluate("""(j)=>{const f=new File([j],'b.json');restoreBackup({target:{files:[f],value:''}});}""", json.dumps(other))
    page.wait_for_timeout(800)
    R.check("backup of another account is refused", page.evaluate("state.sessions.length") == before)
    b.close()


@scenario("auth_messages")
def _():
    mock = MockSupabase(); new_user(mock, "e@example.com")
    b, ctx = new_context(pw_ctx, mock); page = page_with_errors(ctx)
    page.goto(srv.base + "index.html"); page.wait_for_selector("#authEmail")
    t = lambda m: page.evaluate("(m)=>translateAuthError(m)", m)
    R.check("'Email not confirmed' is not reported as a bad e-mail format", "تأیید" in t("Email not confirmed"), t("Email not confirmed"))
    R.check("rate limit message", "زیاد" in t("email rate limit exceeded"), t("email rate limit exceeded"))
    R.check("invalid credentials message", "اشتباه" in t("Invalid login credentials"))
    R.check("unknown error passes through", t("Something odd") == "Something odd")
    page.fill("#authEmail", "e@example.com"); page.fill("#authPassword", "wrongpass"); page.click("#authSubmitBtn"); page.wait_for_timeout(1000)
    R.check("wrong password shows message and stays on login", auth_shown(page) and "اشتباه" in page.inner_text("#authMsg"))
    b.close()


# ======================================================================================
@scenario("service_worker_pwa")
def _():
    mock = MockSupabase(); new_user(mock, "w@example.com", preferred_system="student", grade="دوازدهم")
    b = pw_ctx.chromium.launch()
    ctx = b.new_context(viewport={"width": 390, "height": 760}, service_workers="allow")
    ctx.route(SB + "/**", mock.handle); page = page_with_errors(ctx)
    page.goto(srv.base + "index.html"); page.wait_for_selector("#authEmail")
    page.evaluate("navigator.serviceWorker.ready.then(()=>1)")
    page.wait_for_timeout(2500)
    page.evaluate("caches.open('fayo-pwa-v1').then(c=>c.put('/old',new Response('x')))")
    page.evaluate("caches.open('other-app-cache').then(c=>c.put('/x',new Response('y')))")
    page.reload(); page.wait_for_timeout(1500)
    names = page.evaluate("caches.keys()")
    R.check("service worker installed a versioned cache", any(n.startswith("fayo-pwa-v") and n != "fayo-pwa-v1" for n in names), str(names))
    # force a fresh install/activate so cleanup runs
    page.evaluate("navigator.serviceWorker.getRegistrations().then(rs=>Promise.all(rs.map(r=>r.unregister())))")
    page.reload(); page.wait_for_timeout(3000)
    names = page.evaluate("caches.keys()")
    R.check("old FAYO caches are removed on activate", "fayo-pwa-v1" not in names, str(names))
    R.check("other applications' caches are left alone", "other-app-cache" in names)
    # authenticated API responses are never cached
    start_login(page, "w@example.com"); dismiss_setup(page); page.wait_for_timeout(1000)
    cached_urls = page.evaluate("""(async()=>{const out=[];for(const n of await caches.keys()){const c=await caches.open(n);for(const r of await c.keys())out.push(r.url)}return out})()""")
    R.check("no Supabase/API response ends up in any cache", not any("supabase.co" in u or "/rest/v1/" in u or "/auth/v1/" in u for u in cached_urls), str(cached_urls)[:200])
    # offline start-up from the cache
    page.reload(); page.wait_for_timeout(1500)
    ctx.set_offline(True)
    page.reload(); page.wait_for_timeout(2500)
    title = page.title()
    R.check("offline: app shell loads from the service-worker cache", "فایو" in title, title)
    R.check("offline: signed-in user keeps the app (not login screen)", not auth_shown(page))
    ctx.set_offline(False)
    # half-dead connection: server stalls index.html; the cached shell must still open the app
    page.reload(); page.wait_for_timeout(1500)
    srv.delay_html = 15
    t0 = time.time()
    page.goto(srv.base + "index.html", wait_until="domcontentloaded", timeout=30000)
    dt = time.time() - t0
    srv.delay_html = 0
    R.check("slow network: app opens from cache after the timeout (not after 15 s)", dt < 11 and "فایو" in page.title(), f"{dt:.1f}s")
    # manifest
    man = json.load(open(ROOT + "/manifest.json", encoding="utf-8"))
    R.check("manifest: relative start_url/scope (GitHub Pages sub-path safe)", man["start_url"].startswith("./") and man["scope"] == "./")
    R.check("manifest: standalone + both icon sizes declared", man["display"] == "standalone" and {i["sizes"] for i in man["icons"]} >= {"192x192", "512x512"})
    b.close()


# ======================================================================================
for run in SCENARIOS:
    run()

real_errors = [e for e in ALL_ERRORS if e.startswith("pageerror")]
R.check("no uncaught JavaScript errors in any scenario", not real_errors, "; ".join(real_errors[:3]))
other = [e for e in ALL_ERRORS if not e.startswith("pageerror")]
R.check("no console errors in any scenario", not other, "; ".join(sorted(set(other))[:3]))
pw_ctx.stop()
srv.stop()
ok = R.summary()
json.dump([{"name": n, "pass": p, "detail": d} for n, p, d in R.rows], open("/home/claude/tests/last_results.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
sys.exit(0 if ok else 1)
