"""Tasty transport: plain curl_cffi with chrome TLS on the JSON calls
tasty.co's own pages make. No browser, no login, no cookie and no token.
One session per request thread on the exit config.TASTY_EXIT names (the
server's own IP in production); a retryable failure drops the session, so
the retry rides a fresh connection.

Every call is a GET under https://tasty.co/api/proxy and goes out with the
headers the site's own script sends (XHR_HEADERS plus the page it is
called from as the referer). Links are built here, parameter by parameter
in the order the site's script writes them (every answer was 200 on
2026-12-10):

  tasty/search-feed?size&from[&search_terms][&tag_filters][&sort]
        the search page's list: rows, a count and the filter tags. from +
        size may reach 10,000 (more answers 400); sort is created_at:desc
        or created_at:asc, and no sort is the site's default ranking.
  tasty/recipe/<slug>                 one recipe in full; 404 JSON when unknown
  tasty/recipe/<id>/tips?sort&from    12 tips a page (sort: upvotes, newest);
                                      an unknown id answers an empty list
  tasty/recipe/<id>/related/<n>       up to 15 similar recipes; 404 when unknown
  tasty/food/recent?size&from&featured&sponsoredPreview&credit_type
                                      the newest recipes (credit_type: all,
                                      community_only)
  tasty/recipes/trending?size&featured   the "Trending recipes" box (3 rows)
  tasty/carousels?timezone&carouselItems the recipe page's carousels; the
                                      timezone is required and is written
                                      raw (+06, -05: %2B06 answers 400)
  tasty/suggest?prefix                search suggestions (4 at most)
  tasty/feed-page?from&size&slug&type a tag's or an ingredient's recipes
                                      (type: tag, ingredient); 404 when unknown
  tasty/tag_neighbors/<tag id>        a tag's parent and child tags
  tasty/config/ingredients            the A-Z ingredient index
  tasty/compilation/<slug>            a compilation with its recipes; 404 when unknown
  weaver/recent/articles?page&page_size&sponsored
                                      the newest articles (the site keeps 400)
  article/page/<author>/<slug>        one article; 404 when unknown
  home                                the home page's sections

Two pages are read as documents (PAGE_HEADERS):
  /recipe/<slug>                 the recipe page, whose __NEXT_DATA__ holds
                                 the same record: the fallback when the
                                 recipe call fails
  /sitemaps/tasty/sitemap.xml    every recipe and compilation link (10.7 MB)

Failure taxonomy (scraper_errors, mapped to HTTP by route_glue):
  TastyUpstreamError  transport failure / 5xx / unexpected body   retryable
  TastyBlocked        401 / 403 / 429 / a challenge page          retryable
  TastyBadRequest     the site rejected the parameters (400)      never retried
  TastyNotFound       unknown recipe / compilation / tag / ...    never retried
"""
import secrets
import threading
from urllib.parse import quote

import config
import egress
from scraper_errors import BadRequest, Blocked, NotFound, UpstreamError
from scraper_utils import pages, retry, sessions
from tasty.refs import SITE

IMPERSONATE = "chrome"
API_TIMEOUT = 25
LIST_TIMEOUT = 45           # a 500-row window is ~770 KB
SITEMAP_TIMEOUT = 90        # one 10.7 MB file

API = SITE + "/api/proxy"
SITEMAP = SITE + "/sitemaps/tasty/sitemap.xml"

# What the site's script sends with every data call (samples/calls/*.request.json,
# 2026-12-10). The session adds its own user-agent, client hints,
# accept-language and accept-encoding; `referer` and `sentry-trace` are per call.
XHR_HEADERS = {
    "accept": "*/*",
    "priority": "u=1, i",
    "sec-fetch-dest": "empty",
    "sec-fetch-mode": "cors",
    "sec-fetch-site": "same-origin",
}
# What Chrome sends when it opens a page of the site.
PAGE_HEADERS = {
    "accept": ("text/html,application/xhtml+xml,application/xml;q=0.9,image/jxl,image/avif,image/webp,"
               "image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7"),
    "priority": "u=0, i",
    "sec-fetch-dest": "document",
    "sec-fetch-mode": "navigate",
    "sec-fetch-site": "none",
    "sec-fetch-user": "?1",
    "upgrade-insecure-requests": "1",
}


class TastyUpstreamError(UpstreamError):
    """Transport failure, 5xx or an unexpected payload — retryable."""


class TastyBlocked(TastyUpstreamError, Blocked):
    """401 / 403 / 429, or a challenge page — retryable."""


class TastyBadRequest(BadRequest):
    """The site rejected the parameters (HTTP 400) — never retried."""


class TastyNotFound(NotFound):
    """No such recipe, compilation, article, tag or ingredient — never retried."""


# ---- sessions ------------------------------------------------------------------------

# One curl session per request thread (a curl handle must not be shared
# across threads). The calls are stateless: no cookie or token is needed.
_local = threading.local()


