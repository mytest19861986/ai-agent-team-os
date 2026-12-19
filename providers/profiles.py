"""Browser service profiles: URLs + selectors, all overridable per account.

IMPORTANT: Web UIs change frequently. These selectors are best-effort defaults
and have NOT been verified against live ChatGPT/Claude/Gemini accounts. Every
field can be overridden in the account config:

    account.config = {
        "selectors": {"composer": "...", "send": "...", "response": "..."},
        "base_url": "https://...",
        "new_chat_url": "https://...",
    }

No profile attempts to bypass CAPTCHA, rate limits or access controls.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class BrowserProfile:
    service: str
    name: str
    base_url: str
    new_chat_url: str = ""
    conversation_url_pattern: str = ""  # {conversation_id}
    composer: str = "textarea, [contenteditable='true']"
    send: str = "button[type='submit'], button[aria-label*='Send']"
    response: str = "[data-message-author-role='assistant'], .model-response-text, .font-claude-message"
    response_fallback: str = ".markdown-body, .prose, [class*='response'], [class*='message']"
    logged_in: str = ""
    logged_out: str = "a[href*='login'], button[data-testid='login-button'], a[href*='Sign']"
    login_url_parts: tuple[str, ...] = ()
    file_input: str = "input[type='file']"
    wait_after_send_ms: int = 2_500
    max_response_chars: int = 60_000
    notes: str = ""


BROWSER_PROFILES: dict[str, BrowserProfile] = {
    "chatgpt": BrowserProfile(
        service="chatgpt",
        name="ChatGPT",
        base_url="https://chatgpt.com/",
        new_chat_url="https://chatgpt.com/",
        conversation_url_pattern="https://chatgpt.com/c/{conversation_id}",
        composer="#prompt-textarea, textarea[placeholder*='Message'], div[contenteditable='true']",
        send="button[data-testid='send-button'], button[aria-label='Send prompt'], button[aria-label='Send']",
        response="[data-message-author-role='assistant']",
        logged_in="[data-testid='profile-button'], button[aria-label*='profile'], nav [data-testid]",
        logged_out="a[href*='auth'], button[data-testid='login-button'], a:has-text('Log in')",
        login_url_parts=("/auth", "/login", "accounts.google.com"),
        file_input="input[type='file']",
        notes="Selectors unverified against a live account; override in account config.",
    ),
    "claude": BrowserProfile(
        service="claude",
        name="Claude",
        base_url="https://claude.ai/new",
        new_chat_url="https://claude.ai/new",
        conversation_url_pattern="https://claude.ai/chat/{conversation_id}",
        composer=".ProseMirror, div[contenteditable='true'], textarea[placeholder*='Message']",
        send="button[aria-label='Send message'], button[data-testid='send-button'], button[aria-label*='Send']",
        response=".font-claude-message, [data-testid='message'], [data-content='assistant']",
        logged_in="button[aria-label*='Account'], [data-testid='user-menu'], img[alt*='profile']",
        logged_out="[data-testid='login-button'], a[href*='login'], a:has-text('Sign in')",
        login_url_parts=("/login", "/signup", "accounts.google.com"),
        notes="Selectors unverified against a live account; override in account config.",
    ),
    "gemini": BrowserProfile(
        service="gemini",
        name="Gemini",
        base_url="https://gemini.google.com/app",
        new_chat_url="https://gemini.google.com/app",
        conversation_url_pattern="https://gemini.google.com/app/{conversation_id}",
        composer=".ql-editor, div[contenteditable='true'], textarea",
        send="button[aria-label='Send message'], button[aria-label*='Send'], button[aria-label*='Submit']",
        response=".model-response-text, model-response, message-content",
        logged_in="img[alt*='profile'], a[aria-label*='Google Account'], a[href*='accounts.google.com/SignOut']",
        logged_out="a[href*='accounts.google.com/ServiceLogin'], a:has-text('Sign in')",
        login_url_parts=("accounts.google.com/ServiceLogin", "/signin"),
        notes="Selectors unverified against a live account; override in account config.",
    ),
    "qwen": BrowserProfile(
        service="qwen",
        name="Qwen",
        base_url="https://chat.qwen.ai/",
        new_chat_url="https://chat.qwen.ai/",
        conversation_url_pattern="https://chat.qwen.ai/chat/{conversation_id}",
        composer="textarea, div[contenteditable='true'], div[class*='input'] [contenteditable='true']",
        send="button[class*='send'], button[aria-label*='Send'], button[aria-label*='发送']",
        response=".chat-answer, .markdown-body, [class*='answer'], [class*='message']",
        logged_in="[class*='avatar'], [class*='user']",  # fragile, override in account config
        logged_out="a[href*='login'], button:has-text('登录'), a:has-text('Sign in')",
        login_url_parts=("/login", "/signin", "accounts"),
        notes="No official web adapter in 10x-chat; custom adapter, selectors unverified.",
    ),
    "deepseek": BrowserProfile(
        service="deepseek",
        name="DeepSeek",
        base_url="https://chat.deepseek.com/",
        new_chat_url="https://chat.deepseek.com/",
        conversation_url_pattern="https://chat.deepseek.com/a/chat/s/{conversation_id}",
        composer="#chat-input, textarea, div[contenteditable='true']",
        send="button[aria-label*='Send'], div[class*='send'], button[type='submit']",
        response=".markdown-body, [class*='message'], [class*='answer']",
        logged_in="[class*='avatar'], [class*='user']",  # fragile, override in account config
        logged_out="a[href*='login'], button:has-text('登录'), a:has-text('Sign in')",
        login_url_parts=("/login", "/signin", "/auth"),
        notes="Selectors unverified against a live account; override in account config.",
    ),
    "grok": BrowserProfile(
        service="grok",
        name="Grok",
        base_url="https://grok.com/",
        new_chat_url="https://grok.com/",
        conversation_url_pattern="https://grok.com/c/{conversation_id}",
        composer="textarea, div[contenteditable='true']",
        send="button[aria-label*='Send'], button[aria-label*='Submit'], button[type='submit']",
        response="[data-content='assistant'], .response-content, [class*='message']",
        logged_in="img[alt*='profile'], button[aria-label*='Account']",
        logged_out="a[href*='login'], button:has-text('Sign in')",
        login_url_parts=("/login", "/signin", "/auth"),
        notes="Selectors unverified against a live account; override in account config.",
    ),
    "copilot": BrowserProfile(
        service="copilot",
        name="Microsoft Copilot",
        base_url="https://copilot.microsoft.com/",
        new_chat_url="https://copilot.microsoft.com/",
        conversation_url_pattern="https://copilot.microsoft.com/chats/{conversation_id}",
        composer="textarea, div[contenteditable='true'], #userInput",
        send="button[aria-label*='Send'], button[aria-label*='Submit'], button[type='submit']",
        response="[data-content='ai-message'], .ac-textBlock, [class*='message']",
        logged_in="img[alt*='profile'], button[aria-label*='Account']",
        logged_out="a[href*='login'], button:has-text('Sign in')",
        login_url_parts=("login.microsoftonline.com", "/login", "/signin"),
        notes="Selectors unverified against a live account; override in account config.",
    ),
    "perplexity": BrowserProfile(
        service="perplexity",
        name="Perplexity",
        base_url="https://www.perplexity.ai/",
        new_chat_url="https://www.perplexity.ai/",
        conversation_url_pattern="https://www.perplexity.ai/search/{conversation_id}",
        composer="textarea, div[contenteditable='true'], div[class*='input'] [contenteditable='true']",
        send="button[aria-label*='Send'], button[aria-label*='Submit'], button[type='submit']",
        response=".prose, [class*='answer'], [class*='markdown']",
        logged_in="img[alt*='profile'], button[aria-label*='Account']",
        logged_out="a[href*='login'], button:has-text('Sign in')",
        login_url_parts=("/login", "/signin", "/auth"),
        notes="Selectors unverified against a live account; override in account config.",
    ),
}


def get_profile(service: str, overrides: dict | None = None) -> BrowserProfile:
    base = BROWSER_PROFILES.get(service)
    if not base:
        # A custom service can still be driven with explicit selectors.
        base = BrowserProfile(
            service=service,
            name=service.replace("_", " ").title(),
            base_url="",
            new_chat_url="",
            composer="textarea, div[contenteditable='true']",
            send="button[type='submit'], button[aria-label*='Send']",
            response=".markdown-body, .prose, [class*='message']",
        )
    if not overrides:
        return base
    data = dict(base.__dict__)
    data.update({k: v for k, v in overrides.items() if v is not None and k in data})
    if "selectors" in overrides and isinstance(overrides["selectors"], dict):
        allowed = {
            "composer": "composer",
            "send": "send",
            "response": "response",
            "logged_in": "logged_in",
            "logged_out": "logged_out",
            "file_input": "file_input",
        }
        for key, attr in allowed.items():
            if key in overrides["selectors"]:
                data[attr] = overrides["selectors"][key]
    return BrowserProfile(**data)


BROWSER_SERVICES = tuple(BROWSER_PROFILES.keys())


def validate_profile_url(url: str) -> str | None:
    if not url:
        return None
    if not (url.startswith("https://") or url.startswith("http://")):
        return "URL must start with http:// or https://"
    return None
