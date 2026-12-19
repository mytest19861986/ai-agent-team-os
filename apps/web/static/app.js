/* AI Agent Team OS — core app: state, API, router, SSE, dashboard/projects. */
"use strict";

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmtDate = (s) => {
  if (!s) return "—";
  try { return new Date(s).toLocaleString("fa-IR", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" }); }
  catch { return String(s); }
};
const fmtNum = (n) => {
  try { return Number(n || 0).toLocaleString("fa-IR"); } catch { return String(n || 0); }
};

const state = {
  route: "dashboard",
  project: null,
  tab: "overview",
  dashboard: null,
  projects: [],
  agents: [],
  providers: [],
  catalog: { roles: [], providers: [] },
  settings: null,
  events: [],
  activityPaused: false,
  selectedProjectId: null,
  filePath: null,
  fileContent: "",
  token: localStorage.getItem("aitos_token") || "",
  sse: null,
  lastEvent: 0,
};

const PAGES = {};
const PAGE_META = {
  dashboard: ["داشبورد", "نمای واقعی پروژه‌ها، ایجنت‌ها و اجرای خودمختار"],
  projects: ["مدیر پروژه", "ایجاد، اجرا و پایش پروژه‌های تیم ایجنت"],
  workflow: ["مدیریت گردش کار", "ماشین وضعیت ۱۷ فازی، توقف/ادامه و بازیابی"],
  team: ["ایجنت‌ها و تیم", "نقش‌ها، اعضای تیم و تیم‌ساز"],
  accounts: ["حساب‌های هوش مصنوعی", "ورود مرورگر، نشست، مدل‌ها و صف دستی"],
  browser: ["مرورگر داخلی", "ورود دستی و کنترل از راه دور مرورگر"],
  chat: ["گفت‌وگوی تیم", "پیام‌های ساختاریافته میان ایجنت‌ها"],
  activity: ["فعالیت زنده", "جریان رویدادهای واقعی سیستم"],
  tasks: ["تابلو وظایف", "وضعیت، اولویت و وابستگی وظایف"],
  files: ["فایل و کد", "مرورگر فایل و ویرایشگر کد"],
  terminal: ["ترمینال", "اجرای فرمان در سندباکس پروژه"],
  memory: ["حافظه و اسناد", "حافظه پروژه و پردازش اسناد"],
  logs: ["لاگ‌ها", "ممیزی، فراخوانی مدل و رویدادها"],
  evaluation: ["ارزیابی", "اعتبارسنجی پذیرش و گزارش واقعی"],
  security: ["امنیت", "توقف اضطراری، تأیید انسانی و سیاست‌ها"],
  settings: ["تنظیمات سیستم", "پیکربندی اجرا، سندباکس و API"],
};

const PHASES = [
  ["USER_GOAL", "هدف کاربر"], ["REQUIREMENTS_ANALYSIS", "تحلیل نیازمندی‌ها"],
  ["PROJECT_PLANNING", "برنامه‌ریزی"], ["ARCHITECTURE_DESIGN", "طراحی معماری"],
  ["TASK_DECOMPOSITION", "تفکیک وظایف"], ["AGENT_ASSIGNMENT", "تخصیص ایجنت"],
  ["IMPLEMENTATION", "پیاده‌سازی"], ["CODE_EXECUTION", "اجرای کد"],
  ["AUTOMATED_TESTING", "تست خودکار"], ["CODE_REVIEW", "بازبینی کد"],
  ["SECURITY_REVIEW", "بازبینی امنیت"], ["ERROR_DETECTION", "تشخیص خطا"],
  ["AUTOMATIC_FIX", "اصلاح خودکار"], ["RETEST", "تست مجدد"],
  ["DOCUMENTATION", "مستندسازی"], ["FINAL_VALIDATION", "اعتبارسنجی نهایی"],
  ["PROJECT_DELIVERY", "تحویل پروژه"],
];
const PHASE_FA = Object.fromEntries(PHASES.map(([k, v]) => [k, v]));
const STATUS_FA = {
  draft: "پیش‌نویس", running: "در حال اجرا", paused: "متوقف", awaiting_approval: "منتظر تأیید",
  delivered: "تحویل‌شده", failed: "ناموفق", cancelled: "لغوشده",
};
const TASK_STATUS_FA = {
  queued: "در صف", assigned: "تخصیص‌یافته", running: "در حال اجرا", review: "در بازبینی",
  passed: "تکمیل", failed: "ناموفق", blocked: "مسدود", cancelled: "لغوشده",
};
const HEALTH_FA = {
  logged_in: "نشست فعال", needs_login: "نیاز به ورود", ok: "سالم", unknown: "نامشخص",
  unavailable: "در دسترس نیست", error: "خطا", disabled: "غیرفعال",
};
const KIND_FA = { browser: "مرورگر", api: "API رسمی", ollama: "مدل محلی", manual: "دستی", scripted: "شبیه‌سازی" };

const ICONS = {
  dashboard: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"/>',
  workflow: '<circle cx="5" cy="6" r="2"/><circle cx="19" cy="6" r="2"/><circle cx="12" cy="18" r="2"/><path d="M7 6h10M6.5 7.5 11 16M17.5 7.5 13 16"/>',
  users: '<circle cx="9" cy="8" r="3"/><path d="M3 20a6 6 0 0 1 12 0"/><path d="M16 5a3 3 0 0 1 0 6M18 14a5 5 0 0 1 3 4.5"/>',
  plug: '<path d="M9 3v5M15 3v5M6 8h12v3a6 6 0 0 1-6 6 6 6 0 0 1-6-6Z"/><path d="M12 17v4"/>',
  browser: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M7 6.5h.01M10 6.5h.01"/>',
  chat: '<path d="M4 5h16v11H9l-5 4Z"/><path d="M8 9h8M8 12h5"/>',
  activity: '<path d="M3 12h4l3-7 4 14 3-7h4"/>',
  tasks: '<rect x="4" y="4" width="16" height="16" rx="2"/><path d="M8 9l2 2 3-4M8 15h8"/>',
  files: '<path d="M6 3h8l4 4v14H6Z"/><path d="M14 3v5h5M9 13h6M9 17h6"/>',
  terminal: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 9l4 3-4 3M13 15h4"/>',
  brain: '<path d="M9 4a3 3 0 0 0-3 3 3 3 0 0 0-1 5 3 3 0 0 0 2 5 3 3 0 0 0 3 3h3V4Z"/><path d="M15 4a3 3 0 0 1 3 3 3 3 0 0 1 1 5 3 3 0 0 1-2 5 3 3 0 0 1-3 3h-3V4Z"/>',
  logs: '<path d="M5 4h14v16H5Z"/><path d="M8 8h8M8 12h8M8 16h5"/>',
  chart: '<path d="M4 20V4M4 20h16"/><rect x="7" y="12" width="3" height="5"/><rect x="12" y="8" width="3" height="9"/><rect x="17" y="5" width="3" height="12"/>',
  shield: '<path d="M12 3 5 6v5c0 5 3.5 8 7 10 3.5-2 7-5 7-10V6Z"/><path d="M9 12l2 2 4-4"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-2.8 2.8-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.6V21h-4v-.1a1.7 1.7 0 0 0-1-1.6 1.7 1.7 0 0 0-1.9.3l-.1.1L4.2 16.9l.1-.1a1.7 1.7 0 0 0 .3-1.9 1.7 1.7 0 0 0-1.6-1H3v-4h.1a1.7 1.7 0 0 0 1.6-1 1.7 1.7 0 0 0-.3-1.9L4.2 7 7 4.2l.1.1a1.7 1.7 0 0 0 1.9.3 1.7 1.7 0 0 0 1-1.6V3h4v.1a1.7 1.7 0 0 0 1 1.6 1.7 1.7 0 0 0 1.9-.3l.1-.1L19.8 7l-.1.1a1.7 1.7 0 0 0-.3 1.9 1.7 1.7 0 0 0 1.6 1h.1v4h-.1a1.7 1.7 0 0 0-1.6 1Z"/>',
};

function icon(name) {
  return `<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ICONS.dashboard}</svg>`;
}

function paintIcons() {
  $$("[data-icon]").forEach((el) => {
    el.outerHTML = `<span class="ico">${icon(el.dataset.icon)}</span>`;
  });
}

function toast(msg, type = "info", ms = 3600) {
  const root = $("#toast-root");
  if (!root) return;
  const div = document.createElement("div");
  div.className = `toast ${type}`;
  div.textContent = msg;
  root.appendChild(div);
  setTimeout(() => div.remove(), ms);
}

function openModal(title, bodyHtml, actionsHtml = "", wide = false) {
  const root = $("#modal-root");
  root.innerHTML = `<div class="modal-backdrop" data-close="1">
    <div class="modal ${wide ? "wide" : ""}" role="dialog" aria-modal="true">
      <div class="modal-head"><div><h3>${esc(title)}</h3></div><button class="btn ghost sm" data-close-btn="1">بستن</button></div>
      <div class="modal-body">${bodyHtml}</div>
      <div class="modal-actions">${actionsHtml}</div>
    </div></div>`;
  const close = () => { root.innerHTML = ""; };
  $$('[data-close-btn]', root).forEach((b) => b.addEventListener("click", close));
  root.querySelector(".modal-backdrop")?.addEventListener("click", (e) => { if (e.target.dataset.close) close(); });
  return { root, close };
}

async function api(path, opts = {}) {
  const headers = Object.assign({}, opts.headers || {});
  if (state.token) headers["X-API-Token"] = state.token;
  let body = opts.body;
  if (body !== undefined && !(body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(body);
  }
  const res = await fetch("/api" + path, { ...opts, headers, body });
  let data = {};
  try { data = await res.json(); } catch { data = {}; }
  if (!res.ok) {
    const msg = data.detail || data.message || `HTTP ${res.status}`;
    if (res.status === 401) toast("توکن API لازم است. در تنظیمات سیستم وارد کنید.", "bad");
    throw new Error(msg);
  }
  return data;
}
const post = (p, body, opts = {}) => api(p, { ...opts, method: "POST", body });
const put = (p, body) => api(p, { method: "PUT", body });
const patch = (p, body) => api(p, { method: "PATCH", body });
const del = (p) => api(p, { method: "DELETE" });

async function loadBootstrap() {
  const [dashboard, providers, agents, projects, catalog, settings] = await Promise.allSettled([
    api("/dashboard"), api("/providers"), api("/agents"), api("/projects"),
    api("/catalog"), api("/settings"),
  ]);
  if (dashboard.status === "fulfilled") state.dashboard = dashboard.value;
  if (providers.status === "fulfilled") state.providers = providers.value;
  if (agents.status === "fulfilled") state.agents = agents.value;
  if (projects.status === "fulfilled") state.projects = projects.value;
  if (catalog.status === "fulfilled") state.catalog = catalog.value;
  if (settings.status === "fulfilled") state.settings = settings.value;
}

function statusBadge(status) {
  const cls = ["running", "delivered"].includes(status) ? "ok" : status === "failed" ? "bad" : status === "paused" || status === "draft" ? "warn" : "";
  return `<span class="badge ${cls}">${esc(STATUS_FA[status] || status)}</span>`;
}
function healthBadge(health) {
  const cls = health === "logged_in" || health === "ok" ? "ok" : health === "needs_login" || health === "unknown" ? "warn" : "bad";
  return `<span class="badge ${cls}">${esc(HEALTH_FA[health] || health)}</span>`;
}
function kindBadge(kind) {
  return `<span class="badge ${kind === "scripted" ? "sim" : "accent"}">${esc(KIND_FA[kind] || kind)}</span>`;
}
function roleFa(role) {
  const r = state.catalog.roles?.find((x) => x.key === role);
  return r ? r.name_fa : role;
}
function projectStatusText(p) {
  return `${STATUS_FA[p.status] || p.status} · ${PHASE_FA[p.phase] || p.phase}`;
}
function ring(p, cls = "") {
  return `<div class="ring ${cls}" style="--p:${Math.max(0, Math.min(100, p || 0))}"><span>${Math.round(p || 0)}٪</span></div>`;
}
function progress(p, cls = "") {
  return `<div class="progress ${cls}"><span style="width:${Math.max(0, Math.min(100, p || 0))}%"></span></div>`;
}

function phaseLine(project) {
  const current = PHASES.findIndex(([k]) => k === project.phase);
  return `<div class="phase-line">${PHASES.map(([k, label], i) => `
    <div class="phase-node ${i < current ? "done" : ""} ${i === current ? "current" : ""}">
      <div class="dot-p"></div><div class="name">${esc(label)}</div>
    </div>`).join("")}</div>`;
}

function phaseChips(project) {
  const current = PHASES.findIndex(([k]) => k === project.phase);
  return `<div class="phase-chips">${PHASES.map(([k, label], i) => `<div class="phase-chip ${i < current ? "done" : ""} ${i === current ? "current" : ""}"><i></i>${esc(label)}</div>`).join("")}</div>`;
}

function eventText(ev) {
  const d = ev.data || {};
  const t = ev.type || "";
  if (t === "agent.message") return `${d.message?.sender_name || "ایجنت"}: ${(d.message?.content || "").slice(0, 160)}`;
  if (t === "task.changed") return `وظیفه ${d.task?.title || ""}: ${TASK_STATUS_FA[d.task?.status] || d.event || ""}`;
  if (t === "provider.call") return `فراخوانی ${d.provider || "مدل"}: ${d.status}${d.simulated ? " (شبیه‌سازی)" : ""}`;
  if (t === "project.phase" || t === "project.phase_changed") return `فاز: ${PHASE_FA[d.phase] || d.phase}${d.success === false ? " — ناموفق" : ""}`;
  if (t === "sandbox.run") return `سندباکس: خروج ${d.exit_code ?? "؟"}${d.blocked ? " (مسدود)" : ""}`;
  if (t === "approval.requested") return `درخواست تأیید: ${d.action || ""}`;
  if (t === "approval.decided") return `تأیید ${d.approved ? "پذیرفته" : "رد"} شد: ${d.action || ""}`;
  if (t === "file.changed") return `تغییر فایل: ${d.path || (d.files || []).join(", ") || ""}`;
  if (t === "system.emergency_stop") return "توقف اضطراری فعال شد";
  if (t === "provider.health") return `سلامت حساب: ${HEALTH_FA[d.state] || d.state}`;
  return `${t} ${JSON.stringify(d).slice(0, 120)}`;
}

function appendEvent(ev) {
  state.events.unshift(ev);
  state.events = state.events.slice(0, 300);
  if (state.route === "activity" && !state.activityPaused) {
    const feed = $("#activity-feed");
    if (feed) {
      const item = document.createElement("div");
      item.className = "timeline-item";
      item.innerHTML = `<div class="time">${fmtDate(ev.ts ? new Date(ev.ts * 1000).toISOString() : null)}</div><div class="txt">${esc(eventText(ev))}</div>`;
      feed.prepend(item);
      while (feed.children.length > 200) feed.lastElementChild.remove();
    }
  }
  if (ev.type === "approval.requested") toast("درخواست تأیید انسانی جدید", "warn");
  if (ev.type === "system.emergency_stop") { toast("توقف اضطراری فعال شد", "bad"); pollHealth(); }
  if (ev.type === "agent.message" && state.project) {
    const m = ev.data?.message;
    if (m && m.project_id === state.project.id) {
      const log = $("#chat-log");
      if (log) appendChatMessage(log, m);
    }
  }
}

function connectSSE() {
  if (state.sse) { state.sse.close(); state.sse = null; }
  if (!window.EventSource) return;
  const es = new EventSource("/api/events");
  state.sse = es;
  es.onopen = () => {
    const dot = $("#conn-dot"); const txt = $("#conn-text");
    if (dot) dot.className = "dot ok";
    if (txt) txt.textContent = "اتصال زنده برقرار است";
  };
  es.onerror = () => {
    const dot = $("#conn-dot"); const txt = $("#conn-text");
    if (dot) dot.className = "dot";
    if (txt) txt.textContent = "اتصال رویدادها در حال تلاش… (وضعیت سرویس از health)";
  };
  es.onmessage = (e) => {
    try {
      const ev = JSON.parse(e.data);
      appendEvent(ev);
      state.lastEvent = Date.now();
      if (["project.phase", "task.changed", "provider.call", "sandbox.run"].includes(ev.type)) {
        if (["dashboard", "projects", "project", "workflow", "tasks", "evaluation"].includes(state.route)) {
          clearTimeout(window.__softRefresh);
          window.__softRefresh = setTimeout(() => route(), 900);
        }
      }
      if (ev.type === "project.phase" && state.project && ev.data?.project_id === state.project.id) {
        loadProjectHeader();
      }
    } catch { /* ignore malformed events */ }
  };
}

async function pollHealth() {
  try {
    const h = await api("/health");
    const dot = $("#conn-dot"); const txt = $("#conn-text");
    if (dot) dot.className = "dot " + (h.status === "ok" ? "ok" : "bad");
    if (txt) txt.textContent = h.status === "ok" ? "پایگاه داده و سرویس سالم" : "سرویس با مشکل مواجه است";
    $("#emergency-chip")?.classList.toggle("hidden", !h.emergency_stop);
  } catch {
    const dot = $("#conn-dot"); const txt = $("#conn-text");
    if (dot) dot.className = "dot bad";
    if (txt) txt.textContent = "ارتباط با API برقرار نشد";
  }
}

function parseRoute() {
  const raw = location.hash.replace(/^#\/?/, "");
  const [pathPart, query] = raw.split("?");
  const params = new URLSearchParams(query || "");
  const parts = (pathPart || "").split("/").filter(Boolean);
  if (parts[0] === "projects" && parts[1]) return { name: "project", id: parts[1], tab: parts[2] || "overview", params };
  return { name: parts[0] || "dashboard", params };
}

async function route() {
  const r = parseRoute();
  state.route = r.name;
  state.tab = r.tab || "overview";
  $$(".nav a").forEach((a) => a.classList.toggle("active", a.dataset.route === (r.name === "project" ? "projects" : r.name)));
  $("#sidebar")?.classList.remove("open");
  const meta = PAGE_META[r.name] || ["پروژه", "جزئیات و اجرای پروژه"];
  if (r.name === "project") {
    $("#page-title").textContent = state.project?.title || "پروژه";
    $("#page-subtitle").textContent = state.project ? projectStatusText(state.project) : "جزئیات پروژه";
  } else {
    $("#page-title").textContent = meta[0];
    $("#page-subtitle").textContent = meta[1];
  }
  const page = PAGES[r.name];
  if (!page) { $("#view").innerHTML = `<div class="empty"><b>صفحه پیدا نشد</b>${esc(r.name)}</div>`; return; }
  try { await page(r); }
  catch (err) { console.error(err); $("#view").innerHTML = `<div class="notice bad">خطا در بارگذاری صفحه: ${esc(err.message)}</div>`; }
  paintIcons();
}

async function loadProjectHeader() {
  if (!state.project) return;
  try {
    const p = await api(`/projects/${state.project.id}`);
    state.project = p;
    $("#page-subtitle").textContent = projectStatusText(p);
  } catch { /* ignore */ }
}

/* ------------------------------------------------------------------ pages */

PAGES.dashboard = async () => {
  const [d, history] = await Promise.all([
    api("/dashboard"), api("/events/history?limit=25"),
  ]);
  state.dashboard = d;
  const allSim = d.provider_calls.total > 0 && d.provider_calls.real === 0;
  const recent = d.recent_projects || [];
  $("#view").innerHTML = `
    <div class="hero">
      <h2>تیم خودمختار شما، در یک فضای کاری</h2>
      <p>پروژه را بسپارید؛ تیم ایجنت‌ها نیازمندی‌ها را تحلیل، وظایف را تقسیم، کد را می‌نویسد و در سندباکس اجرا و تست می‌کند. پیشرفت فقط از وضعیت واقعی محاسبه می‌شود.</p>
      <div class="hero-actions">
        <button class="btn primary" data-act="new-project">پروژه جدید</button>
        <a class="btn" href="#/team">تیم بسازید</a>
        <a class="btn ghost" href="#/accounts">افزودن حساب</a>
        <a class="btn ghost" href="#/workflow">گردش کار</a>
      </div>
    </div>
    ${allSim ? `<div class="notice warn">تمام فراخوانی‌های مدل در این داده <b>شبیه‌سازی‌شده</b> هستند؛ برای اتصال واقعی، حساب مرورگر یا کلید API اضافه کنید. هیچ ادعای اتصال واقعی بدون آزمون مطرح نمی‌شود.</div>` : ""}
    <div class="stat-grid">
      <div class="stat accent"><div class="label">پروژه‌ها</div><div class="value">${fmtNum(d.projects.total)}</div><div class="hint">${fmtNum(d.projects.delivered)} تحویل‌شده · ${fmtNum(d.projects.running)} در حال اجرا</div></div>
      <div class="stat good"><div class="label">ایجنت‌ها</div><div class="value">${fmtNum(d.agents)}</div><div class="hint">نقش‌های مستقل با حافظه و ابزار</div></div>
      <div class="stat"><div class="label">وظایف</div><div class="value">${fmtNum(d.tasks.total)}</div><div class="hint">${fmtNum(d.tasks.by_status?.passed || 0)} تکمیل · ${fmtNum(d.tasks.by_status?.running || 0)} در حال اجرا</div></div>
      <div class="stat"><div class="label">حساب‌ها</div><div class="value">${fmtNum(d.accounts.total)}</div><div class="hint">${fmtNum(d.accounts.by_health?.logged_in || 0)} نشست فعال</div></div>
      <div class="stat ${d.provider_calls.real ? "good" : ""}"><div class="label">فراخوانی مدل</div><div class="value">${fmtNum(d.provider_calls.total)}</div><div class="hint">${fmtNum(d.provider_calls.real)} واقعی · ${fmtNum(d.provider_calls.simulated)} شبیه‌سازی</div></div>
      <div class="stat ${d.pending_approvals ? "bad" : ""}"><div class="label">تأییدهای باز</div><div class="value">${fmtNum(d.pending_approvals)}</div><div class="hint">عملیات حساس منتظر تصمیم</div></div>
    </div>
    <div class="grid sidebar-main" style="margin-top:18px">
      <div class="card pad-lg">
        <div class="card-header"><div><h3 class="card-title">پروژه‌های اخیر</h3><div class="card-sub">پیشرفت واقعی از وضعیت فازها و وظایف</div></div><a class="btn sm ghost" href="#/projects">همه پروژه‌ها</a></div>
        ${recent.length ? `<div class="list">${recent.map((p) => `
          <a class="list-item" href="#/projects/${p.id}">
            <div class="ring green" style="--p:${p.progress}"><span>${Math.round(p.progress)}٪</span></div>
            <div class="grow"><div class="title">${esc(p.title)}</div><div class="sub">${esc(PHASE_FA[p.phase] || p.phase)} · ${fmtNum(p.tasks?.length || 0)} وظیفه</div>${progress(p.progress)}</div>
            ${statusBadge(p.status)}
          </a>`).join("")}</div>` : `<div class="empty"><b>پروژه‌ای وجود ندارد</b>با افزودن حساب و ساخت تیم شروع کنید.</div>`}
      </div>
      <div class="card pad-lg">
        <div class="card-header"><div><h3 class="card-title">فعالیت زنده</h3><div class="card-sub">آخرین رویدادهای واقعی سیستم</div></div><a class="btn sm ghost" href="#/activity">همه رویدادها</a></div>
        <div class="timeline">${history.length ? history.slice(-12).reverse().map((ev) => `
          <div class="timeline-item"><div class="time">${fmtDate(ev.ts ? new Date(ev.ts * 1000).toISOString() : null)}</div><div class="txt">${esc(eventText(ev))}</div></div>`).join("") : `<div class="empty">هنوز رویدادی ثبت نشده است.</div>`}
        </div>
      </div>
    </div>`;
  $("#view [data-act='new-project']")?.addEventListener("click", openNewProjectModal);
};

PAGES.projects = async () => {
  const projects = await api("/projects");
  state.projects = projects;
  $("#view").innerHTML = `
    <div class="section-head"><div><h2>پروژه‌ها</h2><p>هر پروژه یک تیم، یک بودجه و یک ماشین وضعیت مستقل دارد.</p></div><button class="btn primary" data-act="new">پروژه جدید</button></div>
    ${projects.length ? `<div class="grid two">${projects.map((p) => `
      <div class="card pad-lg">
        <div class="card-header"><div><h3 class="card-title">${esc(p.title)}</h3><div class="card-sub">${esc(p.goal.slice(0, 130))}${p.goal.length > 130 ? "…" : ""}</div></div><div class="ring ${p.status === "failed" ? "red" : "green"}" style="--p:${p.progress}"><span>${Math.round(p.progress)}٪</span></div></div>
        ${progress(p.progress, p.status === "failed" ? "red" : "green")}
        <div class="inline" style="margin:12px 0">${statusBadge(p.status)}<span class="badge">${esc(PHASE_FA[p.phase] || p.phase)}</span><span class="badge">${fmtNum(p.tasks?.length || 0)} وظیفه</span>${p.simulated_calls ? `<span class="badge sim">${fmtNum(p.simulated_calls)} فراخوانی شبیه‌سازی</span>` : ""}</div>
        <div class="inline"><a class="btn sm" href="#/projects/${p.id}">باز کردن</a><a class="btn sm ghost" href="#/workflow?project=${p.id}">گردش کار</a><a class="btn sm ghost" href="#/tasks?project=${p.id}">وظایف</a></div>
      </div>`).join("")}</div>` : `<div class="empty"><b>هنوز پروژه‌ای ساخته نشده</b>ابتدا یک تیم بسازید، سپس پروژه جدید ایجاد کنید.</div>`}`;
  $("#view [data-act='new']")?.addEventListener("click", openNewProjectModal);
};

function openNewProjectModal() {
  const teams = new Map();
  state.agents.forEach((a) => { if (a.team_id) teams.set(a.team_id, (teams.get(a.team_id) || 0) + 1); });
  if (!teams.size) { toast("ابتدا یک تیم بسازید.", "warn"); location.hash = "#/team"; return; }
  const { close } = openModal("پروژه جدید", `
    <div class="notice info">هدف باید مشخص و قابل آزمون باشد. تیم پس از تحلیل نیازمندی‌ها، وظایف را می‌سازد و در سندباکس اجرا و تست می‌کند.</div>
    <div class="field"><label>عنوان</label><input class="input" id="np-title" placeholder="مثلاً API مدیریت کارها" /></div>
    <div class="field"><label>هدف پروژه (حداقل ۲۰ کاراکتر)</label><textarea class="input" id="np-goal" rows="5" placeholder="چه چیزی باید ساخته شود؟ ورودی/خروجی، محدودیت‌ها و معیار پذیرش را بنویسید."></textarea></div>
    <div class="grid two">
      <div class="field"><label>تیم</label><select class="input" id="np-team">${[...teams.entries()].map(([id, n]) => `<option value="${id}">${esc(id.slice(0, 12))}… (${n} ایجنت)</option>`).join("")}</select></div>
      <div class="field"><label>بودجه زمان (دقیقه)</label><input class="input" id="np-minutes" type="number" value="90" min="5" max="1440" /></div>
    </div>`, `<button class="btn ghost" data-close-btn="1">انصراف</button><button class="btn primary" id="np-create">ایجاد پروژه</button>`);
  $("#np-create")?.addEventListener("click", async () => {
    const title = $("#np-title").value.trim();
    const goal = $("#np-goal").value.trim();
    const team_id = $("#np-team").value;
    const minutes = Number($("#np-minutes").value || 90);
    if (goal.length < 20) { toast("هدف پروژه کوتاه است.", "bad"); return; }
    try {
      const p = await post("/projects", { title, goal, team_id, budget: { max_minutes: minutes } });
      close(); toast("پروژه ساخته شد.", "ok");
      location.hash = `#/projects/${p.id}`;
    } catch (err) { toast(err.message, "bad"); }
  });
}

PAGES.project = async (r) => {
  const p = await api(`/projects/${r.id}`);
  state.project = p;
  state.tab = r.tab || "overview";
  $("#page-title").textContent = p.title;
  $("#page-subtitle").textContent = projectStatusText(p);
  const tabs = [
    ["overview", "نمای کلی"], ["tasks", "وظایف"], ["chat", "گفت‌وگو"],
    ["files", "فایل‌ها"], ["validation", "اعتبارسنجی"],
  ];
  $("#view").innerHTML = `
    <div class="card pad-lg" style="margin-bottom:16px">
      <div class="inline" style="align-items:flex-start">
        <div class="grow"><div class="inline"><h2 style="margin:0;font-size:1.05rem">${esc(p.title)}</h2>${statusBadge(p.status)}<span class="badge">${esc(PHASE_FA[p.phase] || p.phase)}</span>${p.simulated_calls ? `<span class="badge sim">${fmtNum(p.simulated_calls)} شبیه‌سازی</span>` : ""}</div>
        <p class="muted small" style="margin:7px 0 10px;line-height:1.8">${esc(p.goal)}</p>
        <div class="inline"><span class="badge">${fmtNum(p.tasks?.length || 0)} وظیفه</span><span class="badge">${fmtNum(p.usage?.provider_calls || 0)} فراخوانی</span><span class="badge">${fmtNum(p.usage?.messages || 0)} پیام</span></div></div>
        ${ring(p.progress, p.status === "failed" ? "red" : "green")}
      </div>
      ${progress(p.progress, p.status === "failed" ? "red" : "green")}
      <div class="inline" style="margin-top:14px">
        ${["running"].includes(p.status) ? `<button class="btn sm warn" data-act="pause">توقف</button>` : ""}
        ${["paused", "draft", "failed"].includes(p.status) ? `<button class="btn sm primary" data-act="resume">ادامه / اجرا</button>` : ""}
        ${!["delivered", "cancelled"].includes(p.status) ? `<button class="btn sm danger" data-act="cancel">لغو</button>` : ""}
        <a class="btn sm ghost" href="#/workflow?project=${p.id}">گردش کار</a>
        <a class="btn sm ghost" href="#/terminal?project=${p.id}">ترمینال</a>
        <a class="btn sm ghost" href="#/files?project=${p.id}">فایل‌ها</a>
      </div>
      ${p.error_summary ? `<div class="notice bad" style="margin-top:12px">${esc(p.error_summary)}</div>` : ""}
    </div>
    <div class="tabs">${tabs.map(([k, l]) => `<a class="tab ${state.tab === k ? "active" : ""}" href="#/projects/${p.id}/${k}">${l}</a>`).join("")}</div>
    <div id="project-tab"></div>`;
  bindProjectActions();
  await renderProjectTab(p);
};

async function renderProjectTab(p) {
  const box = $("#project-tab");
  if (!box) return;
  if (state.tab === "tasks") {
    const tasks = await api(`/projects/${p.id}/tasks`);
    box.innerHTML = taskBoard(tasks, false);
    bindTaskActions(p.id);
  } else if (state.tab === "chat") {
    const msgs = await api(`/projects/${p.id}/messages?limit=300`);
    box.innerHTML = `<div class="card pad-lg"><div class="card-header"><div><h3 class="card-title">گفت‌وگوی تیم</h3><div class="card-sub">پیام‌های ایجنت‌ها و کاربر؛ محتوای مدل داده غیرقابل اعتماد است.</div></div></div>
      <div class="chat-log" id="chat-log">${msgs.map(chatMessage).join("") || `<div class="empty">پیامی نیست.</div>`}</div>
      <div class="chat-input" style="margin-top:10px"><textarea class="input" id="chat-text" rows="2" placeholder="پیام خود را بنویسید…"></textarea><button class="btn primary" id="chat-send">ارسال</button></div></div>`;
    const send = async () => {
      const text = $("#chat-text").value.trim();
      if (!text) return;
      try {
        const m = await post(`/projects/${p.id}/messages`, { content: text });
        appendChatMessage($("#chat-log"), m);
        $("#chat-text").value = "";
      } catch (err) { toast(err.message, "bad"); }
    };
    $("#chat-send")?.addEventListener("click", send);
    $("#chat-text")?.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } });
  } else if (state.tab === "files") {
    const files = await api(`/projects/${p.id}/files`);
    if (!state.filePath || !files.some((f) => f.path === state.filePath)) {
      state.filePath = files[0]?.path || "";
      state.fileContent = state.filePath ? (await api(`/projects/${p.id}/files/content?path=${encodeURIComponent(state.filePath)}`)).content : "";
    }
    box.innerHTML = await filesPanel(p.id, true);
    bindFileEditor(p.id);
  } else if (state.tab === "validation") {
    box.innerHTML = await validationPanel(p.id);
  } else {
    box.innerHTML = `
      <div class="grid two">
        <div class="card pad-lg"><h3 class="card-title" style="margin-bottom:12px">خط فازها</h3>${phaseChips(p)}
          <div class="kv" style="margin-top:8px">
            <dt>فاز فعلی</dt><dd>${esc(PHASE_FA[p.phase] || p.phase)}</dd>
            <dt>وضعیت</dt><dd>${esc(STATUS_FA[p.status] || p.status)}</dd>
            <dt>پیشرفت</dt><dd>${Math.round(p.progress)}٪ (${fmtNum(p.tasks?.length || 0)} وظیفه)</dd>
            <dt>فراخوانی مدل</dt><dd>${fmtNum(p.usage?.provider_calls || 0)} (${fmtNum(p.usage?.simulated_calls || 0)} شبیه‌سازی)</dd>
          </div></div>
        <div class="card pad-lg"><h3 class="card-title" style="margin-bottom:12px">معیارهای پذیرش</h3>
          ${(p.acceptance_criteria || []).length ? `<div class="list">${p.acceptance_criteria.map((c) => `<div class="list-item"><div class="grow"><div class="title" style="font-weight:500">${esc(c)}</div><div class="sub">تأیید ماشینی در فاز FINAL_VALIDATION</div></div></div>`).join("")}</div>` : `<div class="empty">معیار پذیرش ثبت نشده است.</div>`}
          <div class="divider"></div>
          <h3 class="card-title" style="margin-bottom:10px">تیم پروژه</h3>
          <div class="list">${(p.agents || []).map((a) => `<div class="list-item"><div class="grow"><div class="title">${esc(a.name)}</div><div class="sub">${esc(roleFa(a.role))} · ${esc(a.account?.service || "بدون حساب")}</div></div>${healthBadge(a.account?.health || "unknown")}</div>`).join("")}</div>
        </div>
      </div>
      <div class="card pad-lg" style="margin-top:16px"><h3 class="card-title" style="margin-bottom:10px">وضعیت وظایف</h3><div id="overview-tasks"></div></div>`;
    api(`/projects/${p.id}/tasks`).then((tasks) => {
      const box = $("#overview-tasks");
      if (box) box.innerHTML = tasks.length ? `<div class="list">${tasks.map((t) => `<div class="list-item"><div class="grow"><div class="title">${esc(t.title)}</div><div class="sub">${esc(roleFa(t.role))} · تلاش ${t.attempt}</div></div><span class="badge ${t.status === "passed" ? "ok" : t.status === "failed" ? "bad" : ""}">${TASK_STATUS_FA[t.status] || t.status}</span></div>`).join("")}</div>` : `<div class="empty">وظیفه‌ای ساخته نشده است.</div>`;
    });
  }
}

function bindProjectActions() {
  const p = state.project;
  $$("#view [data-act]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const act = btn.dataset.act;
      try {
        if (act === "pause") { await post(`/projects/${p.id}/pause`); toast("پروژه متوقف شد.", "warn"); }
        if (act === "resume") { await post(`/projects/${p.id}/resume`); toast("اجرای پروژه آغاز شد.", "ok"); }
        if (act === "cancel") { await post(`/projects/${p.id}/cancel`); toast("پروژه لغو شد.", "warn"); }
        await route();
      } catch (err) { toast(err.message, "bad"); }
    });
  });
}

