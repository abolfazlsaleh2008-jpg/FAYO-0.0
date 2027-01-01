# مستندات جامع FAYO — نسخه 0.4.4 (Build 8)

این فایل جایگزین تجمیع‌شده‌ی تمام فایل‌های مستندات، گزارش‌های ممیزی، نتایج تست و راهنماهای انتشار قبلی (`README-FA.txt`، `START-HERE.txt`، `DEPLOY-GITHUB-PAGES-FA.txt`، `PRESERVE-EXISTING-ICONS.txt`، `AUDIT-REPORT-FA.md`، `AUDIT-REPORT-0.4.3-FA.md`، `AUDIT-REPORT-0.4.4-FA.md`، `TEST-RESULTS-FA.txt`، `TEST-RESULTS-0.4.3-FA.txt`) است.

---

## ۱. مشخصات پروژه و اتصال Supabase
- **نام برنامه:** فایو (FAYO)
- **نسخه اجرایی:** `0.4.4` (`APP_BUILD = 8`)
- **Service Worker:** `sw.js` (کش `fayo-pwa-v15`)
- **مخزن GitHub:** `https://github.com/abolfazlsaleh2008-jpg/FAYO-0.0` (شاخه `main`)
- **آدرس GitHub Pages:** `https://abolfazlsaleh2008-jpg.github.io/FAYO-0.0/`
- **آدرس Supabase:** `https://jxuznfuwfyyczcwzztpd.supabase.co` (`Project Ref: jxuznfuwfyyczcwzztpd`)
- **ایمیل مدیر اصلی:** `abwalfzls2@gmail.com`
- **وضعیت کلیدها:** فقط کلید عمومی `publishable` در سمت کلاینت استفاده شده است؛ هیچ کلید `service_role` یا رمز محرمانه‌ای در کد وجود ندارد.

---

## ۲. ساختار بهینه‌شده‌ی مخزن GitHub Pages (۱۰ فایل نهایی)

| فایل | نقش |
|------|-----|
| `index.html` | برنامه اصلی (HTML/CSS/JS)، نسخه `0.4.4` / `Build 8` |
| `sw.js` | Service Worker برای نصب PWA و کش آفلاین (`fayo-pwa-v15`) |
| `manifest.json` | تنظیمات PWA (`dir: "rtl"`، `lang: "fa"`، ارجاع به چهار آیکون نسبی شامل maskable) |
| `icon-192.png` | آیکون اصلی ۱۹۲×۱۹۲ (دست‌نخورده حفظ شده است) |
| `icon-512.png` | آیکون اصلی ۵۱۲×۵۱۲ (دست‌نخورده حفظ شده است) |
| `icon-maskable-192.png` | آیکون maskable ۱۹۲×۱۹۲ با حاشیه امن برای اندروید (افزوده‌شده در Build 8) |
| `icon-maskable-512.png` | آیکون maskable ۵۱۲×۵۱۲ با حاشیه امن برای اندروید (افزوده‌شده در Build 8) |
| `pwa-context.js` | تصمیم هوشمند ثبت Service Worker؛ در محیط‌های پیش‌نمایش/iframe آن را غیرفعال و unregister می‌کند (افزوده‌شده در Build 8) |
| `FAYO-0.4.4-supabase.sql` | مهاجرت نهایی، غیرتخریبی و قابل اجرای مجدد Supabase (جایگزین `0.4.2` و `0.4.3`) |
| `DOCUMENTATION-FA.md` | همین فایل؛ مستندات، ممیزی، نتایج تست و راهنمای انتشار |

علاوه بر ۱۰ فایل بالا، فایل بایگانی مرحله‌ای `FAYO-stage1-fixed.zip` در ریشه مخزن وجود دارد که artifact انتشار محسوب نمی‌شود و پس از تأیید استقرار می‌تواند حذف شود.

