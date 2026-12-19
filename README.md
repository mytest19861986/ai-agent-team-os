# AI Agent Team OS (AITOS)

پلتفرم خودمیزبان برای همکاری خودمختار چند هوش مصنوعی: کاربر یک‌بار در حساب‌های وب وارد می‌شود، تیمی از ایجنت‌ها با نقش‌های مستقل می‌سازد، پروژه را می‌سپارد و تیم نیازمندی‌ها را تحلیل، وظایف را تقسیم، کد را می‌نویسد، در سندباکس اجرا و تست می‌کند، خطا را پیدا و اصلاح می‌کند و نسخه نهایی را تحویل می‌دهد.

> **وضعیت واقعی:** هسته، API، رابط کاربری، مرورگر داخلی، حافظه، سندباکس و چرخه ۱۷ فازی پیاده‌سازی و آزمون شده‌اند. اتصال زنده به ChatGPT/Claude/Gemini در این محیط **آزمون نشده** است، چون حساب کاربری یا کلید API در دسترس نیست. دموی داخل مخزن از ارائه‌دهندهٔ **شبیه‌سازی‌شده (scripted)** استفاده می‌کند و این موضوع در پایگاه داده، گزارش‌ها و رابط کاربری با برچسب «شبیه‌سازی» مشخص است. هیچ موفقیتی با استفاده از Mock به‌عنوان اتصال واقعی گزارش نمی‌شود.
>
> **نسخهٔ 0.2.0:** ارزیابی مدل (Promptfoo-style)، خروجی تریس JSONL، پشتیبان‌گیری/بازیابی، کانال وب‌هوک با امضای HMAC، یادداشت صوتی با STT/TTS اختیاری، آداپتور اختیاری LangGraph و تست‌های HTTP واقعی آداپتورها در برابر سرورهای محلی اضافه شد. مسیرهای HTTP واقعی آداپتورها (OpenAI/Anthropic/Gemini/Ollama) با سرورهای محلی آزمون شده‌اند؛ این کار اتصال زنده را ثابت نمی‌کند.

---

## ۱. شروع سریع

پیش‌نیاز: Python 3.11+، Git، و برای مرورگر: Chromium توسط Playwright.

```bash
cd ai-agent-team-os
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev,browser]"
python -m playwright install chromium
cp .env.example .env
aitos serve --host 127.0.0.1 --port 8123
```

سپس در مرورگر: `http://127.0.0.1:8123` و مستندات API: `http://127.0.0.1:8123/docs`.

اجرای دموی آفلاین (بدون حساب/کلید، با مدل شبیه‌سازی‌شده):

```bash
aitos demo
# یا
python scripts/smoke_demo.py
```

بررسی محیط:

```bash
aitos doctor
```

تست‌ها:

```bash
aitos test
# یا
python -m pytest -q -p no:cacheprovider
```

> اگر `pip install -e` به‌دلیل محدودیت شبکه انجام نشد، وابستگی‌های `pyproject.toml` را جداگانه نصب کنید. رابط کاربری به build step نیاز ندارد و همان استاتیک سرو می‌شود.

---

## ۲. آنچه واقعاً کار می‌کند

| قابلیت | وضعیت | شاهد |
|---|---|---|
| ساخت پروژه، تیم و ایجنت با نقش و حساب | کار می‌کند | تست API + دمو |
| ماشین وضعیت ۱۷ فازی با ثبت هر انتقال در SQLite | کار می‌کند | `tests/unit/test_core.py`, دمو |
| توقف، ادامه، لغو و بازیابی پس از restart | کار می‌کند | تست scheduler/recovery |
| تولید و ویرایش فایل واقعی در workspace | کار می‌کند | دمو، تست API |
| اجرای واقعی کد و pytest در سندباکس | کار می‌کند | ۳ تست واقعی در دمو |
| تشخیص خطای واقعی و اصلاح خودکار | کار می‌کند | باگ 200→201 در دمو |
| مرورگر داخلی و ورود دستی از راه دور | کار می‌کند (با سایت محلی) | تست Chromium واقعی |
| ذخیرهٔ رمزنگاری‌شده نشست و بازیابی پس از restart | کار می‌کند | `test_browser_session.py` |
| حافظه، اسناد، لاگ ممیزی و تأیید انسانی | کار می‌کند | تست API |
| رابط فارسی RTL با ۱۶ بخش | کار می‌کند | رندر Chromium بدون خطای JS |
| ارزیابی مدل با مجموعه‌های ثابت روی حساب واقعی | کار می‌کند | `tests/unit/test_evaluation.py`, صفحهٔ ارزیابی |
| خروجی تریس JSONL (بدون پرامپت و کلید) | کار می‌کند | `tests/integration/test_extended_api.py` |
| پشتیبان‌گیری/بازیابی با اسنپ‌شات SQLite | کار می‌کند | `tests/unit/test_backup.py` |
| کانال وب‌هوک با امضای HMAC و ایجاد پروژهٔ ورودی | کار می‌کند | `tests/unit/test_webhooks.py` |
| یادداشت صوتی + STT/TTS اختیاری و Web Speech در چت | کار می‌کند (STT/TTS با سرور محلی) | `tests/unit/test_voice.py` |
| آداپتور اختیاری LangGraph روی همان فازها | کار می‌کند | `tests/unit/test_langgraph_adapter.py` |
| آداپتورهای HTTP در برابر سرورهای محلی | کار می‌کند (مسیر واقعی کد) | `tests/integration/test_provider_http.py` |
| اتصال زنده به ChatGPT/Claude/Gemini/... | **آزمون‌نشده** | حساب/کلید نداریم؛ مسدود گزارش شده |

