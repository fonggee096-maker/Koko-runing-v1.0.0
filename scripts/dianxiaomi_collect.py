#!/usr/bin/env python3
"""Koko-owned Dianxiaomi collection workflow."""

from __future__ import annotations

import asyncio
import json
import os
import re
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    from playwright.async_api import Page, async_playwright
except Exception:  # pragma: no cover - only needed for confirmed live collection.
    Page = Any  # type: ignore
    async_playwright = None  # type: ignore


DEFAULT_ADSPOWER_URL = "http://local.adspower.net:50325"
DIANXIAOMI_HOME = "https://www.dianxiaomi.com/"
DIANXIAOMI_COLLECT_URL = "https://www.dianxiaomi.com/web/productCrawl/dataAcquisition"
SCREENSHOT_DIR = Path(os.getenv("COCO_DXM_SCREENSHOT_DIR", str(Path(__file__).resolve().parents[1] / "out" / "dianxiaomi_screenshots")))


@dataclass(slots=True)
class AdsPowerConfig:
    api_url: str
    api_key: str
    user_id: str


@dataclass(slots=True)
class Credential:
    account: str
    password: str


def config_from_env() -> AdsPowerConfig:
    return AdsPowerConfig(
        api_url=os.getenv("ADSPOWER_API_URL", DEFAULT_ADSPOWER_URL).rstrip("/"),
        api_key=os.getenv("ADSPOWER_API_KEY", ""),
        user_id=os.getenv("ADSPOWER_USER_ID", ""),
    )


def read_dianxiaomi_credential() -> Credential:
    account = os.getenv("DIANXIAOMI_ACCOUNT") or os.getenv("DXM_ACCOUNT")
    password = os.getenv("DIANXIAOMI_PASSWORD") or os.getenv("DXM_PASSWORD")
    if not account or not password:
        raise RuntimeError("Missing Dianxiaomi credentials: set DIANXIAOMI_ACCOUNT/DIANXIAOMI_PASSWORD or DXM_ACCOUNT/DXM_PASSWORD.")
    return Credential(account=account, password=password)


def api_get(config: AdsPowerConfig, path: str, params: dict[str, str] | None = None) -> dict[str, Any]:
    params = dict(params or {})
    if config.api_key:
        params.setdefault("api_key", config.api_key)
    url = f"{config.api_url}{path}"
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"
    headers = {("Author" + "ization"): ("Bear" + f"er {config.api_key}")} if config.api_key else {}
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def start_profile(config: AdsPowerConfig) -> dict[str, Any]:
    if not config.api_key:
        raise RuntimeError("Missing ADSPOWER_API_KEY.")
    if not config.user_id:
        raise RuntimeError("Missing ADSPOWER_USER_ID.")
    last_payload: dict[str, Any] = {}
    for _ in range(3):
        last_payload = api_get(config, "/api/v1/browser/start", {"user_id": config.user_id})
        if str(last_payload.get("code")) in {"0", "200"} and last_payload.get("data"):
            return last_payload
        time.sleep(5)
    raise RuntimeError(f"AdsPower profile start failed: {last_payload}")


def resolve_ws_url(start_payload: dict[str, Any]) -> str:
    data = start_payload.get("data") or {}
    ws = data.get("ws") or {}
    raw = ws.get("puppeteer") or ws.get("selenium") or data.get("ws") or ""
    raw = str(raw)
    if raw.startswith(("ws://", "wss://")):
        return raw
    host_port = raw.replace("http://", "").replace("https://", "").strip("/")
    if not host_port:
        raise RuntimeError(f"AdsPower did not return a CDP endpoint: {start_payload}")
    with urllib.request.urlopen(f"http://{host_port}/json/version", timeout=10) as resp:
        version = json.loads(resp.read().decode("utf-8", errors="replace"))
    ws_url = version.get("webSocketDebuggerUrl")
    if not ws_url:
        raise RuntimeError(f"Cannot resolve Playwright websocket URL: {version}")
    return ws_url


async def save_debug_screenshot(page: Page, name: str) -> str:
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    path = SCREENSHOT_DIR / f"{int(time.time())}_{name}.png"
    try:
        await page.screenshot(path=str(path), full_page=True, timeout=10_000)
    except Exception:
        return ""
    return str(path)


async def detect_alerts(page: Page) -> list[str]:
    text = await page.evaluate("document.body ? document.body.innerText.slice(0, 2000) : ''")
    alerts = []
    for word in ("验证码", "滑块", "安全验证", "verify", "captcha", "登录失败"):
        if word.lower() in text.lower():
            alerts.append(word)
    return alerts


async def has_dianxiaomi_login(page: Page) -> bool:
    if "login" in page.url.lower():
        return False
    state = await page.evaluate(
        """
        () => {
            const text = document.body ? document.body.innerText : '';
            return {
                text,
                hasPasswordInput: !!document.querySelector('input[type="password"]')
            };
        }
        """
    )
    text = state.get("text") or ""
    has_user_shell = bool(re.search(r"店铺|商品|采集|订单|刊登|授权|首页|产品|仓库|物流", text))
    return bool(has_user_shell and not state.get("hasPasswordInput"))


