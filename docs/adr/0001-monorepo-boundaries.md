# ADR 0001 — Monorepo و مرزهای ماژول

- **وضعیت:** پذیرفته‌شده
- **تاریخ:** 2026-12-19

## زمینه
پروژه باید هستهٔ orchestration، آداپتورهای provider، سرویس‌های مرورگر/سندباکس/حافظه و رابط کاربری را بدون ایجاد وابستگی دایره‌ای کنار هم نگه دارد.

## تصمیم
Monorepo با بسته‌های مستقل: `core` هیچ import از `providers`/`services` ندارد، جز در composition root (`apps/api/services.py`). DTOها در `packages/contracts` بدون وابستگی به core ماندند. مرز provider با قرارداد `BaseProvider` و رابط کاربری با REST/SSE جدا شد.

## پیامدها
- تست هر لایه مستقل است.
- جایگزینی LangGraph/Hindsight/OpenHands بدون تغییر هسته ممکن است.
- هزینهٔ اولیهٔ ساختار بیشتر است، اما وابستگی‌های سنگین اختیاری می‌مانند.
