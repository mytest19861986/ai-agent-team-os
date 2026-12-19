/* AI Agent Team OS — remaining pages. */
"use strict";

Object.assign(PAGES, {

  /* ------------------------------------------------------------- workflow */
  async workflow(r) {
    const projects = await api("/projects");
    state.projects = projects;
    const selected = r.params.get("project") || state.selectedProjectId || projects[0]?.id;
    state.selectedProjectId = selected;
    let detail = null;
    if (selected) { try { detail = await api(`/projects/${selected}`); } catch { detail = null; } }
    $("#view").innerHTML = `
      <div class="section-head"><div><h2>گردش کار خودمختار</h2><p>۱۷ فاز، بازیابی پس از راه‌اندازی مجدد و توقف/ادامه بدون از دست رفتن وضعیت.</p></div>
        <a class="btn ghost" href="#/settings">سیاست‌های اجرا</a></div>
      <div class="card" style="margin-bottom:16px"><div class="inline">
        <label class="small muted">پروژه</label>
        <select class="input" id="wf-project" style="max-width:320px">${projects.map((p) => `<option value="${p.id}" ${p.id === selected ? "selected" : ""}>${esc(p.title)}</option>`).join("")}</select>
        ${detail ? statusBadge(detail.status) : ""}<span class="badge">${detail ? esc(PHASE_FA[detail.phase] || detail.phase) : "—"} </span>
        ${detail ? ring(detail.progress, detail.status === "failed" ? "red" : "green") : ""}
      </div></div>
      ${detail ? `
        <div class="card pad-lg" style="margin-bottom:16px">
          <div class="card-header"><div><h3 class="card-title">خط فازها</h3><div class="card-sub">فاز فعلی: ${esc(PHASE_FA[detail.phase] || detail.phase)}</div></div>
          <div class="inline"><a class="btn sm" href="#/projects/${detail.id}">جزئیات</a><a class="btn sm ghost" href="#/logs">گزارش فاز</a></div></div>
          ${phaseChips(detail)}
          ${progress(detail.progress, detail.status === "failed" ? "red" : "green")}
        </div>
        <div class="grid two">
          <div class="card pad-lg"><h3 class="card-title" style="margin-bottom:12px">کنترل اجرا</h3>
            <div class="inline">
              ${["paused", "draft", "failed"].includes(detail.status) ? `<button class="btn primary" data-wf="start">ادامه / اجرا</button>` : ""}
              ${detail.status === "running" ? `<button class="btn warn" data-wf="pause">توقف</button>` : ""}
              ${!["delivered", "cancelled"].includes(detail.status) ? `<button class="btn danger" data-wf="cancel">لغو</button>` : ""}
              <a class="btn ghost" href="#/terminal?project=${detail.id}">ترمینال</a>
            </div>
            <div class="divider"></div>
            <div class="kv">
              <dt>حداکثر تلاش اصلاح</dt><dd>${fmtNum(state.settings?.max_fix_attempts || 3)}</dd>
              <dt>تلاش‌های ثبت‌شده</dt><dd class="mono ltr">${esc(JSON.stringify(detail.requirements?.workflow?.fix_attempts || {}))}</dd>
              <dt>تاریخچه تست</dt><dd>${fmtNum((detail.requirements?.workflow?.test_history || []).length)} اجرا</dd>
              <dt>فراخوانی مدل</dt><dd>${fmtNum(detail.usage?.provider_calls || 0)} (${fmtNum(detail.usage?.simulated_calls || 0)} شبیه‌سازی)</dd>
              <dt>بازگردانی پس از restart</dt><dd>فعال (auto_resume)</dd>
            </div>
            ${detail.error_summary ? `<div class="notice bad" style="margin-top:12px">${esc(detail.error_summary)}</div>` : ""}
          </div>
          <div class="card pad-lg"><h3 class="card-title" style="margin-bottom:12px">گزارش واقعی اجرا</h3>
            <div class="list">${(detail.requirements?.workflow?.test_history || []).slice(-5).reverse().map((t) => `<div class="list-item"><div class="grow"><div class="title mono ltr">${esc(t.command || "pytest")}</div><div class="sub">خروج ${t.exit_code} · ${fmtNum(t.passed)} پاس · ${fmtNum(t.failed_total)} خطا</div></div><span class="badge ${t.exit_code === 0 ? "ok" : "bad"}">${t.exit_code === 0 ? "موفق" : "ناموفق"}</span></div>`).join("") || `<div class="empty">تستی اجرا نشده است.</div>`}</div>
            <div class="divider"></div><div class="small muted">وضعیت پس از قطع اینترنت یا restart از SQLite بازیابی می‌شود؛ فقط وظایف با lease منقضی به صف برمی‌گردند.</div>
          </div>
        </div>` : `<div class="empty"><b>پروژه‌ای انتخاب نشده</b>ابتدا یک پروژه بسازید.</div>`}`;
    $("#wf-project")?.addEventListener("change", (e) => { state.selectedProjectId = e.target.value; location.hash = `#/workflow?project=${e.target.value}`; });
    $$("#view [data-wf]").forEach((b) => b.addEventListener("click", async () => {
      const act = b.dataset.wf;
      try {
        if (act === "start") await post(`/projects/${detail.id}/resume`);
        if (act === "pause") await post(`/projects/${detail.id}/pause`);
        if (act === "cancel") await post(`/projects/${detail.id}/cancel`);
        toast("عملیات ثبت شد.", "ok"); route();
      } catch (err) { toast(err.message, "bad"); }
    }));
  },

  /* ---------------------------------------------------------------- team */
  async team() {
    const [agents, catalog, providers] = await Promise.all([api("/agents"), api("/catalog"), api("/providers")]);
    state.agents = agents; state.catalog = catalog; state.providers = providers;
    const tab = state.teamTab || "agents";
    const teams = new Map();
    agents.forEach((a) => { if (a.team_id) teams.set(a.team_id, (teams.get(a.team_id) || []).concat(a)); });
    const roles = catalog.roles || [];
    $("#view").innerHTML = `
      <div class="section-head"><div><h2>ایجنت‌ها و تیم</h2><p>هر ایجنت نقش، مدل، حساب، حافظه و ابزار مجزای خود را دارد؛ یک مدل می‌تواند چند نقش داشته باشد.</p></div>
        <div class="inline"><button class="btn primary" data-team-act="add-agent">ایجنت جدید</button><a class="btn ghost" href="#/accounts">مدیریت حساب‌ها</a></div></div>
      <div class="tabs"><button class="tab ${tab === "agents" ? "active" : ""}" data-team-tab="agents">ایجنت‌ها (${agents.length})</button><button class="tab ${tab === "builder" ? "active" : ""}" data-team-tab="builder">تیم‌ساز</button></div>
      <div id="team-content">${tab === "agents" ? teamAgentsHtml(agents, teams) : teamBuilderHtml(roles, providers, teams)}</div>`;
    $$("[data-team-tab]").forEach((b) => b.addEventListener("click", () => { state.teamTab = b.dataset.teamTab; route(); }));
    $$("[data-team-act='add-agent']").forEach((b) => b.addEventListener("click", () => openAgentModal(roles, providers, teams)));
    $$("[data-team-act='edit']").forEach((b) => b.addEventListener("click", () => {
      const agent = agents.find((a) => a.id === b.dataset.agent);
      if (agent) openEditAgentModal(agent, roles, providers, teams);
    }));
    $$("[data-team-act='delete-agent']").forEach((b) => b.addEventListener("click", async () => {
      if (!confirm("ایجنت حذف شود؟ وظایف در حال اجرا باید ابتدا لغو شوند.")) return;
      try { await del(`/agents/${b.dataset.agent}`); toast("ایجنت حذف شد.", "ok"); route(); }
      catch (err) { toast(err.message, "bad"); }
    }));
    $$("[data-team-act='default']").forEach((b) => b.addEventListener("click", async () => {
      const account = $("#default-account")?.value;
      if (!account) { toast("یک حساب انتخاب کنید.", "warn"); return; }
      try { const t = await post("/teams/default", { account_id: account }); toast("تیم پیش‌فرض ساخته شد.", "ok"); route(); }
      catch (err) { toast(err.message, "bad"); }
    }));
    $("#team-builder-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const account = $("#tb-account").value;
      const selected = $$("#team-builder-form input[name=role]:checked").map((x) => x.value);
      if (!selected.length) { toast("حداقل یک نقش انتخاب کنید.", "warn"); return; }
      try {
        const members = selected.map((role) => {
          const r = roles.find((x) => x.key === role);
          return { role, account_id: account, model: $("#tb-model")?.value || "", max_parallel_tasks: Number($("#tb-parallel")?.value || 1) };
        });
        await post("/teams", { members, name_suffix: $("#tb-name")?.value || "" });
        toast("تیم ساخته شد.", "ok"); state.teamTab = "agents"; route();
      } catch (err) { toast(err.message, "bad"); }
    });
  },

  /* ------------------------------------------------------------ accounts */
  async accounts() {
    const [providers, pending] = await Promise.all([api("/providers"), api("/providers/manual/pending")]);
    state.providers = providers;
    $("#view").innerHTML = `
      <div class="section-head"><div><h2>حساب‌های هوش مصنوعی</h2><p>ورود دستی یک‌بار، ذخیره امن نشست، بازیابی پس از restart، و مسیر جایگزین API/مدل محلی.</p></div>
        <div class="inline"><button class="btn primary" data-acc="add">افزودن حساب</button><a class="btn ghost" href="#/browser">مرورگر داخلی</a></div></div>
      <div class="notice info">حساب‌های مرورگری نیازمند ورود دستی هستند. پلتفرم CAPTCHA، محدودیت مصرف یا کنترل دسترسی را دور نمی‌زند؛ در صورت مواجهه، اجرا متوقف و به شما اطلاع داده می‌شود. کلید API فقط رمزنگاری‌شده ذخیره می‌شود.</div>
      ${providers.length ? `<div class="grid three">${providers.map(providerCard).join("")}</div>` : `<div class="empty"><b>حسابی وجود ندارد</b>یک حساب مرورگر، API، Ollama یا شبیه‌سازی اضافه کنید.</div>`}
      <div class="card pad-lg" style="margin-top:18px"><div class="card-header"><div><h3 class="card-title">صف پاسخ دستی</h3><div class="card-sub">اگر ارائه‌دهنده‌ای «دستی» باشد، پاسخ مدل را اینجا وارد کنید. این مسیر به‌عنوان خودمختار گزارش نمی‌شود.</div></div></div>
        ${pending.length ? pending.map((m) => `<div class="card" style="margin-bottom:10px"><div class="small muted mono ltr">${esc(m.prompt.slice(0, 300))}</div><div class="field" style="margin-top:8px"><textarea class="input" id="manual-${esc(m.id)}" rows="3" placeholder="پاسخ مدل را اینجا paste کنید…"></textarea></div><button class="btn sm primary" data-manual="${esc(m.id)}">ثبت پاسخ</button></div>`).join("") : `<div class="empty">درخواست دستی در انتظار نیست.</div>`}
      </div>
      <div class="card pad-lg" style="margin-top:18px"><div class="card-header"><div><h3 class="card-title">مدیر مدل‌ها</h3><div class="card-sub">مدل هر حساب و مدل هر ایجنت (اولویت با ایجنت) قابل تنظیم است.</div></div></div>
        <div class="table-wrap"><table><thead><tr><th>حساب</th><th>سرویس</th><th>مدل</th><th>ایجنت‌ها</th><th>عملیات</th></tr></thead><tbody>${providers.map((p) => `<tr><td>${esc(p.label)}</td><td>${kindBadge(p.kind)} <span class="small muted">${esc(p.service)}</span></td><td><input class="input model-input" data-model="${p.id}" value="${esc(p.model || "")}" placeholder="model" /></td><td class="small">${state.agents.filter((a) => a.account_id === p.id).map((a) => esc(a.name)).join("، ") || "—"}</td><td><button class="btn sm" data-save-model="${p.id}">ذخیره</button></td></tr>`).join("")}</tbody></table></div></div>`;
    $$("[data-acc='add']").forEach((b) => b.addEventListener("click", openProviderModal));
    bindProviderActions();
    $$("[data-manual]").forEach((b) => b.addEventListener("click", async () => {
      const id = b.dataset.manual;
      const text = $("#manual-" + CSS.escape(id))?.value?.trim();
      if (!text) { toast("پاسخ خالی است.", "warn"); return; }
      try { await post(`/providers/manual/${id}/answer`, { response: text }); toast("پاسخ ثبت شد.", "ok"); route(); }
      catch (err) { toast(err.message, "bad"); }
    }));
    $$("[data-save-model]").forEach((b) => b.addEventListener("click", async () => {
      const id = b.dataset.saveModel;
      const model = $(`[data-model="${CSS.escape(id)}"]`)?.value || "";
      try { await patch(`/providers/${id}`, { config: { model } }); toast("مدل ذخیره شد.", "ok"); }
      catch (err) { toast(err.message, "bad"); }
    }));
  },

  /* ------------------------------------------------------------- browser */
  async browser() {
    const providers = (await api("/providers")).filter((p) => p.kind === "browser");
    state.providers = providers;
    const selected = state.browserAccountId && providers.some((p) => p.id === state.browserAccountId)
      ? state.browserAccountId : providers[0]?.id || "";
    state.browserAccountId = selected;
    if (!providers.length) {
      $("#view").innerHTML = `<div class="empty"><b>حساب مرورگری وجود ندارد</b>ابتدا در «حساب‌های هوش مصنوعی» یک حساب مرورگر اضافه کنید.</div><div style="margin-top:14px;text-align:center"><a class="btn primary" href="#/accounts">افزودن حساب</a></div>`;
      return;
    }
    const p = providers.find((x) => x.id === selected);
    $("#view").innerHTML = `
      <div class="section-head"><div><h2>مرورگر داخلی</h2><p>برای ورود دستی، صفحه را ببینید، کلیک/تایپ کنید و نشست رمزنگاری‌شده ذخیره می‌شود.</p></div>
        <div class="inline"><a class="btn ghost" href="#/accounts">حساب‌ها</a></div></div>
      <div class="card" style="margin-bottom:12px"><div class="inline">
        <label class="small muted">حساب</label><select class="input" id="browser-account" style="max-width:320px">${providers.map((x) => `<option value="${x.id}" ${x.id === selected ? "selected" : ""}>${esc(x.label)} (${esc(x.service)})</option>`).join("")}</select>
        ${healthBadge(p.health)}${p.simulated ? `<span class="badge sim">شبیه‌سازی</span>` : ""}
        <span class="small muted" id="browser-state">وضعیت نامشخص</span>
      </div></div>
      <div class="grid sidebar-main">
        <div>
          <div class="browser-frame">
            <div class="browser-bar"><div class="dots"><i></i><i></i><i></i></div>
              <input class="input ltr" id="browser-url" placeholder="https://…" style="flex:1" value="${esc(p.config?.base_url || "")}" />
              <button class="btn sm" id="browser-go">رفتن</button>
            </div>
            <img class="browser-shot" id="browser-shot" alt="screenshot" src="/api/browser/${p.id}/screenshot?t=${Date.now()}" />
            <div class="term-input"><input class="input ltr" id="browser-type" placeholder="متن را بنویسید و Enter بزنید…" /><button class="btn sm" id="browser-submit">تایپ و Enter</button><button class="btn sm ghost" id="browser-tab">Tab</button><button class="btn sm ghost" id="browser-esc">Esc</button><button class="btn sm ghost" id="browser-scroll">پایین</button></div>
          </div>
          <div class="inline" style="margin-top:10px"><button class="btn sm" id="browser-login">شروع ورود</button><button class="btn sm ghost" id="browser-stop">بستن مرورگر</button><button class="btn sm ghost" id="browser-refresh">به‌روزرسانی تصویر</button><a class="btn sm ghost" href="#/accounts">سلامت حساب</a></div>
          <div class="help" style="margin-top:8px">تصویر واقعی صفحه است؛ کلیک روی تصویر با مختصات متناسب منتقل می‌شود. این حالت برای تکمیل ورود دستی است، نه دور زدن محدودیت سرویس.</div>
        </div>
        <div class="card pad-lg">
          <h3 class="card-title" style="margin-bottom:12px">اطلاعات نشست</h3>
          <div class="kv"><dt>سرویس</dt><dd>${esc(p.service)}</dd><dt>نشست رمزنگاری‌شده</dt><dd>${p.session?.encrypted_state ? "بله" : "خیر"}</dd><dt>حجم state</dt><dd>${fmtNum(p.session?.state_bytes || 0)} بایت</dd><dt>پروفایل مستقل</dt><dd>${p.session?.profile_dir ? "بله" : "خیر"}</dd><dt>سلامت</dt><dd>${healthBadge(p.health)} ${esc(p.health_detail || "")}</dd></div>
          <div class="divider"></div>
          <div class="small muted">کوکی و توکن خام به مدل یا لاگ ارسال نمی‌شود. فقط متن پاسخ قابل مشاهده مدل است. برای امنیت بیشتر، داده‌ها را روی دیسک رمزنگاری‌شده نگه دارید.</div>
          <div class="divider"></div>
          <div class="small muted">نشست پس از restart با state رمزنگاری‌شده بازیابی می‌شود؛ تست خودکار با Chromium واقعی در environments محلی انجام شده است.</div>
        </div>
      </div>`;
    $("#browser-account")?.addEventListener("change", (e) => { state.browserAccountId = e.target.value; route(); });
    const refresh = () => { const img = $("#browser-shot"); if (img) img.src = `/api/browser/${p.id}/screenshot?t=${Date.now()}`; loadBrowserInfo(p.id); };
    $("#browser-refresh")?.addEventListener("click", refresh);
    $("#browser-go")?.addEventListener("click", async () => {
      const url = $("#browser-url").value.trim(); if (!url) return;
      try { await post(`/browser/${p.id}/navigate`, { url }); refresh(); } catch (err) { toast(err.message, "bad"); }
    });
    $("#browser-submit")?.addEventListener("click", async () => {
      const text = $("#browser-type").value; if (!text) return;
      try { await post(`/browser/${p.id}/type`, { text, submit: true }); $("#browser-type").value = ""; refresh(); } catch (err) { toast(err.message, "bad"); }
    });
    $("#browser-type")?.addEventListener("keydown", async (e) => { if (e.key === "Enter") { e.preventDefault(); $("#browser-submit")?.click(); } });
    $("#browser-tab")?.addEventListener("click", () => post(`/browser/${p.id}/key`, { key: "Tab" }).then(refresh).catch((e) => toast(e.message, "bad")));
    $("#browser-esc")?.addEventListener("click", () => post(`/browser/${p.id}/key`, { key: "Escape" }).then(refresh).catch((e) => toast(e.message, "bad")));
    $("#browser-scroll")?.addEventListener("click", () => post(`/browser/${p.id}/scroll`, { dy: 500, dx: 0 }).then(refresh).catch((e) => toast(e.message, "bad")));
    $("#browser-login")?.addEventListener("click", async () => {
      try { await post(`/providers/${p.id}/login`, { headless: true }); toast("فرایند ورود آغاز شد؛ در همین صفحه وارد شوید.", "ok"); setTimeout(refresh, 2000); }
      catch (err) { toast(err.message, "bad"); }
    });
    $("#browser-stop")?.addEventListener("click", async () => { try { await post(`/providers/${p.id}/login/stop`); toast("مرورگر بسته شد.", "ok"); } catch (err) { toast(err.message, "bad"); } });
    $("#browser-shot")?.addEventListener("click", async (e) => {
      const img = e.currentTarget;
      const rect = img.getBoundingClientRect();
      const x = ((e.clientX - rect.left) / rect.width) * (img.naturalWidth || 1280);
      const y = ((e.clientY - rect.top) / rect.height) * (img.naturalHeight || 900);
      try { await post(`/browser/${p.id}/click`, { x, y }); setTimeout(refresh, 500); } catch (err) { toast(err.message, "bad"); }
    });
    loadBrowserInfo(p.id);
  },

  /* ---------------------------------------------------------------- chat */
  async chat() {
    const projects = await api("/projects");
    state.projects = projects;
    const pid = new URLSearchParams(location.hash.split("?")[1] || "").get("project") || state.selectedProjectId || projects[0]?.id;
    state.selectedProjectId = pid;
    state.project = projects.find((p) => p.id === pid) || null;
    let msgs = [];
    if (pid) msgs = await api(`/projects/${pid}/messages?limit=300`);
    $("#view").innerHTML = `
      <div class="section-head"><div><h2>گفت‌وگوی تیم</h2><p>پیام‌های ساختاریافته و قابل بازیابی میان ایجنت‌ها و کاربر؛ محتوای مدل داده غیرقابل اعتماد است.</p></div>
        <div class="inline"><select class="input" id="chat-project" style="max-width:320px">${projects.map((p) => `<option value="${p.id}" ${p.id === pid ? "selected" : ""}>${esc(p.title)}</option>`).join("")}</select></div></div>
      <div class="card pad-lg">
        <div class="card-header"><div><h3 class="card-title">پیام‌های تیم</h3><div class="card-sub">پیام کاربر به تیم نمایش داده می‌شود؛ پاسخ ایجنت‌ها از اجرای واقعی گردش کار می‌آید.</div></div><span class="badge">${fmtNum(msgs.length)} پیام</span></div>
        <div class="chat-log" id="chat-log">${msgs.map(chatMessage).join("") || `<div class="empty">پیامی نیست.</div>`}</div>
        <div class="chat-input" style="margin-top:10px"><button class="btn ghost" id="voice-mic" title="دیکتهٔ گفتاری (Web Speech API)">🎤</button><textarea class="input" id="chat-text" rows="2" placeholder="پیام خود را بنویسید…"></textarea><button class="btn primary" id="chat-send">ارسال</button><button class="btn ghost" id="voice-speak" title="خواندن آخرین پیام">🔊</button></div>
        <div class="small muted" style="margin-top:8px">دیکته و پخش صدا در مرورگر انجام می‌شود؛ اگر Web Speech API در دسترس نباشد دکمه‌ها غیرفعال می‌مانند. فایل‌های صوتی و رونویسی در «صدا» فقط با تنظیم اختیاری سرور ارسال می‌شوند.</div>
      </div>`;
    $("#chat-project")?.addEventListener("change", (e) => { state.selectedProjectId = e.target.value; location.hash = `#/chat?project=${e.target.value}`; });
    const send = async () => {
      const text = $("#chat-text").value.trim(); if (!text) return;
      try { const m = await post(`/projects/${pid}/messages`, { content: text }); appendChatMessage($("#chat-log"), m); $("#chat-text").value = ""; }
      catch (err) { toast(err.message, "bad"); }
    };
    $("#chat-send")?.addEventListener("click", send);
    $("#chat-text")?.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } });
    // ---- voice (browser Web Speech API, graceful degradation) -----------------
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    const mic = $("#voice-mic");
    if (mic) {
      if (!SR) { mic.disabled = true; mic.title = "مرورگر از تشخیص گفتار پشتیبانی نمی‌کند"; }
      else {
        let listening = false;
        mic.addEventListener("click", () => {
          if (listening) return;
          try {
            const rec = new SR();
            rec.lang = "fa-IR";
            rec.interimResults = false;
            rec.maxAlternatives = 1;
            rec.onresult = (ev) => { const t = Array.from(ev.results)[0]?.[0]?.transcript || ""; const box = $("#chat-text"); if (box) box.value = (box.value + " " + t).trim(); };
            rec.onerror = (ev) => toast("تشخیص گفتار: " + (ev.error || "خطا"), "bad");
            rec.onend = () => { listening = false; mic.classList.remove("primary"); };
            listening = true; mic.classList.add("primary"); rec.start();
          } catch (err) { toast("دسترسی به میکروفون ممکن نشد.", "bad"); listening = false; }
        });
      }
    }
    const speak = $("#voice-speak");
    if (speak) {
      if (!window.speechSynthesis) { speak.disabled = true; speak.title = "مرورگر از گفتار پشتیبانی نمی‌کند"; }
      else speak.addEventListener("click", () => {
        const last = (msgs.slice().reverse().find((m) => m.content && m.content.trim()) || {}).content;
        if (!last) { toast("پیامی برای خواندن نیست.", "warn"); return; }
        window.speechSynthesis.cancel();
        const u = new SpeechSynthesisUtterance(last.slice(0, 400));
        u.lang = "fa-IR";
        window.speechSynthesis.speak(u);
      });
    }
  },

  /* ------------------------------------------------------------ activity */
  async activity() {
    const events = await api("/events/history?limit=300");
    state.events = events;
    $("#view").innerHTML = `
      <div class="section-head"><div><h2>فعالیت زنده</h2><p>رویدادهای واقعی: فاز، وظیفه، فراخوانی مدل، سندباکس، فایل و تأیید.</p></div>
        <div class="inline"><label class="toggle"><input type="checkbox" id="activity-pause" ${state.activityPaused ? "checked" : ""}/> توقف نمایش</label><button class="btn sm ghost" id="activity-clear">پاک کردن نمایش</button></div></div>
      <div class="grid sidebar-main">
        <div class="card pad-lg"><div class="card-header"><h3 class="card-title">جریان رویدادها</h3><span class="badge ok">زنده</span></div>
          <div class="timeline" id="activity-feed">${events.map((ev) => `<div class="timeline-item"><div class="time">${fmtDate(ev.ts ? new Date(ev.ts * 1000).toISOString() : null)}</div><div class="txt">${esc(eventText(ev))}</div><div class="small dim">${esc(ev.type || "")}</div></div>`).join("") || `<div class="empty">رویدادی ثبت نشده است.</div>`}
        </div>
        <div class="card pad-lg"><h3 class="card-title" style="margin-bottom:10px">راهنمای انواع رویداد</h3><div class="small muted" style="line-height:2">project.phase: تغییر فاز واقعی<br/>task.changed: وضعیت وظیفه<br/>provider.call: فراخوانی مدل و برچسب شبیه‌سازی<br/>sandbox.run: اجرای کد و کد خروج<br/>approval.requested: درخواست تأیید انسانی<br/>file.changed: تغییر فایل واقعی</div>
        </div>
      </div>`;
    $("#activity-pause")?.addEventListener("change", (e) => { state.activityPaused = e.target.checked; });
    $("#activity-clear")?.addEventListener("click", () => { const f = $("#activity-feed"); if (f) f.innerHTML = `<div class="empty">نمایش پاک شد؛ رویدادهای جدید دوباره اضافه می‌شوند.</div>`; });
  },

  /* ---------------------------------------------------------------- tasks */
  async tasks() {
    const projects = await api("/projects");
    state.projects = projects;
    const pid = new URLSearchParams(location.hash.split("?")[1] || "").get("project") || state.selectedProjectId || projects[0]?.id;
    state.selectedProjectId = pid;
    const tasks = pid ? await api(`/projects/${pid}/tasks`) : [];
    $("#view").innerHTML = `
      <div class="section-head"><div><h2>تابلو وظایف</h2><p>وضعیت واقعی وظایف، نقش مسئول، اولویت و لغو.</p></div>
        <div class="inline"><select class="input" id="task-project" style="max-width:320px">${projects.map((p) => `<option value="${p.id}" ${p.id === pid ? "selected" : ""}>${esc(p.title)}</option>`).join("")}</select></div></div>
      ${pid ? `<div class="notice info">${fmtNum(tasks.length)} وظیفه · ${fmtNum(tasks.filter((t) => t.status === "passed").length)} تکمیل · ${fmtNum(tasks.filter((t) => t.status === "running").length)} در حال اجرا</div>${taskBoard(tasks, false)}` : `<div class="empty"><b>پروژه‌ای وجود ندارد</b>ابتدا یک پروژه بسازید.</div>`}`;
    $("#task-project")?.addEventListener("change", (e) => { state.selectedProjectId = e.target.value; location.hash = `#/tasks?project=${e.target.value}`; });
    bindTaskActions(pid);
  },

  /* ---------------------------------------------------------------- files */
  async files() {
    const projects = await api("/projects");
    state.projects = projects;
    const pid = new URLSearchParams(location.hash.split("?")[1] || "").get("project") || state.selectedProjectId || projects[0]?.id;
    state.selectedProjectId = pid;
    if (!pid) { $("#view").innerHTML = `<div class="empty"><b>پروژه‌ای وجود ندارد</b></div>`; return; }
    const files = await api(`/projects/${pid}/files`);
    if (!state.filePath || !files.some((f) => f.path === state.filePath)) {
      state.filePath = files[0]?.path || "";
      state.fileContent = state.filePath ? (await api(`/projects/${pid}/files/content?path=${encodeURIComponent(state.filePath)}`)).content : "";
    }
    $("#view").innerHTML = `
      <div class="section-head"><div><h2>فایل و کد</h2><p>فضای کاری واقعی پروژه؛ ذخیره، ویرایش و حذف با محدودیت مسیر.</p></div>
        <div class="inline"><select class="input" id="file-project" style="max-width:320px">${projects.map((p) => `<option value="${p.id}" ${p.id === pid ? "selected" : ""}>${esc(p.title)}</option>`).join("")}</select><a class="btn sm ghost" href="#/terminal?project=${pid}">ترمینال</a></div></div>
      ${await filesPanel(pid, false)}`;
    $("#file-project")?.addEventListener("change", (e) => { state.selectedProjectId = e.target.value; state.filePath = ""; state.fileContent = ""; location.hash = `#/files?project=${e.target.value}`; });
    bindFileEditor(pid);
  },

  /* -------------------------------------------------------------- terminal */
  async terminal() {
    const projects = await api("/projects");
    state.projects = projects;
    const pid = new URLSearchParams(location.hash.split("?")[1] || "").get("project") || state.selectedProjectId || projects[0]?.id;
    state.selectedProjectId = pid;
    const p = projects.find((x) => x.id === pid);
    state.terminalHistory = state.terminalHistory || [];
    $("#view").innerHTML = `
      <div class="section-head"><div><h2>ترمینال</h2><p>اجرای فرمان در فضای کاری پروژه با محدودیت منابع، مسیر و دستورهای خطرناک.</p></div>
        <div class="inline"><select class="input" id="term-project" style="max-width:320px">${projects.map((x) => `<option value="${x.id}" ${x.id === pid ? "selected" : ""}>${esc(x.title)}</option>`).join("")}</select></div></div>
      <div class="notice ${state.settings?.sandbox_mode === "docker" ? "ok" : "warn"}">سندباکس: <b>${esc(state.settings?.sandbox_mode || "local")}</b> · شبکه: <b>${esc(state.settings?.sandbox_network || "none")}</b>. حالت local شبکه را به‌صورت کامل ایزوله نمی‌کند؛ برای مرز قوی‌تر از Docker/VM استفاده کنید.</div>
      <div class="term">
        <div class="term-head"><span>workspace@aitos</span><span>·</span><span class="small">${esc(p?.title || "")}</span><span class="spacer"></span><span class="badge ${state.settings?.sandbox_mode === "docker" ? "ok" : "warn"}">${esc(state.settings?.sandbox_mode || "local")}</span></div>
        <div class="term-body" id="term-output"><span class="dim">آماده. مثال: python -m pytest -q -p no:cacheprovider</span></div>
        <div class="term-input"><span class="mono" style="color:var(--accent)">$</span><input class="input" id="term-cmd" placeholder="python -m pytest -q" /><button class="btn primary sm" id="term-run">اجرای فرمان</button></div>
      </div>
      <div class="card pad-lg" style="margin-top:16px"><h3 class="card-title" style="margin-bottom:10px">تاریخچه نمایش</h3><div id="term-history" class="small muted">${state.terminalHistory.map((x) => `<div class="mono ltr">${esc(x)}</div>`).join("") || "—"}
      </div>`;
    $("#term-project")?.addEventListener("change", (e) => { state.selectedProjectId = e.target.value; location.hash = `#/terminal?project=${e.target.value}`; });
    const run = async () => {
      const command = $("#term-cmd").value.trim(); if (!command) return;
      const out = $("#term-output");
      out.innerHTML += `\n<div class="cmd">$ ${esc(command)}</div>`;
      try {
        const res = await post(`/projects/${pid}/terminal`, { command, timeout_s: 60 });
        out.innerHTML += `<div>${esc(res.stdout || "")}</div>${res.stderr ? `<div class="err">${esc(res.stderr)}</div>` : ""}
        <div class="dim">exit=${res.exit_code} · ${res.mode} · network_isolated=${res.network_isolated}${res.blocked ? " · مسدود: " + esc(res.blocked_reason) : ""}</div>`;
        state.terminalHistory.unshift(command); state.terminalHistory = state.terminalHistory.slice(0, 20);
      } catch (err) { out.innerHTML += `<div class="err">${esc(err.message)}</div>`; toast(err.message, "bad"); }
      out.scrollTop = out.scrollHeight; $("#term-cmd").value = "";
    };
    $("#term-run")?.addEventListener("click", run);
    $("#term-cmd")?.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); run(); } });
  },

  /* --------------------------------------------------------------- memory */
  async memory() {
    const projects = await api("/projects");
    state.projects = projects;
    const pid = new URLSearchParams(location.hash.split("?")[1] || "").get("project") || state.selectedProjectId || projects[0]?.id;
    state.selectedProjectId = pid;
    const tab = state.memoryTab || "memory";
    let memories = [], docs = [], hits = [];
    if (pid) {
      if (tab === "memory") memories = await api(`/projects/${pid}/memory`);
      else { docs = await api(`/projects/${pid}/documents`); }
    }
    $("#view").innerHTML = `
      <div class="section-head"><div><h2>حافظه و اسناد</h2><p>حافظه پروژه (تصمیم‌ها و درس‌ها) و پردازش اسناد برای زمینه‌سازی مدل.</p></div>
        <div class="inline"><select class="input" id="mem-project" style="max-width:320px">${projects.map((x) => `<option value="${x.id}" ${x.id === pid ? "selected" : ""}>${esc(x.title)}</option>`).join("")}</select></div></div>
      <div class="tabs"><button class="tab ${tab === "memory" ? "active" : ""}" data-mem-tab="memory">حافظه (${memories.length})</button><button class="tab ${tab === "docs" ? "active" : ""}" data-mem-tab="docs">اسناد (${docs.length})</button></div>
      ${!pid ? `<div class="empty"><b>پروژه‌ای وجود ندارد</b></div>` : tab === "memory" ? `
        <div class="grid sidebar-main">
          <div class="card pad-lg"><h3 class="card-title" style="margin-bottom:12px">ورودی‌های حافظه</h3>
            <div class="list">${memories.map((m) => `<div class="list-item"><div class="grow"><div class="title">${esc(m.content)}</div><div class="sub">${esc(m.kind)} · اهمیت ${m.importance} · ${fmtDate(m.created_at)}${m.tags?.length ? " · " + esc(m.tags.join("، ")) : ""}</div></div><button class="btn sm danger" data-mem-del="${m.id}">حذف</button></div>`).join("") || `<div class="empty">حافظه‌ای ثبت نشده است.</div>`}
        </div>
      </div>
          <div class="card pad-lg"><h3 class="card-title" style="margin-bottom:12px">افزودن / جست‌وجو</h3>
            <form id="mem-add"><div class="field"><label>محتوا</label><textarea class="input" id="mem-text" rows="3" placeholder="تصمیم، درس یا واقعیت پروژه…"></textarea></div><div class="grid two"><div class="field"><label>نوع</label><select class="input" id="mem-kind"><option>note</option><option>fact</option><option>decision</option><option>lesson</option></select></div><div class="field"><label>اهمیت (۱–۵)</label><input class="input" id="mem-imp" type="number" min="1" max="5" value="2" /></div></div><button class="btn primary" type="submit">ذخیره در حافظه</button></form>
            <div class="divider"></div>
            <div class="field"><label>جست‌وجو</label><div class="inline"><input class="input" id="mem-search" placeholder="مثلاً تصمیم 201" /><button class="btn sm" id="mem-go">جست‌وجو</button></div></div>
            <div id="mem-hits"></div>
          </div>
        </div>` : `
        <div class="grid two">
          <div class="card pad-lg"><h3 class="card-title" style="margin-bottom:12px">اسناد پردازش‌شده</h3>
            <div class="list">${docs.map((d) => `<div class="list-item"><div class="grow"><div class="title mono ltr">${esc(d.source)}</div><div class="sub">${fmtNum(d.chunks)} قطعه · ${fmtDate(d.created_at)}</div></div></div>`).join("") || `<div class="empty">سندی بارگذاری نشده است.</div>`}
        </div>
        <div class="divider"></div>
        <form id="doc-upload"><div class="field"><label>بارگذاری سند (txt/md/csv/json/pdf)</label><input class="input" type="file" name="file" required /></div><button class="btn primary" type="submit">بارگذاری و پردازش</button></form>
          </div>
          <div class="card pad-lg"><h3 class="card-title" style="margin-bottom:12px">جست‌وجوی اسناد</h3>
            <div class="field"><input class="input" id="doc-search" placeholder="عبارت…" /></div><button class="btn" id="doc-go">جست‌وجو</button><div id="doc-hits" style="margin-top:12px"></div>
          </div>
        </div>`}`;
    $("#mem-project")?.addEventListener("change", (e) => { state.selectedProjectId = e.target.value; location.hash = `#/memory?project=${e.target.value}`; });
    $$("[data-mem-tab]").forEach((b) => b.addEventListener("click", () => { state.memoryTab = b.dataset.memTab; route(); }));
    $("#mem-add")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      try { await post(`/projects/${pid}/memory`, { content: $("#mem-text").value, kind: $("#mem-kind").value, importance: Number($("#mem-imp").value) }); toast("حافظه ثبت شد.", "ok"); route(); }
      catch (err) { toast(err.message, "bad"); }
    });
    $("#mem-go")?.addEventListener("click", async () => {
      const q = $("#mem-search").value.trim(); if (!q) return;
      try { const hits = await api(`/projects/${pid}/memory?q=${encodeURIComponent(q)}`); $("#mem-hits").innerHTML = `<div class="list">${hits.map((m) => `<div class="list-item"><div class="grow"><div class="title">${esc(m.content)}</div><div class="sub">${esc(m.kind)} · اهمیت ${m.importance}</div></div></div>`).join("") || `<div class="empty">نتیجه‌ای نیست.</div>`}
      </div>`; }
      catch (err) { toast(err.message, "bad"); }
    });
    $$("[data-mem-del]").forEach((b) => b.addEventListener("click", async () => { try { await del(`/projects/${pid}/memory/${b.dataset.memDel}`); toast("حافظه حذف شد.", "ok"); route(); } catch (err) { toast(err.message, "bad"); } }));
    $("#doc-upload")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const file = e.target.file.files[0]; if (!file) return;
      const fd = new FormData(); fd.append("file", file);
      try { await api(`/projects/${pid}/documents`, { method: "POST", body: fd }); toast("سند پردازش شد.", "ok"); route(); }
      catch (err) { toast(err.message, "bad"); }
    });
    $("#doc-go")?.addEventListener("click", async () => {
      const q = $("#doc-search").value.trim(); if (!q) return;
      try { const hits = await api(`/projects/${pid}/documents/search?q=${encodeURIComponent(q)}`); $("#doc-hits").innerHTML = `<div class="list">${hits.map((h) => `<div class="list-item"><div class="grow"><div class="title">${esc(h.source)} #${h.chunk_index}</div><div class="sub">${esc(h.content.slice(0, 180))}</div></div></div>`).join("") || `<div class="empty">نتیجه‌ای نیست.</div>`}
      </div>`; }
      catch (err) { toast(err.message, "bad"); }
    });
  },

  /* ----------------------------------------------------------------- logs */
  async logs() {
    const tab = state.logsTab || "audit";
    let rows = [];
    if (tab === "audit") rows = await api("/audit?limit=300");
    else if (tab === "calls") rows = await api("/calls?limit=300");
    else rows = await api("/events/history?limit=300");
    $("#view").innerHTML = `
      <div class="section-head"><div><h2>لاگ‌ها</h2><p>ممیزی امنیتی، فراخوانی مدل و رویدادهای سیستم؛ بدون اسرار.</p></div><button class="btn sm ghost" id="logs-refresh">به‌روزرسانی</button></div>
      <div class="tabs"><button class="tab ${tab === "audit" ? "active" : ""}" data-logs-tab="audit">ممیزی (${rows.length})</button><button class="tab ${tab === "calls" ? "active" : ""}" data-logs-tab="calls">فراخوانی مدل</button><button class="tab ${tab === "events" ? "active" : ""}" data-logs-tab="events">رویدادها</button></div>
      ${tab === "audit" ? `<div class="table-wrap"><table><thead><tr><th>زمان</th><th>بازیگر</th><th>عملیات</th><th>هدف</th><th>نتیجه</th><th>جزئیات</th></tr></thead><tbody>${rows.map((a) => `<tr><td class="small">${fmtDate(a.ts)}</td><td class="small">${esc(a.actor_type)}<br/><span class="dim mono">${esc(a.actor_id)}</span></td><td class="mono ltr">${esc(a.action)}</td><td class="small mono ltr">${esc(a.target)}</td><td><span class="badge ${a.outcome === "ok" ? "ok" : a.outcome === "denied" ? "bad" : "warn"}">${esc(a.outcome)}</span></td><td class="small dim">${esc(JSON.stringify(a.details || {}).slice(0, 180))}</td></tr>`).join("")}</tbody></table></div>` : tab === "calls" ? `<div class="table-wrap"><table><thead><tr><th>زمان</th><th>مدل</th><th>وضعیت</th><th>شبیه‌سازی</th><th>مدت</th><th>پروژه</th><th>خطا</th></tr></thead><tbody>${rows.map((c) => `<tr><td class="small">${fmtDate(c.created_at)}</td><td>${esc(c.provider)}<br/><span class="dim mono small">${esc(c.model)}</span></td><td><span class="badge ${c.status === "ok" ? "ok" : "bad"}">${esc(c.status)}</span></td><td>${c.simulated ? `<span class="badge sim">بله</span>` : `<span class="badge ok">واقعی</span>`}
    </td><td class="mono">${fmtNum(c.duration_ms)}ms</td><td class="small mono">${esc(c.project_id || "—")}</td><td class="small dim">${esc(c.error || "")}</td></tr>`).join("")}</tbody></table></div>` : `<div class="card pad-lg"><div class="timeline">${rows.map((ev) => `<div class="timeline-item"><div class="time">${fmtDate(ev.ts ? new Date(ev.ts * 1000).toISOString() : null)}</div><div class="txt">${esc(eventText(ev))}</div></div>`).join("")}
    </div>
  </div>`}`;
    $$("[data-logs-tab]").forEach((b) => b.addEventListener("click", () => { state.logsTab = b.dataset.logsTab; route(); }));
    $("#logs-refresh")?.addEventListener("click", () => route());
  },

  /* ----------------------------------------------------------- evaluation */
  async evaluation(r) {
    const projects = await api("/projects");
    const providers = await api("/providers");
    state.projects = projects;
    const pid = new URLSearchParams(location.hash.split("?")[1] || "").get("project") || state.selectedProjectId || projects[0]?.id;
    state.selectedProjectId = pid;
    const p = projects.find((x) => x.id === pid);
    let v = null;
    if (pid) v = await api(`/projects/${pid}/validation`);
    const criteria = v?.validation?.criteria || [];
    const passed = criteria.filter((c) => c.verified === true).length;
    const failed = criteria.filter((c) => c.verified === false).length;
    const unverified = criteria.filter((c) => c.verified === null || c.verified === undefined).length;
    $("#view").innerHTML = `
      <div class="section-head"><div><h2>ارزیابی</h2><p>گزارش واقعی معیارهای پذیرش، تست‌ها و تمایز فراخوانی واقعی/شبیه‌سازی.</p></div>
        <div class="inline"><select class="input" id="eval-project" style="max-width:320px">${projects.map((x) => `<option value="${x.id}" ${x.id === pid ? "selected" : ""}>${esc(x.title)}</option>`).join("")}</select></div></div>
      <div class="card pad-lg" style="margin-bottom:16px">
        <div class="card-header"><div><h3 class="card-title">اجرای مجموعهٔ ارزیابی مدل</h3><div class="card-sub">مجموعه‌های ثابت روی یک حساب اجرا می‌شوند؛ نتیجهٔ حساب شبیه‌سازی به‌صراحت جدا برچسب می‌خورد.</div></div>
          <div class="inline">
            <select class="input" id="eval-account" style="max-width:260px">${providers.map((x) => `<option value="${x.id}">${esc(x.label)} (${esc(x.service)}${x.simulated ? " · شبیه‌سازی" : ""})</option>`).join("") || `<option value="">حسابی نیست</option>`}
            </select>
            <select class="input" id="eval-suite" style="max-width:200px"><option value="smoke">Smoke (مدل زنده/محلی)</option><option value="echo">Echo (شبیه‌سازی)</option><option value="contract">Contract (JSON فازها)</option></select>
            <button class="btn primary" id="eval-run" ${providers.length ? "" : "disabled"}>اجرا و اندازه‌گیری</button>
          </div>
      </div>
      <div id="eval-results" class="table-wrap"><div class="empty">هنوز ارزیابی ثبت نشده است.</div></div>
        <div class="inline" style="margin-top:10px"><a class="btn ghost" href="/api/projects/${esc(pid || "")}/traces" target="_blank" rel="noopener">خروجی تریس‌ها (JSONL)</a><span class="small muted">بدون متن پرامپت، پیام و کلید؛ فقط وضعیت، طول و زمان.</span></div>
      </div>
      ${!p ? `<div class="empty"><b>پروژه‌ای وجود ندارد</b></div>` : `
        <div class="stat-grid" style="grid-template-columns:repeat(4,minmax(0,1fr))">
          <div class="stat good"><div class="label">معیار تأییدشده</div><div class="value">${fmtNum(passed)}</div><div class="hint">با اجرای واقعی کد/فایل</div></div>
          <div class="stat ${failed ? "bad" : ""}"><div class="label">معیار ردشده</div><div class="value">${fmtNum(failed)}</div><div class="hint">تست یا شاهد ناموفق</div></div>
          <div class="stat"><div class="label">غیرقابل تأیید ماشین</div><div class="value">${fmtNum(unverified)}</div><div class="hint">نیازمند داوری انسانی/مدل</div></div>
          <div class="stat ${v.total_calls === v.simulated_calls ? "" : "good"}"><div class="label">فراخوانی مدل</div><div class="value">${fmtNum(v.total_calls)}</div><div class="hint">${fmtNum(v.simulated_calls)} شبیه‌سازی · ${fmtNum(v.total_calls - v.simulated_calls)} واقعی</div></div>
        </div>
        <div class="grid two" style="margin-top:16px">
          <div class="card pad-lg"><h3 class="card-title" style="margin-bottom:12px">اعتبارسنجی پذیرش</h3>
            <div class="bar-row"><span>تأیید ماشین</span><div class="bar-track green"><span style="width:${criteria.length ? (passed / criteria.length) * 100 : 0}%"></span></div><b>${fmtNum(passed)}</b></div>
            <div class="bar-row"><span>رد شده</span><div class="bar-track red"><span style="width:${criteria.length ? (failed / criteria.length) * 100 : 0}%"></span></div><b>${fmtNum(failed)}</b></div>
            <div class="bar-row"><span>غیرقابل تأیید</span><div class="bar-track amber"><span style="width:${criteria.length ? (unverified / criteria.length) * 100 : 0}%"></span></div><b>${fmtNum(unverified)}</b></div>
            <div class="divider"></div>
            <div class="table-wrap"><table><thead><tr><th>معیار</th><th>نتیجه</th><th>شاهد</th></tr></thead><tbody>${criteria.map((c) => `<tr><td>${esc(c.criterion)}</td><td>${c.verified === true ? `<span class="badge ok">تأیید</span>` : c.verified === false ? `<span class="badge bad">رد</span>` : `<span class="badge warn">تأیید نشده</span>`}
              </td><td class="small">${esc(c.evidence || "—")}</td></tr>`).join("")}
          </tbody>
        </table>
      </div>
          </div>
          <div class="card pad-lg"><h3 class="card-title" style="margin-bottom:12px">تاریخچه تست و تمایز مدل</h3>
            <div class="list">${(v.test_history || []).slice(-8).reverse().map((t) => `<div class="list-item"><div class="grow"><div class="title mono ltr">${esc(t.command || "pytest")}</div><div class="sub">${fmtNum(t.passed)} پاس · ${fmtNum(t.failed_total)} خطا · خروج ${t.exit_code}</div></div><span class="badge ${t.exit_code === 0 ? "ok" : "bad"}">${t.exit_code === 0 ? "موفق" : "ناموفق"}
            </span>
          </div>`).join("") || `<div class="empty">تستی اجرا نشده است.</div>`}
        </div>
            <div class="divider"></div>
            <div class="small muted">این گزارش فقط از داده‌های واقعی ساخته می‌شود. اگر تمام فراخوانی‌ها شبیه‌سازی باشند، به‌صراحت برچسب «شبیه‌سازی» می‌خورند و ادعای اتصال واقعی مطرح نمی‌شود.</div>
          </div>
        </div>
        <div class="card pad-lg" style="margin-top:16px"><h3 class="card-title" style="margin-bottom:10px">یافته‌های بازبینی</h3><div class="grid two"><div class="small muted">کد: ${fmtNum(v.review_findings?.length || 0)} یافته</div><div class="small muted">امنیت: ${fmtNum(v.security_findings?.length || 0)} یافته</div></div></div>`}`;
    $("#eval-project")?.addEventListener("change", (e) => { state.selectedProjectId = e.target.value; location.hash = `#/evaluation?project=${e.target.value}`; });
    const renderRuns = (runs) => {
      const box = $("#eval-results");
      if (!box) return;
      if (!runs.length) { box.innerHTML = `<div class="empty">هنوز ارزیابی ثبت نشده است.</div>`; return; }
      box.innerHTML = `<table><thead><tr><th>مجموعه</th><th>حساب</th><th>نتیجه</th><th>حالت</th><th>زمان</th><th>تاریخ</th><th>جزئیات</th></tr></thead><tbody>${runs.map((run) => `<tr><td class="mono ltr">${esc(run.suite)}</td><td class="small">${esc(run.service || run.account_id)}</td><td><b>${fmtNum(run.passed)}/${fmtNum(run.total)}</b></td><td>${run.simulated ? `<span class="badge sim">شبیه‌سازی</span>` : `<span class="badge ok">زنده/محلی</span>`}
      </td><td class="mono ltr">${fmtNum(run.duration_ms)} ms</td><td class="small">${esc(run.created_at || "")}</td><td><details><summary class="small">cases</summary><ul style="margin:6px 0 0 18px">${(run.results || []).map((c) => `<li class="small ${c.passed ? "" : "bad"}">${esc(c.name)} — ${c.passed ? "passed" : esc(c.reason)}</li>`).join("")}
      </ul>
    </details>
  </td>
</tr>`).join("")}
</tbody>
</table>`;
    };
    try { renderRuns(await api("/evaluation/runs")); } catch { /* empty state stays */ }
    $("#eval-run")?.addEventListener("click", async () => {
      const account = $("#eval-account")?.value; const suite = $("#eval-suite")?.value;
      if (!account) { toast("حساب مدل وجود ندارد.", "bad"); return; }
      const btn = $("#eval-run"); btn.disabled = true; btn.textContent = "در حال اجرا…";
      try { const run = await post("/evaluation/runs", { account_id: account, suite }); toast(`ارزیابی تمام شد: ${run.passed}/${run.total}${run.simulated ? " (شبیه‌سازی)" : ""}`, run.failed ? "warn" : "ok"); renderRuns(await api("/evaluation/runs")); }
      catch (err) { toast(err.message, "bad"); }
      finally { btn.disabled = false; btn.textContent = "اجرا و اندازه‌گیری"; }
    });
  },

  /* -------------------------------------------------------------- security */
  async security() {
    const [health, settings, approvals] = await Promise.all([api("/health"), api("/settings"), api("/approvals")]);
    state.settings = settings;
    const policy = settings.approval_policy || {};
    $("#view").innerHTML = `
      <div class="section-head"><div><h2>امنیت</h2><p>توقف اضطراری، تأیید انسانی عملیات حساس، سندباکس و سیاست‌ها.</p></div><button class="btn sm ghost" id="sec-refresh">به‌روزرسانی</button></div>
      <div class="grid two">
        <div class="card pad-lg ${health.emergency_stop ? "bad" : ""}">
          <h3 class="card-title" style="margin-bottom:12px">توقف اضطراری</h3>
          <div class="notice ${health.emergency_stop ? "bad" : "ok"}">${health.emergency_stop ? "توقف اضطراری فعال است؛ همه اقدامات ایجنت/سندباکس متوقف شده‌اند." : "سیستم عادی است."}
          </div>
          <div class="inline"><button class="btn danger" data-sec="stop">فعال‌سازی توقف</button><button class="btn" data-sec="clear">رفع توقف</button></div>
          <div class="divider"></div><div class="small muted">توقف اضطراری فوراً در چرخه بعدی فاز و اجرای ترمینال اعمال می‌شود.</div>
        </div>
        <div class="card pad-lg"><h3 class="card-title" style="margin-bottom:12px">سیاست تأیید انسانی</h3>
          <label class="toggle" style="margin-bottom:10px"><input type="checkbox" id="sec-human" ${settings.human_approval_required ? "checked" : ""}/> تأیید برای عملیات حساس الزامی است</label>
          <div class="grid two">
            ${Object.keys(policy).map((k) => `<label class="toggle"><input type="checkbox" class="sec-policy" data-key="${k}" ${policy[k] ? "checked" : ""}/> ${esc(k)}</label>`).join("")}
          </div>
          <div class="divider"></div>
          <div class="field"><label>حالت سندباکس</label><select class="input" id="sec-sandbox"><option value="local" ${settings.sandbox_mode === "local" ? "selected" : ""}>local ( subprocess )</option><option value="docker" ${settings.sandbox_mode === "docker" ? "selected" : ""}>docker (ایزوله‌تر)</option></select></div>
          <button class="btn primary" data-sec="save">ذخیره سیاست</button>
          <div class="notice warn" style="margin-top:12px">حالت local شبکه را به‌طور کامل ایزوله نمی‌کند و مرز کاربر سیستم است. برای اجرای کد نامطمئن از Docker/VM/OpenSandbox استفاده کنید.</div>
        </div>
      </div>
      <div class="card pad-lg" style="margin-top:16px"><div class="card-header"><div><h3 class="card-title">تأییدهای انسانی</h3><div class="card-sub">عملیات حساس تا تصمیم کاربر اجرا نمی‌شوند.</div></div><span class="badge">${fmtNum(approvals.filter((a) => a.status === "pending").length)} در انتظار</span></div>
        ${approvals.length ? `<div class="table-wrap"><table><thead><tr><th>عملیات</th><th>دلیل</th><th>وضعیت</th><th>تصمیم</th></tr></thead><tbody>${approvals.map((a) => `<tr><td class="mono ltr">${esc(a.action)}</td><td class="small">${esc(a.reason || "")}</td><td><span class="badge ${a.status === "pending" ? "warn" : a.status === "approved" ? "ok" : "bad"}">${esc(a.status)}</span></td><td>${a.status === "pending" ? `<div class="inline"><button class="btn sm" data-approve="${a.id}">تأیید</button><button class="btn sm danger" data-reject="${a.id}">رد</button></div>` : "—"}
      </td>
    </tr>`).join("")}
  </tbody>
</table>
</div>` : `<div class="empty">درخواستی نیست.</div>`}
      </div>`;
    $("#sec-refresh")?.addEventListener("click", () => route());
    $$("[data-sec='stop']").forEach((b) => b.addEventListener("click", async () => { try { await post("/emergency-stop", { reason: "manual UI stop" }); toast("توقف اضطراری فعال شد.", "bad"); route(); } catch (err) { toast(err.message, "bad"); } }));
    $$("[data-sec='clear']").forEach((b) => b.addEventListener("click", async () => { try { await post("/clear-emergency-stop"); toast("توقف اضطراری رفع شد.", "ok"); route(); } catch (err) { toast(err.message, "bad"); } }));
    $$("[data-sec='save']").forEach((b) => b.addEventListener("click", async () => {
      const p = {}; $$(".sec-policy").forEach((x) => { p[x.dataset.key] = x.checked; });
      try { await patch("/settings", { approval_policy: p, human_approval_required: $("#sec-human").checked, sandbox_mode: $("#sec-sandbox").value }); toast("سیاست ذخیره شد.", "ok"); }
      catch (err) { toast(err.message, "bad"); }
    }));
    $$("[data-approve]").forEach((b) => b.addEventListener("click", async () => { try { await post(`/approvals/${b.dataset.approve}/decide`, { approve: true }); toast("تأیید شد.", "ok"); route(); } catch (err) { toast(err.message, "bad"); } }));
    $$("[data-reject]").forEach((b) => b.addEventListener("click", async () => { try { await post(`/approvals/${b.dataset.reject}/decide`, { approve: false }); toast("رد شد.", "warn"); route(); } catch (err) { toast(err.message, "bad"); } }));
  },

  /* -------------------------------------------------------------- settings */
  async settings() {
    const [settings, catalog, health] = await Promise.all([api("/settings"), api("/catalog"), api("/health")]);
    state.settings = settings; state.catalog = catalog;
    const fields = [
      ["max_fix_attempts", "حداکثر تلاش اصلاح هر فاز", "number"],
      ["max_phase_attempts", "حداکثر تلاش هر فاز", "number"],
      ["default_max_minutes", "بودجه پیش‌فرض پروژه (دقیقه)", "number"],
      ["context_max_chars", "سقف کاراکتر کانتکست مدل", "number"],
      ["max_provider_calls_per_project", "سقف فراخوانی مدل هر پروژه", "number"],
      ["max_messages_per_project", "سقف پیام هر پروژه", "number"],
      ["sandbox_timeout_s", "مهلت سندباکس (ثانیه)", "number"],
      ["sandbox_memory_mb", "حافظه سندباکس (MB)", "number"],
      ["discussion_rounds", "دورهای گفت‌وگوی گروهی", "number"],
    ];
    const opt = settings.optional_integrations || {};
    $("#view").innerHTML = `
      <div class="section-head"><div><h2>تنظیمات سیستم</h2><p>پیکربندی اجرا، سندباکس، API و توکن. برخی تغییرات نیازمند restart هستند.</p></div><button class="btn primary" id="settings-save">ذخیره تنظیمات</button></div>
      <div class="grid two">
        <div class="card pad-lg"><h3 class="card-title" style="margin-bottom:12px">اجرای خودمختار</h3>
          ${fields.map(([k, label, type]) => `<div class="field"><label>${label}</label><input class="input" type="${type}" data-setting="${k}" value="${esc(settings[k])}" /></div>`).join("")}
          <div class="field"><label>حالت سندباکس</label><select class="input" data-setting="sandbox_mode"><option value="local" ${settings.sandbox_mode === "local" ? "selected" : ""}>local</option><option value="docker" ${settings.sandbox_mode === "docker" ? "selected" : ""}>docker</option></select></div>
          <div class="field"><label>شبکه سندباکس</label><select class="input" data-setting="sandbox_network"><option value="none" ${settings.sandbox_network === "none" ? "selected" : ""}>none</option><option value="allowlist" ${settings.sandbox_network === "allowlist" ? "selected" : ""}>allowlist</option></select></div>
          <label class="toggle"><input type="checkbox" data-setting="browser_headless" ${settings.browser_headless ? "checked" : ""}/> مرورگر headless</label>
          <label class="toggle" style="margin-top:8px"><input type="checkbox" data-setting="auto_resume" ${settings.auto_resume ? "checked" : ""}/> بازیابی خودکار پروژه پس از restart</label>
          <label class="toggle" style="margin-top:8px"><input type="checkbox" data-setting="human_approval_required" ${settings.human_approval_required ? "checked" : ""}/> تأیید انسانی عملیات حساس</label>
        </div>
        <div class="card pad-lg"><h3 class="card-title" style="margin-bottom:12px">API و امنیت</h3>
          <div class="field"><label>توکن API (در مرورگر ذخیره می‌شود)</label><input class="input ltr" id="api-token" type="password" value="${esc(state.token)}" placeholder="X-API-Token" /></div>
          <div class="inline"><button class="btn" id="token-save">ذخیره توکن</button><span class="small muted">${settings.api_token_configured ? "توکن سمت سرور تنظیم شده است." : "توکن سمت سرور تنظیم نشده است."}</span></div>
          <div class="divider"></div>
          <div class="kv"><dt>دایرکتوری داده</dt><dd class="mono ltr">${esc(settings.data_dir)}</dd><dt>پایگاه داده</dt><dd>${esc(settings.database)}</dd><dt>میزبان</dt><dd class="mono ltr">${esc(settings.host)}:${settings.port}</dd><dt>سلامت</dt><dd>${health.status} · emergency=${health.emergency_stop}</dd></div>
          <div class="notice warn" style="margin-top:12px">تغییر data_dir، database، master_key و port نیازمند راه‌اندازی مجدد سرویس است.</div>
        </div>
      </div>
      <div class="card pad-lg" style="margin-top:16px"><h3 class="card-title" style="margin-bottom:10px">کانال‌های پیام‌رسان و پشتیبان‌گیری</h3>
        <div class="grid two">
          <div>
            <div class="small muted" style="margin-bottom:8px">وب‌هوک‌های ثبت‌شده — رویدادها با HMAC امضا می‌شوند و توکن به‌صورت رمزنگاری‌شده نگهداری می‌شود.</div>
            <div id="webhooks-list" class="list"><div class="empty">در حال بارگذاری…</div></div>
            <div class="field" style="margin-top:10px"><label>ثبت وب‌هوک جدید (پل AstrBot/Telegram)</label>
              <div class="inline">
                <input class="input ltr" id="hook-url" placeholder="https://bot.example/hook" style="min-width:200px" />
                <input class="input ltr" id="hook-token" type="password" placeholder="توکن مشترک (حداقل ۱۲)" style="min-width:170px" />
                <button class="btn" id="hook-add">ثبت</button>
              </div></div>
          </div>
          <div>
            <div class="small muted" style="margin-bottom:8px">نسخهٔ پشتیبان — اسنپ‌شات سازگار SQLite + کلیدها + نشست‌های رمزشده</div>
            <div class="inline" style="margin-bottom:10px"><button class="btn primary" id="backup-now">پشتیبان‌گیری هم‌اکنون</button><span class="small muted">در حین اجرای پروژه انجام نمی‌شود.</span></div>
            <div id="backups-list" class="list"><div class="empty">در حال بارگذاری…</div></div>
            <div class="small muted" style="margin-top:8px">بازیابی فقط به دایرکتوری خالیِ جداگانه (<span class="mono ltr">POST /api/restore</span>) و سپس restart با <span class="mono ltr">AITOS_DATA_DIR</span>.</div>
          </div>
        </div>
        <div class="divider"></div>
        <div class="grid four">
          <div class="small muted">LangGraph: <b>${opt.langgraph_installed ? "نصب شده (آداپتور اختیاری)" : "نصب نشده"}</b></div>
          <div class="small muted">STT سرور: <b>${opt.voice_stt_configured ? "تنظیم‌شده" : "خاموش"}</b></div>
          <div class="small muted">TTS سرور: <b>${opt.voice_tts_configured ? "تنظیم‌شده" : "خاموش"}</b></div>
          <div class="small muted">خروجی تریس: <b>${opt.trace_export_configured ? "تنظیم‌شده" : "خاموش"}</b></div>
        </div>
      </div>
      <div class="card pad-lg" style="margin-top:16px"><h3 class="card-title" style="margin-bottom:10px">سرویس‌های قابل اتصال</h3>
        <div class="grid four">${(catalog.providers || []).map((p) => `<div class="list-item"><div class="grow"><div class="title">${esc(p.label)}</div><div class="sub">${esc(p.service)} · ${esc(p.kind)}${p.simulated ? " · شبیه‌سازی" : ""}</div></div></div>`).join("")}
        </div>
        <div class="help" style="margin-top:10px">انتخاب سرویس به معنای استفاده یا تأیید مجوز نیست؛ مجوز و سازگاری در docs/providers.md بررسی شده است.</div>
      </div>`;
    $("#settings-save")?.addEventListener("click", async () => {
      const body = {};
      $$("[data-setting]").forEach((el) => {
        const k = el.dataset.setting;
        if (el.type === "checkbox") body[k] = el.checked;
        else if (el.type === "number") body[k] = Number(el.value);
        else body[k] = el.value;
      });
      try { await patch("/settings", body); toast("تنظیمات ذخیره شد.", "ok"); }
      catch (err) { toast(err.message, "bad"); }
    });
    $("#token-save")?.addEventListener("click", () => { state.token = $("#api-token").value.trim(); localStorage.setItem("aitos_token", state.token); toast("توکن ذخیره شد.", "ok"); });
    // ---- webhooks -------------------------------------------------------------
    const renderHooks = (hooks) => {
      const box = $("#webhooks-list"); if (!box) return;
      box.innerHTML = (hooks || []).map((h) => `<div class="list-item"><div class="grow"><div class="title mono ltr">${esc(h.url)}</div><div class="sub">${esc((h.events || []).join(", ") || "همهٔ رویدادها")} · آخرین: ${h.last_status ?? "—"} ${h.last_error ? "· " + esc(h.last_error) : ""}</div></div><span class="badge">${h.active ? "فعال" : "غیرفعال"}</span><button class="btn sm danger" data-hook-del="${esc(h.id)}">حذف</button></div>`).join("") || `<div class="empty">وب‌هوکی ثبت نشده است.</div>`;
      $$("#webhooks-list [data-hook-del]").forEach((b) => b.addEventListener("click", async () => {
        try { await del(`/channels/webhooks/${b.dataset.hookDel}`); toast("وب‌هوک حذف شد.", "ok"); loadHooks(); }
        catch (err) { toast(err.message, "bad"); }
      }));
    };
    const loadHooks = async () => { try { renderHooks((await api("/channels/webhooks")).webhooks); } catch (err) { $("#webhooks-list").innerHTML = `<div class="empty">${esc(err.message)}</div>`; } };
    await loadHooks();
    $("#hook-add")?.addEventListener("click", async () => {
      try {
        await post("/channels/webhooks", { url: $("#hook-url").value.trim(), token: $("#hook-token").value.trim() });
        $("#hook-url").value = ""; $("#hook-token").value = "";
        toast("وب‌هوک ثبت شد.", "ok"); loadHooks();
      } catch (err) { toast(err.message, "bad"); }
    });
    // ---- backups -------------------------------------------------------------
    const fmtBytes = (n) => n > 1048576 ? (n / 1048576).toFixed(1) + " MB" : n > 1024 ? (n / 1024).toFixed(1) + " KB" : String(n) + " B";
    const renderBackups = (list) => {
      const box = $("#backups-list"); if (!box) return;
      box.innerHTML = (list || []).map((b) => `<div class="list-item"><div class="grow"><div class="title mono ltr">${esc(b.name)}</div><div class="sub">${fmtBytes(b.bytes)} · ${esc(b.created_at || "")}</div></div></div>`).join("") || `<div class="empty">نسخهٔ پشتیبانی وجود ندارد.</div>`;
    };
    const loadBackups = async () => { try { renderBackups((await api("/backups")).backups); } catch (err) { $("#backups-list").innerHTML = `<div class="empty">${esc(err.message)}</div>`; } };
    await loadBackups();
    $("#backup-now")?.addEventListener("click", async () => {
      const btn = $("#backup-now"); btn.disabled = true;
      try { const b = await post("/backup", {}); toast("پشتیبان ساخته شد: " + b.name, "ok"); loadBackups(); }
      catch (err) { toast(err.message, "bad"); }
      finally { btn.disabled = false; }
    });
  },

  /* --------------------------------------------------------------- team utils */
});

