"""JSON / HTML / XML -> clean dicts for every /tasty/* endpoint. Pure
functions, no I/O.

Fixtures (tasty/fixtures/, raw answers of tasty.co captured 2026-12-10):
the search list (a term, a term sorted by date, two tags, no input, a
nonsense word in both rankings, a page past the end, a page that mixes
recipes and compilations), six recipes (a video recipe, a sponsored one, a
community recipe without video, one without nutrition, a clip of a
compilation, the not-found answer) and the recipe page, tips (two sorts,
past the end, an unknown recipe), similar recipes, the latest feed (all,
community, past the end), the trending box and the carousels, suggestions,
a tag's and an ingredient's recipes, a tag's neighbours, the ingredient
index, two compilations (one whose description carries links), the
article list and one article, the home page and the sitemap.

Units the site uses, and what they become here:
  * times are minutes (0 = not given -> null)
  * created_at / approved_at / updated_at are epoch seconds -> ISO UTC
  * a video's duration and a step's place in the video are milliseconds
    -> seconds
  * nutrition is grams per serving, calories in kcal, whole numbers
  * an ingredient's quantity is text as the page prints it ("¼", "1 ½")
A description may carry links and bold tags, and an article's blocks are
HTML: both are returned as plain text with their links listed beside it.
"""
import html as html_lib
import json
import re

from scraper_utils.dates import epoch_utc, iso_utc
from scraper_utils.text import clean, html_to_text, plain
from scraper_utils.values import as_dict, as_list, bool_or_none, count, g, number, to_int
from tasty import refs

_NEXT_DATA_RE = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)
_HREF_RE = re.compile(r'<a\b[^>]*?href="([^"]+)"[^>]*>(.*?)</a>', re.S | re.I)
_URL_BLOCK_RE = re.compile(r"<url>(.*?)</url>", re.S)
_INGREDIENT_LOC_RE = re.compile(r"^/ingredient/([^/?#]+)/?$")


# ---- small helpers -------------------------------------------------------------------

def _text(value):
    return clean(value) if isinstance(value, str) else None


def _prose(value):
    """A longer text, line breaks kept. Some descriptions carry links and
    bold tags: they come back as plain text."""
    return html_to_text(value) if isinstance(value, str) else None


def _link(value):
    """An http(s) link as written; anything else -> None."""
    value = _text(value)
    return value if value and value.startswith(("http://", "https://")) else None


def _minutes(value):
    """Minutes as a whole number; 0 (the site's "not given") -> None."""
    minutes = to_int(value)
    return minutes if minutes and minutes > 0 else None


def _seconds(milliseconds):
    """Milliseconds -> seconds (to the millisecond); 0 and junk -> None."""
    value = number(milliseconds)
    if not value or value < 0:
        return None
    return number(round(value / 1000, 3))


def _keywords(value):
    """'tasty, tasty_vegetarian' or a list -> the words, empties dropped."""
    if isinstance(value, str):
        value = value.split(",")
    words = []
    for word in as_list(value):
        word = _text(word)
        if word and word not in words:
            words.append(word)
    return words