function chatMessage(m) {
  const side = m.sender_agent_id ? "agent" : (m.sender_name === "user" ? "user" : "system");
  const flag = m.payload?.injection_flag ? `<span class="badge bad">الگوی تزریق prompt</span>` : "";
  return `<div class="msg ${side}"><span class="who">${esc(m.sender_name)} ${flag}</span>${esc(m.content)}<span class="meta">${fmtDate(m.created_at)} · ${esc(m.kind)}</span></div>`;
}
function appendChatMessage(log, m) {
  if (!log) return;
  if (!log.querySelector(".empty")) log.innerHTML = "";
  log.insertAdjacentHTML("beforeend", chatMessage(m));
  log.scrollTop = log.scrollHeight;
}

async function loadBrowserInfo(accountId) {
  if (!accountId) return;
  try {
    const info = await api(`/browser/${accountId}/info`);
    const stateEl = $("#browser-state");
    if (stateEl) stateEl.textContent = `${info.url || ""} · ${HEALTH_FA[info.login_state] || info.login_state || ""}`;
    const url = $("#browser-url");
    if (url && !url.value && info.url) url.value = info.url;
  } catch (err) {
    const stateEl = $("#browser-state");
    if (stateEl) stateEl.textContent = "خطا در دریافت وضعیت مرورگر";
  }
}

