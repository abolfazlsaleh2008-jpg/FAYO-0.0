FAYO 0.4.2 — Build 6

محتویات بسته (همه در ریشهٔ GitHub Pages قرار می‌گیرند):
- index.html                  برنامهٔ اصلاح‌شده
- sw.js                       سرویس‌ورکر (cache v13)
- manifest.json               تنظیمات PWA (بدون تغییر)
- FAYO-0.4.2-supabase.sql     مهاجرت یکپارچه، تکرارپذیر و بدون حذف داده
- AUDIT-REPORT-FA.md          گزارش مشکلات، اصلاحات و موارد نیازمند دسترسی
- TEST-RESULTS-FA.txt         نتیجهٔ واقعی تست‌ها
- PRESERVE-EXISTING-ICONS.txt آیکون‌ها در این بسته نیستند

مراحل انتشار:
1) سه فایل index.html و sw.js و manifest.json را در ریشهٔ مخزن جایگزین کنید. icon-192.png و icon-512.png فعلی را نگه دارید.
2) فایل SQL را (اختیاری ولی توصیه‌شده) در Supabase > SQL Editor اجرا کنید. قبل از آن بخش «موارد نیازمند دسترسی» در گزارش را بخوانید.
3) در Supabase > Authentication > URL Configuration آدرس سایت (Site URL) و Redirect URLs را روی آدرس انتشار بگذارید.
4) پس از انتشار، یک بار برنامه را باز کنید تا سرویس‌ورکر v13 جایگزین شود.