---

## ۳. معماری واقعی

```
apps/
  api/          FastAPI: REST + SSE + static dashboard + lifespan
  web/static/   SPA فارسی RTL بدون build step
core/
  workflows/    17-phase durable FSM, fix loop, budgets, recovery
  orchestrator/ optional LangGraph adapter over the same phase handlers
  scheduler/    queue, dependencies, lease/heartbeat
  messaging.py  A2A, group chat, discussion, voting
  permissions/  RBAC, approvals, emergency stop, audit
  roles.py      12 roles with tools/permissions/prompts
  projects.py   project serialization/progress/dashboard
  security.py   Fernet, redaction, path safety, injection heuristics
providers/
  base.py       provider contract
  browser.py    Playwright adapters (ChatGPT/Claude/Gemini/Qwen/DeepSeek/Grok/Copilot/Perplexity)
  api.py        OpenAI-compatible + Anthropic + Gemini
  ollama.py     local models
  manual.py     human-in-the-loop answer queue
  scripted.py   labeled simulation for tests/demo only
  router.py     budgets, rate limit, provider call telemetry
services/
  browser/      persistent profiles, encrypted state, remote control
  sandbox/      local/Docker execution, limits, blocklist
  coding/       files, patch validation, git, tests, static scan
  memory/       lexical memory store (offline)
  context/      deterministic prompt budgeting
  documents/    ingestion/chunk/search (pypdf; optional Docling detection)
  evaluation/   Promptfoo-style suites over the provider router
  telemetry/    redacted JSONL trace export + optional HTTP collector
  backup/       consistent SQLite snapshot backup/restore
  messaging/    HMAC-signed webhook channels + inbound goals
  voice/        voice notes + optional STT/TTS endpoints
  computer-use/  documented boundary only (not implemented)
packages/
  contracts/    DTOs shared across modules
  sdk/          `aitos` CLI
  shared/       event bus, utils
  ui/           UI package boundary
```

جریان داده: کاربر → FastAPI → WorkflowEngine → ProviderRouter → Browser/API/Ollama → پاسخ → اعتبارسنجی و اجرا در Sandbox → تست/بازبینی/اصلاح → تحویل. مدل‌های وب مستقیماً به هم متصل نیستند؛ فقط مدیر مرکزی پیام‌ها را ثبت و مسیر می‌دهد.

### تصمیم‌های مهم و انحراف از سند مرجع

- **LangGraph:** هسته به یک ماشین وضعیت وابسته به فریمورک تبدیل شد تا بازیابی، بودجه و تست پایدار باشد. یک آداپتور اختیاری در `core/orchestrator/` اضافه شد که همان فازها را کامپایل می‌کند (مسیر موفق ۱۴ گام؛ سه فاز تعمیر در موتور می‌ماند). دلایل در `docs/adr/0002-orchestration.md` و `docs/adr/0008-extended-services.md`.
- **OpenTeam:** مجوز PolyForm Noncommercial دارد و یک Chrome extension است، نه کتابخانه؛ فقط مرجع تجربه تیمی. کپی یا استفاده در محصول انجام نشد.
- **10x-chat:** لینک مرجع به یک fork با صفر ستاره و README منبع اصلی (MikeChongCan) اشاره دارد؛ به‌جای وارد کردن کد، لایه Provider Adapter اختصاصی و مستقل ساخته شد. مجوز MIT و هشدار پژوهشی/آموزشی در مستندات ثبت شده است.
- **OpenHands/CUA:** برای MVP از runner مستقل استفاده شد؛ اتصال OpenHands اختیاری است. CUA در فاز ۷ و نیازمند دسکتاپ ایزوله است.
- **Hindsight/OpenViking:** حافظه داخلی و آفلاین جایگزین شد؛ هر دو سرویس سنگین‌اند و OpenViking بخش اصلی AGPL-3.0 دارد. یکپارچه‌سازی اختیاری در `integrations/` مستند شده است.
- **AstrBot:** AGPL-3.0 است؛ به‌عنوان وابستگی وارد نشد. ادغام با کانال وب‌هوک (امضای HMAC) انجام می‌شود، نه با لینک کردن کد.
- **Docling/RAGFlow:** پردازش سادهٔ متن/Markdown/JSON/CSV/HTML و PDF با pypdf؛ Docling در صورت نصب به‌طور خودکار برای PDF استفاده می‌شود و در خطا به pypdf برمی‌گردد.
- **Bifrost/Pipecat/AstrBot:** به‌عنوان وابستگی وارد نشدند. Bifrost/LiteLLM از طریق `base_url` سازگار با OpenAI قابل استفاده است؛ Pipecat با سرویس `voice` و AstrBot با کانال وب‌هوک (HMAC) مرز دارند.
- **PostgreSQL:** SQLAlchemy و `AITOS_DB_URL` پشتیبانی می‌شود، اما در این محیط SQLite واقعی آزمون شده است.

