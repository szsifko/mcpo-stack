"""Render service (chromium-viewer).

Thin HTTP API around Playwright for JavaScript-heavy pages.
Bearer-token protected, bind internally only.
"""

import base64
import os

from fastapi import Depends, FastAPI, HTTPException, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from playwright.async_api import async_playwright

API_KEY = os.environ.get("API_KEY", "")
MAX_HTML_BYTES = 2 * 1024 * 1024

app = FastAPI(title="chromium-viewer")
bearer = HTTPBearer(auto_error=False)


class RenderRequest(BaseModel):
    url: str
    wait_until: str = "networkidle"
    screenshot: bool = False
    width: int = 1280
    height: int = 900
    timeout_ms: int = 30000


async def require_key(
    creds: HTTPAuthorizationCredentials | None = Security(bearer),
) -> None:
    if not API_KEY:
        raise HTTPException(status_code=500, detail="API_KEY not configured")
    if creds is None or creds.credentials != API_KEY:
        raise HTTPException(status_code=401, detail="invalid api key")


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@app.post("/render")
async def render(req: RenderRequest, _: None = Depends(require_key)) -> dict:
    pw = await async_playwright().start()
    browser = None
    try:
        browser = await pw.chromium.launch(args=["--no-sandbox"])
        page = await browser.new_page(viewport={"width": req.width, "height": req.height})
        await page.goto(req.url, timeout=req.timeout_ms, wait_until=req.wait_until)
        result = {"url": req.url, "title": await page.title()}
        if req.screenshot:
            png = await page.screenshot(full_page=False)
            result["screenshot_base64"] = base64.b64encode(png).decode()
        else:
            result["html"] = (await page.content())[:MAX_HTML_BYTES]
        return result
    finally:
        if browser is not None:
            await browser.close()
        await pw.stop()