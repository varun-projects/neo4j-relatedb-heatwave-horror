"""Small HTTP helpers with retries (build time only)."""
import time

from . import config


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
    import requests

    def go():
        r = requests.get(url, params=params, headers=config.HTTP_HEADERS, timeout=timeout)
        r.raise_for_status()
        return r
    return retry(go)


def post(url, json_body=None, data=None, timeout=240):
    import requests

    def go():
        r = requests.post(url, json=json_body, data=data, headers=config.HTTP_HEADERS, timeout=timeout)
        r.raise_for_status()
        return r
    return retry(go)