function taskBoard(tasks, compact = false) {
  const groups = ["queued", "assigned", "running", "passed", "failed"];
  const by = Object.fromEntries(groups.map((g) => [g, tasks.filter((t) => t.status === g)]));
  return `<div class="grid ${compact ? "two" : "four"}">
    ${groups.map((g) => `<div class="card"><div class="card-header"><h3 class="card-title">${TASK_STATUS_FA[g] || g}</h3><span class="badge">${by[g].length}</span></div>
      <div class="list">${by[g].length ? by[g].map((t) => `<div class="list-item"><div class="grow"><div class="title">${esc(t.title)}</div><div class="sub">${esc(roleFa(t.role))} · تلاش ${t.attempt}</div></div><div class="inline"><button class="btn sm ghost" data-task-prio="${t.id}">اولویت</button>${["queued", "assigned", "running"].includes(t.status) ? `<button class="btn sm danger" data-task-cancel="${t.id}">لغو</button>` : ""}</div></div>`).join("") : `<div class="empty small">خالی</div>`}</div></div>`).join("")}
  </div>`;
}

async function validationPanel(projectId) {
  const v = await api(`/projects/${projectId}/validation`);
  const criteria = v.validation?.criteria || [];
  return `<div class="grid two">
    <div class="card pad-lg"><h3 class="card-title" style="margin-bottom:12px">اعتبارسنجی معیارهای پذیرش</h3>
      ${criteria.length ? `<div class="table-wrap"><table><thead><tr><th>معیار</th><th>وضعیت</th><th>شاهد</th></tr></thead><tbody>${criteria.map((c) => `<tr><td>${esc(c.criterion)}</td><td>${c.verified === true ? `<span class="badge ok">تأیید ماشین</span>` : c.verified === false ? `<span class="badge bad">رد شده</span>` : `<span class="badge warn">غیرقابل تأیید ماشین</span>`}</td><td class="small">${esc(c.evidence || "—")}</td></tr>`).join("")}</tbody></table></div>` : `<div class="empty">هنوز اعتبارسنجی نهایی اجرا نشده است.</div>`}
      <div class="divider"></div><div class="inline"><span class="badge">${fmtNum(v.simulated_calls)} شبیه‌سازی از ${fmtNum(v.total_calls)}</span>${v.total_calls === v.simulated_calls ? `<span class="badge sim">همه فراخوانی‌ها شبیه‌سازی</span>` : `<span class="badge ok">بخشی واقعی</span>`}</div></div>
    <div class="card pad-lg"><h3 class="card-title" style="margin-bottom:12px">تاریخچه تست و یافته‌ها</h3>
      <div class="list">${(v.test_history || []).slice(-6).reverse().map((t) => `<div class="list-item"><div class="grow"><div class="title">${esc(t.command || "pytest")}</div><div class="sub">خروج ${t.exit_code} · ${fmtNum(t.passed)} پاس · ${fmtNum(t.failed_total)} خطا</div></div><span class="badge ${t.exit_code === 0 ? "ok" : "bad"}">${t.exit_code === 0 ? "موفق" : "ناموفق"}</span></div>`).join("") || `<div class="empty">تستی اجرا نشده است.</div>`}</div>
      <div class="divider"></div>
      <div class="small muted">یافته‌های بازبینی امنیت: ${fmtNum(v.security_findings?.length || 0)} · ریشه‌های خطا: ${fmtNum(v.root_causes?.length || 0)} · تلاش‌های اصلاح: ${fmtNum(Object.keys(v.fix_attempts || {}).length)}</div></div>
  </div>`;
}

