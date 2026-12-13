import re, sys, io

SRC = "/home/claude/v2/index.html"
src = open(SRC, encoding="utf-8").read()
log = []


def rep(old, new, count=1, label=""):
    global src
    n = src.count(old)
    assert n == count, f"[{label}] expected {count} match(es), found {n} for: {old[:90]!r}"
    src = src.replace(old, new)
    log.append(f"OK  {label} ({n}x)")


def rep_re(pattern, new, count, label):
    global src
    ms = re.findall(pattern, src)
    assert len(ms) == count, f"[{label}] expected {count} regex match(es), found {len(ms)}"
    src = re.sub(pattern, new, src)
    log.append(f"OK  {label} ({len(ms)}x)")


# ---------------------------------------------------------------- version
rep("const APP_VERSION = '0.4.1';", "const APP_VERSION = '0.4.2';", label="version")
rep("const APP_BUILD = 5;", "const APP_BUILD = 6;", label="build")

# ---------------------------------------------------------------- 1. SCROLL (CSS)
rep(
    "  html, body { margin: 0; padding: 0; background: var(--bg); color: var(--text); min-height: 100%; overflow-x: hidden; overscroll-behavior-y: none; }\n",
    "  /* Scrolling fix: only <html> clips horizontal overflow. When both <html> and <body>\n"
    "     were overflow-x:hidden, <body> became a second scroll container and, together with\n"
    "     overscroll-behavior:none/contain, swallowed touch and wheel scrolling. */\n"
    "  html { margin: 0; padding: 0; background: var(--bg); color: var(--text); min-height: 100%; overflow-x: hidden; overscroll-behavior-y: none; }\n"
    "  body { margin: 0; padding: 0; background: var(--bg); color: var(--text); min-height: 100%; }\n",
    label="css html/body scroll")
rep(
    "    padding: 10px 14px 96px;\n    overflow-y: auto;\n    overscroll-behavior-y: contain;\n    -webkit-overflow-scrolling: touch;\n  }",
    "    padding: 10px 14px 96px;\n    /* The page (document) is the scroller; an inner overflow container with\n       overscroll-behavior:contain blocked scroll chaining to it. */\n  }",
    label="css main-content scroll")

# ---------------------------------------------------------------- 2. SESSION PERSISTENCE
rep(
    "function persistStateSnapshot() {\n"
    "  const snapshot = JSON.parse(JSON.stringify(state));\n"
    "  if (snapshot.user && typeof snapshot.user === 'object') delete snapshot.user.access_token;\n"
    "  if (snapshot.generalAuth && typeof snapshot.generalAuth === 'object') delete snapshot.generalAuth.access_token;\n"
    "  localStorage.setItem('fayo_state_v3', JSON.stringify(snapshot));\n"
    "}\n",
    r"""// ---- Auth token store -------------------------------------------------------
// Supabase refresh tokens rotate (single use). Rotating on every page load, or
// letting a stale tab overwrite newer tokens, makes the next start fail with
// "refresh token already used" and sends the user back to the login screen.
// The newest tokens of each workspace are therefore kept in one small key that
// every tab reads before it saves or refreshes.
const AUTH_TOKENS_KEY = 'fayo_auth_tokens_v1';

function readAuthTokens() {
  try {
    const parsed = JSON.parse(localStorage.getItem(AUTH_TOKENS_KEY) || '{}');
    return parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? parsed : {};
  } catch (_) { return {}; }
}

function publishAuthTokens() {
  try {
    const out = {};
    [['student', state.user], ['general', state.generalAuth]].forEach(([kind, s]) => {
      if (s && typeof s === 'object' && s.id && s.email && s.refresh_token) {
        out[kind] = {
          id: String(s.id),
          email: String(s.email).toLowerCase().trim(),
          access_token: s.access_token || '',
          refresh_token: s.refresh_token,
          token_expires_at: Number(s.token_expires_at) || 0,
          rotatedAt: Number(s._rotatedAt) || 0
        };
      }
    });
    localStorage.setItem(AUTH_TOKENS_KEY, JSON.stringify(out));
  } catch (_) {}
}

// Adopt tokens written by another tab/window of the same account when they are newer.
function adoptNewerAuthTokens() {
  const stored = readAuthTokens();
  [['student', state.user], ['general', state.generalAuth]].forEach(([kind, s]) => {
    const r = stored[kind];
    if (!s || !r || typeof s !== 'object') return;
    if (String(r.id || '') !== String(s.id || '') ||
        String(r.email || '').toLowerCase().trim() !== String(s.email || '').toLowerCase().trim()) return;
    if (!r.refresh_token || !(Number(r.rotatedAt) > (Number(s._rotatedAt) || 0))) return;
    s.access_token = r.access_token || s.access_token;
    s.refresh_token = r.refresh_token;
    s.token_expires_at = Number(r.token_expires_at) || s.token_expires_at;
    s._rotatedAt = Number(r.rotatedAt);
    if (s.access_token) s.offline = false;
  });
}

function persistStateSnapshot() {
  adoptNewerAuthTokens();
  localStorage.setItem('fayo_state_v3', JSON.stringify(state));
  publishAuthTokens();
}
""",
    label="persistStateSnapshot + token store")
