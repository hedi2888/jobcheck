"""Client HTTP vers le microservice IA : lit son flux SSE et rend des événements (dict)."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

import httpx


class AIServiceUnavailable(RuntimeError):
    """Le microservice IA ne répond pas."""


class AIClient:
    def __init__(self, base_url: str, timeout: float = 120.0,
                 transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.transport = transport

    def _client(self, timeout: float) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=self.base_url, timeout=timeout, transport=self.transport)

    async def health(self) -> dict | None:
        try:
            async with self._client(3.0) as client:
                response = await client.get("/health")
                return response.json() if response.status_code == 200 else None
        except httpx.HTTPError:
            return None

    async def analyze(self, offer_text: str) -> AsyncIterator[dict]:
        """Événements sources / verdict / token / error / metadata / done, dans l'ordre d'arrivée."""
        try:
            async with self._client(self.timeout) as client:
                async with client.stream("POST", "/analyze/stream", json={"offer_text": offer_text}) as response:
                    if response.status_code != 200:
                        body = (await response.aread()).decode(errors="replace")[:300]
                        raise AIServiceUnavailable(f"HTTP {response.status_code} : {body}")
                    data_lines: list[str] = []
                    async for line in response.aiter_lines():
                        if line.startswith("data:"):
                            data_lines.append(line[len("data:"):].strip())
                        elif line == "" and data_lines:  # ligne vide = fin d'un événement SSE
                            yield json.loads("\n".join(data_lines))
                            data_lines = []
        except httpx.HTTPError as exc:
            raise AIServiceUnavailable(f"microservice IA injoignable ({self.base_url}) : {exc}") from exc