async function filesPanel(projectId, embedded = false) {
  const files = await api(`/projects/${projectId}/files`);
  return `<div class="file-grid">
    <div class="file-tree"><div class="list" style="padding:6px">${files.length ? files.map((f) => `<div class="file-item ${state.filePath === f.path ? "active" : ""}" data-file="${esc(f.path)}">${esc(f.path)}</div>`).join("") : `<div class="empty">فایلی وجود ندارد.</div>`}</div></div>
    <div class="card">
      <div class="card-header"><h3 class="card-title">ویرایشگر کد</h3><div class="inline"><button class="btn sm" id="file-save">ذخیره</button><button class="btn sm ghost" id="file-new">فایل جدید</button><button class="btn sm danger" id="file-del">حذف</button></div></div>
      <div class="field"><label>مسیر فایل</label><input class="input ltr" id="file-path" value="${esc(state.filePath || "")}" placeholder="app/main.py" /></div>
      <textarea class="code-editor" id="file-content" spellcheck="false">${esc(state.fileContent)}</textarea>
    </div>
  </div>`;
}

function bindTaskActions(projectId) {
  $$("#view [data-task-prio]").forEach((btn) => btn.addEventListener("click", async () => {
    const id = btn.dataset.taskPrio;
    const value = prompt("اولویت عددی (بزرگ‌تر = مهم‌تر):", "1");
    if (value === null) return;
    try { await post(`/tasks/${id}/priority`, { priority: Number(value) }); toast("اولویت به‌روزرسانی شد.", "ok"); route(); }
    catch (err) { toast(err.message, "bad"); }
  }));
  $$("#view [data-task-cancel]").forEach((btn) => btn.addEventListener("click", async () => {
    try { await post(`/tasks/${btn.dataset.taskCancel}/cancel`); toast("وظیفه لغو شد.", "warn"); route(); }
    catch (err) { toast(err.message, "bad"); }
  }));
}

