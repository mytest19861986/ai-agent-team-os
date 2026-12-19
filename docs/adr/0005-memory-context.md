# ADR 0005 — حافظه داخلی و جایگزین‌های سنگین

- **وضعیت:** پذیرفته‌شده
- **تاریخ:** 2026-12-19

Hindsight (MIT، سرویس PostgreSQL+LLM) و OpenViking (AGPL-3.0 برای سرور، Apache-2.0 برای SDK) امکانات پیشرفته‌ای دارند، اما برای MVP یک حافظهٔ آفلاین و سبک با token-overlap/importance/recency در SQLite پیاده شد. رابط `MemoryService` طوری است که یک adapter اختیاری می‌تواند جایگزین شود.

هیچ ادعای برابری با Hindsight/OpenViking وجود ندارد. این انتخاب برای قابلیت اجرا بدون سرویس خارجی است.