function teamAgentsHtml(agents, teams) {
  if (!agents.length) return `<div class="empty"><b>ایجنتی وجود ندارد</b>در تیم‌ساز یک تیم بسازید یا ایجنت جدید اضافه کنید.</div>`;
  return `<div class="grid three">${agents.map((a) => `
    <div class="card">
      <div class="card-header"><div><h3 class="card-title">${esc(a.name)}</h3><div class="card-sub">${esc(roleFa(a.role))}</div></div><div class="inline">${healthBadge(a.account?.health || "unknown")}${a.account?.simulated ? `<span class="badge sim">شبیه‌سازی</span>` : ""}
      </div>
    </div>
      <div class="kv" style="margin-bottom:10px"><dt>حساب</dt><dd>${esc(a.account?.label || a.account?.service || "—")}</dd><dt>مدل</dt><dd class="mono ltr">${esc(a.model || "—")}</dd><dt>تیم</dt><dd class="mono ltr">${esc(a.team_id || "—")}</dd><dt>وضعیت</dt><dd>${esc(a.status)}</dd></div>
      <div class="inline"><button class="btn sm" data-team-act="edit" data-agent="${a.id}">ویرایش</button><button class="btn sm danger" data-team-act="delete-agent" data-agent="${a.id}">حذف</button></div>
    </div>`).join("")}
</div>`;
}

