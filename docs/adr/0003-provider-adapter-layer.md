# ADR 0003 — لایه Adapter مستقل برای ارائه‌دهندگان

- **وضعیت:** پذیرفته‌شده
- **تاریخ:** 2026-12-19

## زمینه
ChatGPT، Claude، Gemini، Qwen، DeepSeek، Grok، Copilot و Perplexity UIهای متفاوتی دارند. تصلب selector در هسته، نگهداری را غیرممکن می‌کند.

## تصمیم
هر سرویس یک `BrowserProfile` با URL و selectorهای قابل override دارد. `BrowserProvider` فقط قرارداد استاندارد را پیاده می‌کند: health، login، send، conversation. API/Ollama/Manual/Scripted نیز همان قرارداد را دارند. انتخابگرها در `providers/profiles.py` متمرکز و با config حساب قابل جایگزینی‌اند.

## محدودیت‌ها
- هیچ selectorی در این محیط با حساب زنده تأیید نشده است.
- CAPTCHA/rate limit bypass انجام نمی‌شود؛ در صورت مواجهه اجرا متوقف می‌شود.
- تغییر UI سرویس‌ها نیازمند به‌روزرسانی selector است.
