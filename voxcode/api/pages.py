"""Serve the web UI pages with the API token injected (same-origin only)."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.responses import HTMLResponse

from voxcode.config.settings import settings

UI_DIR = Path(__file__).resolve().parents[1] / "ui"


def page(name: str) -> HTMLResponse:
    html = (UI_DIR / name).read_text(encoding="utf-8")
    token_json = json.dumps(settings.API_TOKEN).replace("<", "\\u003c")
    script = f"<script>window.VOXCODE_TOKEN = {token_json};</script>"
    return HTMLResponse(html.replace("</head>", f"{script}\n</head>", 1))