function teamBuilderHtml(roles, providers, teams) {
  return `<div class="grid two">
    <div class="card pad-lg"><h3 class="card-title" style="margin-bottom:12px">تیم‌ساز</h3>
      <form id="team-builder-form">
        <div class="field"><label>حساب مدل (برای همه اعضا)</label><select class="input" id="tb-account" required><option value="">— انتخاب —</option>${providers.map((p) => `<option value="${p.id}">${esc(p.label)} (${esc(p.service)}${p.simulated ? " · شبیه‌سازی" : ""})</option>`).join("")}
        </select>
      </div>
        <div class="field"><label>پسوند نام تیم (اختیاری)</label><input class="input" id="tb-name" placeholder="مثلاً Alpha" /></div>
        <div class="grid two"><div class="field"><label>مدل پیش‌فرض (اختیاری)</label><input class="input" id="tb-model" placeholder="gpt-4o-mini / qwen…" /></div><div class="field"><label>موازی‌سازی هر ایجنت</label><input class="input" id="tb-parallel" type="number" min="1" max="4" value="1" /></div></div>
        <div class="small muted" style="margin-bottom:8px">نقش‌ها</div>
        <div class="grid two" style="max-height:260px;overflow:auto">${roles.map((r) => `<label class="toggle" style="padding:6px;border:1px solid var(--line);border-radius:8px"><input type="checkbox" name="role" value="${r.key}" ${["project_manager","product_manager","software_architect","backend_developer","frontend_developer","qa_engineer","code_reviewer","security_engineer","documentation_writer"].includes(r.key) ? "checked" : ""}/> ${esc(r.name_fa)} <span class="dim small">${esc(r.key)}</span></label>`).join("")}
        </div>
        <div class="inline" style="margin-top:12px"><button class="btn primary" type="submit">ساخت تیم</button><span class="small muted">${roles.length} نقش</span></div>
      </form>
    </div>
    <div class="card pad-lg"><h3 class="card-title" style="margin-bottom:12px">تیم‌های موجود</h3>
      ${teams.size ? [...teams.entries()].map(([tid, ags]) => `<div class="list-item" style="margin-bottom:8px"><div class="grow"><div class="title mono ltr">${esc(tid)}</div><div class="sub">${ags.map((a) => esc(a.name)).join("، ")}</div></div><span class="badge">${ags.length} ایجنت</span></div>`).join("") : `<div class="empty">تیمی ساخته نشده است.</div>`}
      <div class="divider"></div>
      <div class="field"><label>تیم پیش‌فرض با یک حساب</label><div class="inline"><select class="input" id="default-account"><option value="">— حساب —</option>${providers.map((p) => `<option value="${p.id}">${esc(p.label)}</option>`).join("")}
      </select><button class="btn sm primary" data-team-act="default">ساخت تیم پیش‌فرض</button></div></div>
    </div>
  </div>`;
}

