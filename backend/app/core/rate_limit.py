import time

from fastapi import HTTPException, Request, status
from redis.asyncio import Redis

from app.core.config import settings

_redis_client: Redis | None = None
# Fallback en memoria por si Redis no está disponible temporalmente
_memory_buckets: dict[str, tuple[int, float]] = {}


def _get_redis() -> Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = Redis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=1.5,
            socket_timeout=1.5,
        )
    return _redis_client


def _extract_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


async def enforce_rate_limit(
    request: Request,
    scope: str,
    max_requests: int,
    window_seconds: int,
    identifier: str | None = None,
) -> None:
    """Limita la frecuencia de peticiones usando Redis (con fallback en memoria)."""
    ip = _extract_client_ip(request)
    suffix = f":{identifier.lower().strip()}" if identifier else ""
    key = f"rl:{scope}:{ip}{suffix}"

    count: int
    ttl: int

    try:
        client = _get_redis()
        count = int(await client.incr(key))
        if count == 1:
            await client.expire(key, window_seconds)
            ttl = window_seconds
        else:
            raw_ttl = int(await client.ttl(key))
            ttl = raw_ttl if raw_ttl > 0 else window_seconds
    except Exception:
        now = time.monotonic()
        current_count, expires_at = _memory_buckets.get(key, (0, 0.0))
        if now >= expires_at:
            current_count = 1
            expires_at = now + window_seconds
        else:
            current_count += 1
        _memory_buckets[key] = (current_count, expires_at)
        count = current_count
        ttl = max(1, int(expires_at - now))

    if count > max_requests:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                "Demasiados intentos en poco tiempo. "
                f"Esperá {ttl} segundos antes de volver a intentar."
            ),
            headers={"Retry-After": str(ttl)},
        )