---

## ۴. اتصال حساب‌های هوش مصنوعی

### روش مرورگر (بدون API Key)

1. در رابط: «حساب‌های هوش مصنوعی → افزودن حساب → مرورگر».
2. سرویس را انتخاب کنید (ChatGPT، Claude، Gemini، Qwen، DeepSeek، Grok، Copilot، Perplexity) یا سرویس سفارشی با `base_url` و selector بدهید.
3. «ورود» را بزنید؛ در «مرورگر داخلی» صفحه واقعی را ببینید، کلیک/تایپ کنید و وارد شوید.
4. «بررسی سلامت» را بزنید. نشست با Fernet رمزنگاری و پروفایل مرورگر در مسیر داده (خارج از Git) ذخیره می‌شود.
5. پس از restart، state رمزنگاری‌شده بازیابی می‌شود. این مسیر با Chromium واقعی و یک سایت محلی آزمون شده است.

**محدودیت‌ها:** CAPTCHA، محدودیت مصرف، ورود دومرحله‌ای و کنترل دسترسی هرگز دور زده نمی‌شود. در صورت مواجهه، اجرا متوقف و در رابط کاربری اطلاع داده می‌شود. selectorها پیش‌فرض و قابل override هستند و در برابر حساب‌های زنده تأیید نشده‌اند.

### روش API یا مدل محلی

- OpenAI-compatible: OpenAI، DeepSeek، Qwen/DashScope، xAI/Grok، OpenRouter، Groq و هر endpoint سازگار.
- Anthropic Messages و Gemini generateContent پشتیبانی می‌شوند.
- Ollama: `AITOS_OLLAMA_BASE_URL` و مدل؛ در این محیط Ollama نصب نبود.
- کلید API فقط رمزنگاری‌شده ذخیره می‌شود و هرگز به مدل، لاگ یا پیام‌ها نمی‌رود.

### روش دستی

اگر نه حساب مرورگر و نه کلید API دارید، حساب «دستی» بسازید. درخواست در صف می‌ماند و پاسخ مدل را در رابط وارد می‌کنید. این مسیر **خودمختار نیست** و در گزارش‌ها جدا است.

---

## ۵. چرخه خودمختار

۱۷ فاز: هدف → تحلیل نیازمندی → برنامه‌ریزی → معماری → تفکیک وظایف → تخصیص ایجنت → پیاده‌سازی → اجرای کد → تست خودکار → بازبینی کد → بازبینی امنیت → تشخیص خطا → اصلاح خودکار → تست مجدد → مستندسازی → اعتبارسنجی نهایی → تحویل.

- هر فاز و هر انتقال قبل از اجرا در SQLite ثبت می‌شود.
- حداکثر تلاش اصلاح هر ریشه، حداکثر ورود به فاز، سقف فراخوانی/پیام/زمان و توقف اضطراری.
- خطای login/rate-limit به‌جای retry، پروژه را متوقف می‌کند.
- در صورت شکست نهایی، وضعیت `failed` است؛ هرگز موفقیت ساختگی ساخته نمی‌شود.
- `DELIVERY_REPORT.md` در workspace پروژه نوشته می‌شود و تمایز واقعی/شبیه‌سازی را نشان می‌دهد.

---

## ۶. امنیت

