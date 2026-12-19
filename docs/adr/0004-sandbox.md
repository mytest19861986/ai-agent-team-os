# ADR 0004 — Sandbox: محلی برای توسعه، Docker برای مرز قوی

- **وضعیت:** پذیرفته‌شده
- **تاریخ:** 2026-12-19

## تصمیم
`SandboxService` دو حالت دارد: `local` (subprocess با RLIMIT، محیط پاک، timeout، بلاک‌لیست) و `docker` (`--network none`، read-only، cap-drop، pids/memory). حالت پیش‌فرض local است تا در محیط‌های بدون Docker هم قابل اجرا باشد.

## محدودیت
در این محیط `unshare -n` مجاز نبود؛ بنابراین ایزوله‌سازی شبکه در حالت local اعمال نمی‌شود. این محدودیت صریحاً در رابط و مستندات اعلام شده است. برای کد نامطمئن، Docker/VM/OpenSandbox توصیه می‌شود.

## تست
اجرای واقعی `pytest`، timeout، بلاک دستور مخرب، حذف اسرار از محیط و رد مسیر فرار در `tests/security/test_security.py` پوشش داده شده است.
