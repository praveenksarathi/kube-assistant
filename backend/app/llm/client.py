"""
Ollama HTTP client.

Handles endpoint discovery for WSL2/container environments where Ollama
runs on the Windows host and the backend runs in Linux.

Discovery order:
1. OLLAMA_BASE_URL from settings (already validated as a local/private address)
2. host.docker.internal:11434
3. WSL2 default gateway from /etc/resolv.conf nameserver or ip route

Only one LLM inference request runs at a time (semaphore) to prevent VRAM
exhaustion on a laptop GPU.
"""

import asyncio
import json
import os
from pathlib import Path
from typing import AsyncIterator, Optional

import httpx

from app.core.config import get_settings
from app.core.exceptions import OllamaUnavailableError
from app.core.logging import get_logger

logger = get_logger(__name__)

# Global semaphore — only one LLM call at a time on a laptop GPU
_inference_semaphore: Optional[asyncio.Semaphore] = None


def get_inference_semaphore() -> asyncio.Semaphore:
    global _inference_semaphore
    if _inference_semaphore is None:
        settings = get_settings()
        _inference_semaphore = asyncio.Semaphore(settings.llm_num_parallel)
    return _inference_semaphore


# ---------------------------------------------------------------------------
# Endpoint discovery
# ---------------------------------------------------------------------------

def _read_wsl2_gateway() -> Optional[str]:
    """
    Read the WSL2 default gateway IP from /proc/net/route or ip route output.
    Returns the IP string or None if not on WSL2.
    """
    # Method 1: read from /etc/resolv.conf nameserver (works on most WSL2 setups)
    resolv = Path("/etc/resolv.conf")
    if resolv.exists():
        for line in resolv.read_text().splitlines():
            if line.startswith("nameserver"):
                ip = line.split()[-1]
                # Skip the special Ultrahub/VPN DNS addresses — use ip route instead
                if not ip.startswith("10.255"):
                    return ip

    # Method 2: read default gateway from /proc/net/route
    route = Path("/proc/net/route")
    if route.exists():
        try:
            for line in route.read_text().splitlines()[1:]:
                parts = line.split()
                if len(parts) >= 3 and parts[1] == "00000000":
                    # Gateway is in hex little-endian
                    gateway_hex = parts[2]
                    octets = [
                        int(gateway_hex[i:i+2], 16)
                        for i in range(6, -2, -2)
                    ]
                    return ".".join(str(o) for o in octets)
        except Exception:
            pass

    return None


async def _probe_ollama(url: str, timeout: float = 3.0) -> bool:
    """Return True if Ollama responds at the given base URL."""
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.get(f"{url}/api/tags")
            return response.status_code == 200
    except Exception:
        return False


async def discover_ollama_endpoint() -> str:
    """
    Probe candidate Ollama endpoints and return the first one that responds.
    Raises OllamaUnavailableError if none respond.
    """
    settings = get_settings()

    candidates = [settings.ollama_base_url]

    # Add host.docker.internal (works in some Rancher Desktop / Docker configs)
    if "host.docker.internal" not in settings.ollama_base_url:
        candidates.append("http://host.docker.internal:11434")

    # Add WSL2 gateway
    gateway = _read_wsl2_gateway()
    if gateway:
        gateway_url = f"http://{gateway}:11434"
        if gateway_url not in candidates:
            candidates.append(gateway_url)

    logger.info("ollama_endpoint_discovery_start", candidates=candidates)

    for url in candidates:
        if await _probe_ollama(url):
            logger.info("ollama_endpoint_discovered", url=url)
            return url

    raise OllamaUnavailableError(
        f"Cannot reach Ollama at any of: {candidates}. "
        "Ensure Ollama is running on Windows (it starts automatically after install). "
        "If using a VPN or custom network, set OLLAMA_BASE_URL to the correct IP in .env. "
        "See docs/troubleshooting.md#ollama-connectivity"
    )


# ---------------------------------------------------------------------------
# Model info
# ---------------------------------------------------------------------------

class ModelInfo:
    def __init__(self, name: str, size: int, modified: str):
        self.name = name
        self.size = size
        self.modified = modified

    def __repr__(self) -> str:
        return f"ModelInfo(name={self.name!r}, size={self.size})"


# ---------------------------------------------------------------------------
# Ollama client
# ---------------------------------------------------------------------------

