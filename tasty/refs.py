"""Reference resolvers, link builders and the choice tables for /tasty/*.

ONE param per input: every reference accepts the site's own key OR a
tasty.co link of the same record. Resolvers raise ValueError with a
user-facing message (RefField turns it into a 400).

Identifier shapes (tasty.co, 2026-12-10; the sitemap lists 8,347 recipes
and 2,822 compilations):
  * recipe       the slug, the last segment of /recipe/<slug>
                 (one-pot-garlic-parmesan-pasta). Every recipe also has a
                 numeric id (2932): the site's tips and related calls take
                 the id, its recipe call takes the slug only (recipe/2932
                 answers 404), and nothing maps an id back to a slug. So
                 recipes/details takes a slug or a link; recipes/tips and
                 recipes/similar take an id as well.
  * compilation  the slug of /compilation/<slug>; the compilation call
                 answers 404 for the numeric id.
  * article      <author>/<slug>, the two segments of
                 /article/<author>/<slug>.
  * tag          the tag's name, lower case with underscores
                 (under_30_minutes); /tag/<name>. The site matches it
                 case-sensitively ("Dinner" lists nothing).
  * ingredient   the slug of /ingredient/<slug> (all-purpose-flour).
"""
import re
from urllib.parse import unquote, urlparse

SITE = "https://tasty.co"
HOSTS = ("tasty.co",)

PAGE_SIZE = 20              # the site's own page size on every list
TIPS_PAGE_SIZE = 12         # the tips call serves 12 a page and reads no size
POPULAR_WINDOW = 500        # the site's default ranking holds 500 rows (see api.py)
MAX_OFFSET = 10000          # from + size above 10,000 answers HTTP 400 (2026-12-10)
MAX_SIMILAR = 15            # recipe/<id>/related/<n> answers 15 rows at most
MAX_SUGGESTIONS = 4         # the suggest call answers 4 at most
MAX_TAGS = 5                # tags of one search (all must match)

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,159}$")
ID_RE = re.compile(r"^[0-9]{1,9}$")
TAG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,79}$")
AUTHOR_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$")

# public sort -> the token the site's own search call sends (no token = its default ranking)
SEARCH_SORTS = {"popular": None, "latest": "created_at:desc", "oldest": "created_at:asc"}
# public sort -> the tips call's token (the page's "Most helpful" and "Newest")
TIPS_SORTS = {"most_helpful": "upvotes", "newest": "newest"}
# public type -> the credit_type the latest feed sends
LATEST_TYPES = {"all": "all", "community": "community_only"}
SITEMAP_TYPES = ("all", "recipes", "compilations")
FEED_TYPES = ("tag", "ingredient")

_RECIPE_HELP = ("Must be a recipe slug (one-pot-garlic-parmesan-pasta) or a tasty.co recipe link "
                "(https://tasty.co/recipe/one-pot-garlic-parmesan-pasta).")
_RECIPE_ID_HELP = ("Must be a recipe id (2932), a recipe slug (one-pot-garlic-parmesan-pasta) or a tasty.co "
                   "recipe link (https://tasty.co/recipe/one-pot-garlic-parmesan-pasta).")
_NO_ID_LOOKUP = ("The site has no recipe lookup by numeric id: pass the recipe's slug "
                 "(one-pot-garlic-parmesan-pasta) or its tasty.co link. Search rows carry both.")
_COMPILATION_HELP = ("Must be a compilation slug (cheese-the-pain-away) or a tasty.co compilation link "
                     "(https://tasty.co/compilation/cheese-the-pain-away).")
_ARTICLE_HELP = ("Must be <author>/<slug> (jesseszewczyk/easy-make-ahead-work-lunches) or a tasty.co article "
                 "link (https://tasty.co/article/jesseszewczyk/easy-make-ahead-work-lunches).")
_TAG_HELP = "Must be a tag name (dinner, under_30_minutes) or a tasty.co tag link (https://tasty.co/tag/dinner)."
_INGREDIENT_HELP = ("Must be an ingredient slug (salmon, all-purpose-flour) or a tasty.co ingredient link "
                    "(https://tasty.co/ingredient/salmon).")


# ---- links ---------------------------------------------------------------------------

def recipe_link(slug):
    return f"{SITE}/recipe/{slug}" if slug else None


def compilation_link(slug):
    return f"{SITE}/compilation/{slug}" if slug else None


def article_link(path):
    """'author/slug' -> the article's link."""
    return f"{SITE}/article/{path}" if path else None


def tag_link(name):
    return f"{SITE}/tag/{name}" if name else None


def ingredient_link(slug):
    return f"{SITE}/ingredient/{slug}" if slug else None


def brand_link(slug):
    return f"{SITE}/brand/{slug}" if slug else None


