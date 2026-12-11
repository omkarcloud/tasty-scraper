"""The /tasty/* endpoint functions (route_glue's route_table calls them
with the schema's loaded kwargs).

Caching (cache.cached_call) sits here, on the upstream pieces as well as
on the answers, so endpoints that read the same thing pay one fetch:

  tasty.recipe         a recipe in full: recipes/details answers it, and
                       recipes/tips and recipes/similar read the recipe's
                       id from it when they are asked by slug
  tasty.search_page    one 20-row page of the search list
  tasty.search_window  the first 500 rows of the default ranking
  tasty.feed_window    500 rows of a tag's or an ingredient's recipes
  tasty.sitemap        the parsed sitemap, sliced per page

How the site's lists page, and what is done about it (measured 2026-12-10):

  * The search list in its default order ("popular") is a ranking of at
    most 500 rows. With search words those 500 come from a recommender:
    its count is inflated (2,596 for "chicken", where 1,380 recipes match
    the word) and a nonsense word still gets rows. Asked for rows past
    500, the site switches to its plain word index, in another order, and
    rows repeat (103 unique of 120 across the line). So `popular` serves
    the ranking's 500 rows and no more, and `total_matches` is the word
    index's count: the list `sort=latest` walks to its end.
  * Without search words (tags only, or nothing) the default order is not
    stable between two calls: 20-row pages repeat rows (187 unique of 200).
    One call is one consistent list, so the 500 rows are taken in ONE call
    and sliced.
  * A tag's recipes have the same unstable order, so they are read in
    windows of 500 rows: no row repeats inside a window. For a complete
    walk of a tag without any repeat, recipes/search with `tags` and
    sort=latest is the list to page.
  * Sorted by date, the search list is stable and walks to its end
    (from + size up to 10,000).
"""
from cache import DontCache, cached_call

import config
from scraper_utils import fanout
from tasty import cache_config as ttl
from tasty import parsers
from tasty import refs
from tasty.fetch import (TastyNotFound, TastyUpstreamError, fetch_article, fetch_articles, fetch_carousels,
                         fetch_compilation, fetch_feed, fetch_home, fetch_ingredients, fetch_latest,
                         fetch_recipe, fetch_recipe_page, fetch_related, fetch_search, fetch_sitemap,
                         fetch_suggestions, fetch_tag_neighbors, fetch_tips, fetch_trending)

PAGE = refs.PAGE_SIZE
WINDOW = refs.POPULAR_WINDOW


def _private():
    """Whether to return what the site's pages never show (config's switch)."""
    return bool(config.TASTY_UNSHOWN_AUTHOR_FIELDS)


def _start(page, per_page=PAGE):
    return (page - 1) * per_page


# ---- recipes/search ------------------------------------------------------------------

def _fetch_search_page(query, tags, sort, start):
    return parsers.parse_search(fetch_search(query, tags or (), sort, start, PAGE), _private())


def _search_page(query, tags, sort, start):
    """One 20-row page of the search list, as the site's own page asks for it."""
    return cached_call("tasty.search_page", {"query": query, "tags": tags, "sort": sort, "start": start},
                       _fetch_search_page, ttl.SEARCH_CACHE)


def _fetch_search_window(tags):
    return parsers.parse_search(fetch_search(None, tags or (), None, 0, WINDOW), _private())


def _search_window(tags):
    """The first 500 rows of the default ranking of a search without words, in one call."""
    return cached_call("tasty.search_window", {"tags": tags}, _fetch_search_window, ttl.SEARCH_CACHE)


def _popular(query, tags, page):
    """-> (rows of the page, rows the ranking holds, total matches, filters)."""
    start = _start(page)
    if not query:
        window = _search_window(tags)
        return (window["results"][start:start + PAGE], min(window["count"], len(window["results"])),
                window["count"], window["filters"])
    first = _search_page(query, tags, None, 0)
    ranked = min(first["count"], WINDOW)
    if start == 0:
        rows = first["results"]
    else:
        rows = _search_page(query, tags, None, start)["results"] if start < ranked else []
    matches = _search_page(query, tags, refs.SEARCH_SORTS["latest"], 0)["count"]
    return rows, ranked, matches, first["filters"]


def _recipes_search(query, tags, sort, page):
    sort = sort or "popular"
    if sort == "popular":
        rows, listed, matches, filters = _popular(query, tags, page)
    else:
        start = _start(page)
        answer = _search_page(query, tags, refs.SEARCH_SORTS[sort], start)
        rows, listed, matches, filters = answer["results"], answer["count"], answer["count"], answer["filters"]
        if not filters and start:       # a page past the end answers no filter tags
            filters = _search_page(query, tags, refs.SEARCH_SORTS[sort], 0)["filters"]
    return {
        "query": query,
        "tags": tags or [],
        "sort": sort,
        "total_matches": matches,
        "results": rows,
        "filters": filters,
        "pagination": parsers.pagination(page, PAGE, listed),
    }