rep("  // Strip any legacy persisted access token immediately on startup.\n  try { persistStateSnapshot(); } catch (_) {}",
    "  // Normalise the stored snapshot (and publish the auth tokens) on startup.\n  try { persistStateSnapshot(); } catch (_) {}",
    label="loadState comment")

# _rotatedAt on every successful token refresh
rep("    session.token_expires_at = Date.now() + (Number(data.expires_in || 3600) * 1000);\n    session.offline = false;",
    "    session.token_expires_at = Date.now() + (Number(data.expires_in || 3600) * 1000);\n    session._rotatedAt = Date.now();\n    session.offline = false;",
    count=2, label="_rotatedAt on refresh")
# ... and on every login
# refresh wrappers: cross-tab lock + fast path
rep(
    "function refreshGeneralSupabaseSession() {\n  if (generalRefreshPromise) return generalRefreshPromise;\n  generalRefreshPromise = performRefreshGeneralSupabaseSession().finally(() => {",
    r"""// Serialise refreshes across tabs (Web Locks) and skip the network entirely when a
// token that is still comfortably valid is already available (our own, or one that
// another tab has just stored).
async function withAuthRefreshLock(kind, performFn) {
  const run = async () => {
    adoptNewerAuthTokens();
    const s = kind === 'general' ? state.generalAuth : state.user;
    if (s && s.access_token && s.refresh_token && !s.offline &&
        Number(s.token_expires_at) - Date.now() > 120000) {
      scheduleAuthRefresh(kind);
      return true;
    }
    return performFn();
  };
  if (typeof navigator !== 'undefined' && navigator.locks && typeof navigator.locks.request === 'function') {
    let started = false;
    try {
      return await navigator.locks.request('fayo-auth-refresh-' + kind, async () => { started = true; return run(); });
    } catch (err) {
      if (started) return false;
    }
  }
  return run();
}

function refreshGeneralSupabaseSession() {
  if (generalRefreshPromise) return generalRefreshPromise;
  generalRefreshPromise = withAuthRefreshLock('general', performRefreshGeneralSupabaseSession).finally(() => {""",
    label="general refresh lock")
rep(
    "function refreshSupabaseSession() {\n  if (studentRefreshPromise) return studentRefreshPromise;\n  studentRefreshPromise = performRefreshSupabaseSession().finally(() => {",
    "function refreshSupabaseSession() {\n  if (studentRefreshPromise) return studentRefreshPromise;\n  studentRefreshPromise = withAuthRefreshLock('student', performRefreshSupabaseSession).finally(() => {",
    label="student refresh lock")

# ---------------------------------------------------------------- 3. ENVIRONMENT CHOICE
# state field
rep("  pendingStudyDeletesByAccount: {},\n  activeSystem: 'student',",
    "  pendingStudyDeletesByAccount: {},\n  preferredSystemByAccount: {},\n  activeSystem: 'student',",
    label="state.preferredSystemByAccount")
rep("        generalDataAccountEmail: String(parsed.generalDataAccountEmail || '')\n      };",
    "        generalDataAccountEmail: String(parsed.generalDataAccountEmail || ''),\n"
    "        preferredSystemByAccount: parsed.preferredSystemByAccount && typeof parsed.preferredSystemByAccount === 'object' && !Array.isArray(parsed.preferredSystemByAccount) ? parsed.preferredSystemByAccount : {}\n      };",
    label="loadState preferredSystemByAccount")

