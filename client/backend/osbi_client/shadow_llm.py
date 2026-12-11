"""Local-model chat client for shadow report editing/writing.

The client config ``reportLlm`` section supplies the endpoint and model;
remote HTTPS endpoints carry their own key. Every caller must degrade to
deterministic selection/formatting when the model is unavailable.
"""
from __future__ import annotations

import logging
from urllib.parse import urlsplit

import httpx
from osbi_contracts.timeouts import DEFAULT_TIMEOUT_SECONDS, MODEL_TIMEOUT_ENV, resolve_timeout_seconds

logger = logging.getLogger(__name__)

LOOPBACK_HOSTS = {'localhost', '127.0.0.1', '::1'}


class LlmError(RuntimeError):
    """Bounded, redacted model-call failure."""


class ReportLlm:
    def __init__(self, base_url: str, model: str,
                 api_key: str = '', timeout: float = DEFAULT_TIMEOUT_SECONDS):
        self.base_url = base_url.rstrip('/')
        self.model = model
        self.api_key = api_key
        self.timeout = resolve_timeout_seconds(timeout, 'OSBI_REPORT_LLM_TIMEOUT_SECONDS', MODEL_TIMEOUT_ENV)

    @classmethod
    def from_config(cls, config) -> 'ReportLlm | None':
        settings = getattr(config, 'reportLlm', None)
        if settings is None or not settings.enabled or not settings.baseUrl or not settings.model:
            return None
        parsed = urlsplit(settings.baseUrl)
        local = parsed.hostname in LOOPBACK_HOSTS
        if not local and not settings.apiKey:
            logger.warning('report LLM disabled: remote endpoint without key')
            return None
        return cls(settings.baseUrl, settings.model, settings.apiKey,
                   settings.timeoutSeconds)

    async def chat(self, messages: list, *, temperature: float = 0.1,
                   max_tokens: int = 1024, timeout: float | None = None) -> str:
        headers = {'Authorization': f'Bearer {self.api_key}'} if self.api_key else {}
        payload = dict(model=self.model, messages=messages,
                       temperature=temperature, max_tokens=max_tokens)
        request_timeout = resolve_timeout_seconds(
            self.timeout if timeout is None else timeout,
            'OSBI_REPORT_LLM_TIMEOUT_SECONDS', MODEL_TIMEOUT_ENV)
        try:
            async with httpx.AsyncClient(timeout=request_timeout,
                                         trust_env=False) as client:
                response = await client.post(
                    self.base_url + '/chat/completions',
                    headers=headers, json=payload)
            if not response.is_success:
                raise LlmError(f'model HTTP {response.status_code}')
            data = response.json()
            content = data['choices'][0]['message'].get('content') or ''
            return content
        except (httpx.HTTPError, ValueError, KeyError, IndexError, OSError) as error:
            raise LlmError(f'{type(error).__name__}') from error