class OllamaClient:
    """
    Async HTTP client for the Ollama API.

    All inference calls (generate, chat) respect the global semaphore so
    only one runs at a time, preventing VRAM exhaustion.
    """

    def __init__(self, base_url: Optional[str] = None):
        self._base_url: Optional[str] = base_url
        self._http_timeout = httpx.Timeout(120.0, connect=5.0)

    async def _get_base_url(self) -> str:
        if self._base_url is None:
            self._base_url = await discover_ollama_endpoint()
        return self._base_url

    async def health(self) -> bool:
        """Return True if Ollama is reachable."""
        try:
            url = await self._get_base_url()
            return await _probe_ollama(url)
        except OllamaUnavailableError:
            return False
        except Exception:
            return False

    async def list_models(self) -> list[ModelInfo]:
        """Return list of models currently available in Ollama."""
        url = await self._get_base_url()
        async with httpx.AsyncClient(timeout=self._http_timeout) as client:
            response = await client.get(f"{url}/api/tags")
            response.raise_for_status()
            data = response.json()
            return [
                ModelInfo(
                    name=m.get("name", ""),
                    size=m.get("size", 0),
                    modified=m.get("modified_at", ""),
                )
                for m in data.get("models", [])
            ]

    async def get_running_models(self) -> list[dict]:
        """Return models currently loaded in memory (from /api/ps)."""
        try:
            url = await self._get_base_url()
            async with httpx.AsyncClient(timeout=self._http_timeout) as client:
                response = await client.get(f"{url}/api/ps")
                if response.status_code == 200:
                    return response.json().get("models", [])
        except Exception:
            pass
        return []

    async def chat(
        self,
        model: str,
        messages: list[dict],
        stream: bool = True,
        options: Optional[dict] = None,
    ) -> AsyncIterator[str]:
        """
        Send a chat request to Ollama and yield token strings.

        Uses the inference semaphore to serialise requests on a laptop GPU.
        Each yielded string is a token chunk from the model.
        """
        url = await self._get_base_url()
        settings = get_settings()

        payload = {
            "model": model,
            "messages": messages,
            "stream": stream,
            "options": options or {
                "num_ctx": settings.llm_context_length,
                "temperature": settings.llm_temperature,
            },
        }

        async with get_inference_semaphore():
            logger.debug(
                "ollama_chat_start",
                model=model,
                message_count=len(messages),
                stream=stream,
            )
            async with httpx.AsyncClient(timeout=self._http_timeout) as client:
                async with client.stream(
                    "POST", f"{url}/api/chat", json=payload
                ) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line.strip():
                            continue
                        try:
                            chunk = json.loads(line)
                            token = chunk.get("message", {}).get("content", "")
                            if token:
                                yield token
                            if chunk.get("done"):
                                break
                        except json.JSONDecodeError:
                            continue

    async def generate(
        self,
        model: str,
        prompt: str,
        system: Optional[str] = None,
        stream: bool = True,
        options: Optional[dict] = None,
        format: Optional[str] = None,
    ) -> AsyncIterator[str]:
        """
        Send a generate request and yield token strings.
        Use chat() for multi-turn conversations; use generate() for single prompts.
        """
        url = await self._get_base_url()
        settings = get_settings()

        payload: dict = {
            "model": model,
            "prompt": prompt,
            "stream": stream,
            "options": options or {
                "num_ctx": settings.llm_context_length,
                "temperature": settings.llm_temperature,
            },
        }
        if system:
            payload["system"] = system
        if format:
            payload["format"] = format

        async with get_inference_semaphore():
            logger.debug("ollama_generate_start", model=model, stream=stream)
            async with httpx.AsyncClient(timeout=self._http_timeout) as client:
                async with client.stream(
                    "POST", f"{url}/api/generate", json=payload
                ) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line.strip():
                            continue
                        try:
                            chunk = json.loads(line)
                            token = chunk.get("response", "")
                            if token:
                                yield token
                            if chunk.get("done"):
                                break
                        except json.JSONDecodeError:
                            continue

    async def embed(self, model: str, text: str) -> list[float]:
        """Generate an embedding vector for the given text."""
        url = await self._get_base_url()
        payload = {"model": model, "input": text}
        async with httpx.AsyncClient(timeout=self._http_timeout) as client:
            response = await client.post(f"{url}/api/embed", json=payload)
            response.raise_for_status()
            data = response.json()
            # Ollama /api/embed returns {"embeddings": [[...]]}
            embeddings = data.get("embeddings", [])
            if embeddings and isinstance(embeddings[0], list):
                return embeddings[0]
            return embeddings


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

_client: Optional[OllamaClient] = None


def get_ollama_client() -> OllamaClient:
    """Return the module-level OllamaClient singleton."""
    global _client
    if _client is None:
        _client = OllamaClient()
    return _client
