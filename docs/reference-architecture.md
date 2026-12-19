# طرح معماری تیم خودمختار هوش مصنوعی (AI Team)

هدف: یک نرم‌افزار محلی که کاربر یک بار در حساب‌های وب مدل‌ها وارد شود، هدف پروژه را تعیین کند و تیم مدل‌ها با تقسیم کار، گفت‌وگو، تولید کد، اجرا، تست و بازبینی، خروجی قابل تحویل بسازد. اتصال وب فقط در صورت مجاز بودن طبق شرایط سرویس؛ API رسمی و مدل محلی مسیر جایگزین هستند.

## ۱. جدول انتخاب مخازن

اولویت P0 نسخه اولیه، P1 تکمیل، P2 اختیاری است. لینک‌ها مراجع بالادستی هستند، نه ادعای سازگاری آماده. موارد تکمیلی باید پیش از استفاده از نظر نسخه، مجوز و سازگاری بررسی شوند.

| بخش | انتخاب اصلی و لینک GitHub | مکمل / جایگزین | وظیفه و روش اتصال | اولویت |
|---|---|---|---|---|
| هسته مرکزی | [LangGraph](https://github.com/langchain-ai/langgraph) | [DeerFlow](https://github.com/bytedance/deer-flow) | گراف وظایف، checkpoint، حلقه اصلاح؛ DeerFlow مرجع معماری نه مدیر دوم | P0 |
| تیم مدل‌های وب | [OpenTeam](https://github.com/afumu/openteam) | [10x-chat](https://github.com/alexandrutodor/10x-chat) | مرجع گفت‌وگوی تیمی؛ انتخاب اجرایی اولیه 10x-chat به دلیل مجوز MIT؛ OpenTeam فقط استفاده غیرتجاری طبق مجوز | P0 |
| مرورگر و نشست | [Playwright](https://github.com/microsoft/playwright) | [Browser Use](https://github.com/browser-use/browser-use)، [Playwright MCP](https://github.com/microsoft/playwright-mcp) | پروفایل مجزا، ورود دستی، صف مستقل هر حساب | P0 |
| تشخیص عناصر | [Stagehand](https://github.com/browserbase/stagehand) | [Agent Browser](https://github.com/vercel-labs/agent-browser) | انتخابگرهای پایدار و بازیابی خطا؛ ابتدا Playwright ساده | P1 |
| حافظه دائمی | [Hindsight](https://github.com/vectorize-io/hindsight) | [OpenViking](https://github.com/volcengine/OpenViking) | بازیابی تصمیم‌ها و دانش پروژه؛ ابتدا فقط یکی | P1 |
| پردازش اسناد | [Docling](https://github.com/docling-project/docling) | [RAGFlow](https://github.com/infiniflow/ragflow) | تبدیل اسناد به متن ساختاریافته؛ RAG در صورت نیاز | P1 |
| کنترل کامپیوتر | [CUA](https://github.com/trycua/cua) | [Windows MCP](https://github.com/CursorTouch/Windows-MCP) | کنترل دسکتاپ ایزوله؛ Windows فقط در صورت نیاز | P2 |
| برنامه‌نویسی | [OpenHands](https://github.com/OpenHands/OpenHands) | [T3 Code](https://github.com/pingdotgg/t3code) | مرجع عامل توسعه؛ برای MVP ابزار اجرای patch و تست مستقل از مدل | P0 |
| اجرای ایمن | [OpenSandbox](https://github.com/alibaba/OpenSandbox) | [MCP Context Forge](https://github.com/IBM/mcp-context-forge) | اولی sandbox؛ دومی درگاه MCP است و جایگزین sandbox نیست | P0 |
| مدل محلی | [Ollama](https://github.com/ollama/ollama) | [llama.cpp](https://github.com/ggml-org/llama.cpp) | مدل پشتیبان و وظایف محلی | P1 |
| مدیریت API | [Bifrost](https://github.com/maximhq/bifrost) | [LiteLLM](https://github.com/BerriAI/litellm) | مسیریابی API رسمی؛ مسیر وب جداگانه | P1 |
| مدیریت کانتکست | [Context Mode](https://github.com/mksglu/context-mode) | [OpenViking](https://github.com/volcengine/OpenViking) | خلاصه‌سازی، بازیابی گزینشی، محدودیت حجم پیام | P1 |
| صوت | [Pipecat](https://github.com/pipecat-ai/pipecat) | — | ورودی و خروجی صوتی، جدا از موتور پروژه | P2 |
| پیام‌رسان | [AstrBot](https://github.com/AstrBotDevs/AstrBot) | [LangBot](https://github.com/langbot-app/LangBot) | اعلان و دریافت هدف با احراز هویت | P2 |
| رابط کاربری | [AionUi](https://github.com/iOfficeAI/AionUi) | [Open WebUI](https://github.com/open-webui/open-webui) | مرجع طراحی؛ رابط اختصاصی React برای کنترل پروژه | P1 |
| ارزیابی | [Langfuse](https://github.com/langfuse/langfuse) | [Promptfoo](https://github.com/promptfoo/promptfoo) | trace و ارزیابی پاسخ؛ تست کد مستقل | P1 |
| روش توسعه | [Superpowers](https://github.com/obra/superpowers) | — | برنامه‌ریزی، TDD و بازبینی | P1 |
| API داخلی | [FastAPI](https://github.com/fastapi/fastapi) | — | REST و SSE برای رابط و کنترل پروژه | P0 |
| وضعیت و صف | [PostgreSQL](https://github.com/postgres/postgres) | [SQLite](https://github.com/sqlite/sqlite) | وضعیت پایدار، پیام‌ها، وظایف و lease؛ SQLite برای MVP تک‌پردازه | P0 |
| نسخه‌بندی | [Git](https://github.com/git/git) | — | worktree مستقل هر وظیفه و ادغام کنترل‌شده | P0 |
| تست و CI | [pytest](https://github.com/pytest-dev/pytest) | [Playwright](https://github.com/microsoft/playwright) | تست واحد، یکپارچه و رابط کاربری | P0 |

Orca، Strata، Freefall، Ponytail و OpenUI از فهرست اولیه به دلیل ابهام در هویت دقیق مخزن یا همپوشانی، انتخاب قطعی نشده‌اند. برای نسخه اول ضروری نیستند.

## ۲. معماری و جریان داده

```mermaid
flowchart TD
 U[کاربر / داشبورد] --> API[FastAPI]
 API --> G[LangGraph Supervisor]
 G <--> DB[(State / Task / Message DB)]
 G <--> M[Memory / Documents]
 G --> R[Provider Router]
 R --> W[Browser Worker / 10x-chat]
 R --> A[Official API / Bifrost]
 R --> L[Ollama]
 W --> C[ChatGPT / Gemini / Claude / Qwen / others]
 C --> W
 W --> R
 R --> G
 G --> E[Execution Worker]
 E --> S[OpenSandbox / Git worktrees]
 S --> T[Tests / Review]
 T --> G
 G --> O[Delivery / Report]
```

مدل‌های وب مستقیم به یکدیگر متصل نیستند. مدیر مرکزی پیام و خروجی هر مدل را ثبت و برای نقش بعدی ارسال می‌کند. فقط مدیر مرکزی مجوز تخصیص کار و تغییر وضعیت دارد. پاسخ مدل به‌تنهایی مجوز اجرای فرمان نیست.

## ۳. نقش‌ها و اتصال مدل‌ها

| نقش | مدل پیشنهادی قابل تغییر | خروجی |
|---|---|---|
| مدیر | ChatGPT یا مدل محلی | برنامه، DAG وظایف، تصمیم ادامه/توقف |
| معمار | Claude | طراحی و قراردادها |
| محقق | Gemini | مستندات و منابع |
| توسعه‌دهنده | Qwen / Claude | patch و تست |
| بازبین | DeepSeek / ChatGPT | ایرادها و پیشنهاد اصلاح |
| QA | Gemini / مدل مستقل | سناریوهای تست و گزارش |

10x-chat طبق README از ChatGPT، Gemini، Claude، Grok، Perplexity و NotebookLM پشتیبانی می‌کند. Qwen و DeepSeek در فهرست تأییدشده آن نیستند؛ DeepSeek در OpenTeam ذکر شده است. برای Qwen آداپتور اختصاصی یا API رسمی لازم است. نقش‌ها صرفاً پیش‌فرض قابل تنظیم‌اند، نه رتبه‌بندی کیفیت مدل‌ها.

## ۴. ساختار پیشنهادی مخزن جدید

```text
ai-team/
  apps/
    api/                 # FastAPI, auth, SSE
    dashboard/           # React: team, tasks, live logs, approvals
  core/
    graph/               # supervisor, planner, reviewer, repair, delivery
    contracts/           # Task, Message, Artifact, ProviderResult
    scheduler/           # queue, lease, retry, cancellation
    policies/            # permissions, budgets, approval rules
  workers/
    browser/             # TypeScript / Playwright / 10x-chat wrapper
      adapters/          # chatgpt, gemini, claude, qwen, deepseek, grok
      sessions/          # profile registry; no credentials in Git
    executor/            # sandbox client, patch validation, test runner
    documents/           # Docling
  integrations/
    memory/              # Hindsight or OpenViking
    providers/           # official API, Ollama, Bifrost
    observability/       # Langfuse
    channels/            # Pipecat, AstrBot
  storage/               # migrations, repositories
  configs/               # roles.yaml, providers.yaml, policies.yaml
  prompts/               # versioned role prompts
  tests/                 # unit, integration, e2e, security
  infra/                 # compose.yaml, Dockerfiles
  docs/                  # ADR, runbooks, licenses
  AGENTS.md
  README.md
  .env.example
  .gitignore
```

## ۵. قراردادهای داخلی

```typescript
interface ProviderRequest {
  requestId: string; projectId: string; taskId: string;
  provider: string; conversationId?: string; prompt: string;
  artifactRefs: string[]; timeoutMs: number;
}
interface ProviderResult {
  requestId: string;
  status: 'ok' | 'login_required' | 'rate_limited' | 'timeout' | 'error';
  text?: string; conversationId?: string; artifactRefs?: string[];
}
interface Task {
  id: string; projectId: string; role: string; dependsOn: string[];
  acceptanceCriteria: string[]; attempt: number;
  status: 'queued' | 'running' | 'review' | 'passed' | 'failed' | 'blocked';
}
```

API پیشنهادی: `POST /projects`، `POST /projects/{id}/runs`، `GET /runs/{id}`، `GET /runs/{id}/events` (SSE)، `POST /runs/{id}/cancel`، `POST /runs/{id}/resume`، `POST /approvals/{id}`، `GET /providers`.

## ۶. گردش کار خودمختار

1. دریافت هدف، تعیین معیار پذیرش و بودجه زمان/درخواست.
2. ساخت برنامه و گراف وابستگی وظایف؛ تخصیص نقش‌ها.
3. اجرای موازی وظایف مستقل با worktree مجزا؛ ثبت پیام‌ها و artifactها.
4. دریافت patch ساختاریافته از مدل، اعتبارسنجی و اعمال در sandbox.
5. اجرای واقعی build، lint، تست و بررسی امنیت؛ ذخیره stdout/stderr.
6. بازبینی مستقل و بازگرداندن خطاها به توسعه‌دهنده؛ حداکثر سه تلاش اولیه برای هر وظیفه.
7. ادغام فقط پس از عبور تست‌ها؛ اجرای تست کل پروژه.
8. تحویل مخزن، راهنمای نصب، گزارش تست و محدودیت‌های باقی‌مانده. اگر معیارها برآورده نشد، وضعیت blocked/failed نه موفقیت ساختگی.

برای بازیابی پس از قطع سیستم: checkpoint پایدار، شناسه یکتای درخواست، lease و heartbeat، ثبت نتیجه قبل از تغییر وضعیت، جلوگیری از ارسال دوباره درخواست با نتیجه نامعلوم. برای هر پروفایل مرورگر فقط یک درخواست فعال؛ رعایت محدودیت سرویس و توقف هنگام CAPTCHA یا نیاز به ورود مجدد.

## ۷. نقشه توسعه و معیار پذیرش

| مرحله | کار | معیار پایان |
|---|---|---|
| ۱ | 10x-chat + Playwright، دو مدل وب | ورود دستی و حفظ نشست بعد از restart؛ ارسال و دریافت پاسخ واقعی |
| ۲ | LangGraph + DB + پیام‌رسانی داخلی | دو مدل به پاسخ یکدیگر ارجاع دهند؛ اجرای قابل بازیابی |
| ۳ | Git + sandbox + runner | تولید برنامه کوچک از صفر، اجرای تست و اصلاح خطا بدون مداخله معمول |
| ۴ | داشبورد و مدل‌های بیشتر | نمایش وضعیت، لاگ، توقف، ادامه و مدیریت نشست‌ها؛ آداپتور Qwen در صورت مجاز بودن |
| ۵ | حافظه، اسناد و ارزیابی | بازیابی تصمیم‌های قبلی، تست رگرسیون و ثبت trace |
| ۶ | صوت، پیام‌رسان، CUA | اتصال اختیاری بدون تغییر هسته |

## ۸. امنیت، مجوز و محدودیت‌ها

- پروفایل مرورگر حاوی اطلاعات حساس است؛ خارج از Git، با دسترسی محدود سیستم‌عامل، جدا از sandbox و بدون ارسال cookie/token به مدل‌ها نگهداری شود.
- اجرای کد با کاربر غیر root، محدودیت CPU/RAM/time، شبکه بسته پیش‌فرض و بدون mount کردن Docker socket یا فایل‌های شخصی. دسترسی شبکه فقط با allowlist لازم.
- خروجی مدل و محتوای سایت داده غیرقابل اعتماد است؛ جلوگیری از prompt injection، اعتبارسنجی patch و فرمان، محدودیت مسیر فایل و حذف اسرار از لاگ.
- خرید، انتشار عمومی، حذف داده مهم، ارسال اطلاعات محرمانه و تغییرات حساس نیازمند تأیید مشخص کاربر است. ورود اولیه و ورود مجدد ممکن است دستی باشد.
- اتوماسیون وب ممکن است طبق شرایط ارائه‌دهنده مجاز نباشد؛ از دور زدن CAPTCHA، محدودیت مصرف و کنترل دسترسی خودداری شود. اشتراک وب معادل API نامحدود نیست.
- OpenTeam (afumu) مجوز PolyForm Noncommercial 1.0.0 دارد؛ برای محصول تجاری بدون مجوز جداگانه استفاده نشود. 10x-chat طبق README مجوز MIT دارد، اما هشدار استفاده پژوهشی/آموزشی و رعایت شرایط سرویس دارد. OpenViking با AGPL-3.0 معرفی شده؛ تعهدات مجوز بررسی شود. مجوز همه وابستگی‌ها و commitهای دقیق پیش از انتشار ثبت شود.
- این طرح معماری است، نه نرم‌افزار نصب‌شده یا آزمایش‌شده. اتصال OpenHands به مدل وب به صورت آماده فرض نشده است؛ MVP از runner مستقل استفاده می‌کند. هیچ تضمینی برای خودمختاری مطلق یا کیفیت همه پروژه‌ها وجود ندارد.

## ۹. منابع بررسی‌شده و تصمیم نهایی

- [OpenTeam README](https://github.com/afumu/openteam) و [طراحی داخلی](https://github.com/afumu/openteam/blob/main/docs/DESIGN.md): مرجع همکاری مدل‌های وب و محدودیت مجوز.
- [10x-chat README](https://github.com/alexandrutodor/10x-chat): پروفایل پایدار، CLI و مدل‌های پشتیبانی‌شده.
- [DeerFlow backend](https://github.com/bytedance/deer-flow/blob/main/backend/README.md): مرجع معماری عامل، پیکربندی مدل و اجرای محلی؛ اتصال وب آماده تأیید نشده.
- [OpenTeam خودمیزبان](https://github.com/raghavpillai/openteam): مرجع فضای کاری مشترک و تیم دارای مرورگر/دسکتاپ؛ نه تأیید استفاده از چت وب به‌عنوان موتور مدل.
- [OpenViking](https://github.com/volcengine/OpenViking): مرجع مدیریت حافظه و کانتکست.

سایر لینک‌های جدول پیشنهادهای فنی هستند و در این بررسی تک‌تک باز و آزمایش نشده‌اند. پیش از پیاده‌سازی، لینک، مجوز، نسخه، API و تست سازگاری هر کدام را بررسی و نسخه را pin کنید.

**پایه نهایی پیشنهادی:** مخزن جدید با LangGraph + 10x-chat + Playwright + FastAPI + SQLite + Git + OpenSandbox. OpenTeam مرجع تجربه تیمی است، نه وابستگی اجباری. پس از اثبات چرخه کامل ساخت و تست، سایر اجزا به شکل افزونه اضافه شوند.