def absolute_link(path):
    """A site path ('/feature/x') -> its full link; a full link as it is."""
    if not isinstance(path, str) or not path.strip():
        return None
    path = path.strip()
    if path.startswith(("http://", "https://")):
        return path
    return SITE + (path if path.startswith("/") else "/" + path)


def row_link(kind, slug):
    """The link of a list row by its type: recipe, compilation or article."""
    if kind == "compilation":
        return compilation_link(slug)
    if kind == "article":
        return article_link(slug)
    return recipe_link(slug)


# ---- resolvers -----------------------------------------------------------------------

def _site_path(value, help_text):
    """The path of a tasty.co link or of a bare site path (None when the
    value is neither); a link to another host raises ValueError(help_text)."""
    if value.startswith("/") and not value.startswith("//"):
        return unquote(value.split("?", 1)[0].split("#", 1)[0])
    if not value.startswith(("http://", "https://", "//", "www.tasty.co/", "tasty.co/")):
        return None
    url = value
    if url.startswith("//"):
        url = "https:" + url
    elif not url.startswith("http"):
        url = "https://" + url
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if not any(host == h or host == "www." + h for h in HOSTS):
        raise ValueError(help_text)
    return unquote(parsed.path or "/")


def _segments(path, marker):
    """The path segments after /<marker>/ ('/recipe/a-b/' -> ['a-b']); []
    when the path is not under that marker."""
    parts = [p for p in path.split("/") if p]
    if len(parts) >= 2 and parts[0] == marker:
        return parts[1:]
    return []


def _slug(value, marker, help_text, pattern=SLUG_RE):
    value = (value or "").strip()
    path = _site_path(value, help_text)
    if path is not None:
        parts = _segments(path, marker)
        slug = parts[0].lower() if len(parts) == 1 else ""
    else:
        slug = value.lower()
    if not pattern.match(slug):
        raise ValueError(help_text)
    return slug


def resolve_recipe_slug(value):
    """Recipe slug or recipe link -> the slug. A bare number is refused
    with the reason: the site has no lookup by id."""
    if ID_RE.match((value or "").strip()):
        raise ValueError(_NO_ID_LOOKUP)
    return _slug(value, "recipe", _RECIPE_HELP)


def resolve_recipe(value):
    """Recipe id, slug or link -> {"id": 2932} or {"slug": "..."}."""
    text = (value or "").strip()
    if ID_RE.match(text):
        return {"id": int(text)}
    return {"slug": _slug(text, "recipe", _RECIPE_ID_HELP)}


def resolve_compilation(value):
    """Compilation slug or compilation link -> the slug."""
    return _slug(value, "compilation", _COMPILATION_HELP)


def resolve_ingredient(value):
    """Ingredient slug, name ('All purpose flour') or link -> the slug."""
    text = (value or "").strip()
    if _site_path(text, _INGREDIENT_HELP) is None:
        text = re.sub(r"\s+", "-", text)
    return _slug(text, "ingredient", _INGREDIENT_HELP)


def tag_name(value):
    """How the site writes a tag's name: lower case, spaces as underscores
    ('Under 30 Minutes' -> 'under_30_minutes'). ValueError when it cannot
    be a tag name."""
    name = re.sub(r"\s+", "_", (value or "").strip().lower())
    if not TAG_RE.match(name):
        raise ValueError(_TAG_HELP)
    return name


def resolve_tag(value):
    """Tag name or tag link -> the tag's name."""
    text = (value or "").strip()
    path = _site_path(text, _TAG_HELP)
    if path is not None:
        parts = _segments(path, "tag")
        if len(parts) != 1:
            raise ValueError(_TAG_HELP)
        text = parts[0]
    return tag_name(text)


def resolve_tags(value):
    """'vegetarian, Under 30 Minutes' -> ['vegetarian', 'under_30_minutes'],
    repeats dropped, at most MAX_TAGS."""
    names = []
    for raw in str(value or "").split(","):
        if not raw.strip():
            continue
        name = resolve_tag(raw)
        if name not in names:
            names.append(name)
    if not names:
        raise ValueError(_TAG_HELP)
    if len(names) > MAX_TAGS:
        raise ValueError(f"At most {MAX_TAGS} tags per search.")
    return names


def resolve_article(value):
    """'author/slug' or an article link -> 'author/slug'."""
    text = (value or "").strip()
    path = _site_path(text, _ARTICLE_HELP)
    if path is not None:
        parts = _segments(path, "article")
    else:
        parts = [p for p in text.split("/") if p]
    if len(parts) != 2 or not AUTHOR_RE.match(parts[0]) or not SLUG_RE.match(parts[1].lower()):
        raise ValueError(_ARTICLE_HELP)
    return f"{parts[0]}/{parts[1].lower()}"