# main-login branch: ask once, then enter the chosen environment directly
rep(
    "      const isNewSetup = (authMode === 'register' || !u.user_metadata?.grade);\n"
    "      completeLogin({\n"
    "        id: u.id,\n"
    "        email: returnedEmail,\n"
    "        name: u.user_metadata?.full_name || name,\n"
    "        avatar: u.user_metadata?.avatar || '🎓',\n"
    "        grade: u.user_metadata?.grade || 'دوازدهم',\n"
    "        major: u.user_metadata?.major || 'تجربی',\n"
    "        access_token: res.data.access_token,\n"
    "        refresh_token: res.data.refresh_token || '',\n"
    "        token_expires_at: Date.now() + (Number(res.data.expires_in || 3600) * 1000),\n"
    "        offline: false\n"
    "      }, isNewSetup);\n"
    "      return;\n",
    "      const isNewSetup = (authMode === 'register' || !u.user_metadata?.grade);\n"
    "      const loggedInUser = {\n"
    "        id: u.id,\n"
    "        email: returnedEmail,\n"
    "        name: u.user_metadata?.full_name || name,\n"
    "        avatar: u.user_metadata?.avatar || '🎓',\n"
    "        grade: u.user_metadata?.grade || 'دوازدهم',\n"
    "        major: u.user_metadata?.major || 'تجربی',\n"
    "        access_token: res.data.access_token,\n"
    "        refresh_token: res.data.refresh_token || '',\n"
    "        token_expires_at: Date.now() + (Number(res.data.expires_in || 3600) * 1000),\n"
    "        _rotatedAt: Date.now(),\n"
    "        offline: false\n"
    "      };\n"
    "      // Known account: go straight to its saved environment. First sign-in of an\n"
    "      // account (no saved choice anywhere): ask once which environment to use.\n"
    "      const savedSystem = getPreferredSystem(returnedEmail, u.user_metadata);\n"
    "      if (savedSystem) {\n"
    "        enterEnvironmentAfterLogin(savedSystem, loggedInUser, isNewSetup);\n"
    "      } else {\n"
    "        pendingEnvLogin = { user: loggedInUser, isNewSetup };\n"
    "        msgEl.textContent = '';\n"
    "        document.getElementById('environmentChooserModal').classList.add('open');\n"
    "      }\n"
    "      return;\n",
    label="handleAuthSubmit env choice")
rep("  const attemptId = ++authSubmitSeq;\n  authSubmitInFlight = true;",
    "  pendingEnvLogin = null;\n  const attemptId = ++authSubmitSeq;\n  authSubmitInFlight = true;",
    label="reset pendingEnvLogin per attempt")

# modal login paths also stamp _rotatedAt
rep("token_expires_at: Date.now() + (Number(loginRes.data.expires_in || 3600) * 1000), offline: isOfflineAuth };",
    "token_expires_at: Date.now() + (Number(loginRes.data.expires_in || 3600) * 1000), _rotatedAt: Date.now(), offline: isOfflineAuth };",
    label="general modal login _rotatedAt")
rep("      token_expires_at: Date.now() + (Number(loginRes.data.expires_in || 3600) * 1000),\n      offline: false\n    };\n    state.isAdmin = false;",
    "      token_expires_at: Date.now() + (Number(loginRes.data.expires_in || 3600) * 1000),\n      _rotatedAt: Date.now(),\n      offline: false\n    };\n    state.isAdmin = false;",
    label="student modal login _rotatedAt")

