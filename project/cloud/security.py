"""Write-endpoint authentication: shared X-API-Key token, constant-time compare."""
import hmac

from fastapi import Header, HTTPException

from config import settings


def require_token(x_api_key: str | None = Header(default=None)):
    if settings.api_token and not hmac.compare_digest(x_api_key or "", settings.api_token):
        raise HTTPException(status_code=401, detail="unauthorized")