- اجرای کد در workspace با محدودیت CPU/RAM/زمان/خروجی و مسیر امن.
- محیط پاک‌شده؛ حذف `AITOS_*` و اسرار از محیط سندباکس.
- بلاک‌لیست دستورهای مخرب و خواندن مسیرهای حساس.
- رد کردن نوشتن توکن‌های واقعی در فایل‌های تولیدشده.
- رمزنگاری نشست مرورگر و کلیدهای API با Fernet.
- RBAC بر اساس نقش، تأیید انسانی عملیات حساس، توقف اضطراری و لاگ ممیزی.
- محتوای فایل/وب/مدل به‌عنوان داده غیرقابل اعتماد علامت‌گذاری و در prompt محصور می‌شود.
- **محدودیت local sandbox:** ایزوله‌سازی شبکه کامل نیاز به namespace دارد و در این محیط مجاز نبود (`unshare -n` رد شد). برای مرز قوی از حالت Docker/VM/OpenSandbox استفاده کنید. جزئیات در `docs/security.md`.

---

## ۷. تست و گزارش واقعی

```bash
aitos test
```

نتیجه در این محیط: **۴۰ تست موفق** (unit، security، integration API، integration Chromium، recovery، e2e دمو، ارزیابی/تریس/پشتیبان/وب‌هوک/صدا/LangGraph و تست HTTP آداپتورها).

- **واقعی:** FastAPI/SQLite، sandbox و pytest واقعی، تولید فایل، git commit، تشخیص ۲ خطای واقعی (کد 200 و اعتبارسنجی خالی)، اصلاح و عبور ۳ تست، تحویل، ذخیره/بازیابی نشست Chromium با سایت محلی، رندر ۱۶ صفحهٔ رابط کاربری بدون خطای JS، اسنپ‌شات/بازیابی SQLite، امضای HMAC رویدادها، STT/TTS با سرور محلی، کامپایل و اجرای LangGraph روی همان فازها.
- **شبیه‌سازی:** پاسخ‌های مدل با ارائه‌دهندهٔ scripted تولید شده‌اند. تعداد فراخوانی‌ها و برچسب simulated در DB/گزارش ثبت است. تست‌های آداپتور HTTP در برابر سرور محلی، مسیر واقعی کد را می‌سنجند نه کلید زنده را.
- **آزمون‌نشده:** اتصال زنده به ChatGPT/Claude/Gemini/Qwen/DeepSeek/Grok/Copilot/Perplexity، API واقعی، Ollama، Docker sandbox، CUA/Pipecat/AstrBot. دلیل: نبود حساب/کلید/سرویس در محیط.

جزئیات دقیق: `docs/TEST_REPORT.md` و `PROGRESS.md`.

---

## ۸. ساختار مخزن

ساختار کامل در `AGENTS.md` و `README` این بخش:

```
apps/  core/  providers/  services/  packages/
integrations/  database/  migrations/  configs/  scripts/
tests/{unit,integration,security,e2e}/  docs/{adr,...}
Dockerfile  docker-compose.yml  .env.example  LICENSE
```

---

## ۹. نقشه راه

- انجام‌شده در 0.2.0: ارزیابی مدل با مجموعه‌های ثابت، خروجی تریس JSONL، پشتیبان‌گیری/بازیابی، کانال وب‌هوک امضاشده، یادداشت صوتی با STT/TTS اختیاری، آداپتور LangGraph، تشخیص Docling.
- فاز ۹–۱۰: اتصال زنده به سه سرویس با حساب کاربری، ثبت شواهد، تنظیم selectorها بر اساس DOM واقعی.
- Harden sandbox با Docker/VM، سیاست شبکه allowlist، اجازه‌نامه‌های دقیق‌تر.
- ادغام اختیاری OpenHands/Hindsight/OpenViking در `integrations/` و خروجی Langfuse/OTel از روی JSONL تریس.
- ارزیابی مداوم در محیطی با کلید واقعی (مجموعه‌های smoke/contract آماده‌اند).
- بسته‌بندی دسکتاپ (Electron/Tauri) و noVNC برای ورود مرورگر در نصب سرور.

---

## ۱۰. مجوز

کد این پروژه: Apache-2.0 (فایل `LICENSE`). مجوز وابستگی‌های خارجی جداگانه است؛ هیچ کدی از OpenTeam (PolyForm Noncommercial) یا AstrBot (AGPL-3.0) وارد نشده است. برای استفادهٔ تجاری، مجوز همهٔ وابستگی‌ها و شرایط سرویس ارائه‌دهندگان را بازبینی کنید.

---

## ۱۱. محدودیت‌های صادقانه

- دموی داخل مخزن یک پروژهٔ کوچک FastAPI است و کیفیت آن به کیفیت مدل واقعی وابسته است؛ ادعای «خودمختاری مطلق» یا «تولید هر پروژه‌ای» نداریم.
- selectorهای مرورگر به‌راحتی با تغییر UI سرویس‌ها می‌شکنند و باید قبل از استفادهٔ جدی به‌روزرسانی شوند.
- حالت local sandbox مرز امنیتی کامل نیست.
- در این محیط اتصال زنده به هیچ سرویس AI آزمون نشد؛ هر گزارش موفقیت باید همین محدودیت را همراه داشته باشد.