async def set_native_value(page: Page, selector: str, value: str) -> int:
    return await page.evaluate(
        """
        ({ selector, value }) => {
            const inputSetter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
            const visible = el => !!(el.offsetWidth || el.offsetHeight || el.getClientRects().length);
            let count = 0;
            document.querySelectorAll(selector).forEach(el => {
                if (!visible(el)) return;
                inputSetter.call(el, value);
                el.dispatchEvent(new Event('input', { bubbles: true }));
                el.dispatchEvent(new Event('change', { bubbles: true }));
                count += 1;
            });
            return count;
        }
        """,
        {"selector": selector, "value": value},
    )


async def login_dianxiaomi(page: Page, credential: Credential, skip_login: bool) -> dict[str, Any]:
    await page.goto(DIANXIAOMI_HOME, wait_until="domcontentloaded", timeout=30_000)
    await page.wait_for_timeout(2500)
    if await has_dianxiaomi_login(page):
        return {"logged_in": True, "status": "cookie_valid", "url": page.url, "alerts": []}
    if skip_login:
        return {"logged_in": False, "status": "cookie_expired", "url": page.url, "alerts": await detect_alerts(page)}

    await set_native_value(page, 'input[name*="user"], input[name*="account"], input[type="text"], input[placeholder*="账号"], input[placeholder*="手机"]', credential.account)
    await set_native_value(page, 'input[type="password"], input[placeholder*="密码"]', credential.password)
    for selector in ('button:has-text("登录")', 'input[type="submit"]', 'button[type="submit"]'):
        loc = page.locator(selector).first
        if await loc.count():
            await loc.click()
            break
    await page.wait_for_timeout(5000)
    return {"logged_in": await has_dianxiaomi_login(page), "status": "login_checked", "url": page.url, "alerts": await detect_alerts(page)}


async def submit_collection_url(page: Page, product_url: str) -> dict[str, Any]:
    await page.goto(DIANXIAOMI_COLLECT_URL, wait_until="domcontentloaded", timeout=30_000)
    await page.wait_for_timeout(4000)
    alerts = await detect_alerts(page)
    if alerts:
        return {"submitted": False, "reason": "risk_alert", "alerts": alerts, "screenshot": await save_debug_screenshot(page, "dxm_collect_alert")}

    textarea = page.locator('textarea[placeholder*="网址"], textarea[placeholder*="产品的网址"], textarea').first
    if not await textarea.count():
        return {"submitted": False, "reason": "collect_entry_not_found", "alerts": alerts, "screenshot": await save_debug_screenshot(page, "dxm_collect_entry_missing")}
    await textarea.fill(product_url)
    for selector in ('button:has-text("开始采集")', 'button:has-text("采集")', 'button:has-text("确定")'):
        loc = page.locator(selector).filter(visible=True).first
        if await loc.count():
            await loc.click()
            await page.wait_for_timeout(5000)
            return {"submitted": True, "reason": "collect_submitted", "alerts": await detect_alerts(page), "url": page.url}
    return {"submitted": False, "reason": "collect_button_not_found", "alerts": alerts, "screenshot": await save_debug_screenshot(page, "dxm_collect_button_missing")}


async def run_dianxiaomi_collect(
    product_url: str,
    store_name: str = "",
    skip_login: bool = True,
    supplier_origin: str = "",
) -> dict[str, Any]:
    if async_playwright is None:
        return {"status": "failed", "reason": "playwright_not_available", "alerts": []}
    config = config_from_env()
    credential = Credential(account="", password="")
    if not skip_login:
        credential = read_dianxiaomi_credential()
    try:
        start_payload = start_profile(config)
        ws_url = resolve_ws_url(start_payload)
        async with async_playwright() as pw:
            browser = await pw.chromium.connect_over_cdp(ws_url)
            context = browser.contexts[0] if browser.contexts else await browser.new_context()
            page = context.pages[0] if context.pages else await context.new_page()
            login = await login_dianxiaomi(page, credential, skip_login=skip_login)
            if not login.get("logged_in"):
                await browser.close()
                return {
                    "status": "failed",
                    "reason": login.get("status") or "dianxiaomi_login_required",
                    "alerts": login.get("alerts") or [],
                    "product_url": product_url,
                    "supplier_origin": supplier_origin,
                    "store_name": store_name,
                }
            collect = await submit_collection_url(page, product_url)
            await browser.close()
    except Exception as exc:
        return {"status": "failed", "reason": str(exc), "alerts": [], "product_url": product_url, "supplier_origin": supplier_origin}

    return {
        "status": "ok" if collect.get("submitted") else "failed",
        "reason": collect.get("reason") or "",
        "alerts": collect.get("alerts") or [],
        "product_url": product_url,
        "supplier_origin": supplier_origin,
        "store_name": store_name,
        "collect": collect,
        "publish_attempted": False,
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Run Koko-owned Dianxiaomi collection for one confirmed 1688 product URL.")
    parser.add_argument("--product-url", required=True)
    parser.add_argument("--supplier-origin", default="")
    parser.add_argument("--store-name", default="")
    parser.add_argument("--no-skip-login", action="store_true")
    parser.add_argument("--out", default="")
    args = parser.parse_args()
    payload = asyncio.run(
        run_dianxiaomi_collect(
            product_url=args.product_url,
            store_name=args.store_name,
            skip_login=not args.no_skip_login,
            supplier_origin=args.supplier_origin,
        )
    )
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
