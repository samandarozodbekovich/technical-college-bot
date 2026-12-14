"""Vercel entry point: Vercel looks for a top-level `app = FastAPI(...)` in this file.

The real app is app/web.py, mounted at "/". If it fails to start (a missing env var, an
unreachable database), every URL answers 503 with the reason instead of a bare
FUNCTION_INVOCATION_FAILED.
"""
import logging

from fastapi import FastAPI
from fastapi.responses import JSONResponse

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

try:
    from app.web import app as web
except BaseException as e:  # BaseException: our config checks raise SystemExit
    logging.getLogger("index").exception("Startup failed")
    error = f"{type(e).__name__}: {e}"[:500]

    @app.api_route("/{path:path}", methods=["GET", "POST"])
    async def startup_failed(path: str) -> JSONResponse:
        return JSONResponse({"ok": False, "startup_error": error}, status_code=503)
else:
    app.mount("/", web)
