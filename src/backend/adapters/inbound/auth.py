from base64 import b64decode
from hmac import compare_digest
from urllib.parse import urlsplit

from fastapi.responses import JSONResponse


OPEN_PATHS = ("/healthz",)


def authenticate(header: str, reviewers: dict[str, str]) -> str | None:
    try:
        scheme, encoded = header.split(" ", 1)
        name, secret = b64decode(encoded, validate=True).decode().split(":", 1)
    except (ValueError, UnicodeError):
        return None
    expected = reviewers.get(name)
    # 등록되지 않은 이름도 비교해요. 응답 시간으로 등록된 이름을 알아낼 수 없게 하려는 거예요.
    matched = compare_digest(secret.encode(), (expected or "\0" + secret).encode())
    return name if scheme.lower() == "basic" and expected is not None and matched else None


def install_auth(app, reviewers: dict[str, str], local_actor: str = "local-reviewer"):
    """검토자별로 기본 인증을 하고 모든 POST·DELETE 요청이 같은 출처에서 왔는지 확인해요."""

    @app.middleware("http")
    async def protect(request, call_next):
        if request.url.path in OPEN_PATHS:
            return await call_next(request)
        actor = local_actor
        if reviewers:
            actor = authenticate(request.headers.get("authorization", ""), reviewers)
            if actor is None:
                return JSONResponse({"detail": "Authentication required"}, 401, {"WWW-Authenticate": "Basic"})
        request.state.actor = actor
        if request.method in {"POST", "DELETE"}:
            origin = request.headers.get("origin")
            if origin and urlsplit(origin).netloc.lower() != request.headers.get("host", "").lower():
                return JSONResponse({"detail": "Cross-site submission rejected"}, 403)
            if request.headers.get("sec-fetch-site") == "cross-site":
                return JSONResponse({"detail": "Cross-site submission rejected"}, 403)
        return await call_next(request)

    return lambda request: request.state.actor