function openAgentModal(roles, providers, teams) {
  const { close } = openModal("ایجنت جدید", `
    <div class="grid two">
      <div class="field"><label>نام</label><input class="input" id="ag-name" placeholder="مثلاً معمار ارشد" /></div>
      <div class="field"><label>نقش</label><select class="input" id="ag-role">${roles.map((r) => `<option value="${r.key}">${esc(r.name_fa)} (${esc(r.key)})</option>`).join("")}
      </select>
    </div>
      <div class="field"><label>حساب</label><select class="input" id="ag-account"><option value="">— بدون حساب —</option>${providers.map((p) => `<option value="${p.id}">${esc(p.label)} (${esc(p.service)})</option>`).join("")}
      </select>
    </div>
      <div class="field"><label>مدل (اختیاری)</label><input class="input" id="ag-model" placeholder="gpt-4o-mini" /></div>
      <div class="field"><label>تیم</label><select class="input" id="ag-team"><option value="">— بدون تیم —</option>${[...teams.keys()].map((t) => `<option value="${t}">${esc(t)}</option>`).join("")}
      </select>
    </div>
    </div>`, `<button class="btn ghost" data-close-btn="1">انصراف</button><button class="btn primary" id="ag-create">ساخت ایجنت</button>`);
  $("#ag-create")?.addEventListener("click", async () => {
    try {
      await post("/agents", { name: $("#ag-name").value, role: $("#ag-role").value, account_id: $("#ag-account").value || null, model: $("#ag-model").value, team_id: $("#ag-team").value || null });
      close(); toast("ایجنت ساخته شد.", "ok"); route();
    } catch (err) { toast(err.message, "bad"); }
  });
}

