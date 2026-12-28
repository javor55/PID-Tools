"""
Chybové odpovědi API: `detail` je stálý kód pro programy (stejný ve všech jazycích), vedle něj `message` říká totéž větou
v jazyce požadavku (`?lang=`, Accept-Language) a tu ukazuje rozhraní. Věty: app/messages.py.
"""
from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from .. import i18n
from ..app.messages import sentence


def _field(err):
    """Název pole z chyby pydantic (`loc` = kde, název, …) bez částí těla požadavku."""
    return ".".join(str(x) for x in err.get("loc", ()) if x not in ("body", "query", "path", "header")) or "–"


def install(app: FastAPI, lang_of):
    """Chybové odpovědi aplikace: `detail` beze změny a k němu `message`. `lang_of(request)` = jazyk požadavku."""
    def body(detail, message):
        out = dict(detail=jsonable_encoder(detail))
        return out if message is None else dict(out, message=message)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        text = sentence(exc.detail) if isinstance(exc.detail, str) else None
        return JSONResponse(body(exc.detail, text), exc.status_code, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def bad_input(request: Request, exc: RequestValidationError):
        errs = exc.errors()
        names = ", ".join(dict.fromkeys(_field(e) for e in errs))
        return JSONResponse(body(errs, i18n.T("api_field", x=names)), 422)

    @app.exception_handler(Exception)
    async def crash(request: Request, exc: Exception):                 # mimo middleware jazyka, proto podle požadavku
        text = i18n.TEXTS[lang_of(request)]["api_internal"]
        return JSONResponse(body("internal error", text), 500)
