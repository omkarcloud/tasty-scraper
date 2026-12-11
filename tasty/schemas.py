"""Marshmallow request schemas for every /tasty/* route.

ONE param per input (never a sibling `url` / `id` pair):

    recipe       a recipe slug (one-pot-garlic-parmesan-pasta) OR a tasty.co
                 recipe link; recipes/tips and recipes/similar also take
                 the numeric recipe id (2932)
    compilation  a compilation slug OR a tasty.co compilation link
    article      <author>/<slug> OR a tasty.co article link
    tag          a tag name (dinner, under_30_minutes) OR a tasty.co tag link
    tags         up to 5 tag names, comma-separated (all must match)
    ingredient   an ingredient slug (salmon) OR a tasty.co ingredient link

Lists are served 20 rows a page, the site's own page size (tips: 12, the
only size the site's tips call serves).
"""
from schema_fields import BaseSchema, ChoiceField, LimitField, PageField, QueryField, RefField
from scraper_utils.schema import max_length as _max_length
from tasty import refs

MAX_QUERY_LENGTH = 100
MAX_LIST_PAGE = refs.MAX_OFFSET // refs.PAGE_SIZE      # 500: the site refuses from + size above 10,000
MAX_TIPS_PAGE = 1000                                    # 12,000 tips; the most-tipped recipe seen has 2,758
MAX_ARTICLES_PAGE = 100                                 # the site keeps its newest 400 articles (20 pages)
MAX_SITEMAP_PAGE = 10000
MAX_SITEMAP_LIMIT = 1000


class RecipeSlugField(RefField):
    resolver = staticmethod(refs.resolve_recipe_slug)


class RecipeRefField(RefField):
    resolver = staticmethod(refs.resolve_recipe)


class CompilationRefField(RefField):
    resolver = staticmethod(refs.resolve_compilation)


class ArticleRefField(RefField):
    resolver = staticmethod(refs.resolve_article)


class TagRefField(RefField):
    resolver = staticmethod(refs.resolve_tag)


class TagsRefField(RefField):
    """'vegetarian, Under 30 Minutes' -> ['vegetarian', 'under_30_minutes']."""
    resolver = staticmethod(refs.resolve_tags)


class IngredientRefField(RefField):
    resolver = staticmethod(refs.resolve_ingredient)


class DefaultedChoice(ChoiceField):
    """A choice whose empty value means its default, as a missing one does
    (StrippedString hands back None for `?sort=`)."""

    def _deserialize(self, value, attr, data, **kwargs):
        value = super()._deserialize(value, attr, data, **kwargs)
        if value is None and isinstance(self.load_default, str):
            return self.load_default
        return value


def _page_field(max_page=MAX_LIST_PAGE, rows=refs.PAGE_SIZE):
    return PageField(max_page=max_page, metadata={"description": f"page number, from 1 ({rows} rows a page)"})


# ---- recipes -------------------------------------------------------------------------

class RecipesSearchSchema(BaseSchema):
    query = QueryField(required=False, load_default=None, validate=_max_length(MAX_QUERY_LENGTH),
                       metadata={"description": "search words (chicken, one pot pasta); without it every recipe "
                                                "the tags select"})
    tags = TagsRefField(required=False, load_default=None,
                        metadata={"description": "up to 5 tag names, comma-separated; a recipe must carry all of "
                                                 "them (vegetarian,under_30_minutes). tags/list names the site's "
                                                 "filter tags"})
    sort = DefaultedChoice(list(refs.SEARCH_SORTS), load_default="popular",
                           metadata={"description": "popular (the site's own ranking, its first 500 rows), "
                                                    "latest or oldest (every match, by date)"})
    page = _page_field()


class RecipeDetailsSchema(BaseSchema):
    recipe = RecipeSlugField(metadata={"description": "recipe slug (one-pot-garlic-parmesan-pasta) or a tasty.co "
                                                      "recipe link"})


class RecipeTipsSchema(BaseSchema):
    recipe = RecipeRefField(metadata={"description": "recipe id (2932), recipe slug or a tasty.co recipe link"})
    sort = DefaultedChoice(list(refs.TIPS_SORTS), load_default="most_helpful",
                           metadata={"description": "most_helpful (most upvoted first) or newest"})
    page = _page_field(MAX_TIPS_PAGE, refs.TIPS_PAGE_SIZE)


class RecipeSimilarSchema(BaseSchema):
    recipe = RecipeRefField(metadata={"description": "recipe id (2932), recipe slug or a tasty.co recipe link"})


class RecipesLatestSchema(BaseSchema):
    type = DefaultedChoice(list(refs.LATEST_TYPES), load_default="all",
                           metadata={"description": "all (every new recipe) or community (recipes sent in by "
                                                    "members)"})
    page = _page_field()


class RecipesTrendingSchema(BaseSchema):
    pass


class SearchSuggestionsSchema(BaseSchema):
    query = QueryField(max_length=MAX_QUERY_LENGTH,
                       metadata={"description": "the start of a search word (chick, pas)"})


# ---- tags and ingredients ------------------------------------------------------------

class TagsListSchema(BaseSchema):
    pass


class TagRecipesSchema(BaseSchema):
    tag = TagRefField(metadata={"description": "tag name (dinner, under_30_minutes) or a tasty.co tag link"})
    page = _page_field()


class IngredientsListSchema(BaseSchema):
    pass


class IngredientRecipesSchema(BaseSchema):
    ingredient = IngredientRefField(metadata={"description": "ingredient slug (salmon, all-purpose-flour) or a "
                                                             "tasty.co ingredient link"})
    page = _page_field()


# ---- compilations, articles, home, sitemap -------------------------------------------

class CompilationDetailsSchema(BaseSchema):
    compilation = CompilationRefField(metadata={"description": "compilation slug (cheese-the-pain-away) or a "
                                                               "tasty.co compilation link"})


class ArticlesListSchema(BaseSchema):
    page = _page_field(MAX_ARTICLES_PAGE)


class ArticleDetailsSchema(BaseSchema):
    article = ArticleRefField(metadata={"description": "author/slug (jesseszewczyk/easy-make-ahead-work-lunches) "
                                                       "or a tasty.co article link"})


class HomeSchema(BaseSchema):
    pass


class SitemapLinksSchema(BaseSchema):
    type = DefaultedChoice(list(refs.SITEMAP_TYPES), load_default="all",
                           metadata={"description": "all (default), recipes or compilations"})
    page = PageField(max_page=MAX_SITEMAP_PAGE, metadata={"description": "page number, from 1"})
    limit = LimitField(default=100, max_size=MAX_SITEMAP_LIMIT,
                       metadata={"description": "links per page (default 100, up to 1,000)"})