function openEditAgentModal(agent, roles, providers, teams) {
  const { close } = openModal("ویرایش ایجنت", `
    <div class="grid two">
      <div class="field"><label>نام</label><input class="input" id="ag-name" value="${esc(agent.name)}" /></div>
      <div class="field"><label>نقش</label><select class="input" id="ag-role">${roles.map((r) => `<option value="${r.key}" ${r.key === agent.role ? "selected" : ""}>${esc(r.name_fa)} (${esc(r.key)})</option>`).join("")}
      </select>
    </div>
      <div class="field"><label>حساب</label><select class="input" id="ag-account"><option value="">— بدون حساب —</option>${providers.map((p) => `<option value="${p.id}" ${p.id === agent.account_id ? "selected" : ""}>${esc(p.label)} (${esc(p.service)})</option>`).join("")}
      </select>
    </div>
      <div class="field"><label>مدل</label><input class="input" id="ag-model" value="${esc(agent.model || "")}" /></div>
      <div class="field"><label>تیم</label><select class="input" id="ag-team"><option value="">— بدون تیم —</option>${[...teams.keys()].map((t) => `<option value="${t}" ${t === agent.team_id ? "selected" : ""}>${esc(t)}</option>`).join("")}
      </select>
    </div>
    </div>`, `<button class="btn ghost" data-close-btn="1">انصراف</button><button class="btn primary" id="ag-save">ذخیره</button>`);
  $("#ag-save")?.addEventListener("click", async () => {
    try {
      await patch(`/agents/${agent.id}`, {
        name: $("#ag-name").value,
        role: $("#ag-role").value,
        account_id: $("#ag-account").value || null,
        model: $("#ag-model").value,
        team_id: $("#ag-team").value || null,
      });
      close(); toast("ایجنت به‌روزرسانی شد.", "ok"); route();
    } catch (err) { toast(err.message, "bad"); }
  });
}