### حفظ آیکون‌ها
- فایل‌های اصلی `icon-192.png` و `icon-512.png` بدون تغییر و جایگزینی حفظ شده‌اند.
- توصیه‌ی «آیکون maskable جداگانه» در Build 8 اعمال شده است: فایل‌های `icon-maskable-192.png` و `icon-maskable-512.png` با حاشیه امن اضافه و در `manifest.json` با `purpose: "maskable"` ثبت شده‌اند.

### فایل‌های مخصوص محیط توسعه/سرور (در GitHub Pages نیاز نیستند)
فایل‌های `package.json`، `server.js`، `metadata.json` و `bun.lock` (و پوشه `public/` شامل فایل‌های پیوست‌شده) فقط برای اجرای پیش‌نمایش در محیط سرور Node.js / AI Studio نگه داشته شده‌اند و در بسته انتشار استاتیک GitHub Pages قرار ندارند.

---

## ۳. خلاصه ممیزی فنی و اصلاحات اعمال‌شده (Build 6 → Build 7 → Build 8)

### الف) پایداری نشست، اسکرول و انتخاب محیط (Build 6 — نسخه 0.4.2)
- **اسکرول:** رفع قطع زنجیره اسکرول لمسی و چرخ ماوس (اصلاح `overflow-x: hidden` تکراری روی `html`/`body` و `overscroll-behavior`).
- **حفظ نشست و توکن یک‌بارمصرف Supabase:** ذخیره دوباره توکن دسترسی و جلوگیری از چرخش غیرضروری در Refresh عادی (اگر بیش از ۲ دقیقه اعتبار داشته باشد)، اشتراک توکن‌ها بین تب‌ها با کلید `fayo_auth_tokens_v1` و سریال‌سازی Refresh با Web Locks.
- **بازگشت ناخواسته کاربر PRO به محیط دانش‌آموزی:** اجرای «صفحه شروع» فقط یک بار در هر ورود و فقط در محیط دانش‌آموزی.
- **اعتبارسنجی و امنیت کلاینت:** محافظت `JSON.parse` روی `fayo_local_accounts`، جلوگیری از ارسال تکراری صف آفلاین (`syncOfflineQueue`)، اعتبارسنجی داده‌های پشتیبان و escape کردن فیلدها در HTML/PDF، رفع خطای `navigator.vibrate`، Fallback شش‌ثانیه‌ای از کش در اینترنت کند، حذف ارجاع مرده به `supabase-config.js` و اصلاح پیام‌های خطای «Email not confirmed» و محدودیت تعداد درخواست.
- **منوی سه‌خطی:** در فایل‌های ارسالی منوی همبرگری وجود نداشت؛ دو منوی موجود (انتخاب سیستم بالای صفحه و تب MORE) بدون مشکل کار می‌کنند.

