# -*- coding: utf-8 -*-
"""Network layer. urllib-based; honors env proxy or explicit --proxy.

Design: one helper per payload type; every failure raises SourceUnavailable
so callers can degrade one source without killing the whole command.
"""

import json
import os
import urllib.error
import urllib.request


class SourceUnavailable(Exception):
    """A data source could not be reached or returned unusable data."""


def _build_opener(proxy: str | None) -> urllib.request.OpenerDirector:
    if proxy:
        handler = urllib.request.ProxyHandler({"http": proxy, "https": proxy})
    else:
        # Honor environment proxies (http_proxy/https_proxy), default urllib behavior.
        handler = urllib.request.ProxyHandler(urllib.request.getproxies())
    return urllib.request.build_opener(handler)


_UA = "tsm/0.1.0 (public-data CLI; contact: local user)"


def http_get(url: str, timeout: int = 25, proxy: str | None = None) -> bytes:
    """GET url, return raw bytes. Raise SourceUnavailable on any failure."""
    req = urllib.request.Request(url, headers={"User-Agent": _UA})
    opener = _build_opener(proxy)
    try:
        with opener.open(req, timeout=timeout) as resp:
            return resp.read()
    except urllib.error.HTTPError as e:
        raise SourceUnavailable(f"HTTP {e.code} for {url}") from e
    except (urllib.error.URLError, OSError, TimeoutError) as e:
        raise SourceUnavailable(f"network error for {url}: {e}") from e


def http_get_json(url: str, timeout: int = 25, proxy: str | None = None) -> dict:
    """GET url, parse JSON. Raise SourceUnavailable on bad JSON."""
    raw = http_get(url, timeout=timeout, proxy=proxy)
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise SourceUnavailable(f"bad JSON from {url}: {e}") from e