function providerCard(p) {
  return `<div class="card">
    <div class="card-header"><div><h3 class="card-title">${esc(p.label)}</h3><div class="card-sub">${esc(p.service)} · ${fmtDate(p.created_at)}</div></div><div class="inline">${kindBadge(p.kind)}</div></div>
    <div class="inline" style="margin-bottom:10px">${healthBadge(p.health)}<span class="badge">${p.enabled ? "فعال" : "غیرفعال"}</span>${p.has_secret ? `<span class="badge ok">کلید ذخیره‌شده</span>` : ""}${p.session?.encrypted_state ? `<span class="badge ok">نشست رمزنگاری‌شده</span>` : ""}
    </div>
    <div class="kv" style="margin-bottom:10px"><dt>سلامت</dt><dd class="small">${esc(p.health_detail || "—")}</dd><dt>مدل</dt><dd class="mono ltr">${esc(p.model || "—")}</dd><dt>فراخوانی</dt><dd>${fmtNum(p.calls_count)}</dd></div>
    <div class="inline">
      <button class="btn sm" data-prov-health="${p.id}">بررسی سلامت</button>
      ${p.kind === "browser" ? `<button class="btn sm" data-prov-login="${p.id}">ورود</button><a class="btn sm ghost" href="#/browser?account=${p.id}">مرورگر</a>` : ""}
      ${p.kind !== "manual" ? `<button class="btn sm ghost" data-prov-test="${p.id}">تست</button>` : ""}
      <button class="btn sm danger" data-prov-del="${p.id}">حذف</button>
    </div>
  </div>`;
}