def _session():
    return sessions.thread_session(
        _local, lambda: egress.exit_session(config.TASTY_EXIT, impersonate=IMPERSONATE))


def _drop_session():
    """Close the thread's session so the retry rides a fresh connection / exit."""
    sessions.drop(_local)


def _retrying(fn):
    """fn() under the shared retry policy: only TastyUpstreamError (Blocked
    included) is retried; NotFound and BadRequest surface at once."""
    return retry.run(fn, config, TastyUpstreamError, lambda e: _drop_session())


# ---- one request ---------------------------------------------------------------------

def trace_header():
    """A `sentry-trace` value as the site's script makes one for each call:
    <32 hex trace id>-<16 hex span id>-0 (the last part says "not sampled")."""
    return f"{secrets.token_hex(16)}-{secrets.token_hex(8)}-0"


def xhr_headers(referer):
    return {**XHR_HEADERS, "referer": referer, "sentry-trace": trace_header()}


def _is_json(resp):
    return "json" in (resp.headers.get("content-type") or "")


def _site_message(resp):
    """The message of the site's {"status": 404, "message": "..."} error body."""
    try:
        return str(resp.json().get("message") or "")[:200]
    except Exception:
        return ""


def _classify(resp, label):
    """A 200 passes. A 404 with the API's JSON error -> NotFound (a 404
    page means the path itself is unknown: an upstream error); 400 ->
    BadRequest; 401 / 403 / 429 or a challenge page -> Blocked; anything
    else -> upstream error."""
    status = resp.status_code
    if pages.is_challenged(status, resp.headers, resp.text if status in (403, 429, 503) else ""):
        raise TastyBlocked(f"challenge page for {label}")
    if status == 200:
        return
    if status == 404 and _is_json(resp):
        raise TastyNotFound(f"{label} not found")
    if status == 400:
        raise TastyBadRequest(_site_message(resp) or f"the site rejected {label}")
    if status in (401, 403, 429):
        raise TastyBlocked(f"HTTP {status} for {label}")
    raise TastyUpstreamError(f"HTTP {status} for {label}")


def _send(url, headers, label, timeout):
    try:
        return _session().get(url, headers=headers, timeout=timeout)
    except Exception as e:
        raise TastyUpstreamError(f"request failed for {label}: {type(e).__name__}: {e}")


def _get_json(path, referer, label, kind=dict, timeout=API_TIMEOUT):
    """GET <API><path> -> the decoded JSON, which must be a `kind`."""
    def once():
        resp = _send(API + path, xhr_headers(referer), label, timeout)
        _classify(resp, label)
        try:
            payload = resp.json()
        except Exception:
            raise TastyBlocked(f"non-JSON answer for {label}: {resp.text[:120]!r}")
        if not isinstance(payload, kind):
            raise TastyUpstreamError(f"unexpected payload for {label}: {resp.text[:120]!r}")
        return payload
    return _retrying(once)


def _get_page(url, label, timeout=API_TIMEOUT):
    """GET a document of the site -> its text. 404 -> NotFound."""
    def once():
        resp = _send(url, PAGE_HEADERS, label, timeout)
        if pages.is_challenged(resp.status_code, resp.headers, resp.text if resp.status_code != 200 else ""):
            raise TastyBlocked(f"challenge page for {label}")
        if resp.status_code == 404:
            raise TastyNotFound(f"{label} not found")
        if resp.status_code in (401, 403, 429):
            raise TastyBlocked(f"HTTP {resp.status_code} for {label}")
        if resp.status_code != 200:
            raise TastyUpstreamError(f"HTTP {resp.status_code} for {label}")
        return resp.text
    return _retrying(once)


def _expect(payload, key, label):
    if key not in payload:
        raise TastyUpstreamError(f"{label} answered no {key}: {str(payload)[:120]!r}")
    return payload


# ---- lists ---------------------------------------------------------------------------

def search_path(terms=None, tags=(), sort=None, start=0, size=20):
    """The search call's path, written as the site's script writes it."""
    path = f"/tasty/search-feed?size={size}&from={start}"
    if terms:
        path += "&search_terms=" + quote(terms, safe="")
    if tags:
        path += "&tag_filters=" + quote(",".join(tags), safe="")
    if sort:
        path += "&sort=" + sort
    return path


def fetch_search(terms=None, tags=(), sort=None, start=0, size=20):
    """One window of the search list: {count, items, filterTags}."""
    referer = SITE + "/search" + (f"?q={quote(terms, safe='')}" if terms else "")
    label = f"search {terms or ''!r} tags={','.join(tags) or '-'} sort={sort or 'default'} from={start}"
    payload = _get_json(search_path(terms, tags, sort, start, size), referer, label, timeout=LIST_TIMEOUT)
    return _expect(payload, "items", label)