### ب) ایزوله‌سازی سیستم دانش‌آموزی و پلنر، PRO، شبکه و ظاهر (Build 7 — نسخه 0.4.3)
- **انتخابگر سیستم پیش از ورود (`#authSystemSelector`):** انتخاب مستقل «سیستم دانش‌آموزی» یا «سیستم پلنر» با ذخیره در `fayo_last_auth_system`، نمایش پویای فیلدهای اختصاصی ثبت‌نام (`#regStudentFields` و `#regGeneralFields`) و تطبیق دکمه‌های ورود و حالت آفلاین.
- **رفع باگ همگام‌سازی تم دانش‌آموزی (`studentPrefsUpdatedAt`):** جلوگیری از بازنویسی تم تازه ذخیره‌شده توسط مقادیر قدیمی‌تر سرور هنگام رفرش سریع.
- **رفع گیرکردن نمای پلنر (`completeLogin`):** فراخوانی `activateStudentSpace('HOME')` هنگام ورود مجدد به سیستم دانش‌آموزی پس از خروج از پلنر.
- **جداسازی کامل پروفایل، تم و داده‌ها:** تفکیک `#studentProfileSection` و `#generalProfileSection`، تم مستقل روی `body.general-space`، ذخیره تنظیمات پلنر با `item_type = 'general_prefs'`، شمارش کاربران آنلاین فقط برای دانش‌آموزان احرازهویت‌شده و خنثی‌سازی تزریق فرمول (`=`, `+`, `-`, `@`) در خروجی CSV پلنر.
- **PRO، رتبه‌بندی و به‌روزرسانی‌ها:** بررسی خودکار نسخه جدید (`checkAppUpdatesQuiet`) بلافاصله پس از ورود، سازگاری با `fayo_app_releases` و `app_releases`، نمایش شفاف اشتراک مدت‌دار و دائمی (`pro_expires_at`)، رفع باگ نمایش/XSS در جدول رتبه‌بندی (`escapeHtml`)، هم‌ترازی محاسبه XP با فرمول سرور و همگام‌سازی تایمر با مقایسه `cloudUpdatedAt`.
- **اصلاح ثبت‌نام ایمیل و پایداری شبکه:** حذف هدر غیرضروری `Authorization: Bearer sb_publishable_...` در درخواست‌های `/auth/v1/*`، اعتبارسنجی فوری ایمیل/رمز/آفلاین پیش از ارسال، ارسال `redirect_to`، ترجمه فارسی خطاهای Supabase، تلاش مجدد خودکار برای خطاهای لحظه‌ای شبکه، و تایم‌اوت ۱۰–۲۰ ثانیه‌ای.
- **پس‌زمینه لوگو:** اضافه شدن پس‌زمینه سرمه‌ای تیره پشت `.brand-logo` بدون تغییر فایل‌های PNG اصلی و وجود SVG پشتیبان روی `onerror`.

### پ) هم‌ترازی با ممیزی زنده Supabase و CSV توابع (Build 8 — نسخه 0.4.4)
- **ارتقای نسخه:** `index.html` به `0.4.4` (`APP_BUILD = 8`) و `sw.js` به `fayo-pwa-v15`.
- **هم‌ترازی خطاهای PRO:** افزودن پیام‌های فارسی برای `verified_email_required`، `profile_not_found` و `invalid_duration` مطابق تابع زنده `fayo_redeem_pro_code`.
- **مهاجرت جامع `FAYO-0.4.4-supabase.sql`:**
  - حفظ کامل تمام اصلاحات قبلی `0.4.2` و `0.4.3` (بدون حذف هیچ توکن یا محافظ امنیتی).
  - بستن مجوز اجرای overload ناامن `fayo_v4_import_offline_session(p_email, ...)` برای `PUBLIC`، `anon` و `authenticated` (این overload فاقد بررسی `auth.uid()` بود).
  - فیلتر کردن `fayo_get_online_count()` به کاربران دانش‌آموزی (`coalesce(workspace, 'student') = 'student'`). **محدودیت مهم:** کد فعلی رابط کاربری برای نمایش حضور آنلاین از `fayo_v3_app_status()` استفاده می‌کند؛ بنابراین این تغییر به‌تنهایی ثابت نمی‌کند شمارش نمایشی برنامه فقط دانش‌آموزان را حساب می‌کند. تعریف و منطق شمارش داخل `fayo_v3_app_status()` باید در مرحله بعد با ساختار واقعی دیتابیس تطبیق داده شود.
  - بستن دسترسی خواندن ناشناس (`anon`) روی `public.fayo_study_rooms` با حفظ دسترسی `SELECT` برای `authenticated`.
  - قفل‌گذاری پویا روی تمام overloadهای RPCهای `fayo_*` از طریق `pg_proc`، محافظت ستون‌های `is_pro` و `pro_expires_at`، RLS کامل `general_planner_items`، محدودسازی `app_releases` و `fayo_app_releases`، محافظ عدم حذف گزارش‌های `study_sessions` و گاردهای یکنوا برای تایمرها.