function bindProviderActions() {
  $$("[data-prov-health]").forEach((b) => b.addEventListener("click", async () => {
    try { const r = await post(`/providers/${b.dataset.provHealth}/health`); toast(`سلامت: ${HEALTH_FA[r.state] || r.state}`, r.state === "ok" || r.state === "logged_in" ? "ok" : "warn"); route(); }
    catch (err) { toast(err.message, "bad"); }
  }));
  $$("[data-prov-login]").forEach((b) => b.addEventListener("click", async () => {
    try { await post(`/providers/${b.dataset.provLogin}/login`, { headless: true }); toast("فرایند ورود آغاز شد؛ در مرورگر داخلی ادامه دهید.", "ok"); }
    catch (err) { toast(err.message, "bad"); }
  }));
  $$("[data-prov-test]").forEach((b) => b.addEventListener("click", async () => {
    try { const r = await post(`/providers/${b.dataset.provTest}/test`, { prompt: "[PHASE:VOTE] Is the service reachable? VOTE: yes" }); toast(`تست: ${r.status}${r.simulated ? " (شبیه‌سازی)" : ""}`, r.status === "ok" ? "ok" : "bad"); }
    catch (err) { toast(err.message, "bad"); }
  }));
  $$("[data-prov-del]").forEach((b) => b.addEventListener("click", async () => {
    if (!confirm("حساب و نشست آن حذف شود؟")) return;
    try { await del(`/providers/${b.dataset.provDel}`); toast("حساب حذف شد.", "ok"); route(); }
    catch (err) { toast(err.message, "bad"); }
  }));
}

