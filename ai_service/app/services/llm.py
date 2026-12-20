"""Client LLM au format OpenAI (Chat Completions), en streaming.

Le même code fonctionne avec Ollama en local (http://localhost:11434/v1), Groq ou tout
fournisseur compatible : seul le .env change (LLM_BASE_URL, LLM_MODEL, LLM_API_KEY).
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

import httpx


class LLMError(RuntimeError):
    """Le LLM est injoignable ou a renvoyé une erreur."""


class LLMClient:
    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str = "ollama",
        timeout: float = 120.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout
        self.transport = transport  # remplacé par un faux transport dans les tests

    async def stream_chat(
        self, messages: list[dict], max_tokens: int = 220, temperature: float = 0.1
    ) -> AsyncIterator[str]:
        """Envoie la conversation et renvoie le texte morceau par morceau (tokens)."""
        payload = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": True,
        }
        headers = {"Authorization": f"Bearer {self.api_key}"}
        try:
            async with httpx.AsyncClient(timeout=self.timeout, transport=self.transport) as client:
                async with client.stream(
                    "POST", f"{self.base_url}/chat/completions", json=payload, headers=headers
                ) as response:
                    if response.status_code != 200:
                        body = (await response.aread()).decode(errors="replace")[:300]
                        raise LLMError(f"HTTP {response.status_code} : {body}")
                    async for line in response.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        data = line[len("data:") :].strip()
                        if data == "[DONE]":
                            break
                        choices = json.loads(data).get("choices") or [{}]
                        piece = (choices[0].get("delta") or {}).get("content")
                        if piece:
                            yield piece
        except httpx.HTTPError as exc:
            raise LLMError(f"LLM injoignable ({self.base_url}) : {exc}") from exc
