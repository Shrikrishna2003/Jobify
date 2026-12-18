"""Thin Gemini client over the REST generateContent endpoint.

Uses `requests` (already a Jobify dependency) so no extra SDK is needed. Tests and
other providers can replace `get_client()`; the orchestrator only needs an object
with `generate(system, contents, tools)`.
"""
import logging
import time
from dataclasses import dataclass, field

import requests
# pyrefly: ignore[missing-import]
from django.conf import settings

logger = logging.getLogger(__name__)

ENDPOINT = 'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent'
RETRY_STATUSES = {429, 500, 502, 503, 504}


class LLMError(Exception):
    """Raised with a message that is safe to show to the user."""


class LLMNotConfigured(LLMError):
    pass


@dataclass
class FunctionCall:
    name: str
    args: dict
    id: str | None = None


@dataclass
class LLMResponse:
    text: str = ''
    function_calls: list = field(default_factory=list)
    content: dict | None = None  # raw model turn, replayed verbatim on tool rounds


class GeminiClient:
    def __init__(self, api_key, model, timeout):
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def generate(self, system, contents, tools=None):
        body = {
            'systemInstruction': {'parts': [{'text': system}]},
            'contents': contents,
        }
        if tools:
            body['tools'] = [{'functionDeclarations': tools}]
        headers = {'x-goog-api-key': self.api_key, 'Content-Type': 'application/json'}
        url = ENDPOINT.format(model=self.model)

        attempts = 3
        response = None
        for attempt in range(attempts):
            last = attempt == attempts - 1
            try:
                response = requests.post(
                    url, headers=headers, json=body, timeout=(5, self.timeout),
                )
            except requests.Timeout as error:
                # Retrying a timeout would just make the user wait again.
                logger.warning('Gemini did not answer within %s seconds (model %s).', self.timeout, self.model)
                raise LLMError(
                    'The AI service took too long to answer. Please try again, '
                    'or ask the site admin to try a faster model.'
                ) from error
            except requests.RequestException as error:
                logger.warning('Gemini request failed: %s', error.__class__.__name__)
                if not last:
                    time.sleep(1.0 * (attempt + 1))
                    continue
                raise LLMError('The AI service could not be reached. Please try again.') from error
            if response.status_code in RETRY_STATUSES and not last:
                time.sleep(1.0 * (attempt + 1))
                continue
            break

        if response.status_code >= 400:
            # Log Google's own error text (never the API key) so problems can be diagnosed.
            logger.error(
                'Gemini returned HTTP %s for model %s: %s',
                response.status_code, self.model, str(getattr(response, 'text', ''))[:600],
            )
        if response.status_code == 429:
            raise LLMError('The AI service is busy right now. Please try again in a moment.')
        if response.status_code in (400, 401, 403, 404):
            raise LLMError('The AI service is not set up correctly. Please contact the site admin.')
        if response.status_code >= 400:
            raise LLMError('The AI service had a problem. Please try again.')

        try:
            data = response.json()
        except ValueError as error:
            raise LLMError('The AI service returned an unreadable response.') from error
        return self._parse(data)

    @staticmethod
    def _parse(data):
        candidates = data.get('candidates') or []
        if not candidates:
            raise LLMError('The AI service did not return an answer. Try rephrasing your message.')
        content = candidates[0].get('content') or {}
        parts = content.get('parts') or []
        text = ''.join(
            part['text'] for part in parts
            if isinstance(part.get('text'), str) and not part.get('thought')
        )
        calls = []
        for part in parts:
            call = part.get('functionCall')
            if isinstance(call, dict) and call.get('name'):
                args = call.get('args')
                calls.append(FunctionCall(
                    name=call['name'],
                    args=args if isinstance(args, dict) else {},
                    id=call.get('id'),
                ))
        return LLMResponse(text=text.strip(), function_calls=calls, content=content or None)


def get_client():
    api_key = getattr(settings, 'GEMINI_API_KEY', '')
    if not api_key:
        raise LLMNotConfigured(
            'The AI assistant is not configured yet. Ask the site admin to set GEMINI_API_KEY.'
        )
    return GeminiClient(
        api_key=api_key,
        model=settings.GEMINI_MODEL,
        timeout=settings.AI_REQUEST_TIMEOUT,
    )