- **ثبت اعلان نسخه Build 8 در دیتابیس زنده:** رکورد نسخه `0.4.4` / `Build 8` در هر دو جدول `app_releases` (id=2) و `fayo_app_releases` (id=2) با لینک دانلود GitHub Pages ثبت شد؛ چون `checkAppUpdatesQuiet` هر دو جدول را می‌خواند، اعلان به‌روزرسانی در کلاینت قابل مشاهده است.
- **FORCE RLS روی جداول انتشار:** علاوه بر RLS و چهار policy موجود (SELECT برای `authenticated` و INSERT/UPDATE/DELETE برای ادمین)، `FORCE ROW LEVEL SECURITY` روی `app_releases` و `fayo_app_releases` فعال شد تا RLS حتی برای مالک جدول هم اعمال شود. نقش `postgres` در این پروژه `BYPASSRLS` دارد، بنابراین عملیات ادمین (از جمله انتشار نسخه از پنل مدیریتی) بدون تغییر کار می‌کند.

---

## ۴. خلاصه نتایج تست و ممیزی زنده (صادقانه)

### PASS (اجرا و تأیید شده در محیط تست)
- **Build 6 (نسخه 0.4.2):** بازتولید خطاهای قبلی (۳/۷ موفق در 0.4.1 ← ۷/۷ موفق در 0.4.2) و ۱۳۲/۱۳۲ تست مرورگر Playwright (۱۵ سناریو) با سرور شبیه‌سازی‌شده Supabase.
- **Build 7 (نسخه 0.4.3):** بررسی نحوی `server.js` و اسکریپت‌های داخل `index.html`، صفر شناسه تکراری (۱۸۶ شناسه)، صفر تابع گمشده (۷۷ هندلر)، اسکن اسرار (۰ مورد)، تست E2E واقعی Chromium (حالت آفلاین دانش‌آموزی/پلنر، انتخابگر سیستم، PRO، رتبه‌بندی، نشست و رفرش، مدیر، CSV، PWA و SW)، و تست زنده `Chromium -> Supabase /auth/v1/signup` (CORS سالم و پاسخ `422` بدون خطای شبکه).
- **Build 8 (نسخه 0.4.4):** ارتقای نسخه به `0.4.4 / Build 8` و کش `fayo-pwa-v15`، بررسی نحوی و ساخت، اعتبارسنجی `manifest.json`، صفر شناسه تکراری، صفر افشای اسرار، و بررسی پوشش کامل `FAYO-0.4.4-supabase.sql` نسبت به `0.4.2` و `0.4.3`.

### ممیزی زنده Supabase (آخرین وضعیت دیده‌شده با کلید عمومی `anon`)
- `fayo_profiles`، `study_sessions`، `general_planner_items`، `fayo_pro_codes`، `fayo_installs`، `app_presence`، `fayo_app_releases`، `app_releases`، `leaderboard_profiles` و RPCهای `fayo_register_install`، `fayo_get_install_count`، `fayo_get_leaderboard`، `fayo_v3_app_status`، `fayo_redeem_pro_code` همگی برای `anon` پاسخ `401` برمی‌گردانند.
- جدول `fayo_study_rooms` برای `anon` هنوز `HTTP 200` باز برمی‌گرداند (در `FAYO-0.4.4-supabase.sql` بسته می‌شود).
- پنجره حضور آنلاین سرور در `fayo_v3_app_status()` برابر ۱۰ ثانیه است؛ بنابراین polling پنج‌ثانیه‌ای کلاینت نباید کاهش یابد.

