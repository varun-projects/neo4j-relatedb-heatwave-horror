"""Small HTTP helpers with retries (build time only).

Uses `requests`. If `requests` fails certificate verification (its bundled CA list does not include a corporate or proxy
root certificate), the request is retried once with the standard library's urllib, which verifies against the operating
system's certificate store. Verification is never disabled."""
import json as _json
import time
import urllib.error
import urllib.parse
import urllib.request

from . import config


class _Resp:
    """The parts of requests.Response this project uses."""

    def __init__(self, content, status_code):
        self.content = content
        self.status_code = status_code

    def json(self):
        return _json.loads(self.content.decode("utf-8"))

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


def _urllib(method, url, params=None, json_body=None, data=None, timeout=240):
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    headers = dict(config.HTTP_HEADERS)
    body = None
    if json_body is not None:
        body = _json.dumps(json_body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    elif data is not None:
        body = urllib.parse.urlencode(data).encode("utf-8")
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return _Resp(r.read(), r.status)
    except urllib.error.HTTPError as e:
        return _Resp(e.read(), e.code)


def _send(method, url, params=None, json_body=None, data=None, timeout=240):
    import requests
    try:
        if method == "GET":
            return requests.get(url, params=params, headers=config.HTTP_HEADERS, timeout=timeout)
        return requests.post(url, json=json_body, data=data, headers=config.HTTP_HEADERS, timeout=timeout)
    except requests.exceptions.SSLError:
        return _urllib(method, url, params, json_body, data, timeout)


def retry(fn, tries=3, wait=4):
    last = None
    for k in range(tries):
        try:
            return fn()
        except Exception as e:      # network hiccups are common; try again before giving up
            last = e
            time.sleep(wait * (k + 1))
    raise last


def get(url, params=None, timeout=240):
    def go():
        r = _send("GET", url, params=params, timeout=timeout)
        r.raise_for_status()
        return r
    return retry(go)


def post(url, json_body=None, data=None, timeout=240, tries=3, wait=4):
    def go():
        r = _send("POST", url, json_body=json_body, data=data, timeout=timeout)
        r.raise_for_status()
        return r
    return retry(go, tries=tries, wait=wait)
