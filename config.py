"""Configuration for the Tasty Scraper. Everything can be set with an environment
variable; the defaults work out of the box.

    PORT          port the API listens on (default 8000)
    TASTY_PROXY   not needed: tasty.co answers your own connection, so leave it
                  unset. Set it only to send every request through a proxy of
                  your own, e.g. http://user:pass@host:port
    CACHE         0 fetches anew on every call (default 1: an answer is kept in memory for
                  a while)

Everything else below is a plain constant with a working default.
"""
import os

PORT = int(os.environ.get("PORT", "8000"))

TASTY_PROXY = os.environ.get("TASTY_PROXY") or None


# ---- what the code reads off config: defaults for a direct run ----
CACHE_ENABLED = os.environ.get("CACHE", "1").lower() not in ("0", "false", "no", "off")   # answers kept in memory for a while (cache.py)
MAX_RETRIES = 3
RETRY_BACKOFF = 2
TASTY_EXIT = TASTY_PROXY      # the exit every session leaves through: your proxy, or direct
TASTY_TIMEZONE = '-05'
TASTY_UNSHOWN_AUTHOR_FIELDS = False