# environment helpers (placed right before the system auth modal helpers)
rep(
    "let pendingSystemTarget = null;\n",
    r"""// ==================== ENVIRONMENT (SYSTEM) PREFERENCE ====================
// Each account remembers its environment ('student' | 'general'): locally, and in
// the Supabase user metadata so it also follows the account to other devices.
let pendingEnvLogin = null;

function normalizeSystemName(value) {
  return value === 'general' || value === 'student' ? value : '';
}

function getPreferredSystem(email, meta) {
  const key = String(email || '').toLowerCase().trim();
  const local = normalizeSystemName((state.preferredSystemByAccount || {})[key]);
  return local || normalizeSystemName(meta && meta.preferred_system);
}

function savePreferredSystem(email, system, accessToken) {
  const key = String(email || '').toLowerCase().trim();
  const value = normalizeSystemName(system);
  if (!key || !value) return;
  if (!state.preferredSystemByAccount || typeof state.preferredSystemByAccount !== 'object') state.preferredSystemByAccount = {};
  const changed = state.preferredSystemByAccount[key] !== value;
  state.preferredSystemByAccount[key] = value;
  if (changed) saveState();
  if (changed && accessToken) {
    // Best effort: a failure here only means the choice stays local to this device.
    sbFetch('/auth/v1/user', {
      method: 'PUT',
      headers: { 'Authorization': 'Bearer ' + accessToken },
      body: JSON.stringify({ data: { preferred_system: value } })
    }, 8000, 'public').catch(() => {});
  }
}

function rememberActiveSystemPreference(system) {
  const session = system === 'general' ? state.generalAuth : state.user;
  if (!session || !session.email) return;
  savePreferredSystem(session.email, system, (!session.offline && session.access_token) ? session.access_token : '');
}

function completeGeneralLoginFromSession(userObj) {
  const email = String(userObj.email || '').toLowerCase().trim();
  switchGeneralAccountData(email);
  restoreGenTimerState();
  state.generalAuth = {
    id: userObj.id, email, authenticated: true,
    access_token: userObj.access_token, refresh_token: userObj.refresh_token || '',
    token_expires_at: userObj.token_expires_at, _rotatedAt: userObj._rotatedAt || Date.now(),
    offline: false
  };
  state.activeSystem = 'general';
  saveState();
  scheduleAuthRefresh('general');
  document.getElementById('authScreen').style.display = 'none';
  initAppUI();
  activateGeneralSpace();
  recordInstallAndPresence();
  pullGeneralPlannerFromSupabase(email).then(() => syncGeneralPlannerToSupabase());
}

function enterEnvironmentAfterLogin(system, userObj, isNewSetup) {
  const chosen = normalizeSystemName(system) || 'student';
  savePreferredSystem(userObj.email, chosen, userObj.access_token);
  if (chosen === 'general') {
    completeGeneralLoginFromSession(userObj);
  } else {
    completeLogin(userObj, isNewSetup);
  }
}

function chooseEnvironment(system) {
  const pending = pendingEnvLogin;
  pendingEnvLogin = null;
  closeModal('environmentChooserModal');
  if (!pending) return;
  enterEnvironmentAfterLogin(system, pending.user, pending.isNewSetup);
}

let pendingSystemTarget = null;
""",
    label="environment helpers")

# remember the environment whenever it is entered
rep("function activateGeneralSpace() {\n  state.activeSystem = 'general';\n  saveState();",
    "function activateGeneralSpace() {\n  state.activeSystem = 'general';\n  saveState();\n  rememberActiveSystemPreference('general');",
    label="remember general")
rep("function activateStudentSpace(tab = 'HOME') {\n  state.activeSystem = 'student';\n  saveState();",
    "function activateStudentSpace(tab = 'HOME') {\n  state.activeSystem = 'student';\n  saveState();\n  rememberActiveSystemPreference('student');",
    label="remember student")

# chooser modal markup
rep('<div id="postLoginSetupModal" class="modal-backdrop">',
    '<div id="environmentChooserModal" class="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="envChooserTitle">\n'
    '  <div class="modal-box">\n'
    '    <h3 id="envChooserTitle" style="margin:0 0 6px;">محیط کاری خود را انتخاب کنید</h3>\n'
    '    <p style="font-size:12px;color:var(--muted);margin:0 0 12px;">این انتخاب برای حساب شما ذخیره می‌شود و در ورودهای بعدی مستقیم باز می‌شود. بعداً از منوی بالای صفحه هم قابل تغییر است.</p>\n'
    '    <button type="button" id="envChooseStudentBtn" class="btn btn-primary btn-block" style="margin-bottom:8px;" onclick="chooseEnvironment(\'student\')">🎓 دانش‌آموزی (مطالعه و کنکور)</button>\n'
    '    <button type="button" id="envChooseGeneralBtn" class="btn btn-ghost btn-block" onclick="chooseEnvironment(\'general\')">🌐 عمومی (پلنر، تقویم و پروژه)</button>\n'
    '  </div>\n'
    '</div>\n\n'
    '<div id="postLoginSetupModal" class="modal-backdrop">',
    label="chooser modal html")

