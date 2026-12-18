import html
import logging
from datetime import datetime, timezone
from urllib.parse import urlsplit

import requests
from django.core.cache import cache
from django.utils.html import strip_tags


ARBEITNOW_API_URL = 'https://www.arbeitnow.co.uk/api/job-board-api'
ARBEITNOW_CACHE_KEY = 'delivery:arbeitnow:jobs'
ARBEITNOW_CACHE_SECONDS = 15 * 60
ARBEITNOW_STALE_CACHE_KEY = 'delivery:arbeitnow:jobs:stale'
ARBEITNOW_STALE_CACHE_SECONDS = 24 * 60 * 60

logger = logging.getLogger(__name__)


class ArbeitNowAPIError(Exception):
    def __init__(self, message, stale_jobs=None):
        super().__init__(message)
        self.stale_jobs = stale_jobs


def _raise_refresh_error(message, cause):
    stale_jobs = cache.get(ARBEITNOW_STALE_CACHE_KEY)
    if stale_jobs is not None:
        raise ArbeitNowAPIError(message, stale_jobs=stale_jobs) from cause
    raise ArbeitNowAPIError(message) from cause


def _text(value):
    return value.strip() if isinstance(value, str) else ''


def _text_list(value):
    if not isinstance(value, list):
        return []
    return [_text(item) for item in value if isinstance(item, str) and item.strip()]


def _posted_at(value):
    try:
        return datetime.fromtimestamp(float(value), tz=timezone.utc)
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def _normalize_job(item):
    if not isinstance(item, dict):
        return None

    url = _text(item.get('url'))
    try:
        parsed_url = urlsplit(url)
    except ValueError:
        return None
    if not _text(item.get('title')) or parsed_url.scheme not in {'http', 'https'} or not parsed_url.netloc:
        return None

    description = strip_tags(html.unescape(_text(item.get('description'))))
    return {
        'title': _text(item.get('title')),
        'company_name': _text(item.get('company_name')) or 'Company not specified',
        'description': ' '.join(description.split()),
        'location': _text(item.get('location')) or 'Location not specified',
        'remote': item.get('remote') is True,
        'url': url,
        'tags': _text_list(item.get('tags')),
        'job_types': _text_list(item.get('job_types')),
        'posted_at': _posted_at(item.get('created_at')),
    }


def fetch_arbeitnow_jobs():
    cached_jobs = cache.get(ARBEITNOW_CACHE_KEY)
    if cached_jobs is not None:
        return cached_jobs

    try:
        response = requests.get(ARBEITNOW_API_URL, timeout=(3.05, 10))
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as error:
        _raise_refresh_error(
            f'Unable to retrieve Arbeitnow job listings: {error}',
            error,
        )

    if not isinstance(payload, dict) or not isinstance(payload.get('data'), list):
        error = ValueError('Arbeitnow returned an unexpected response format.')
        _raise_refresh_error(str(error), error)

    jobs = []
    for item in payload['data']:
        job = _normalize_job(item)
        if job is None:
            logger.warning('Skipping an invalid job in the Arbeitnow response.')
            continue
        jobs.append(job)

    cache.set(ARBEITNOW_CACHE_KEY, jobs, ARBEITNOW_CACHE_SECONDS)
    cache.set(
        ARBEITNOW_STALE_CACHE_KEY,
        jobs,
        ARBEITNOW_STALE_CACHE_SECONDS,
    )
    return jobs