def recipes_search(**data):
    return _recipes_search(**data)


# ---- the shared recipe record --------------------------------------------------------

def _fetch_recipe_record(slug):
    """The recipe call; when it fails (not when it says "unknown"), the
    recipe page's own copy of the same record."""
    try:
        raw = fetch_recipe(slug)
    except TastyNotFound:
        raise TastyNotFound(f"recipe {slug} not found")
    except TastyUpstreamError as error:
        raw = parsers.recipe_from_page(fetch_recipe_page(slug))
        if raw is None:
            raise error
    return parsers.parse_recipe(raw, _private())


def _recipe(slug):
    return cached_call("tasty.recipe", {"slug": slug}, _fetch_recipe_record, ttl.RECIPE_CACHE)


def recipe_details(recipe):
    return _recipe(recipe)


def _recipe_identity(recipe):
    """{id, name, slug, link} of the recipe a tips / similar call is about.
    Asked by slug, the recipe record gives its id; asked by id, the name
    and slug stay unknown (the site maps no id back to a slug)."""
    if "id" in recipe:
        return {"id": recipe["id"], "name": None, "slug": None, "link": None}
    record = _recipe(recipe["slug"])
    return {key: record[key] for key in ("id", "name", "slug", "link")}


# ---- recipes/similar -----------------------------------------------------------------

def _fetch_similar(recipe_id):
    try:
        payload = fetch_related(recipe_id, refs.MAX_SIMILAR)
    except TastyNotFound:
        raise TastyNotFound(f"recipe {recipe_id} not found")
    return parsers.parse_rows(payload.get("items"), _private())


def _similar(recipe_id):
    return cached_call("tasty.similar", {"recipe_id": recipe_id}, _fetch_similar, ttl.SIMILAR_CACHE)


def recipe_similar(recipe):
    identity = _recipe_identity(recipe)
    rows = _similar(identity["id"])
    return {"recipe": identity, "count": len(rows), "results": rows}


# ---- recipes/tips --------------------------------------------------------------------

def _fetch_tips_page(recipe_id, sort, start):
    return parsers.parse_tips(fetch_tips(recipe_id, sort, start))


def _tips_page(recipe_id, sort, start):
    return cached_call("tasty.tips", {"recipe_id": recipe_id, "sort": sort, "start": start},
                       _fetch_tips_page, ttl.TIPS_CACHE)


def recipe_tips(recipe, sort, page):
    sort = sort or "most_helpful"
    identity = _recipe_identity(recipe)
    answer = _tips_page(identity["id"], refs.TIPS_SORTS[sort], _start(page, refs.TIPS_PAGE_SIZE))
    if not answer["count"] and "id" in recipe:
        # The tips call answers an empty list for an id that does not
        # exist; the related call says 404 for it.
        _similar(identity["id"])
    return {
        "recipe": identity,
        "sort": sort,
        "results": answer["tips"],
        "pagination": parsers.pagination(page, refs.TIPS_PAGE_SIZE, answer["count"]),
    }


# ---- recipes/latest, recipes/trending, search/suggestions ----------------------------

def _recipes_latest(type, page):
    kind = type or "all"
    payload = fetch_latest(refs.LATEST_TYPES[kind], _start(page), PAGE)
    return {
        "type": kind,
        "results": parsers.parse_rows(payload.get("items"), _private()),
        "pagination": parsers.pagination(page, PAGE, parsers.list_count(payload)),
    }


def recipes_latest(**data):
    return cached_call("tasty.latest", data, _recipes_latest, ttl.LATEST_CACHE)


def _recipes_trending():
    private = _private()
    trending = parsers.parse_rows(fetch_trending().get("items"), private)
    # The carousels only add to the answer: when their call fails, the
    # trending rows are answered without them rather than not at all.
    carousels = fanout.soft(fetch_carousels, None, (TastyUpstreamError,))()
    answer = {
        "trending": trending,
        "popular": parsers.parse_popular(carousels, private),
        "collections": parsers.parse_collections(carousels, private),
    }
    return DontCache(answer) if carousels is None else answer      # without its carousels: the next ask tries again


def recipes_trending():
    return cached_call("tasty.trending", {}, _recipes_trending, ttl.TRENDING_CACHE)


def _search_suggestions(query):
    rows = parsers.parse_suggestions(fetch_suggestions(query))
    return {"query": query, "count": len(rows), "suggestions": rows}


def search_suggestions(**data):
    return cached_call("tasty.suggestions", data, _search_suggestions, ttl.SUGGESTIONS_CACHE)


# ---- tags ----------------------------------------------------------------------------

def _tags_list():
    groups = parsers.parse_filters(fetch_search(None, (), None, 0, PAGE).get("filterTags"))
    return {"count": sum(len(group["tags"]) for group in groups), "groups": groups}


