import httpx
import asyncio
import logging
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = 30.0
MAX_RETRIES = 3
RETRY_BACKOFF = [1.0, 3.0, 7.0]  # seconds between retries


async def fetch_json(
    url: str,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    retries: int = MAX_RETRIES,
) -> dict:
    """
    Fetch a JSON endpoint with retry + exponential backoff.
    Raises httpx.HTTPStatusError on final failure.
    """
    last_exc: Exception | None = None

    for attempt in range(retries):
        try:
            async with httpx.AsyncClient(
                headers=headers or {},
                timeout=timeout,
                follow_redirects=True,
            ) as client:
                response = await client.get(url, params=params)
                response.raise_for_status()
                return response.json()

        except (httpx.HTTPStatusError, httpx.RequestError, httpx.TimeoutException) as exc:
            last_exc = exc
            if attempt < retries - 1:
                wait = RETRY_BACKOFF[attempt]
                logger.warning(
                    f"Fetch attempt {attempt + 1} failed for {url}: {exc}. "
                    f"Retrying in {wait}s..."
                )
                await asyncio.sleep(wait)
            else:
                logger.error(f"All {retries} attempts failed for {url}: {exc}")

    raise last_exc
