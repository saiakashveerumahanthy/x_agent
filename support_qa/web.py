"""The page and the few calls it makes. It only opens on this computer, except in the view-only demo."""

from pathlib import Path

from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from support_qa import config, demo, report
from support_qa.store import Store

PAGE = Path(__file__).parent / "page"


class FreshFiles(StaticFiles):
    """Make the browser check for a newer page every time, so an old copy is never used."""

    def file_response(self, *args, **kwargs) -> Response:
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


def _table():
    if config.DEMO:  # never open the real table here, because anyone may be looking
        return report.hide_private(demo.table())
    store = Store(config.DB_PATH)
    try:
        table = store.table()
    finally:
        store.close()
    return table if config.SHOW_NAMES else report.hide_private(table)


def home(request: Request) -> Response:
    return FileResponse(PAGE / "index.html", headers={"Cache-Control": "no-cache"})


def data(request: Request) -> Response:
    return JSONResponse(report.build(_table(), request.query_params.get("company", "")) | {"demo": config.DEMO})


def export(request: Request) -> Response:
    table = _table()
    text = report.safe_csv(table[table["overall"].notna()])
    return Response(text.encode("utf-8-sig"), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="reviews.csv"'})


async def _change(request: Request, action) -> Response:
    if config.DEMO:
        return JSONResponse({"error": "The demo is view-only"}, 403)
    # Other websites cannot send this content type here without permission, so they cannot change your data.
    if request.headers.get("content-type", "").split(";")[0] != "application/json":
        return JSONResponse({"error": "Send JSON"}, 415)
    try:
        body = await request.json()
        store = Store(config.DB_PATH)
        try:
            found = action(store, body)
        finally:
            store.close()
    except (ValueError, KeyError, TypeError):
        return JSONResponse({"error": "That did not look right"}, 400)
    return JSONResponse({"ok": True}) if found else JSONResponse({"error": "Reply not found"}, 404)


async def rate(request: Request) -> Response:
    """Save a score from 1 to 5. A score of null takes the rating back."""
    def action(store: Store, body: dict) -> bool:
        if body["score"] is None:
            return store.clear_human(str(body["id"]))
        return store.save_human(str(body["id"]), body["score"])
    return await _change(request, action)


async def checked(request: Request) -> Response:
    return await _change(request, lambda store, body: store.mark_checked(str(body["id"])))


app = Starlette(
    routes=[Route("/", home), Route("/api/data", data), Route("/reviews.csv", export),
            Route("/api/rate", rate, methods=["POST"]), Route("/api/checked", checked, methods=["POST"]),
            Mount("/page", FreshFiles(directory=PAGE))],
    middleware=[Middleware(TrustedHostMiddleware, allowed_hosts=["*"] if config.DEMO else ["127.0.0.1", "localhost"])])
