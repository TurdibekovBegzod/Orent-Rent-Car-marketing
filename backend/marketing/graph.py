"""Meta Graph API: one call at a time, only what the connection checks need (Agentic's connectors, `_call`).

An Instagram-login token (IGAA…) is read through graph.instagram.com, a Facebook / Business one through
graph.facebook.com. A read Meta's servers fail (502, 503, 504, no answer) is asked again twice, after 1 and 2 seconds;
a write is never sent twice. Errors carry Meta's own words only, never the token or the address.
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, Mapping, Optional

TIMEOUT = 20
# Meta refused only for its call limit (an app, a user or an account over its calls of the hour): not known, not a no.
LIMITED = re.compile(r"\(#(4|17|32|613|80001|80002|80004)\)|request limit|rate limit|too many calls", re.I)


class MetaError(Exception):
    """Meta's words; `code`: its error number (0: none), which the words it writes for people leave out."""

    def __init__(self, message: str = "", code: int = 0) -> None:
        super().__init__(message)
        self.code = code


def version(env: Mapping[str, str]) -> str:
    return str(env.get("META_API_VERSION") or "v25.0")


def base(token: str, env: Mapping[str, str]) -> str:
    host = "graph.instagram.com" if str(token or "").startswith("IG") else "graph.facebook.com"
    return f"https://{host}/{version(env)}"


def _encode(params: Mapping[str, Any]) -> Dict[str, str]:
    return {k: (json.dumps(v) if isinstance(v, (dict, list)) else str(v)) for k, v in params.items() if v is not None}


def _send(method: str, url: str, params: Dict[str, str]) -> "tuple[int, bytes]":
    data = urllib.parse.urlencode(params)
    if method == "GET":
        req = urllib.request.Request(f"{url}?{data}" if data else url, method="GET")
    else:
        req = urllib.request.Request(url, data=data.encode(), method="POST",
                                     headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:  # noqa: S310 — https Graph API only
            return r.status, r.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def call(method: str, path: str, token: Optional[str], env: Mapping[str, str], *, host: str = "",
         **params: Any) -> Dict[str, Any]:
    """One Graph API call with `token` (None: no token, as for the app's own oauth call)."""
    p = _encode(params)
    if token is not None:
        p["access_token"] = token
    url = f"{host or base(token or '', env)}/{path}"
    tries = 3 if method == "GET" else 1
    status, raw = 0, b""
    for attempt in range(tries):
        try:
            status, raw = _send(method, url, p)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            if attempt + 1 < tries:
                time.sleep(attempt + 1)
                continue
            raise MetaError(f"Meta API did not answer ({type(exc).__name__})") from None
        if status not in (502, 503, 504) or attempt + 1 == tries:
            break
        time.sleep(attempt + 1)
    try:
        body = json.loads(raw or b"{}")
    except ValueError:
        body = {}
    if status >= 400 or (isinstance(body, dict) and body.get("error")):
        err = body.get("error") if isinstance(body, dict) else None
        err = err if isinstance(err, dict) else {}
        msg = str(err.get("error_user_msg") or err.get("message") or f"HTTP {status}")
        code = err.get("code")
        raise MetaError(msg.replace(token, "***") if token else msg, code if type(code) is int else 0)
    return body if isinstance(body, dict) else {"data": body}


def status_of(url: str, params: Mapping[str, Any]) -> int:
    """The HTTP status a GET of a public address answers (the webhook's check); raises OSError when nothing answers."""
    status, _ = _send("GET", url, _encode(params))
    return status