### وضعیت تأییدشده‌ی دیتابیس زنده (بررسی مستقیم SQL — ۲۰۲۶/۱۲/۳۱)
- هر ۱۵ جدول عمومی RLS فعال دارند؛ `FORCE ROW LEVEL SECURITY` روی `fayo_profiles`، `general_planner_items`، `app_releases` و `fayo_app_releases` فعال است.
- هر دو جدول انتشار چهار policy کامل دارند: SELECT برای `authenticated` و INSERT/UPDATE/DELETE فقط برای ادمین (`fayo_is_admin()`).
- رکورد اعلان نسخه `0.4.4` / `Build 8` در هر دو جدول `app_releases` و `fayo_app_releases` ثبت شده است (لینک دانلود: `https://abolfazlsaleh2008-jpg.github.io/FAYO-0.0/`).
- توابع کلیدی `fayo_is_admin`، `fayo_get_online_count`، `fayo_v3_app_status` و `fayo_redeem_pro_code` در دیتابیس زنده وجود دارند.

### NOT TESTED / NEEDS ACCESS (نیازمند اقدام دستی مالک)
- **تأیید نهایی بقیه‌ی موارد مهاجرت:** بخش جداول انتشار migrate و تأیید زنده شده است (RLS + چهار policy + FORCE RLS + رکورد Build 8 در هر دو جدول). باقی موارد `FAYO-0.4.4-supabase.sql` — قفل همه‌ی overloadهای RPC از طریق `pg_proc`، محافظت ستون‌های `is_pro`/`pro_expires_at`، بستن anon روی `fayo_study_rooms`، محافظ عدم حذف `study_sessions` و گاردهای یکنوا — نیازمند اجرای کامل فایل SQL (غیرتخریبی و قابل اجرا مجدد) یا ممیزی مستقل است؛ این فایل به‌تنهایی تأیید امنیت کامل دیتابیس نیست.
- **Push مستقیم به GitHub (`FAYO-0.0`):** اتصال نوشتن احرازهویت‌شده به GitHub در این محیط فعال نیست؛ فایل‌ها باید دستی آپلود و Commit شوند.
- **بخش‌های غایب در CSV ممیزی ارسالی:** بدنه توابع `fayo_get_install_count`، `fayo_save_study_session`، `fayo_get_leaderboard`، DDL جداول، تریگرها و `pg_policies`.
- **تست واقعی روی گوشی Android/iOS و Safari آیفون** و **تأیید ورود زنده ایمیل/رمز با لینک Confirm Email**.

---

## ۵. راهنمای کوتاه انتشار

1. **اجرای SQL در Supabase (غیرتخریبی و قابل اجرا مجدد):**
   - وارد داشبورد پروژه `jxuznfuwfyyczcwzztpd` → `SQL Editor` شوید.
   - محتوای کامل `FAYO-0.4.4-supabase.sql` را اجرا (Run) کنید؛ بخش جداول انتشار قبلاً تأیید زنده شده (RLS + policy + FORCE RLS + رکورد Build 8) و اجرای مجدد فایل با آن سازگار است.
   - در خروجی بخش تأیید پایانی مطمئن شوید `anon_execute` برای توابع `fayo_*` مقدار `false` دارد.
2. **انتشار روی GitHub Pages (`abolfazlsaleh2008-jpg/FAYO-0.0`):**
   - هر **۱۰ فایل** جدول بخش ۲ را در ریشه شاخه `main` قرار دهید و Commit/Push کنید (فایل‌های تکراری/قدیمی قبلی مخزن را می‌توانید پس از اطمینان از پشتیبان پاک کنید).
   - در `Settings -> Pages` بررسی کنید Source روی `main` و مسیر `/ (root)` باشد.
3. **بررسی تنظیمات Auth پس از انتشار:**
   - در `Supabase -> Authentication -> URL Configuration` آدرس `https://abolfazlsaleh2008-jpg.github.io/FAYO-0.0/` را برای `Site URL` و `Redirect URLs` تأیید کنید.
   - پس از انتشار، سایت را یک بار باز کنید تا Service Worker نسخه `v15` جایگزین نسخه‌های قبلی شود.