function openProviderModal() {
  const catalog = state.catalog.providers || [];
  const services = catalog.map((p) => p.service);
  const { close } = openModal("افزودن حساب هوش مصنوعی", `
    <div class="notice warn">حساب مرورگر برای ورود دستی است و خودکار وارد نمی‌شود؛ هیچ CAPTCHA یا محدودیتی دور زده نمی‌شود. کلید API فقط رمزنگاری‌شده ذخیره می‌شود.</div>
    <div class="grid two">
      <div class="field"><label>نوع</label><select class="input" id="pv-kind"><option value="browser">مرورگر</option><option value="api">API رسمی</option><option value="ollama">مدل محلی Ollama</option><option value="manual">دستی (پاسخ انسانی)</option><option value="scripted">شبیه‌سازی (فقط تست)</option></select></div>
      <div class="field"><label>سرویس</label><input class="input" id="pv-service" list="service-list" placeholder="chatgpt / openai / ollama…" /><datalist id="service-list">${services.map((s) => `<option value="${esc(s)}">`).join("")}
      </datalist>
    </div>
      <div class="field"><label>برچسب</label><input class="input" id="pv-label" placeholder="ChatGPT حساب اصلی" /></div>
      <div class="field"><label>مدل</label><input class="input" id="pv-model" placeholder="gpt-4o-mini / qwen2.5-coder / llama3" /></div>
      <div class="field"><label>Base URL (اختیاری)</label><input class="input ltr" id="pv-base" placeholder="https://api.openai.com/v1" /></div>
      <div class="field"><label>کلید API (اختیاری، رمزنگاری می‌شود)</label><input class="input ltr" id="pv-key" type="password" placeholder="sk-…" /></div>
      <div class="field"><label>سناریوی شبیه‌سازی</label><input class="input" id="pv-scenario" value="todo_demo" placeholder="todo_demo / echo" /></div>
    </div>
    <div class="help">انتخاب «شبیه‌سازی» فقط برای تست/دمو است و در گزارش‌ها به‌عنوان simulated علامت می‌خورد.</div>`, `<button class="btn ghost" data-close-btn="1">انصراف</button><button class="btn primary" id="pv-create">افزودن</button>`);
  $("#pv-create")?.addEventListener("click", async () => {
    const kind = $("#pv-kind").value;
    const service = $("#pv-service").value.trim() || kind;
    const label = $("#pv-label").value.trim() || service;
    const config = {};
    if ($("#pv-model").value) config.model = $("#pv-model").value;
    if ($("#pv-base").value) config.base_url = $("#pv-base").value;
    if (kind === "scripted") config.scenario = $("#pv-scenario").value || "todo_demo";
    try {
      await post("/providers", { service, kind, label, config, api_key: $("#pv-key").value || undefined });
      close(); toast("حساب اضافه شد.", "ok"); route();
    } catch (err) { toast(err.message, "bad"); }
  });
}
