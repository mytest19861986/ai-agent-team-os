# ADR 0007 — مجوز وابستگی‌ها و انتخاب‌های مرجع

- **وضعیت:** پذیرفته‌شده
- **تاریخ:** 2026-12-19

## بررسی
- OpenTeam (afumu): PolyForm Noncommercial 1.0.0 → به‌عنوان وابستگی وارد نشد؛ فقط مرجع تجربه.
- 10x-chat: README اصلی MIT و هشدار پژوهشی/آموزشی دارد؛ لینک مرجع به fork با صفر ستاره اشاره می‌کند. کد آن وارد نشد.
- LangGraph: MIT → استفاده اختیاری؛ هسته مستقل ماند.
- Playwright: Apache-2.0 → استفاده مستقیم.
- Docling: MIT؛ OpenHands: MIT؛ Stagehand: MIT؛ Hindsight: MIT؛ Ollama: MIT؛ Bifrost: Apache-2.0؛ Pipecat: BSD-2؛ AionUi: Apache-2.0؛ Langfuse: MIT (دایرکتوری‌های ee مجوز جداگانه)؛ Promptfoo: MIT؛ Superpowers: MIT.
- OpenViking: AGPL-3.0 برای سرور، Apache-2.0 برای SDKها.
- AstrBot: AGPL-3.0.
- CUA: مجوز در ریشهٔ مخزن یکسان نبود؛ در MVP استفاده نشد.

## تصمیم
هیچ کدی از مخازن با مجوز محدودکننده (OpenTeam، AstrBot، AGPL) کپی یا لینک داده نشد. وابستگی‌های MIT/Apache/BSD فقط در صورت نیاز و با ذکر مجوز استفاده می‌شوند. مستندات و `docs/phase0-research.md` جزئیات را نگه می‌دارند.