def pagination(page, per_page, total):
    """The block route_glue.paginate lifts into count / pages / next."""
    total = max(to_int(total) or 0, 0)
    return {"page": page, "items_per_page": per_page,
            "total_pages": -(-total // per_page) if per_page else 0, "total_count": total}


def _times(node):
    node = as_dict(node)
    return {
        "prep_minutes": _minutes(g(node, "prep_time", "minutes")),
        "cook_minutes": _minutes(g(node, "cook_time", "minutes")),
        "total_minutes": _minutes(g(node, "total_time", "minutes")),
    }


def _thumbnails(raw):
    """The three sizes the site serves a list picture in (300, 600 and 900 px wide)."""
    return {
        "small": _link(raw.get("thumb_standard")),
        "medium": _link(raw.get("thumb_big")),
        "large": _link(raw.get("thumb_dblbig")),
    }


# ---- list rows -----------------------------------------------------------------------

def _row_authors(credits, private=False):
    """A row's credits -> the people (a brand credit is the row's `brand`).
    `private` adds what the site's pages never show: a community member's
    account id and profile picture."""
    authors = []
    for credit in as_list(credits):
        if not isinstance(credit, dict) or credit.get("type") == "brand" or not _text(credit.get("name")):
            continue
        author = {
            "name": _text(credit.get("name")),
            "type": _text(credit.get("type")),
            "is_verified": bool_or_none(credit.get("is_verified")),
        }
        if private:
            author["user_id"] = to_int(credit.get("user_id"))
            author["image"] = _link(credit.get("picture_url"))
        authors.append(author)
    return authors


def _brand(node):
    """{id, name, slug, image} of a sponsoring brand, or None."""
    node = as_dict(node)
    slug = _text(node.get("slug"))
    name = _text(node.get("name"))
    if not (slug or name):
        return None
    return {
        "id": to_int(node.get("id")),
        "name": name,
        "slug": slug,
        "link": refs.brand_link(slug),
        "image": _link(node.get("image") or node.get("image_url") or node.get("thumbnail_url")),
    }


def _row_brand(raw):
    if raw.get("brand_slug") or raw.get("brand_name"):
        return _brand({"id": raw.get("brand_id"), "name": raw.get("brand_name"), "slug": raw.get("brand_slug"),
                       "image": raw.get("brand_thumbnail")})
    for credit in as_list(raw.get("credits")):
        if isinstance(credit, dict) and credit.get("type") == "brand":
            return _brand(credit)
    return None


def parse_row(raw, private=False):
    """One row of a list (search, a feed, similar, a carousel): a recipe or
    a compilation."""
    raw = as_dict(raw)
    kind = _text(raw.get("type")) or "recipe"
    slug = _text(raw.get("slug"))
    return {
        "id": to_int(raw.get("id")),
        "name": _text(raw.get("name")),
        "slug": slug,
        "link": refs.row_link(kind, slug),
        "type": kind,
        "image": _link(raw.get("thumbnail_url")),
        "image_alt": _text(raw.get("thumbnail_alt_text")),
        "thumbnails": _thumbnails(raw),
        "aspect_ratio": _text(raw.get("aspect_ratio")),
        "times": _times(raw.get("times")),
        "tags": _keywords(raw.get("tags")),         # the site repeats a name that sits under two tag types
        "authors": _row_authors(raw.get("credits"), private),
        "brand": _row_brand(raw),
        "compilation_ids": [i for i in (to_int(i) for i in as_list(raw.get("compilations"))) if i is not None],
    }


def parse_article_row(raw):
    """One article of a list. Its slug is 'author/slug'."""
    raw = as_dict(raw)
    slug = _text(raw.get("slug"))
    return {
        "id": to_int(raw.get("id")),
        "title": _text(raw.get("title")),
        "slug": slug,
        "link": refs.article_link(slug),
        "type": "article",
        "author_username": slug.split("/", 1)[0] if slug and "/" in slug else None,
        "image": _link(raw.get("thumbnail_url")),
        "image_alt": _text(raw.get("thumbnail_alt_text")),
        "keywords": _keywords(raw.get("keywords")),
    }


def parse_rows(items, private=False):
    """Rows of any list: recipes and compilations, and articles where a
    list carries them."""
    rows = []
    for raw in as_list(items):
        if not isinstance(raw, dict):
            continue
        rows.append(parse_article_row(raw) if raw.get("type") == "article" else parse_row(raw, private))
    return rows


def list_count(payload):
    """The total a list answer publishes (0 when it has none)."""
    return count(as_dict(payload).get("count")) or 0


# ---- search --------------------------------------------------------------------------

def parse_filters(node):
    """The search answer's filterTags -> [{name, tags: [{name, display_name, link}]}]."""
    groups = []
    for name, tags in as_dict(node).items():
        rows = []
        for tag in as_list(tags):
            tag_name = _text(g(tag, "name"))
            if tag_name:
                rows.append({"name": tag_name, "display_name": _text(g(tag, "display_name")),
                             "link": refs.tag_link(tag_name)})
        if rows:
            groups.append({"name": _text(name), "tags": rows})
    return groups


def parse_search(payload, private=False):
    """A search answer -> {count, results, filters}."""
    payload = as_dict(payload)
    return {
        "count": list_count(payload),
        "results": parse_rows(payload.get("items"), private),
        "filters": parse_filters(payload.get("filterTags")),
    }


# ---- one recipe ----------------------------------------------------------------------

def recipe_from_page(page_html):
    """The recipe record a recipe page carries in its __NEXT_DATA__ (the
    same object the recipe call answers), or None."""
    match = _NEXT_DATA_RE.search(page_html or "")
    if not match:
        return None
    try:
        data = json.loads(match.group(1))
    except ValueError:
        return None
    recipe = g(data, "props", "pageProps", "recipe")
    return recipe if isinstance(recipe, dict) and recipe.get("id") else None


def _unit(node):
    node = as_dict(node)
    return _text(node.get("quantity")), _text(node.get("display"))


def _ingredient(raw):
    raw = as_dict(raw)
    quantity, unit = _unit(raw.get("primary_unit"))
    metric_quantity, metric_unit = _unit(raw.get("metric_unit"))
    name = _text(raw.get("name"))
    comment = _text(raw.get("extra_comment"))
    line = " ".join(p for p in (quantity, unit, name) if p)
    if comment:
        line += f", {comment}"
    if metric_quantity:
        line += f" ({metric_quantity} {metric_unit})" if metric_unit else f" ({metric_quantity})"
    return {
        "name": name,
        "quantity": quantity,
        "unit": unit,
        "metric_quantity": number(metric_quantity) if metric_quantity else None,
        "metric_unit": metric_unit,
        "comment": comment,
        "text": line or None,
    }


def _ingredient_sections(node):
    sections = []
    for raw in as_list(node):
        raw = as_dict(raw)
        ingredients = [_ingredient(i) for i in as_list(raw.get("ingredients")) if isinstance(i, dict)]
        if ingredients or _text(raw.get("name")):
            sections.append({"name": _text(raw.get("name")), "ingredients": ingredients})
    return sections


def _instructions(node):
    steps = []
    for raw in as_list(node):
        text = _prose(g(raw, "display_text"))
        if not text:
            continue
        start, end = _seconds(g(raw, "start_time")), _seconds(g(raw, "end_time"))
        if end is not None and number(g(raw, "start_time")) == 0:
            start = 0           # the step opens the video; a step that is not timed has 0 for both
        steps.append({
            "step": len(steps) + 1,
            "text": text,
            "video_start_seconds": start,
            "video_end_seconds": end,
        })
    return steps


def _tags(node):
    tags = []
    for raw in as_list(node):
        name = _text(g(raw, "name"))
        if not name:
            continue
        tags.append({
            "id": to_int(g(raw, "id")),
            "name": name,
            "display_name": _text(g(raw, "display_name")),
            "type": _text(g(raw, "type")),
            "root_type": _text(g(raw, "root_tag_type")),
            "parent_name": _text(g(raw, "parent_tag_name")),
            "link": refs.tag_link(name),
        })
    return tags


def _nutrition(node):
    """Per serving, as the page's "Nutrition Info" prints it. None when
    the recipe has none."""
    node = as_dict(node)
    values = {
        "calories": to_int(node.get("calories")),
        "fat_grams": to_int(node.get("fat")),
        "carbohydrates_grams": to_int(node.get("carbohydrates")),
        "fiber_grams": to_int(node.get("fiber")),
        "sugar_grams": to_int(node.get("sugar")),
        "protein_grams": to_int(node.get("protein")),
    }
    if all(v is None for v in values.values()):
        return None
    return {**values, "updated_at": iso_utc(node.get("updated_at"))}


def _rating(node):
    """"96% would make again" and the votes behind it. None without votes."""
    node = as_dict(node)
    total = to_int(node.get("count_total"))
    if not total:
        return None
    return {
        "score_percent": to_int(node.get("score")),
        "positive_count": to_int(node.get("count_positive")),
        "negative_count": to_int(node.get("count_negative")),
        "total_count": total,
    }


def _rendition(name, raw):
    raw = as_dict(raw)
    if not _link(raw.get("url")):
        return None
    return {
        "name": _text(raw.get("name")) or name,
        "link": _link(raw.get("url")),
        "poster": _link(raw.get("poster_url")),
        "width": to_int(raw.get("width")),
        "height": to_int(raw.get("height")),
        "aspect": _text(raw.get("aspect")),
        "container": _text(raw.get("container")),
        "content_type": _text(raw.get("content_type")),
        "duration_seconds": _seconds(raw.get("duration")),
        "bit_rate_kbps": to_int(raw.get("bit_rate")),
        "file_size_bytes": to_int(raw.get("file_size")),
    }


def _video(raw):
    """The recipe's or compilation's video, or None when it has none."""
    link = _link(raw.get("video_url"))
    hls = _link(raw.get("video_hls_url"))
    renditions = [r for r in (_rendition(name, node) for name, node in as_dict(raw.get("video_urls")).items()) if r]
    if not (link or hls or renditions):
        return None
    return {
        "id": to_int(raw.get("video_id")),
        "link": link,
        "hls_link": hls,
        "duration_seconds": _seconds(raw.get("video_duration")),
        "type": _text(raw.get("video_type")),
        "is_licensed": bool_or_none(raw.get("is_licensed_video")),
        "renditions": renditions,
    }


def _credit(node):
    """The byline of a record: {byline, role, type, names}. The site answers an
    empty text for some recipes and an object for others."""
    node = as_dict(node)
    names = [n for n in (_text(n) for n in as_list(node.get("names"))) if n]
    byline = _text(node.get("byline"))
    role = _text(node.get("role"))
    if not (names or byline or role):
        return None
    return {"byline": byline, "role": role, "type": _text(node.get("type")), "names": names}


def _credit_brand(node):
    node = as_dict(node)
    if node.get("type") != "brand":
        return None
    return _brand({"id": node.get("id"), "name": node.get("byline") or g(node, "names", 0),
                   "slug": node.get("slug"), "image": node.get("thumbnail_url")})


def _seo_values(node, name):
    return [v for v in (_text(g(t, "value")) for t in as_list(node) if g(t, "name") == name) if v]


def _named_link(node, link_of):
    """{name, slug} -> {name, slug, link}, or None."""
    node = as_dict(node)
    slug = _text(node.get("slug"))
    if not (slug or _text(node.get("name"))):
        return None
    return {"name": _text(node.get("name")), "slug": slug, "link": link_of(slug)}


def _show(node):
    node = as_dict(node)
    if not _text(node.get("name")):
        return None
    return {"id": to_int(node.get("id")), "name": _text(node.get("name"))}


def _tips_summary(node):
    node = as_dict(node)
    text = _prose(node.get("content"))
    if not text:
        return None
    return {"header": _text(node.get("header")), "byline": _text(node.get("by_line")), "text": text}


def _clip(node):
    """Where a recipe sits inside its compilation's video, in seconds."""
    node = as_dict(node)
    if not node.get("status"):
        return None
    start, end = number(g(node, "time_range", "start_time")), number(g(node, "time_range", "end_time"))
    if start is None and end is None:
        return None
    return {"start_seconds": start, "end_seconds": end}


def _record_base(raw, kind, link):
    return {
        "id": to_int(raw.get("id")),
        "name": _text(raw.get("name")),
        "slug": _text(raw.get("slug")),
        "link": link,
        "type": kind,
        "description": _prose(raw.get("description")),
        "description_links": _links_in(raw.get("description") if isinstance(raw.get("description"), str) else ""),
        "image": _link(raw.get("thumbnail_url")),
        "image_alt": _text(raw.get("thumbnail_alt_text")),
        "beauty_image": _link(raw.get("beauty_url")),
        "aspect_ratio": _text(raw.get("aspect_ratio")),
    }


def _record_meta(raw):
    return {
        "show": _show(raw.get("show")),
        "keywords": _keywords(raw.get("keywords")),
        "language": _text(raw.get("language")),
        "country": _text(raw.get("country")),
        "created_at": epoch_utc(raw.get("created_at")),
        "approved_at": epoch_utc(raw.get("approved_at")),
        "updated_at": epoch_utc(raw.get("updated_at")),
    }


def parse_recipe(raw, private=False):
    """The recipe call's answer (or the page's copy of it) -> the record."""
    raw = as_dict(raw)
    slug = _text(raw.get("slug"))
    seo_tags = raw.get("seo_tags")
    thumbnails = _thumbnails(raw)
    video = _video(raw)
    non_video = as_dict(raw.get("non_video_recipe"))
    categories = _seo_values(seo_tags, "recipeCategory")
    cuisines = _seo_values(seo_tags, "recipeCuisine")
    return {
        **_record_base(raw, "recipe", refs.recipe_link(slug)),
        "thumbnails": thumbnails,
        "seo_title": _text(raw.get("seo_title")),
        "servings": to_int(raw.get("num_servings")),
        "servings_noun": _text(raw.get("servings_text")),
        "times": _times(raw.get("times")),
        "category": categories[0] if categories else None,
        "cuisine": cuisines[0] if cuisines else None,
        "tools": _seo_values(seo_tags, "tool"),
        "rating": _rating(raw.get("ratings")),
        "nutrition": _nutrition(raw.get("nutrition")),
        "ingredient_sections": _ingredient_sections(raw.get("ingredient_sections")),
        "instructions": _instructions(raw.get("instructions")),
        "tips_summary": _tips_summary(raw.get("tips_summary")),
        "has_video": video is not None,
        "video": video,
        "compilation_clip": _clip(raw.get("compilation_child")),
        "media_type": _text(non_video.get("type")) if non_video.get("status") else ("video" if video else None),
        "credit": _credit(raw.get("credits")),
        "brand": _credit_brand(raw.get("credits")),
        "featured_in": _named_link(raw.get("featured_in"), refs.compilation_link),
        "inspired_by": ({"host": _text(g(raw, "inspired_by", "host")), "link": _link(g(raw, "inspired_by", "url"))}
                        if _link(g(raw, "inspired_by", "url")) else None),
        "tags": _tags(raw.get("tags")),
        "breadcrumb_tag_ids": [i for i in (to_int(p) for p in str(raw.get("seo_path") or "").split(","))
                               if i is not None],
        "linked_recipes": parse_rows(raw.get("linked_recipes"), private),
        "more_recipes": [{"name": _text(name), "results": parse_rows(rows, private)}
                         for name, rows in as_dict(raw.get("recirc_feeds")).items() if as_list(rows)],
        "is_community": bool_or_none(raw.get("is_community")),
        "is_sponsored": bool_or_none(raw.get("is_sponsored_recipe")),
        "is_shoppable": bool_or_none(raw.get("is_shoppable")),
        "is_app_only": bool_or_none(raw.get("is_app_only")),
        "has_tips_and_ratings": bool_or_none(raw.get("tips_and_ratings_enabled")),
        **_record_meta(raw),
    }


# ---- tips ----------------------------------------------------------------------------

def _photo(node):
    """A tip's photo: an object with its size on the tips call, a bare link on the home page."""
    if isinstance(node, str):
        return {"link": _link(node), "width": None, "height": None} if _link(node) else None
    node = as_dict(node)
    if not _link(node.get("url")):
        return None
    return {"link": _link(node.get("url")), "width": to_int(node.get("width")), "height": to_int(node.get("height"))}


def parse_tip(raw):
    raw = as_dict(raw)
    return {
        "id": to_int(raw.get("tip_id")),
        "text": _prose(raw.get("tip_body")),
        "author": {"name": _text(raw.get("author")), "avatar": _link(raw.get("author_avatar_url"))},
        "photo": _photo(raw.get("tip_photo")),
        "upvotes": to_int(raw.get("upvotes_total")),
        "updated_at": epoch_utc(raw.get("updated_at")),
    }


def parse_tips(payload):
    """The tips call -> {count, tips}."""
    payload = as_dict(payload)
    return {
        "count": count(payload.get("tips_count")) or 0,
        "tips": [parse_tip(t) for t in as_list(payload.get("tips")) if isinstance(t, dict)],
    }


# ---- suggestions, trending, carousels ------------------------------------------------

def parse_suggestions(payload):
    """The suggest call's list -> [{text, search_value, type}]."""
    rows = []
    for raw in as_list(payload):
        text = _text(g(raw, "display"))
        if text:
            rows.append({"text": text, "search_value": _text(g(raw, "search_value")) or text,
                         "type": _text(g(raw, "type"))})
    return rows


def parse_popular(payload, private=False):
    """The carousels answer -> the rows of its "Top" carousel."""
    return parse_rows(g(payload, "popular", "items"), private)


def parse_collections(payload, private=False):
    """The carousels answer -> its rotating collections ("Winter Warm Ups"...)."""
    out = []
    for raw in as_list(as_dict(payload).get("assorted")):
        rows = parse_rows(g(raw, "items"), private)
        if rows:
            out.append({"name": _text(g(raw, "name")), "category": _text(g(raw, "category")), "results": rows})
    return out


# ---- tag and ingredient feeds --------------------------------------------------------

def parse_feed_tag(node):
    """The tag record a tag feed carries, or None (an ingredient feed has none)."""
    node = as_dict(node)
    name = _text(node.get("name"))
    if not name:
        return None
    return {
        "id": to_int(node.get("id")),
        "name": name,
        "display_name": _text(node.get("display_name")),
        "type": _text(node.get("tag_type_name")),
        "link": refs.tag_link(name),
        "created_at": epoch_utc(node.get("created_at")),
        "updated_at": epoch_utc(node.get("updated_at")),
    }


def parse_feed(payload, private=False):
    """A feed-page answer -> {title, description, tag, count, results}."""
    payload = as_dict(payload)
    return {
        "title": _text(payload.get("title")),
        "description": _prose(payload.get("seo_description")),
        "tag": parse_feed_tag(payload.get("tag")),
        "count": list_count(payload),
        "results": parse_rows(payload.get("items"), private),
    }


def _tag_ref(node):
    name = _text(g(node, "name"))
    if not name:
        return None
    return {"id": to_int(g(node, "id")), "name": name, "display_name": _text(g(node, "display_name")),
            "link": refs.tag_link(name)}


def parse_tag_neighbors(payload):
    """A tag's neighbours -> {parent, children}; a tag outside the tree has neither."""
    payload = as_dict(payload)
    return {
        "parent": _tag_ref(payload.get("parent")),
        "children": [t for t in (_tag_ref(c) for c in as_list(payload.get("children"))) if t],
    }


def parse_ingredients(payload):
    """The A-Z index -> a flat list in the site's order: [{name, slug, link, letter, description}]."""
    rows = []
    for letter, items in as_dict(payload).items():
        for raw in as_list(items):
            # The site's own link names the slug its ingredient page is under
            # ("/ingredient/jalapeno", where `slug` and `key` say "jalapeño").
            loc = _INGREDIENT_LOC_RE.match(_text(g(raw, "loc")) or "")
            slug = (loc.group(1) if loc else None) or _text(g(raw, "slug")) or _text(g(raw, "key"))
            if not slug:
                continue
            rows.append({
                "name": _text(g(raw, "title")),
                "slug": slug,
                "link": refs.ingredient_link(slug),
                "letter": _text(letter),
                "description": _prose(g(raw, "seo_description")),
            })
    return rows


# ---- compilations --------------------------------------------------------------------

def parse_compilation(raw, private=False):
    """The compilation call's answer -> the record with its recipes."""
    raw = as_dict(raw)
    slug = _text(raw.get("slug"))
    recipes = parse_rows(g(raw, "recipes", "items"), private)
    video = _video(raw)
    return {
        **_record_base(raw, "compilation", refs.compilation_link(slug)),
        "has_video": video is not None,
        "video": video,
        "credit": _credit(raw.get("credits")),
        "tags": _tags(raw.get("tags")),
        "recipes_count": count(g(raw, "recipes", "count")) or len(recipes),
        "recipes": recipes,
        **_record_meta(raw),
    }


# ---- articles ------------------------------------------------------------------------

def _links_in(*fragments):
    """Every link of some HTML fragments -> [{text, link}], repeats dropped."""
    links, seen = [], set()
    for fragment in fragments:
        for href, inner in _HREF_RE.findall(fragment or ""):
            href = html_lib.unescape(href).strip()
            if not href.startswith(("http://", "https://")) or href in seen:
                continue
            seen.add(href)
            links.append({"text": plain(inner), "link": href})
    return links


def _block_image(raw):
    """The largest copy of a block's picture: {link, width, height, alt}."""
    raw = as_dict(raw)
    images = as_dict(raw.get("images"))
    node = as_dict(images.get("original") or images.get("wide") or images.get("standard") or images.get("mobile"))
    if not _link(node.get("url")):
        return None
    return {"link": _link(node.get("url")), "width": to_int(node.get("width")), "height": to_int(node.get("height")),
            "alt": _text(raw.get("alt_text"))}


def parse_article_block(raw):
    """One block of an article (the site calls them sub-buzzes): a heading,
    its text, the pictures and the links it points to."""
    raw = as_dict(raw)
    header, description, attribution = raw.get("header"), raw.get("description"), raw.get("attribution")
    images = [_block_image(raw)] if raw.get("images") else []
    images += [_block_image(p) for p in as_list(raw.get("photo_set_collection"))]
    return {
        "id": to_int(raw.get("id")),
        "type": _text(raw.get("form")),
        "number": to_int(raw.get("number")),
        "heading": plain(header) if isinstance(header, str) else None,
        "text": html_to_text(description) if isinstance(description, str) else None,
        "source": plain(attribution) if isinstance(attribution, str) else None,
        "images": [i for i in images if i],
        "links": _links_in(header if isinstance(header, str) else "",
                           description if isinstance(description, str) else "",
                           attribution if isinstance(attribution, str) else ""),
    }


def _article_author(raw, private=False):
    """A byline as the article page shows it: the name, the picture and the
    author's page. `private` adds what only the page's data carries (bio,
    email and social profiles)."""
    raw = as_dict(raw)
    username = _text(raw.get("username"))
    author = {
        "id": to_int(raw.get("id")),
        "name": _text(raw.get("display_name")),
        "username": username,
        "title": _text(raw.get("title")),
        "avatar": _link(raw.get("avatar")),
        "link": f"https://www.buzzfeed.com/{username}" if username else None,
    }
    if private:
        author.update({
            "bio": _prose(raw.get("bio")),
            "email": _text(raw.get("email")),
            "facebook": _link(raw.get("facebook_page_url")),
            "twitter": _link(raw.get("twitter_page_url")),
        })
    return author


def _article_images(node):
    """The article's pictures by the site's own size names."""
    node = as_dict(node)
    return {name: _link(node.get(name)) for name in ("small", "standard", "big", "dblbig", "wide", "dblwide", "square")
            if _link(node.get(name))}


def parse_article(payload, private=False):
    """The article call's answer -> the record with its blocks."""
    raw = as_dict(as_dict(payload).get("article"))
    username = _text(raw.get("username"))
    slug = _text(raw.get("uri")) or _text(raw.get("slug"))
    path = f"{username}/{slug}" if username and slug else None
    blocks = [parse_article_block(b) for b in as_list(raw.get("sub_buzzes")) if isinstance(b, dict)]
    images = _article_images(raw.get("images"))
    return {
        "id": to_int(raw.get("id")),
        "title": _text(raw.get("title")),
        "slug": path,
        "link": _link(raw.get("canonical_url")) or refs.article_link(path),
        "type": "article",
        "description": plain(raw.get("description")) if isinstance(raw.get("description"), str) else None,
        "seo_title": _text(raw.get("seo_title")),
        "image": _link(raw.get("picture")) or _link(raw.get("thumbnail_url")),
        "image_alt": _text(raw.get("pictureAlt")),
        "images": images or None,
        "authors": [_article_author(b, private) for b in as_list(raw.get("bylines")) if isinstance(b, dict)],
        "category": _text(raw.get("category")),
        "section": _text(g(raw, "classification", "section")),
        "edition": _text(g(raw, "classification", "edition")),
        "format": _text(g(raw, "format", "page_type")),
        "tags": [t for t in _keywords(raw.get("tags")) if not t.startswith("--")],
        "block_count": len(blocks),
        "blocks": blocks,
        "is_sponsored": bool_or_none(raw.get("isAd")),
        "is_quiz": bool_or_none(raw.get("is_quiz")),
        "language": _text(raw.get("language")),
        "published_at": epoch_utc(to_int(raw.get("published"))),
        "updated_at": epoch_utc(to_int(raw.get("edit_updated")) or to_int(raw.get("last_updated"))),
    }


# ---- home ----------------------------------------------------------------------------

def _home_tip(raw):
    raw = as_dict(raw)
    slug = _text(raw.get("recipe_slug"))
    return {
        "text": _prose(raw.get("tip_body")),
        "author": {"name": _text(raw.get("author")), "avatar": _link(raw.get("author_avatar_url"))},
        "photo": _photo(raw.get("tip_photo")),
        "recipe": {"id": to_int(raw.get("recipe_id")), "name": _text(raw.get("recipe_name")), "slug": slug,
                   "link": refs.recipe_link(slug)},
    }


def _home_video(raw):
    raw = as_dict(raw)
    return {
        "title": _text(raw.get("title")) or _text(raw.get("caption")) or _text(raw.get("show_name")),
        "image": _link(raw.get("thumbnail_url")),
        "video_id": to_int(raw.get("video_id")),
        "video_link": _link(g(raw, "video_urls", "large")) or _link(g(raw, "video_urls", "small")),
        "video_link_small": _link(g(raw, "video_urls", "small")),
        "youtube_link": _link(raw.get("youtube_url")) or _link(raw.get("show_youtube_url")),
    }


def parse_home(payload, private=False):
    """The home call -> its sections, each under the name the site gives it."""
    payload = as_dict(payload)

    def rows(name):
        return parse_rows(g(payload, name, "content"), private)

    featured = payload.get("featured_recipe")
    package = as_dict(payload.get("featured_package"))
    return {
        "featured_recipe": parse_row(featured, private) if isinstance(featured, dict) and featured.get("id") else None,
        "featured_package": ({"title": _text(package.get("title")), "link": refs.absolute_link(package.get("slug")),
                              "results": parse_rows(package.get("content"), private)} if package else None),
        "best_recipes": rows("best_recipes"),
        "recent_recipes": rows("recent_recipes"),
        "community_recipes": rows("community_recipes"),
        "featured_articles": rows("featured_articles"),
        "recent_articles": rows("recent_articles"),
        "more_articles": rows("more_articles"),
        "tips": [_home_tip(t) for t in as_list(g(payload, "tips", "content")) if isinstance(t, dict)],
        "shows": {"link": _link(g(payload, "shows", "url")),
                  "results": [_home_video(v) for v in as_list(g(payload, "shows", "content")) if isinstance(v, dict)]},
        "stories": {"link": _link(g(payload, "stories", "url")),
                    "results": [_home_video(v) for v in as_list(g(payload, "stories", "content")) if isinstance(v, dict)]},
    }


# ---- sitemap -------------------------------------------------------------------------

def _xml(block, tag):
    match = re.search(rf"<{tag}>(.*?)</{tag}>", block, re.S)
    if not match:
        return None
    value = match.group(1).strip()
    if value.startswith("<![CDATA["):
        value = value[9:-3]
    return clean(html_lib.unescape(value))


def parse_sitemap(text):
    """The sitemap -> one row per recipe or compilation link, in the
    file's order: [{link, slug, type, name, last_modified, image, video_link, tags}]."""
    rows = []
    for block in _URL_BLOCK_RE.findall(text or ""):
        link = _xml(block, "loc")
        match = re.match(r"^https://tasty\.co/(recipe|compilation)/([^/?#]+)/?$", link or "")
        if not match:
            continue
        tags = _xml(block, "video:tag")
        rows.append({
            "link": link,
            "slug": match.group(2),
            "type": match.group(1),
            "name": _xml(block, "image:title") or _xml(block, "video:title"),
            "last_modified": _xml(block, "lastmod"),
            "image": _link(_xml(block, "image:loc")) or _link(_xml(block, "video:thumbnail_loc")),
            "video_link": _link(_xml(block, "video:content_loc")),
            "tags": [t.strip() for t in tags.split(",") if t.strip()] if tags else [],
        })
    return rows
