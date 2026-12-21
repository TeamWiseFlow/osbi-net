"""Outbound-only WeCom group webhook delivery, including report attachments."""
from __future__ import annotations

import asyncio
from collections import deque
import logging
from pathlib import Path
import re
import threading
import time
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx

WEBHOOK_BASE = 'https://qyapi.weixin.qq.com/cgi-bin/webhook/'
MESSAGE_TYPES = ('text', 'markdown')
FILE_LIMIT = 20 * 1024 * 1024
_rate_lock = threading.Lock()
_send_times: dict[str, deque[float]] = {}


def _redact_webhook_request_log(record: logging.LogRecord) -> bool:
    """httpx logs request URLs at INFO, including webhook credentials by default."""
    if isinstance(record.args, tuple):
        record.args = tuple(
            value.copy_with(query=b'key=REDACTED')
            if isinstance(value, httpx.URL) and value.host == 'qyapi.weixin.qq.com'
            and value.path.startswith('/cgi-bin/webhook/') else value
            for value in record.args)
    return True


logging.getLogger('httpx').addFilter(_redact_webhook_request_log)


def validate_webhook_url(value: str) -> str:
    """Accept the official send endpoint; keep its credential out of errors."""
    if not isinstance(value, str):
        raise ValueError('WeCom webhookUrl must be a string')
    value = value.strip()
    if not value:
        return ''
    parsed = urlsplit(value)
    params = parse_qs(parsed.query, keep_blank_values=True)
    if (parsed.scheme != 'https' or parsed.netloc.lower() != 'qyapi.weixin.qq.com'
            or parsed.path != '/cgi-bin/webhook/send' or parsed.fragment
            or set(params) != {'key'} or len(params['key']) != 1
            or not params['key'][0].strip()):
        raise ValueError('Use the official HTTPS WeCom group webhook URL with one key')
    return WEBHOOK_BASE + 'send?' + urlencode({'key': params['key'][0]})


def parse_mentions(value) -> list[str]:
    """Read user IDs or @all from a list or a comma/whitespace-separated field."""
    if value is None or value == '':
        return []
    if isinstance(value, str):
        items = re.split(r'[,，;；\s]+', value.strip())
    elif isinstance(value, list) and all(isinstance(item, str) for item in value):
        items = [item.strip() for item in value]
    else:
        raise ValueError('WeCom mentioned must contain user IDs or @all')
    if any(re.search(r'[<>\s]', item) for item in items):
        raise ValueError('WeCom mention IDs cannot contain whitespace or angle brackets')
    return list(dict.fromkeys(item for item in items if item))


def split_utf8(text: str, limit: int) -> list[str]:
    """Preserve content and Unicode boundaries, preferring nearby line breaks."""
    remaining = text.encode('utf-8')
    parts = []
    while remaining:
        chunk = remaining[:limit].decode('utf-8', errors='ignore')
        if not chunk:
            raise ValueError('The message byte limit cannot fit one character')
        if len(remaining) > limit:
            newline = chunk.rfind('\n')
            if newline >= len(chunk) // 2:
                chunk = chunk[:newline + 1]
        parts.append(chunk)
        remaining = remaining[len(chunk.encode('utf-8')):]
    return parts


async def _wait_for_slot(key: str):
    """Share the rolling 20-per-minute budget across this process's targets."""
    while True:
        with _rate_lock:
            now = time.monotonic()
            timestamps = _send_times.setdefault(key, deque())
            while timestamps and timestamps[0] <= now - 60:
                timestamps.popleft()
            if len(timestamps) < 20:
                timestamps.append(now)
                return
            delay = timestamps[0] + 60 - now + 0.01
        await asyncio.sleep(delay)


class _DeliveryError(Exception):
    """A provider failure safe to record without the credential-bearing URL."""