# ---------------------------------------------------------------- start page must not hijack navigation
rep("  if (state.isPro && state.startPage && state.startPage !== 'HOME') {\n    switchTab(state.startPage);\n  }",
    "  // Open the saved start page once per sign-in. initAppUI() also runs after profile\n"
    "  // edits and background syncs; it must never move the user to another tab or pull\n"
    "  // them out of the general-planner space (which made a refresh return to the student space).\n"
    "  if (!initAppUI._startPageApplied && state.isPro && state.startPage && state.startPage !== 'HOME' &&\n"
    "      state.activeSystem !== 'general' && hasSystemAuth('student')) {\n"
    "    initAppUI._startPageApplied = true;\n"
    "    switchTab(state.startPage);\n"
    "  }",
    label="initAppUI start page")
rep("function completeLogin(userObj, openSetupAfter = false) {\n",
    "function completeLogin(userObj, openSetupAfter = false) {\n  initAppUI._startPageApplied = false;\n",
    label="reset start page on login")
rep("function logoutUser() {\n",
    "function logoutUser() {\n  initAppUI._startPageApplied = false;\n",
    label="reset start page on logout")

# ---------------------------------------------------------------- auth error messages
rep(
    "function translateAuthError(msg) {\n"
    "  if (!msg) return 'اتصال به سرور ممکن نشد؛ ورود محلی فعال شد.';\n"
    "  const m = msg.toLowerCase();\n"
    "  if (m.includes('invalid login')) return 'ایمیل یا رمز عبور اشتباه است.';\n"
    "  if (m.includes('already registered')) return 'این ایمیل قبلاً ثبت شده است.';\n"
    "  if (m.includes('password')) return 'رمز عبور باید حداقل ۶ کاراکتر باشد.';\n"
    "  if (m.includes('email')) return 'فرمت ایمیل وارد شده معتبر نیست.';\n"
    "  return msg;\n"
    "}\n",
    "function translateAuthError(msg) {\n"
    "  if (!msg) return 'ورود انجام نشد. دوباره تلاش کنید.';\n"
    "  const m = String(msg).toLowerCase();\n"
    "  if (m.includes('invalid login')) return 'ایمیل یا رمز عبور اشتباه است.';\n"
    "  if (m.includes('not confirmed')) return 'ایمیل شما هنوز تأیید نشده است؛ لینک تأیید ارسال‌شده به ایمیل را باز کنید.';\n"
    "  if (m.includes('already registered')) return 'این ایمیل قبلاً ثبت شده است.';\n"
    "  if (m.includes('rate limit') || m.includes('too many') || m.includes('for security purposes')) return 'تعداد درخواست‌ها زیاد است؛ چند دقیقه بعد دوباره تلاش کنید.';\n"
    "  if (m.includes('password')) return 'رمز عبور باید حداقل ۶ کاراکتر باشد.';\n"
    "  if (m.includes('email') && m.includes('invalid')) return 'فرمت ایمیل وارد شده معتبر نیست.';\n"
    "  return msg;\n"
    "}\n",
    label="translateAuthError")

# ---------------------------------------------------------------- vibrate console noise
rep("    alarmInterval = null;\n  }\n  try { if (navigator.vibrate) navigator.vibrate(0); } catch (e) {}\n}",
    "    alarmInterval = null;\n    // Only cancel vibration if the alarm was actually running; calling vibrate() on every\n"
    "    // idle timer tick produced a browser console error before the first user tap.\n"
    "    try { if (navigator.vibrate) navigator.vibrate(0); } catch (e) {}\n  }\n}",
    label="stopRestAlarm vibrate")

