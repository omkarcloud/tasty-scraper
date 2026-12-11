"""Offline tests for the /tasty/* request schemas and the reference
resolvers.

    python -m pytest tasty/test_schemas.py -q
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from schema_fields import load_query  # noqa: E402
from tasty import refs, schemas  # noqa: E402

RECIPE_LINK = "https://tasty.co/recipe/one-pot-garlic-parmesan-pasta"


def ok(schema, query):
    data, error = load_query(schema, query)
    assert error is None, error
    return data


def bad(schema, query, field):
    data, error = load_query(schema, query)
    assert data is None
    assert field in error["errors"], error
    return " ".join(error["errors"][field])


# ---- refs ----------------------------------------------------------------------------

@pytest.mark.parametrize("value, expected", [
    ("one-pot-garlic-parmesan-pasta", "one-pot-garlic-parmesan-pasta"),
    (" One-Pot-Garlic-Parmesan-Pasta ", "one-pot-garlic-parmesan-pasta"),
    (RECIPE_LINK, "one-pot-garlic-parmesan-pasta"),
    (RECIPE_LINK + "/?utm=x#tips", "one-pot-garlic-parmesan-pasta"),
    ("tasty.co/recipe/5-roll-up-recipes", "5-roll-up-recipes"),
    ("www.tasty.co/recipe/a_b-c", "a_b-c"),
    ("//tasty.co/recipe/chicken-10-ways", "chicken-10-ways"),
    ("/recipe/chicken-10-ways", "chicken-10-ways"),
    ("http://www.tasty.co/recipe/chicken-10-ways", "chicken-10-ways"),
])
def test_resolve_recipe_slug(value, expected):
    assert refs.resolve_recipe_slug(value) == expected


@pytest.mark.parametrize("value", [
    "", "a b", "https://example.com/recipe/x", "https://tasty.co/compilation/x", "https://tasty.co/recipe/",
    "https://tasty.co/recipe/a/b", "https://tasty.co/", "x" * 161, "-abc", "a/b", "https://nottasty.co/recipe/x",
])
def test_resolve_recipe_slug_rejects(value):
    with pytest.raises(ValueError) as e:
        refs.resolve_recipe_slug(value)
    assert "tasty.co" in str(e.value)


def test_resolve_recipe_slug_refuses_an_id_with_the_reason():
    with pytest.raises(ValueError) as e:
        refs.resolve_recipe_slug("2932")
    assert "no recipe lookup by numeric id" in str(e.value) and "slug" in str(e.value)


def test_resolve_recipe_takes_id_slug_or_link():
    assert refs.resolve_recipe("2932") == {"id": 2932}
    assert refs.resolve_recipe(" 30 ") == {"id": 30}
    assert refs.resolve_recipe("one-pot-garlic-parmesan-pasta") == {"slug": "one-pot-garlic-parmesan-pasta"}
    assert refs.resolve_recipe(RECIPE_LINK) == {"slug": "one-pot-garlic-parmesan-pasta"}
    for value in ("", "a b", "https://example.com/recipe/x", "x" * 161):
        with pytest.raises(ValueError) as e:
            refs.resolve_recipe(value)
        assert "recipe id (2932)" in str(e.value)


def test_resolve_compilation():
    assert refs.resolve_compilation("cheese-the-pain-away") == "cheese-the-pain-away"
    assert refs.resolve_compilation("https://tasty.co/compilation/cheese-the-pain-away") == "cheese-the-pain-away"
    for value in ("", RECIPE_LINK, "a b", "https://example.com/compilation/x"):
        with pytest.raises(ValueError):
            refs.resolve_compilation(value)


def test_resolve_article():
    path = "jesseszewczyk/easy-make-ahead-work-lunches"
    assert refs.resolve_article(path) == path
    assert refs.resolve_article(f"https://tasty.co/article/{path}") == path
    assert refs.resolve_article(f"https://tasty.co/article/{path}/?x=1") == path
    assert refs.resolve_article("emilyhunt_/Cozy-Winter-Soup-Recipes") == "emilyhunt_/cozy-winter-soup-recipes"
    for value in ("", "easy-make-ahead-work-lunches", "a/b/c", RECIPE_LINK, "https://tasty.co/article/jesseszewczyk",
                  "https://www.buzzfeed.com/article/a/b"):
        with pytest.raises(ValueError) as e:
            refs.resolve_article(value)
        assert "tasty.co" in str(e.value)


@pytest.mark.parametrize("value, expected", [
    ("dinner", "dinner"),
    ("Dinner", "dinner"),
    ("Under 30 Minutes", "under_30_minutes"),
    ("5_ingredients_or_less", "5_ingredients_or_less"),
    ("tasty-ewd-healthy", "tasty-ewd-healthy"),
    ("https://tasty.co/tag/under_30_minutes", "under_30_minutes"),
    ("/tag/weeknight", "weeknight"),
])
def test_resolve_tag(value, expected):
    assert refs.resolve_tag(value) == expected


def test_resolve_tag_rejects():
    for value in ("", "a,b", "https://tasty.co/ingredient/salmon", "https://tasty.co/tag/", "x" * 81, "dinner!"):
        with pytest.raises(ValueError) as e:
            refs.resolve_tag(value)
        assert "tag name" in str(e.value)


def test_resolve_tags():
    assert refs.resolve_tags("vegetarian, Under 30 Minutes,vegetarian,,") == ["vegetarian", "under_30_minutes"]
    assert refs.resolve_tags("https://tasty.co/tag/italian") == ["italian"]
    with pytest.raises(ValueError):
        refs.resolve_tags(" , ")
    with pytest.raises(ValueError) as e:
        refs.resolve_tags("a,b,c,d,e,f")
    assert "At most 5" in str(e.value)


def test_resolve_ingredient():
    assert refs.resolve_ingredient("salmon") == "salmon"
    assert refs.resolve_ingredient("All purpose flour") == "all-purpose-flour"
    assert refs.resolve_ingredient("https://tasty.co/ingredient/all-purpose-flour") == "all-purpose-flour"
    for value in ("", "https://tasty.co/tag/dinner", "a/b"):
        with pytest.raises(ValueError):
            refs.resolve_ingredient(value)


def test_links():
    assert refs.recipe_link("a-b") == "https://tasty.co/recipe/a-b"
    assert refs.row_link("compilation", "c") == "https://tasty.co/compilation/c"
    assert refs.row_link("article", "me/x") == "https://tasty.co/article/me/x"
    assert refs.row_link("recipe", None) is None
    assert refs.absolute_link("/feature/easy-weeknight-dinners") == "https://tasty.co/feature/easy-weeknight-dinners"
    assert refs.absolute_link("https://thomas.tasty.co/") == "https://thomas.tasty.co/"
    assert refs.absolute_link("") is None


# ---- recipes/search ------------------------------------------------------------------

def test_search_defaults():
    assert ok(schemas.RecipesSearchSchema, {}) == {"query": None, "tags": None, "sort": "popular", "page": 1}
    data = ok(schemas.RecipesSearchSchema, {"query": "  one   pot pasta ", "tags": "Vegetarian, under_30_minutes",
                                           "sort": "LATEST", "page": "3"})
    assert data == {"query": "one pot pasta", "tags": ["vegetarian", "under_30_minutes"], "sort": "latest", "page": 3}
    assert ok(schemas.RecipesSearchSchema, {"sort": "", "query": ""})["sort"] == "popular"
    assert ok(schemas.RecipesSearchSchema, {"sort": "oldest"})["sort"] == "oldest"


def test_search_rejects():
    assert "popular, latest, oldest" in bad(schemas.RecipesSearchSchema, {"sort": "price"}, "sort")
    assert "At most 5" in bad(schemas.RecipesSearchSchema, {"tags": "a,b,c,d,e,f"}, "tags")
    assert "tag name" in bad(schemas.RecipesSearchSchema, {"tags": "dinner!"}, "tags")
    bad(schemas.RecipesSearchSchema, {"query": "x" * 101}, "query")
    bad(schemas.RecipesSearchSchema, {"page": "0"}, "page")
    bad(schemas.RecipesSearchSchema, {"page": "501"}, "page")
    assert ok(schemas.RecipesSearchSchema, {"page": "500"})["page"] == 500
    bad(schemas.RecipesSearchSchema, {"limit": "5"}, "limit")       # an unknown param is refused


# ---- the recipe endpoints ------------------------------------------------------------

def test_recipe_details():
    assert ok(schemas.RecipeDetailsSchema, {"recipe": RECIPE_LINK}) == {"recipe": "one-pot-garlic-parmesan-pasta"}
    assert "Missing" in bad(schemas.RecipeDetailsSchema, {}, "recipe")
    assert "no recipe lookup by numeric id" in bad(schemas.RecipeDetailsSchema, {"recipe": "2932"}, "recipe")
    assert "tasty.co recipe link" in bad(schemas.RecipeDetailsSchema, {"recipe": "https://example.com/x"}, "recipe")


def test_recipe_tips():
    assert ok(schemas.RecipeTipsSchema, {"recipe": "2932"}) == {"recipe": {"id": 2932}, "sort": "most_helpful",
                                                              "page": 1}
    data = ok(schemas.RecipeTipsSchema, {"recipe": RECIPE_LINK, "sort": "newest", "page": "2"})
    assert data == {"recipe": {"slug": "one-pot-garlic-parmesan-pasta"}, "sort": "newest", "page": 2}
    assert "most_helpful, newest" in bad(schemas.RecipeTipsSchema, {"recipe": "2932", "sort": "oldest"}, "sort")
    bad(schemas.RecipeTipsSchema, {"recipe": "2932", "page": "1001"}, "page")
    bad(schemas.RecipeTipsSchema, {"sort": "newest"}, "recipe")


def test_recipe_similar():
    assert ok(schemas.RecipeSimilarSchema, {"recipe": "2932"}) == {"recipe": {"id": 2932}}
    assert "recipe id (2932)" in bad(schemas.RecipeSimilarSchema, {"recipe": "a b"}, "recipe")


def test_latest_trending_suggestions():
    assert ok(schemas.RecipesLatestSchema, {}) == {"type": "all", "page": 1}
    assert ok(schemas.RecipesLatestSchema, {"type": "Community", "page": "4"}) == {"type": "community", "page": 4}
    assert "all, community" in bad(schemas.RecipesLatestSchema, {"type": "brand"}, "type")
    assert ok(schemas.RecipesTrendingSchema, {}) == {}
    bad(schemas.RecipesTrendingSchema, {"size": "9"}, "size")
    assert ok(schemas.SearchSuggestionsSchema, {"query": " chick "}) == {"query": "chick"}
    bad(schemas.SearchSuggestionsSchema, {}, "query")
    bad(schemas.SearchSuggestionsSchema, {"query": "  "}, "query")
    bad(schemas.SearchSuggestionsSchema, {"query": "x" * 101}, "query")


# ---- tags, ingredients ---------------------------------------------------------------

def test_tags_and_ingredients():
    assert ok(schemas.TagsListSchema, {}) == {}
    assert ok(schemas.TagRecipesSchema, {"tag": "Under 30 Minutes"}) == {"tag": "under_30_minutes", "page": 1}
    assert ok(schemas.TagRecipesSchema, {"tag": "https://tasty.co/tag/dinner", "page": "9"}) == {"tag": "dinner",
                                                                                               "page": 9}
    assert "tag name" in bad(schemas.TagRecipesSchema, {"tag": "https://tasty.co/recipe/x"}, "tag")
    bad(schemas.TagRecipesSchema, {}, "tag")
    assert ok(schemas.IngredientsListSchema, {}) == {}
    assert ok(schemas.IngredientRecipesSchema, {"ingredient": "Salmon"}) == {"ingredient": "salmon", "page": 1}
    assert "ingredient slug" in bad(schemas.IngredientRecipesSchema, {"ingredient": "a/b"}, "ingredient")


# ---- compilations, articles, home, sitemap -------------------------------------------

def test_compilation_article_home():
    assert ok(schemas.CompilationDetailsSchema, {"compilation": "https://tasty.co/compilation/chicken-10-ways"}) == {
        "compilation": "chicken-10-ways"}
    assert "compilation slug" in bad(schemas.CompilationDetailsSchema, {"compilation": RECIPE_LINK}, "compilation")
    assert ok(schemas.ArticlesListSchema, {}) == {"page": 1}
    bad(schemas.ArticlesListSchema, {"page": "101"}, "page")
    assert ok(schemas.ArticleDetailsSchema, {"article": "https://tasty.co/article/marietelling/baking-hacks"}) == {
        "article": "marietelling/baking-hacks"}
    assert "author" in bad(schemas.ArticleDetailsSchema, {"article": "baking-hacks"}, "article")
    assert ok(schemas.HomeSchema, {}) == {}


def test_sitemap_links():
    assert ok(schemas.SitemapLinksSchema, {}) == {"type": "all", "page": 1, "limit": 100}
    assert ok(schemas.SitemapLinksSchema, {"type": "Recipes", "page": "2", "limit": "1000"}) == {
        "type": "recipes", "page": 2, "limit": 1000}
    assert "all, recipes, compilations" in bad(schemas.SitemapLinksSchema, {"type": "tags"}, "type")
    bad(schemas.SitemapLinksSchema, {"limit": "1001"}, "limit")
    bad(schemas.SitemapLinksSchema, {"limit": "0"}, "limit")


def test_every_field_has_a_description():
    for name in dir(schemas):
        cls = getattr(schemas, name)
        if isinstance(cls, type) and issubclass(cls, schemas.BaseSchema) and cls is not schemas.BaseSchema:
            for field_name, field in cls().fields.items():
                assert field.metadata.get("description"), f"{name}.{field_name} has no description"