class WeComWebhookPusher:
    def __init__(self, *, webhook_url: str = '', msg_type: str = 'text',
                 mentioned='', timeout: float = 30,
                 transport: httpx.AsyncBaseTransport | None = None):
        self.url = validate_webhook_url(webhook_url)
        if msg_type not in MESSAGE_TYPES:
            raise ValueError('WeCom msgType must be text or markdown')
        self.msg_type = msg_type
        self.mentioned = parse_mentions(mentioned)
        self.timeout = timeout
        self.transport = transport

    async def _post(self, client: httpx.AsyncClient, url: str, **kwargs) -> dict:
        try:
            response = await client.post(url, **kwargs)
            response.raise_for_status()
        except httpx.HTTPStatusError as error:
            raise _DeliveryError(f'WeCom HTTP {error.response.status_code}') from None
        except httpx.HTTPError as error:
            # Exception messages can include the full webhook URL and key.
            raise _DeliveryError(f'WeCom {type(error).__name__}') from None
        try:
            body = response.json()
        except ValueError:
            raise _DeliveryError('WeCom invalid_response') from None
        if not isinstance(body, dict) or type(body.get('errcode')) is not int:
            raise _DeliveryError('WeCom invalid_response')
        if body['errcode'] != 0:
            raise _DeliveryError(f'WeCom errcode={body["errcode"]}')
        return body

    async def _send(self, client: httpx.AsyncClient, payload: dict):
        await _wait_for_slot(self.url)
        return await self._post(client, self.url, json=payload)

    async def send_text(self, text: str) -> dict:
        if not self.url:
            return dict(sent=False, message='webhook_not_configured')
        if not text:
            return dict(sent=False, message='empty')
        prefix = ''
        if self.msg_type == 'markdown' and self.mentioned:
            ids = ('all' if user == '@all' else user for user in self.mentioned)
            prefix = ' '.join(f'<@{user}>' for user in ids) + '\n'
            if len(prefix.encode('utf-8')) > 4092:
                return dict(sent=False, message='mentions_too_long')
        try:
            parts = split_utf8(prefix + text, 2048 if self.msg_type == 'text' else 4096)
        except (UnicodeError, ValueError):
            return dict(sent=False, message='invalid_text')
        sent = 0
        try:
            async with httpx.AsyncClient(timeout=self.timeout, transport=self.transport,
                                         follow_redirects=False) as client:
                for part in parts:
                    content = dict(content=part)
                    if self.msg_type == 'text' and sent == 0 and self.mentioned:
                        content['mentioned_list'] = self.mentioned
                    await self._send(client, dict(msgtype=self.msg_type,
                                                  **{self.msg_type: content}))
                    sent += 1
        except _DeliveryError as error:
            message = str(error)
            if sent:
                message = f'partially_sent {sent}/{len(parts)}; {message}'
            return dict(sent=False, message=message, partsSent=sent,
                        partsTotal=len(parts), partial=bool(sent))
        return dict(sent=True, message='', partsSent=sent, partsTotal=len(parts), partial=False)

    async def send_file(self, file_path: str | Path, *, file_name: str | None = None) -> dict:
        result = dict(sent=False, file=str(file_path), message='')
        if not self.url:
            return {**result, 'message': 'webhook_not_configured'}
        path = Path(file_path)
        try:
            if not path.is_file():
                return {**result, 'message': 'file_not_found'}
            size = path.stat().st_size
            if not 5 < size <= FILE_LIMIT:
                return {**result, 'message': 'file_size_out_of_range (must be >5 bytes and <=20 MiB)'}
            filename = Path(file_name or path.name).name
            if not filename or any(char in filename for char in '\r\n'):
                return {**result, 'message': 'invalid_file_name'}
            key = parse_qs(urlsplit(self.url).query)['key'][0]
            upload_url = WEBHOOK_BASE + 'upload_media?' + urlencode(dict(key=key, type='file'))
            async with httpx.AsyncClient(timeout=self.timeout, transport=self.transport,
                                         follow_redirects=False) as client:
                with path.open('rb') as source:
                    uploaded = await self._post(
                        client, upload_url,
                        files={'media': (filename, source, 'application/octet-stream',
                                         {'Content-Length': str(size)})})
                media_id = uploaded.get('media_id')
                if not isinstance(media_id, str) or not media_id.strip():
                    raise _DeliveryError('WeCom upload_missing_media_id')
                await self._send(client, dict(msgtype='file', file=dict(media_id=media_id)))
        except _DeliveryError as error:
            return {**result, 'message': str(error)}
        except OSError as error:
            return {**result, 'message': f'file_read_failed ({type(error).__name__})'}
        return {**result, 'sent': True}
