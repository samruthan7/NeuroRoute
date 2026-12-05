import re
from uuid import UUID

from fastapi import HTTPException, Request

from backend.app.persistence.database import Database

TOKEN_FORMAT = re.compile(r"[A-Za-z0-9_-]{43}\Z")


async def principal(request: Request) -> UUID:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() == "bearer" and TOKEN_FORMAT.fullmatch(token):
        database: Database = request.app.state.database
        owner = await database.authenticate(token)
        if owner is not None:
            limit = getattr(request.app.state, "write_limit", None)
            if (
                limit is not None
                and request.method == "POST"
                and not request.url.path.endswith("/cancel")
                and (retry := limit.retry_after(owner)) is not None
            ):
                raise HTTPException(
                    429, "write_rate_limited", headers={"Retry-After": str(retry)}
                )
            return owner
    raise HTTPException(
        401, "authentication_required", headers={"WWW-Authenticate": "Bearer"}
    )