# ---------------------------------------------------------------- defensive rendering / backup import
rep("JSON.parse(localStorage.getItem('fayo_local_accounts') || '{}')", "readLocalAccounts()", count=2, label="readLocalAccounts uses (2 originals)")
rep("function htmlJsArg(value) {",
    "function safeNum(value) {\n  const n = Number(value);\n  return Number.isFinite(n) ? n : 0;\n}\n\n"
    "function readLocalAccounts() {\n  try {\n    const parsed = JSON.parse(localStorage.getItem('fayo_local_accounts') || '{}');\n"
    "    return parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? parsed : {};\n  } catch (_) { return {}; }\n}\n\n"
    "function sanitizeRestoredSession(item) {\n"
    "  if (!item || typeof item !== 'object' || Array.isArray(item)) return null;\n"
    "  const id = String(item.id ?? item.client_session_id ?? '').trim().slice(0, 120);\n"
    "  const subject = String(item.subject ?? '').trim().slice(0, 120);\n"
    "  const minutes = Number(item.minutes);\n"
    "  const tests = Number(item.tests ?? 0);\n"
    "  const descriptive = Number(item.descriptive ?? 0);\n"
    "  if (!id || !subject || !Number.isFinite(minutes) || minutes < 0 || minutes > 525600 ||\n"
    "      !Number.isFinite(tests) || tests < 0 || tests > 1000 ||\n"
    "      !Number.isFinite(descriptive) || descriptive < 0 || descriptive > 1000) return null;\n"
    "  const m = Math.round(minutes), t = Math.round(tests), d = Math.round(descriptive);\n"
    "  const out = {\n"
    "    id, subject, minutes: m, tests: t, descriptive: d,\n"
    "    distraction: String(item.distraction ?? '').slice(0, 60),\n"
    "    note: String(item.note ?? '').slice(0, 2000),\n"
    "    xp: m * 2 + t * 3 + d * 4,\n"
    "    date: /^\\d{4}-\\d{2}-\\d{2}$/.test(String(item.date || '')) ? String(item.date) : getLocalIsoDate(),\n"
    "    createdAt: Number.isFinite(Number(item.createdAt)) ? Number(item.createdAt) : Date.now()\n"
    "  };\n"
    "  if (item.updatedAt != null) out.updatedAt = item.updatedAt;\n"
    "  return out;\n}\n\n"
    "function htmlJsArg(value) {",
    label="helpers safeNum/readLocalAccounts/sanitizeRestoredSession")
rep("        if (typeof student !== 'object' || Array.isArray(student)) throw new Error('Invalid student backup');\n",
    "        if (typeof student !== 'object' || Array.isArray(student)) throw new Error('Invalid student backup');\n"
    "        // Never import unvalidated report records: their fields are rendered into the UI.\n"
    "        if (Array.isArray(student.sessions)) student.sessions = student.sessions.map(sanitizeRestoredSession).filter(Boolean);\n"
    "        if (Array.isArray(student.offlineQueue)) student.offlineQueue = student.offlineQueue.map(sanitizeRestoredSession).filter(Boolean);\n",
    label="sanitize restored sessions")

rep("${s.tests} تست • ${s.descriptive} تشریحی</div>", "${safeNum(s.tests)} تست • ${safeNum(s.descriptive)} تشریحی</div>", label="render tests/desc")
rep('<span class="pill">${s.minutes} دقیقه</span>', '<span class="pill">${safeNum(s.minutes)} دقیقه</span>', label="render minutes")
rep("<td>${s.minutes} دقیقه</td>", "<td>${safeNum(s.minutes)} دقیقه</td>", label="pdf minutes")
rep("<td>${s.tests}</td>", "<td>${safeNum(s.tests)}</td>", label="pdf tests")
rep("<td>${s.descriptive}</td>", "<td>${safeNum(s.descriptive)}</td>", label="pdf desc")
rep('<span class="pill">${item.minutes} دقیقه</span>', '<span class="pill">${safeNum(item.minutes)} دقیقه</span>', label="general minutes")
rep('<span class="pill">${p.xp} XP</span>', '<span class="pill">${safeNum(p.xp)} XP</span>', label="leaderboard xp")
rep_re(r"\(a, b\) => a \+ b\.(minutes|tests|descriptive)", r"(a, b) => a + safeNum(b.\1)", 7, "reduce sums")
rep("    subMap[s.subject].min += s.minutes;\n    subMap[s.subject].tests += s.tests;\n    subMap[s.subject].desc += s.descriptive;",
    "    subMap[s.subject].min += safeNum(s.minutes);\n    subMap[s.subject].tests += safeNum(s.tests);\n    subMap[s.subject].desc += safeNum(s.descriptive);",
    label="subject map sums")
rep("return state.sessions.reduce((acc, s) => acc + (s.xp || s.minutes * 2), 0);",
    "return state.sessions.reduce((acc, s) => acc + safeNum(s.xp || safeNum(s.minutes) * 2), 0);",
    label="getTotalXP")

open(SRC, "w", encoding="utf-8").write(src)
print("\n".join(log))
print("patched OK")