function bindFileEditor(projectId) {
  const pathInput = $("#file-path");
  const content = $("#file-content");
  if (!pathInput || !content) return;
  $$("#view [data-file]").forEach((item) => item.addEventListener("click", async () => {
    state.filePath = item.dataset.file;
    $$("#view [data-file]").forEach((x) => x.classList.toggle("active", x === item));
    try {
      const data = await api(`/projects/${projectId}/files/content?path=${encodeURIComponent(state.filePath)}`);
      pathInput.value = state.filePath;
      content.value = data.content;
      state.fileContent = data.content;
    } catch (err) { toast(err.message, "bad"); }
  }));
  $("#file-save")?.addEventListener("click", async () => {
    const path = pathInput.value.trim();
    if (!path) { toast("مسیر فایل لازم است.", "bad"); return; }
    try {
      await put(`/projects/${projectId}/files`, { path, content: content.value });
      state.filePath = path;
      state.fileContent = content.value;
      toast("فایل ذخیره شد.", "ok");
      route();
    } catch (err) { toast(err.message, "bad"); }
  });
  $("#file-new")?.addEventListener("click", () => {
    pathInput.value = "notes/new-file.md";
    content.value = "# New file\n";
    state.filePath = "";
    state.fileContent = "# New file\n";
    pathInput.focus();
  });
  $("#file-del")?.addEventListener("click", async () => {
    const path = pathInput.value.trim();
    if (!path || !confirm(`فایل ${path} حذف شود؟`)) return;
    try { await del(`/projects/${projectId}/files?path=${encodeURIComponent(path)}`); toast("فایل حذف شد.", "warn"); state.filePath = ""; state.fileContent = ""; route(); }
    catch (err) { toast(err.message, "bad"); }
  });
}

/* --------------------------------------------------------------- init */
async function init() {
  paintIcons();
  $("#menu-btn")?.addEventListener("click", () => $("#sidebar")?.classList.toggle("open"));
  $("#refresh-btn")?.addEventListener("click", async () => { await loadBootstrap(); await route(); toast("به‌روزرسانی شد.", "ok"); });
  $("#new-project-btn")?.addEventListener("click", openNewProjectModal);
  $("#emergency-chip")?.addEventListener("click", () => { location.hash = "#/security"; });
  window.addEventListener("hashchange", route);
  connectSSE();
  pollHealth();
  setInterval(pollHealth, 20000);
  try { await loadBootstrap(); } catch (err) { console.error(err); }
  await route();
}

window.addEventListener("DOMContentLoaded", init);