def tags_list():
    return cached_call("tasty.tags", {}, _tags_list, ttl.TAGS_CACHE)


def _fetch_feed_window(kind, slug, window):
    return parsers.parse_feed(fetch_feed(kind, slug, window * WINDOW, WINDOW), _private())


def _feed_page(kind, slug, page):
    """-> (the feed's own record, the 20 rows of `page`), read from the
    500-row window the page falls in."""
    start = _start(page)
    window = start // WINDOW
    try:
        feed = cached_call("tasty.feed_window", {"kind": kind, "slug": slug, "window": window},
                           _fetch_feed_window, ttl.FEED_CACHE)
    except TastyNotFound:
        raise TastyNotFound(f"{kind} {slug} not found")
    offset = start - window * WINDOW
    return feed, feed["results"][offset:offset + PAGE]


def _fetch_tag_neighbors(tag_id):
    return parsers.parse_tag_neighbors(fetch_tag_neighbors(tag_id))


def _tag_neighbors(tag_id):
    """A tag's parent and children. They only add to the answer: when
    their call fails, the tag's recipes are answered without them."""
    if not tag_id:
        return {"parent": None, "children": []}
    try:
        return cached_call("tasty.tag_neighbors", {"tag_id": tag_id}, _fetch_tag_neighbors, ttl.TAGS_CACHE)
    except TastyUpstreamError as error:
        print(f"tasty: neighbours of tag {tag_id} skipped: {type(error).__name__}: {error}")
        return {"parent": None, "children": []}


def tag_recipes(tag, page):
    feed, rows = _feed_page("tag", tag, page)
    record = feed["tag"] or {"id": None, "name": tag, "display_name": feed["title"], "type": None,
                             "link": refs.tag_link(tag), "created_at": None, "updated_at": None}
    return {
        "tag": {**record, "description": feed["description"], **_tag_neighbors(record["id"])},
        "results": rows,
        "pagination": parsers.pagination(page, PAGE, feed["count"]),
    }


# ---- ingredients ---------------------------------------------------------------------

def _ingredients_list():
    rows = parsers.parse_ingredients(fetch_ingredients())
    return {"count": len(rows), "ingredients": rows}


def ingredients_list():
    return cached_call("tasty.ingredients", {}, _ingredients_list, ttl.INGREDIENTS_CACHE)


def ingredient_recipes(ingredient, page):
    feed, rows = _feed_page("ingredient", ingredient, page)
    return {
        "ingredient": {"name": feed["title"], "slug": ingredient, "link": refs.ingredient_link(ingredient),
                       "description": feed["description"]},
        "results": rows,
        "pagination": parsers.pagination(page, PAGE, feed["count"]),
    }


# ---- compilations, articles, home ----------------------------------------------------

def _compilation_details(compilation):
    try:
        raw = fetch_compilation(compilation)
    except TastyNotFound:
        raise TastyNotFound(f"compilation {compilation} not found")
    return parsers.parse_compilation(raw, _private())


def compilation_details(**data):
    return cached_call("tasty.compilation", data, _compilation_details, ttl.COMPILATION_CACHE)


def _articles_list(page):
    payload = fetch_articles(page, PAGE)
    return {
        "results": parsers.parse_rows(payload.get("items")),
        "pagination": parsers.pagination(page, PAGE, parsers.list_count(payload)),
    }


def articles_list(**data):
    return cached_call("tasty.articles", data, _articles_list, ttl.ARTICLES_CACHE)


def _article_details(article):
    try:
        payload = fetch_article(article)
    except TastyNotFound:
        raise TastyNotFound(f"article {article} not found")
    return parsers.parse_article(payload, _private())


def article_details(**data):
    return cached_call("tasty.article", data, _article_details, ttl.ARTICLE_CACHE)


def _home():
    return parsers.parse_home(fetch_home(), _private())


def home():
    return cached_call("tasty.home", {}, _home, ttl.HOME_CACHE)


# ---- sitemap/links -------------------------------------------------------------------

def _sitemap():
    return cached_call("tasty.sitemap", {}, lambda: parsers.parse_sitemap(fetch_sitemap()), ttl.SITEMAP_CACHE)


def sitemap_links(type, page, limit):
    kind = type or "all"
    links = _sitemap()
    counts = {"recipes": 0, "compilations": 0}
    for row in links:
        counts[row["type"] + "s"] = counts.get(row["type"] + "s", 0) + 1
    rows = links if kind == "all" else [row for row in links if row["type"] + "s" == kind]
    start = _start(page, limit)
    return {
        "type": kind,
        "sitemap": refs.SITE + "/sitemaps/tasty/sitemap.xml",
        "counts_by_type": counts,
        "results": rows[start:start + limit],
        "pagination": parsers.pagination(page, limit, len(rows)),
    }