def fetch_feed(kind, slug, start=0, size=20):
    """One window of a tag's or an ingredient's recipes: {count, tag,
    title, seo_description, items}. Unknown tag / ingredient -> NotFound."""
    label = f"{kind} {slug}"
    path = f"/tasty/feed-page?from={start}&size={size}&slug={quote(slug, safe='')}&type={kind}"
    payload = _get_json(path, f"{SITE}/{kind}/{slug}", label, timeout=LIST_TIMEOUT)
    return _expect(payload, "items", label)


def fetch_latest(credit_type="all", start=0, size=20):
    """One window of the newest recipes: {count, items, ...}."""
    path = (f"/tasty/food/recent?size={size}&from={start}&featured=false&sponsoredPreview=false"
            f"&credit_type={credit_type}")
    return _expect(_get_json(path, SITE + "/latest", "latest recipes"), "items", "latest recipes")


def fetch_trending():
    """The "Trending recipes" box: {count, items} (3 rows; no param changes it)."""
    payload = _get_json("/tasty/recipes/trending?size=6&featured=false", SITE + "/", "trending recipes")
    return _expect(payload, "items", "trending recipes")


def fetch_carousels():
    """The recipe page's carousels: {popular: {category, items}, assorted}.
    The timezone goes out raw, as the page writes it."""
    path = f"/tasty/carousels?timezone={config.TASTY_TIMEZONE}&carouselItems=6"
    return _expect(_get_json(path, SITE + "/", "carousels"), "popular", "carousels")


def fetch_suggestions(prefix):
    """Search suggestions for what was typed -> a list (may be empty)."""
    return _get_json("/tasty/suggest?prefix=" + quote(prefix, safe=""), SITE + "/",
                     f"suggestions {prefix!r}", kind=list)


def fetch_ingredients():
    """The A-Z ingredient index: {"A": [{slug, title, ...}], ...}."""
    return _get_json("/tasty/config/ingredients", SITE + "/ingredient", "ingredients")


def fetch_tag_neighbors(tag_id):
    """A tag's {parent, children}; both null for a tag outside the tree."""
    return _get_json(f"/tasty/tag_neighbors/{int(tag_id)}", SITE + "/", f"tag {tag_id} neighbours")


def fetch_home():
    """The home page's sections."""
    return _get_json("/home", SITE + "/", "home")


# ---- records -------------------------------------------------------------------------

def fetch_recipe(slug):
    """One recipe in full. Unknown slug -> NotFound."""
    label = f"recipe {slug}"
    payload = _get_json(f"/tasty/recipe/{quote(slug, safe='')}", f"{SITE}/recipe/{slug}", label)
    return _expect(payload, "id", label)


def fetch_recipe_page(slug):
    """The recipe's page (its __NEXT_DATA__ carries the same record)."""
    return _get_page(f"{SITE}/recipe/{quote(slug, safe='')}", f"recipe page {slug}")


def fetch_tips(recipe_id, sort="upvotes", start=0):
    """One page of a recipe's tips: {tips, tips_count}."""
    label = f"tips of recipe {recipe_id}"
    payload = _get_json(f"/tasty/recipe/{int(recipe_id)}/tips?sort={sort}&from={start}",
                        f"{SITE}/recipe/{recipe_id}", label)
    return _expect(payload, "tips", label)


def fetch_related(recipe_id, count):
    """Up to 15 recipes similar to one: {count, items}. Unknown id -> NotFound."""
    label = f"recipes similar to {recipe_id}"
    payload = _get_json(f"/tasty/recipe/{int(recipe_id)}/related/{int(count)}", f"{SITE}/recipe/{recipe_id}", label)
    return _expect(payload, "items", label)


def fetch_compilation(slug):
    """A compilation with its recipes. Unknown slug -> NotFound."""
    label = f"compilation {slug}"
    payload = _get_json(f"/tasty/compilation/{quote(slug, safe='')}", f"{SITE}/compilation/{slug}", label)
    return _expect(payload, "id", label)


def fetch_articles(page, size):
    """One page of the newest articles: {count, items, ...}. The site
    serves 100 a page at most."""
    path = f"/weaver/recent/articles?page={page}&page_size={size}&sponsored=false"
    return _expect(_get_json(path, SITE + "/guides", "articles"), "items", "articles")


def fetch_article(path):
    """One article by 'author/slug': {article, subbuzzes}. Unknown -> NotFound."""
    label = f"article {path}"
    payload = _get_json(f"/article/page/{quote(path, safe='/')}", f"{SITE}/article/{path}", label,
                        timeout=LIST_TIMEOUT)
    return _expect(payload, "article", label)


def fetch_sitemap():
    """The sitemap's text: every recipe and compilation link."""
    text = _get_page(SITEMAP, "sitemap", timeout=SITEMAP_TIMEOUT)
    if "<urlset" not in text[:2000]:
        raise TastyUpstreamError(f"the sitemap answered something else: {text[:120]!r}")
    return text
