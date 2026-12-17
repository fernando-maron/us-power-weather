"""One function to call an API and get JSON back, with retries.

The source check showed frequent timeouts, so every call goes through here.
It never writes the URL with its parameters anywhere, because the EIA API key
travels in the parameters.
"""

import logging
import time

import requests

from us_power_weather import config

log = logging.getLogger(__name__)

# Errors that are worth another try: too many requests and server-side problems.
RETRY_STATUS_CODES = {429, 500, 502, 503, 504}


class FetchError(Exception):
    """A call failed for good (after all the tries, or on an error that retrying won't fix)."""


def get_json(url, params=None, sleep=time.sleep):
    """Call url with params and return the JSON answer.

    Retries on timeouts, connection errors and the codes in RETRY_STATUS_CODES,
    waiting 2, 4, 8, 16 seconds between tries (see config.py).
    Raises FetchError if it still fails after config.MAX_TRIES tries.
    `sleep` is a parameter only so tests can skip the waiting.
    """
    for attempt in range(1, config.MAX_TRIES + 1):
        started = time.monotonic()  # a clock for measuring how long the call takes
        try:
            response = requests.get(
                url, params=params, timeout=config.REQUEST_TIMEOUT_SECONDS
            )
        except (requests.Timeout, requests.ConnectionError) as error:
            # Only the type of the error: its text can contain the full URL with the key.
            reason = type(error).__name__
            elapsed = time.monotonic() - started
        else:
            elapsed = time.monotonic() - started
            if response.status_code < 400:
                # Logging every duration shows later if EIA is slow at certain hours.
                log.info("%s answered in %.1f s", url, elapsed)
                return response.json()
            if response.status_code not in RETRY_STATUS_CODES:
                # An error that retrying won't fix, for example 401 (bad key) or 404.
                raise FetchError(
                    f"{url} answered HTTP {response.status_code}"
                ) from None
            reason = f"HTTP {response.status_code}"

        if attempt == config.MAX_TRIES:
            raise FetchError(
                f"{url} failed after {attempt} tries (last: {reason})"
            ) from None

        wait = config.RETRY_WAIT_SECONDS * 2 ** (attempt - 1)
        log.warning(
            "%s: %s after %.1f s, try %d of %d, waiting %d s",
            url,
            reason,
            elapsed,
            attempt,
            config.MAX_TRIES,
            wait,
        )
        sleep(wait)
