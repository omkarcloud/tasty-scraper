"""Offline tests for tasty/parsers.py against the raw captures in
fixtures/ (taken 2026-12-10, untrimmed; the three largest are packed with
gzip), plus the transport's reading of the site's error bodies and the
endpoint logic of tasty/api.py with the fetch layer replaced.

    python -m pytest tasty/test_parsers.py -q
"""
import gzip
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cache  # noqa: E402
from tasty import api, fetch, parsers, refs  # noqa: E402

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


def raw(name):
    path = os.path.join(FIXTURES, name)
    if os.path.exists(path + ".gz"):
        with gzip.open(path + ".gz", "rt", encoding="utf-8") as f:
            return f.read()
    with open(path, encoding="utf-8") as f:
        return f.read()


def load(name):
    return json.loads(raw(name))


def recipe(name, **kw):
    return parsers.parse_recipe(load(name), **kw)


ROW_KEYS = ["id", "name", "slug", "link", "type", "image", "image_alt", "thumbnails", "aspect_ratio", "times",
            "tags", "authors", "brand", "compilation_ids"]


# ---- search --------------------------------------------------------------------------

def test_search_page():
    answer = parsers.parse_search(load("search_chicken.json"))
    assert answer["count"] == 2596 and len(answer["results"]) == 20
    row = answer["results"][0]
    assert list(row) == ROW_KEYS
    assert row["id"] == 3383 and row["name"] == "Original Orange Chicken by Panda Express"
    assert row["slug"] == "original-orange-chicken-by-panda-express"
    assert row["link"] == "https://tasty.co/recipe/original-orange-chicken-by-panda-express"
    assert row["type"] == "recipe" and row["aspect_ratio"] == "1:1"
    assert row["image"] == "https://img.buzzfeed.com/thumbnailer-prod-us-east-1/video-api/assets/131902.jpg"
    assert row["image_alt"] is None
    assert row["thumbnails"]["small"].endswith("resize=300:*") and row["thumbnails"]["large"].endswith("resize=900:*")
    assert row["times"] == {"prep_minutes": 20, "cook_minutes": 15, "total_minutes": 65}
    assert row["tags"][:3] == ["north_american", "chinese", "comfort_food"]
    assert len(row["tags"]) == 28 and len(set(row["tags"])) == 28          # the raw row lists "chicken" twice
    assert row["authors"] == [{"name": "Pierce Abernathy", "type": "internal", "is_verified": False}]
    assert row["brand"] is None and row["compilation_ids"] == [2269, 3319, 3370]
    assert len({r["id"] for r in answer["results"]}) == 20


def test_search_filters():
    filters = parsers.parse_search(load("search_no_input.json"))["filters"]
    assert [g["name"] for g in filters] == ["dietary", "meal", "cooking_style", "occasion", "cuisine", "difficulty"]
    assert sum(len(g["tags"]) for g in filters) == 54
    assert filters[0]["tags"][0] == {"name": "alcohol_free", "display_name": "Alcohol-Free",
                                    "link": "https://tasty.co/tag/alcohol_free"}
    assert {"name": "under_30_minutes", "display_name": "Under 30 Minutes",
            "link": "https://tasty.co/tag/under_30_minutes"} in filters[5]["tags"]


def test_search_sorted_by_date_and_tags():
    latest = parsers.parse_search(load("search_chicken_latest.json"))
    assert latest["count"] == 1380                      # the word index's count, not the ranking's 2,596
    ids = [r["id"] for r in latest["results"]]
    assert ids == sorted(ids, reverse=True) and ids[0] == 9972
    tagged = parsers.parse_search(load("search_chicken_two_tags.json"))
    assert tagged["count"] == 354
    assert all({"vegetarian", "italian"} <= set(r["tags"]) for r in tagged["results"])


def test_search_rows_of_both_kinds_and_a_brand():
    rows = parsers.parse_search(load("search_with_compilations.json"))["results"]
    kinds = {r["type"] for r in rows}
    assert kinds == {"recipe", "compilation"}
    compilation = next(r for r in rows if r["type"] == "compilation")
    assert compilation["link"] == f"https://tasty.co/compilation/{compilation['slug']}"
    assert compilation["times"] == {"prep_minutes": None, "cook_minutes": None, "total_minutes": None}
    assert compilation["compilation_ids"] == []
    sponsored = next(r for r in parsers.parse_rows(load("latest.json")["items"]) if r["id"] == 9972)
    assert sponsored["brand"] == {
        "id": 166, "name": "Sprite", "slug": "sprite", "link": "https://tasty.co/brand/sprite",
        "image": "https://img.buzzfeed.com/tasty-app-user-assets-prod-us-east-1/recipes/"
                 "30100b518dd549fea80aa2a5b4ae8cba.png"}
    assert sponsored["authors"] == []                   # a brand credit is the brand, not a person


def test_search_empty_answers():
    for name in ("search_no_result.json", "search_past_end.json"):
        answer = parsers.parse_search(load(name))
        assert answer["results"] == []
    assert parsers.parse_search(load("search_no_result.json")) == {"count": 0, "results": [], "filters": []}
    assert parsers.parse_search(load("search_past_end.json"))["count"] == 1380
    nonsense = parsers.parse_search(load("search_nonsense_popular.json"))
    assert nonsense["count"] == 1738 and len(nonsense["results"]) == 20     # the ranking answers anything
    assert parsers.parse_search(None) == {"count": 0, "results": [], "filters": []}
    assert parsers.parse_search({"items": [None, "x", {}]})["results"][0]["id"] is None


def test_unshown_author_fields_are_off_unless_asked():
    items = load("latest_community.json")["items"]
    member = next(i for i in items if i["id"] == 8586)
    assert member["credits"][0]["user_id"] == 23874753          # the raw row carries them
    shown = parsers.parse_row(member)
    assert shown["authors"] == [{"name": "Melanie Flett", "type": "community", "is_verified": False}]
    private = parsers.parse_row(member, private=True)["authors"][0]
    assert private["user_id"] == 23874753 and private["image"].startswith("https://lh3.googleusercontent.com/")


def test_pagination_block():
    assert parsers.pagination(1, 20, 1380) == {"page": 1, "items_per_page": 20, "total_pages": 69,
                                               "total_count": 1380}
    assert parsers.pagination(3, 12, 0) == {"page": 3, "items_per_page": 12, "total_pages": 0, "total_count": 0}
    assert parsers.pagination(1, 20, None)["total_count"] == 0
    assert parsers.pagination(1, 20, 20)["total_pages"] == 1 and parsers.pagination(1, 20, 21)["total_pages"] == 2


# ---- one recipe ----------------------------------------------------------------------

def test_recipe_in_full():
    r = recipe("recipe_one_pot_garlic_parmesan_pasta.json")
    assert list(r)[:5] == ["id", "name", "slug", "link", "type"]
    assert r["id"] == 2932 and r["name"] == "One-Pot Garlic Parmesan Pasta"
    assert r["link"] == "https://tasty.co/recipe/one-pot-garlic-parmesan-pasta"
    assert r["description"].startswith("This delicious one-pot pasta dish") and "<" not in r["description"]
    assert r["servings"] == 4 and r["servings_noun"] == "servings"
    assert r["times"] == {"prep_minutes": 10, "cook_minutes": 22, "total_minutes": 32}
    assert r["category"] == "Meal" and r["cuisine"] is None and r["tools"] == ["Measuring Spoons"]
    assert r["rating"] == {"score_percent": 96, "positive_count": 15234, "negative_count": 780, "total_count": 16014}
    assert r["nutrition"] == {"calories": 283, "fat_grams": 5, "carbohydrates_grams": 49, "fiber_grams": 1,
                              "sugar_grams": 6, "protein_grams": 12, "updated_at": "2026-10-25T19:59:04Z"}
    assert r["credit"] is None and r["brand"] is None      # this recipe's credits are an empty text
    assert r["featured_in"] == {"name": "Cheese the Pain Away", "slug": "cheese-the-pain-away",
                                "link": "https://tasty.co/compilation/cheese-the-pain-away"}
    assert r["inspired_by"] == {"host": "damndelicious.net",
                                "link": "http://damndelicious.net/2014/10/11/one-pot-garlic-parmesan-pasta/"}
    assert r["keywords"] == ["tasty", "tasty_vegetarian"]
    assert r["breadcrumb_tag_ids"] == [8757513, 9295874, 64453]
    assert r["show"] == {"id": 17, "name": "Tasty"}
    assert r["language"] == "eng" and r["country"] == "US"
    assert r["created_at"] == "2017-10-30T16:28:45Z" and r["approved_at"] == "2017-10-31T14:39:00Z"
    assert r["updated_at"] == "2024-03-27T17:14:04Z"
    assert (r["is_community"], r["is_sponsored"], r["is_shoppable"], r["is_app_only"]) == (False, False, True, False)
    assert r["has_tips_and_ratings"] is True
    assert r["tips_summary"]["header"] == "Highlights" and r["tips_summary"]["byline"] == "Powered By Botatouille"
    assert r["tips_summary"]["text"].startswith("• Try using heavy cream") and "\n" in r["tips_summary"]["text"]
    assert r["linked_recipes"] == [] and r["more_recipes"] == []


def test_recipe_ingredients_and_steps():
    r = recipe("recipe_one_pot_garlic_parmesan_pasta.json")
    assert len(r["ingredient_sections"]) == 1 and r["ingredient_sections"][0]["name"] is None
    ingredients = r["ingredient_sections"][0]["ingredients"]
    assert len(ingredients) == 9
    assert ingredients[1] == {"name": "garlic", "quantity": "4", "unit": "cloves", "metric_quantity": None,
                              "metric_unit": None, "comment": "minced", "text": "4 cloves garlic, minced"}
    assert ingredients[2]["metric_quantity"] == 470 and ingredients[2]["metric_unit"] == "mL"
    assert ingredients[2]["text"] == "2 cups chicken broth (470 mL)"
    assert ingredients[5] == {"name": "salt", "quantity": None, "unit": None, "metric_quantity": None,
                              "metric_unit": None, "comment": "to taste", "text": "salt, to taste"}
    assert ingredients[7]["quantity"] == "¼"                 # a quantity stays as the page prints it
    steps = r["instructions"]
    assert [s["step"] for s in steps] == [1, 2, 3, 4, 5, 6]
    assert steps[0]["text"].startswith("Heat unsalted butter in a large skillet")
    assert steps[0]["video_start_seconds"] == 3.21 and steps[0]["video_end_seconds"] == 11.7
    sections = recipe("recipe_sponsored_by_brand.json")["ingredient_sections"]
    assert [s["name"] for s in sections] == ["Chicken pot pie filling", "Cornbread crust"]
    assert sections[0]["ingredients"][1]["text"] == "1 medium yellow onion, chopped"


def test_recipe_video_and_tags():
    r = recipe("recipe_one_pot_garlic_parmesan_pasta.json")
    assert r["has_video"] is True and r["media_type"] == "video"
    video = r["video"]
    assert video["id"] == 33267 and video["link"] == "https://vid.tasty.co/output/58958/mp4_640x640/1509380974"
    assert video["hls_link"].endswith(".m3u8") and video["duration_seconds"] == 64.324
    assert video["type"] == "imaVideo" and video["is_licensed"] is True
    assert [v["name"] for v in video["renditions"]] == ["mp4_640x640", "mp4_720x720"]
    assert video["renditions"][0] == {
        "name": "mp4_640x640", "link": "https://vid.tasty.co/output/58958/mp4_640x640/1509380974",
        "poster": "https://img.buzzfeed.com/video-transcoder-prod/output/58958/mp4_640x640/1509380974_00001.png",
        "width": 640, "height": 640, "aspect": "square", "container": "mp4", "content_type": "video/mp4",
        "duration_seconds": 64.324, "bit_rate_kbps": 6954, "file_size_bytes": 55909478}
    assert len(r["tags"]) == 30
    assert r["tags"][0] == {"id": 10742773, "name": "budget", "display_name": "Budget", "type": "cooking_style",
                            "root_type": "cooking_style", "parent_name": "cooking_style",
                            "link": "https://tasty.co/tag/budget"}


def test_recipe_sponsored_by_a_brand():
    r = recipe("recipe_sponsored_by_brand.json")
    assert r["id"] == 9972 and r["is_sponsored"] is True
    assert r["brand"] == {"id": 166, "name": "Sprite", "slug": "sprite", "link": "https://tasty.co/brand/sprite",
                          "image": "https://img.buzzfeed.com/tasty-app-user-assets-prod-us-east-1/recipes/"
                                   "30100b518dd549fea80aa2a5b4ae8cba.png"}
    assert r["credit"] == {"byline": "Sprite", "role": None, "type": "brand", "names": ["Sprite"]}
    assert r["cuisine"] == "North American" and r["tips_summary"] is None
    assert r["beauty_image"].startswith("https://img.buzzfeed.com/")
    assert r["seo_title"].startswith("Jalapeño Cornbread")
    assert r["instructions"][0]["video_start_seconds"] is None        # 0 = the step is not timed
    assert r["instructions"][0]["video_end_seconds"] is None
    assert len(r["video"]["renditions"]) == 1 and r["video"]["renditions"][0]["aspect"] == "portrait"


def test_recipe_from_the_community_without_video():
    r = recipe("recipe_community_no_video.json")
    assert r["id"] == 8589 and r["is_community"] is True
    assert r["description"] is None                           # the site sends an empty text
    assert r["has_video"] is False and r["video"] is None and r["media_type"] == "image"
    assert r["credit"] == {"byline": "Miriam Diamant", "role": "Community Member", "type": None,
                           "names": ["Miriam Diamant"]}
    assert r["keywords"] == [] and r["seo_title"] is None and r["featured_in"] is None
    assert r["rating"] == {"score_percent": 78, "positive_count": 34, "negative_count": 10, "total_count": 44}
    assert r["compilation_clip"] is None


def test_recipe_without_nutrition_and_a_compilation_clip():
    old = recipe("recipe_no_nutrition.json")
    assert old["id"] == 30 and old["nutrition"] is None
    assert old["credit"] == {"byline": None, "role": "Tasty Team", "type": None, "names": []}
    assert old["servings"] == 1 and old["servings_noun"] == "serving"
    assert old["tools"] == ["Dry Measuring Cups"] and old["cuisine"] == "Fusion"
    # the first step shown opens the video: it starts at 0, it is not a step without a start
    assert load("recipe_no_nutrition.json")["instructions"][2]["start_time"] == 0
    assert (old["instructions"][2]["video_start_seconds"], old["instructions"][2]["video_end_seconds"]) == (0, 8.317)
    assert (old["instructions"][0]["video_start_seconds"], old["instructions"][0]["video_end_seconds"]) == (None, None)
    clip = recipe("recipe_compilation_child.json")
    assert clip["compilation_clip"] == {"start_seconds": 37.15, "end_seconds": 78.25}
    assert clip["featured_in"]["slug"] == "3-course-chicken-dinner"


def test_recipe_tolerates_junk():
    empty = parsers.parse_recipe({})
    assert empty["id"] is None and empty["link"] is None and empty["rating"] is None and empty["video"] is None
    assert empty["ingredient_sections"] == [] and empty["instructions"] == [] and empty["tags"] == []
    assert parsers.parse_recipe(None)["name"] is None
    odd = parsers.parse_recipe({"credits": "", "ratings": {"count_total": 0}, "times": None, "seo_path": None,
                                "nutrition": {}, "video_urls": [], "tags": [None, {"name": ""}]})
    assert odd["credit"] is None and odd["rating"] is None and odd["nutrition"] is None and odd["tags"] == []


def test_recipe_page_carries_the_same_record():
    page = raw("recipe_page_one_pot_garlic_parmesan_pasta.html")
    assert parsers.recipe_from_page(page) == load("recipe_one_pot_garlic_parmesan_pasta.json")
    assert parsers.recipe_from_page(raw("recipe_page_not_found.html")) is None
    assert parsers.recipe_from_page("<html></html>") is None and parsers.recipe_from_page(None) is None
    assert parsers.recipe_from_page('<script id="__NEXT_DATA__" type="application/json">{broken</script>') is None


# ---- tips ----------------------------------------------------------------------------

def test_tips():
    answer = parsers.parse_tips(load("tips_2932.json"))
    assert answer["count"] == 2758 and len(answer["tips"]) == 12
    tip = answer["tips"][0]
    assert tip["id"] == 2550 and tip["upvotes"] == 4235 and tip["updated_at"] == "2018-06-21T23:35:41Z"
    assert tip["text"].startswith("hi i’m 11, interested in cooking")
    assert tip["author"] == {"name": "ciarabranigann", "avatar": "https://img.buzzfeed.com/"
                             "tasty-app-user-assets-prod-us-east-1/avatars/default/donut.png"}
    assert tip["photo"]["width"] == 960 and tip["photo"]["height"] == 1280
    assert tip["photo"]["link"].startswith("https://img.buzzfeed.com/tasty-app-user-assets-prod-us-east-1/tips/")
    assert sum(t["photo"] is None for t in answer["tips"]) == 4
    upvotes = [t["upvotes"] for t in answer["tips"]]
    assert upvotes == sorted(upvotes, reverse=True)
    newest = parsers.parse_tips(load("tips_2932_newest.json"))["tips"]
    stamps = [t["updated_at"] for t in newest]
    assert stamps == sorted(stamps, reverse=True) and newest[0]["id"] == 702438


def test_tips_empty_answers():
    assert parsers.parse_tips(load("tips_past_end.json")) == {"count": 2758, "tips": []}
    assert parsers.parse_tips(load("tips_unknown_recipe.json")) == {"count": 0, "tips": []}
    assert parsers.parse_tips(None) == {"count": 0, "tips": []}


# ---- similar, latest, trending, carousels, suggestions -------------------------------

def test_similar_and_latest_rows():
    similar = parsers.parse_rows(load("related_2932.json")["items"])
    assert len(similar) == 15 and all(list(r) == ROW_KEYS for r in similar)
    assert all(r["type"] == "recipe" and r["link"].startswith("https://tasty.co/recipe/") for r in similar)
    latest = load("latest.json")
    rows = parsers.parse_rows(latest["items"])
    assert parsers.list_count(latest) == 6091 and [r["id"] for r in rows][:3] == [9978, 9977, 9976]
    community = load("latest_community.json")
    assert parsers.list_count(community) == 812
    assert all(r["authors"][0]["type"] == "community" for r in parsers.parse_rows(community["items"]))
    past = load("latest_past_end.json")
    assert parsers.parse_rows(past["items"]) == [] and parsers.list_count(past) == 6091


def test_trending_and_carousels():
    trending = parsers.parse_rows(load("trending.json")["items"])
    assert [r["id"] for r in trending] == [2891, 868, 2088]
    carousels = load("carousels.json")
    popular = parsers.parse_popular(carousels)
    assert len(popular) == 6 and popular[0]["name"] == "Asparagus-Stuffed Chicken Breast"
    collections = parsers.parse_collections(carousels)
    assert [(c["name"], c["category"], len(c["results"])) for c in collections] == [
        ("Winter Warm Ups", "Seasonal", 4), ("Rice is Nice", "Daily", 4), ("Buffalo Everything", "Daily", 4),
        ("Breakfast for Dinner", "Daily", 4)]
    assert parsers.parse_popular({}) == [] and parsers.parse_collections({}) == []


def test_suggestions():
    assert parsers.parse_suggestions(load("suggest_chick.json")) == [
        {"text": "chicken", "search_value": "chicken", "type": "ingredient"},
        {"text": "chicken breast", "search_value": "chicken breast", "type": "ingredient"},
        {"text": "chicken thighs", "search_value": "chicken thighs", "type": "ingredient"},
        {"text": "chicken alfredo", "search_value": "chicken alfredo", "type": "ingredient"}]
    assert parsers.parse_suggestions(load("suggest_none.json")) == []
    assert parsers.parse_suggestions(None) == []


# ---- tags and ingredients ------------------------------------------------------------

def test_tag_feed():
    feed = parsers.parse_feed(load("feed_tag_dinner.json"))
    assert feed["title"] == "Dinner" and feed["count"] == 3716 and len(feed["results"]) == 20
    assert feed["description"].startswith("It's been a long day")
    assert feed["tag"] == {"id": 64486, "name": "dinner", "display_name": "Dinner", "type": "seo",
                           "link": "https://tasty.co/tag/dinner", "created_at": "2017-03-03T15:38:49Z",
                           "updated_at": "2023-05-10T15:46:15Z"}
    assert all("dinner" in r["tags"] for r in feed["results"])
    past = parsers.parse_feed(load("feed_tag_past_end.json"))
    assert past["results"] == [] and past["count"] == 3716 and past["tag"]["name"] == "dinner"
    wrong_case = parsers.parse_feed(load("feed_tag_wrong_case.json"))      # ?slug=Dinner: the tag, but no rows
    assert wrong_case["count"] == 0 and wrong_case["results"] == [] and wrong_case["tag"]["name"] == "dinner"


def test_ingredient_feed():
    feed = parsers.parse_feed(load("feed_ingredient_salmon.json"))
    assert feed["title"] == "Salmon" and feed["count"] == 128 and feed["tag"] is None
    assert feed["description"] is None and len(feed["results"]) == 20
    past = parsers.parse_feed(load("feed_ingredient_past_end.json"))
    assert past["results"] == [] and past["count"] == 128 and past["title"] == "Salmon"


def test_tag_neighbors():
    near = parsers.parse_tag_neighbors(load("tag_neighbors_dinner.json"))
    assert near["parent"] == {"id": 9295813, "name": "meal", "display_name": "Meal",
                              "link": "https://tasty.co/tag/meal"}
    assert len(near["children"]) == 18 and near["children"][0]["name"] == "seafood"
    assert parsers.parse_tag_neighbors(load("tag_neighbors_none.json")) == {"parent": None, "children": []}


def test_ingredient_index():
    rows = parsers.parse_ingredients(load("ingredients.json"))
    assert len(rows) == 198
    assert rows[0] == {"name": "All purpose flour", "slug": "all-purpose-flour",
                       "link": "https://tasty.co/ingredient/all-purpose-flour", "letter": "A", "description": None}
    assert {r["letter"] for r in rows} >= {"A", "S", "Z"} and len({r["slug"] for r in rows}) == 198
    assert any(r["slug"] == "salmon" for r in rows)
    # the slug is the one of the site's own link: its `slug` field says "jalapeño" for /ingredient/jalapeno
    assert next(r for r in rows if r["name"] == "Jalapeño") == {
        "name": "Jalapeño", "slug": "jalapeno", "link": "https://tasty.co/ingredient/jalapeno", "letter": "J",
        "description": None}
    assert all(refs.resolve_ingredient(r["slug"]) == r["slug"] for r in rows)       # every row can be asked for
    assert all(refs.resolve_ingredient(r["link"]) == r["slug"] for r in rows)
    assert parsers.parse_ingredients({"A": [{"slug": "a-b", "title": "A b"}, {"key": "c"}]})[1]["slug"] == "c"
    assert parsers.parse_ingredients(None) == []


# ---- compilations --------------------------------------------------------------------

def test_compilation():
    c = parsers.parse_compilation(load("compilation_cheese_the_pain_away.json"))
    assert c["id"] == 3117 and c["name"] == "Cheese the Pain Away" and c["type"] == "compilation"
    assert c["link"] == "https://tasty.co/compilation/cheese-the-pain-away"
    assert c["description"].startswith("Ever wondered why Jerry")
    assert c["credit"] == {"byline": "Jervaz Fernandes", "role": "Tasty Team", "type": None,
                           "names": ["Jervaz Fernandes"]}
    assert c["recipes_count"] == 41 and len(c["recipes"]) == 41
    assert all(list(r) == ROW_KEYS and r["type"] == "recipe" for r in c["recipes"])
    assert c["has_video"] is True and c["video"]["id"] == 155104 and c["video"]["duration_seconds"] == 2232.831
    assert c["video"]["hls_link"] == "https://vid.tasty.co/output/236137/hls24_1649796728.m3u8"
    assert c["tags"][0]["name"] == "dairy" and c["show"] == {"id": 17, "name": "Tasty"}
    assert c["created_at"] == "2022-04-08T10:58:09Z" and c["keywords"] == []
    assert c["description_links"] == []
    assert parsers.parse_compilation({})["recipes"] == []


def test_compilation_description_is_plain_text_with_its_links():
    c = parsers.parse_compilation(load("compilation_description_with_links.json"))
    assert c["id"] == 470 and c["slug"] == "4-romantic-dinners-for-date-night"
    assert "<a " in load("compilation_description_with_links.json")["description"]
    assert "<" not in c["description"] and "bacon asparagus pastry twists" in c["description"]
    assert "\n\n" in c["description"]                       # the paragraphs stay apart
    assert c["description_links"][0] == {"text": "bacon asparagus pastry twists",
                                         "link": "https://tasty.co/recipe/bacon-asparagus-pastry-twists"}
    assert len(c["recipes"]) == 9 and c["recipes_count"] == 9


# ---- articles ------------------------------------------------------------------------

def test_article_list():
    payload = load("articles_page_1.json")
    rows = parsers.parse_rows(payload["items"])
    assert parsers.list_count(payload) == 400 and len(rows) == 20
    first = rows[0]
    assert list(first) == ["id", "title", "slug", "link", "type", "author_username", "image", "image_alt",
                           "keywords"]
    assert first["id"] == 8148396 and first["slug"] == "lukefield/kfc-dune-meal-12th-spice-review"
    assert first["link"] == "https://tasty.co/article/lukefield/kfc-dune-meal-12th-spice-review"
    assert first["author_username"] == "lukefield" and first["type"] == "article"
    assert first["title"].startswith("I Tried KFC's Limited-Edition")
    assert first["keywords"] == ["food tasty", "foodfb", "freelance-bfdc", "movies", "topical"]   # the empty one dropped
    assert first["image_alt"].startswith("A box of KFC chicken tenders")
    past = load("articles_past_end.json")
    assert parsers.parse_rows(past["items"]) == [] and parsers.list_count(past) == 400


def test_article_in_full():
    a = parsers.parse_article(load("article_easy_make_ahead_work_lunches.json"))
    assert a["id"] == 4939136 and a["title"] == "32 Easy Work Lunches You Can Pack In The Morning"
    assert a["slug"] == "jesseszewczyk/easy-make-ahead-work-lunches"
    assert a["link"] == "https://tasty.co/article/jesseszewczyk/easy-make-ahead-work-lunches"
    assert a["description"] == "Salad is great, but there are other options."
    assert a["seo_title"] == "32 Lunch Ideas For Work That Are Easy To Make Ahead"
    assert a["category"] == "Tasty" and a["section"] == "Tasty" and a["edition"] == "US"
    assert a["format"] == "list_countup" and a["language"] == "en"
    assert a["tags"] == ["evergreen", "lunch", "reciperoundup", "recipes", "tastyapp", "tastyfeed"]
    assert a["published_at"] == "2018-11-25T00:41:03Z" and a["updated_at"] == "2026-06-03T20:36:47Z"
    assert a["is_sponsored"] is False and a["is_quiz"] is False
    assert set(a["images"]) == {"small", "standard", "big", "dblbig", "wide", "dblwide", "square"}
    assert a["block_count"] == 33 and len(a["blocks"]) == 33


def test_article_blocks_are_plain_text_with_their_links():
    blocks = parsers.parse_article(load("article_easy_make_ahead_work_lunches.json"))["blocks"]
    intro = blocks[0]
    assert intro["type"] == "text" and intro["number"] is None and intro["images"] == []
    assert intro["heading"].startswith("When it comes to work lunches, it seems")
    assert intro["links"] == [{"text": "work lunches",
                               "link": "https://tasty.co/article/jesseszewczyk/recipes-for-work-lunches"}]
    first = blocks[1]
    assert first["type"] == "image" and first["number"] == 1 and first["heading"] == "BLTA Sandwich"
    assert first["text"].startswith("Nothing says lunch quite like a crispy, cold BLT!")
    assert first["source"] == "tasty.co"
    assert first["links"] == [{"text": "BLTA Sandwich", "link": "https://tasty.co/recipe/blta-sandwich"}]
    assert first["images"] == [{
        "link": "https://img.buzzfeed.com/buzzfeed-static/static/2025-01/14/17/asset/d48a1a8118e4/"
                "sub-buzz-872-1736876262-1.jpg",
        "width": 1200, "height": 2134,
        "alt": "A freshly sliced BLT sandwich with crispy bacon, lettuce, tomato, and avocado on bread, "
               "wrapped in paper on a wooden surface"}]
    photo_sets = [b for b in blocks if b["type"] == "photo_set"]
    assert len(photo_sets) == 5 and all(len(b["images"]) >= 1 for b in photo_sets)
    for block in blocks:
        for value in (block["heading"], block["text"], block["source"]):
            assert value is None or ("<" not in value and "&nbsp;" not in value and "&amp;" not in value)


def test_article_authors_show_what_the_page_shows():
    payload = load("article_easy_make_ahead_work_lunches.json")
    assert payload["article"]["bylines"][0]["email"]                    # the raw answer carries one
    authors = parsers.parse_article(payload)["authors"]
    assert authors[0] == {
        "id": 4069289, "name": "Jesse Szewczyk", "username": "jesseszewczyk", "title": "BuzzFeed Staff",
        "avatar": "https://img.buzzfeed.com/buzzfeed-static/static/user_images/HjkO2HwA_large.jpg"
                  "?output-format=jpg&crop=500%253A500%253B0%252C0",
        "link": "https://www.buzzfeed.com/jesseszewczyk"}
    assert authors[1]["name"] == "Kimberley Wehby" and authors[1]["title"] == "Tasty Staff"
    assert "@" not in json.dumps(parsers.parse_article(payload))
    private = parsers.parse_article(payload, private=True)["authors"][0]
    assert private["email"] and private["bio"].startswith("Jesse Szewczyk is a food writer")
    assert private["facebook"].startswith("https://www.facebook.com/") and private["twitter"].startswith("https://")
    assert parsers.parse_article({})["authors"] == [] and parsers.parse_article(None)["blocks"] == []


# ---- home ----------------------------------------------------------------------------

def test_home():
    home = parsers.parse_home(load("home.json"))
    assert list(home) == ["featured_recipe", "featured_package", "best_recipes", "recent_recipes",
                          "community_recipes", "featured_articles", "recent_articles", "more_articles", "tips",
                          "shows", "stories"]
    assert list(home["featured_recipe"]) == ROW_KEYS and home["featured_recipe"]["type"] == "recipe"
    assert home["featured_package"]["title"] == "Weeknight Dinners"
    assert home["featured_package"]["link"] == "https://tasty.co/feature/easy-weeknight-dinners"
    assert len(home["featured_package"]["results"]) == 4
    assert (len(home["best_recipes"]), len(home["recent_recipes"]), len(home["community_recipes"])) == (5, 7, 6)
    assert (len(home["featured_articles"]), len(home["recent_articles"]), len(home["more_articles"])) == (1, 6, 8)
    assert all(r["type"] == "article" for r in home["recent_articles"])
    tip = home["tips"][0]
    assert tip["author"]["name"] == "hiddle" and tip["photo"]["link"].endswith(".jpeg")
    assert tip["recipe"] == {"id": 4148, "name": "How To Make The Fluffiest Pancakes",
                             "slug": "tasty-101-buttermilk-pancakes",
                             "link": "https://tasty.co/recipe/tasty-101-buttermilk-pancakes"}
    assert home["shows"]["link"] == "https://www.youtube.com/buzzfeedtasty" and len(home["shows"]["results"]) == 3
    show = home["shows"]["results"][0]
    assert show["title"] == "Why Aged Sushi Is Better Than Fresh Sushi"
    assert show["youtube_link"] == "https://www.youtube.com/watch?v=Tlwr08vbqpk"
    assert show["video_link"].endswith("landscape_720/1644356401")
    assert home["stories"]["link"] == "https://www.instagram.com/buzzfeedtasty/"
    assert home["stories"]["results"][0]["youtube_link"] is None
    empty = parsers.parse_home({})
    assert empty["featured_recipe"] is None and empty["best_recipes"] == [] and empty["tips"] == []


# ---- sitemap -------------------------------------------------------------------------

def test_sitemap():
    rows = parsers.parse_sitemap(raw("sitemap.xml"))
    assert len(rows) == 11169
    assert sum(r["type"] == "recipe" for r in rows) == 8347
    assert sum(r["type"] == "compilation" for r in rows) == 2822
    assert rows[0] == {
        "link": "https://tasty.co/compilation/4-sweet-gifts-for-your-valentine",
        "slug": "4-sweet-gifts-for-your-valentine", "type": "compilation",
        "name": "4 Sweet Gifts for Your Valentine", "last_modified": "2019-09-09",
        "image": "https://img.buzzfeed.com/thumbnailer-prod-us-east-1/video-api/assets/135490.jpg",
        "video_link": "https://vid.tasty.co/output/76975/hls24_1517964316.m3u8",
        "tags": ["kid friendly", "liquid measuring cup", "indulgent sweets", "mixing bowl", "north american",
                 "dairy", "desserts", "special occasion"]}
    assert all(r["link"] == f"https://tasty.co/{r['type']}/{r['slug']}" for r in rows)
    assert all(len(r["last_modified"]) == 10 for r in rows)
    assert not any("&amp;" in (r["name"] or "") for r in rows)
    assert parsers.parse_sitemap("") == [] and parsers.parse_sitemap(None) == []
    assert parsers.parse_sitemap("<urlset><url><loc>https://tasty.co/tag/dinner</loc></url></urlset>") == []


# ---- the transport's reading of the site's answers -----------------------------------

class _Resp:
    def __init__(self, status, body, content_type="application/json; charset=utf-8"):
        self.status_code, self.text, self.headers = status, body, {"content-type": content_type}

    def json(self):
        return json.loads(self.text)


def test_classify_reads_the_sites_error_bodies():
    fetch._classify(_Resp(200, "{}"), "x")
    with pytest.raises(fetch.TastyNotFound) as e:
        fetch._classify(_Resp(404, raw("recipe_not_found.json")), "recipe no-such")
    assert str(e.value) == "recipe no-such not found"
    with pytest.raises(fetch.TastyNotFound):
        fetch._classify(_Resp(404, raw("compilation_not_found.json")), "compilation x")
    with pytest.raises(fetch.TastyNotFound):
        fetch._classify(_Resp(404, raw("not_found.json")), "tag x")
    with pytest.raises(fetch.TastyBadRequest) as e:
        fetch._classify(_Resp(400, raw("bad_request.json")), "search")
    assert str(e.value) == "Bad Request"
    # a 404 PAGE means the path itself is unknown to the site: not "no such record"
    with pytest.raises(fetch.TastyUpstreamError) as e:
        fetch._classify(_Resp(404, raw("recipe_page_not_found.html"), "text/html; charset=utf-8"), "x")
    assert not isinstance(e.value, fetch.TastyNotFound)
    for status in (401, 403, 429):
        with pytest.raises(fetch.TastyBlocked):
            fetch._classify(_Resp(status, "denied", "text/html"), "x")
    for status in (500, 502, 504):
        with pytest.raises(fetch.TastyUpstreamError) as e:
            fetch._classify(_Resp(status, '{"status":504}'), "x")
        assert not isinstance(e.value, fetch.TastyBlocked)
    challenge = _Resp(403, "<title>Just a moment...</title>", "text/html")
    challenge.headers["cf-mitigated"] = "challenge"
    with pytest.raises(fetch.TastyBlocked):
        fetch._classify(challenge, "x")


def test_links_are_written_as_the_sites_script_writes_them():
    assert fetch.search_path("chicken") == "/tasty/search-feed?size=20&from=0&search_terms=chicken"
    assert fetch.search_path("one pot", ["vegetarian", "italian"], "created_at:desc", 40) == (
        "/tasty/search-feed?size=20&from=40&search_terms=one%20pot&tag_filters=vegetarian%2Citalian"
        "&sort=created_at:desc")
    assert fetch.search_path(None, (), None, 0, 500) == "/tasty/search-feed?size=500&from=0"
    trace = fetch.trace_header()
    parts = trace.split("-")
    assert [len(p) for p in parts] == [32, 16, 1] and parts[2] == "0" and trace != fetch.trace_header()
    headers = fetch.xhr_headers("https://tasty.co/search?q=chicken")
    assert headers["accept"] == "*/*" and headers["sec-fetch-site"] == "same-origin"
    assert headers["referer"] == "https://tasty.co/search?q=chicken" and "sentry-trace" in headers
    assert "user-agent" not in headers and "accept-language" not in headers and "cookie" not in headers


# ---- api.py with the fetch layer replaced --------------------------------------------

@pytest.fixture
def site(monkeypatch):
    """api.py with no cache and a scripted site: records every call."""
    calls = []
    def uncached(namespace, data, fn, ttl, **kw):
        result = fn(**data)
        return result.data if isinstance(result, cache.DontCache) else result
    monkeypatch.setattr(api, "cached_call", uncached)
    monkeypatch.setattr(api.config, "TASTY_UNSHOWN_AUTHOR_FIELDS", False, raising=False)

    def search(terms=None, tags=(), sort=None, start=0, size=20):
        calls.append(("search", terms, tuple(tags), sort, start, size))
        if terms == "zzqxjwv":
            return load("search_no_result.json") if sort else load("search_nonsense_popular.json")
        if sort:
            return load("search_chicken_latest.json") if start == 0 else load("search_past_end.json")
        if terms:
            return load("search_chicken.json")
        return load("search_no_input.json")

    def feed(kind, slug, start=0, size=20):
        calls.append(("feed", kind, slug, start, size))
        if slug == "no-such":
            raise fetch.TastyNotFound(f"{kind} {slug} not found")
        if kind == "ingredient":
            return load("feed_ingredient_salmon.json") if start == 0 else load("feed_ingredient_past_end.json")
        return load("feed_tag_dinner.json") if start == 0 else load("feed_tag_past_end.json")

    def tips(recipe_id, sort="upvotes", start=0):
        calls.append(("tips", recipe_id, sort, start))
        if recipe_id == 2932:
            return load("tips_2932.json") if start == 0 else load("tips_past_end.json")
        return load("tips_unknown_recipe.json")

    def related(recipe_id, count):
        calls.append(("related", recipe_id, count))
        if recipe_id == 99999999:
            raise fetch.TastyNotFound("x not found")
        return load("related_2932.json") if recipe_id == 2932 else {"count": 0, "items": []}

    def recipe_call(slug):
        calls.append(("recipe", slug))
        if slug == "no-such":
            raise fetch.TastyNotFound("x not found")
        if slug == "call-fails":
            raise fetch.TastyUpstreamError("HTTP 502")
        return load("recipe_one_pot_garlic_parmesan_pasta.json")

    def recipe_page(slug):
        calls.append(("recipe_page", slug))
        return raw("recipe_page_one_pot_garlic_parmesan_pasta.html")

    monkeypatch.setattr(api, "fetch_search", search)
    monkeypatch.setattr(api, "fetch_feed", feed)
    monkeypatch.setattr(api, "fetch_tips", tips)
    monkeypatch.setattr(api, "fetch_related", related)
    monkeypatch.setattr(api, "fetch_recipe", recipe_call)
    monkeypatch.setattr(api, "fetch_recipe_page", recipe_page)
    monkeypatch.setattr(api, "fetch_tag_neighbors", lambda tag_id: load("tag_neighbors_dinner.json"))
    monkeypatch.setattr(api, "fetch_trending", lambda: load("trending.json"))
    monkeypatch.setattr(api, "fetch_carousels", lambda: load("carousels.json"))
    monkeypatch.setattr(api, "fetch_sitemap", lambda: raw("sitemap.xml"))
    return calls


def test_api_search_popular_with_words(site):
    answer = api.recipes_search(query="chicken", tags=None, sort="popular", page=1)
    assert list(answer) == ["query", "tags", "sort", "total_matches", "results", "filters", "pagination"]
    assert len(answer["results"]) == 20 and answer["results"][0]["id"] == 3383
    # the ranking holds 500 rows; total_matches is the word index's count
    assert answer["pagination"] == {"page": 1, "items_per_page": 20, "total_pages": 25, "total_count": 500}
    assert answer["total_matches"] == 1380 and len(answer["filters"]) == 6
    assert ("search", "chicken", (), None, 0, 20) in site and ("search", "chicken", (), "created_at:desc", 0, 20) in site
    site.clear()
    past = api.recipes_search(query="chicken", tags=None, sort="popular", page=26)
    assert past["results"] == [] and past["pagination"]["total_count"] == 500
    assert not any(c[4] >= 500 for c in site)          # the site is never asked past the ranking's last row


def test_api_search_nonsense_word(site):
    popular = api.recipes_search(query="zzqxjwv", tags=None, sort="popular", page=1)
    assert len(popular["results"]) == 20 and popular["total_matches"] == 0      # related rows, no real match
    latest = api.recipes_search(query="zzqxjwv", tags=None, sort="latest", page=1)
    assert latest["results"] == [] and latest["pagination"]["total_count"] == 0 and latest["total_matches"] == 0


def test_api_search_popular_without_words_reads_one_window(site, monkeypatch):
    window = load("search_no_input.json")
    window["items"] = [dict(window["items"][i % 20], id=1000 + i) for i in range(500)]
    monkeypatch.setattr(api, "fetch_search", lambda terms=None, tags=(), sort=None, start=0, size=20:
                        site.append(("search", terms, tuple(tags), sort, start, size)) or window)
    answer = api.recipes_search(query=None, tags=["vegan"], sort="popular", page=3)
    assert site == [("search", None, ("vegan",), None, 0, 500)]         # one call, 500 rows
    assert [r["id"] for r in answer["results"]] == list(range(1040, 1060))
    assert answer["pagination"] == {"page": 3, "items_per_page": 20, "total_pages": 25, "total_count": 500}
    assert answer["total_matches"] == 10000 and answer["tags"] == ["vegan"] and answer["query"] is None
    assert api.recipes_search(query=None, tags=["vegan"], sort="popular", page=26)["results"] == []


def test_api_search_by_date(site):
    answer = api.recipes_search(query="chicken", tags=["italian"], sort="latest", page=1)
    assert site == [("search", "chicken", ("italian",), "created_at:desc", 0, 20)]
    assert answer["sort"] == "latest" and answer["pagination"]["total_count"] == 1380
    assert answer["total_matches"] == 1380 and answer["results"][0]["id"] == 9972
    site.clear()
    past = api.recipes_search(query="chicken", tags=None, sort="oldest", page=70)
    assert site[0] == ("search", "chicken", (), "created_at:asc", 1380, 20)
    assert past["results"] == [] and past["pagination"]["total_pages"] == 69 and len(past["filters"]) == 6


def test_api_recipe_details_and_the_page_fallback(site):
    assert api.recipe_details("one-pot-garlic-parmesan-pasta")["id"] == 2932
    assert site == [("recipe", "one-pot-garlic-parmesan-pasta")]
    site.clear()
    assert api.recipe_details("call-fails")["id"] == 2932               # the page's copy of the record
    assert site == [("recipe", "call-fails"), ("recipe_page", "call-fails")]
    with pytest.raises(fetch.TastyNotFound) as e:
        api.recipe_details("no-such")
    assert str(e.value) == "recipe no-such not found"


def test_api_tips(site):
    by_id = api.recipe_tips(recipe={"id": 2932}, sort="most_helpful", page=1)
    assert site == [("tips", 2932, "upvotes", 0)]
    assert by_id["recipe"] == {"id": 2932, "name": None, "slug": None, "link": None}
    assert by_id["pagination"] == {"page": 1, "items_per_page": 12, "total_pages": 230, "total_count": 2758}
    assert len(by_id["results"]) == 12 and by_id["sort"] == "most_helpful"
    site.clear()
    by_slug = api.recipe_tips(recipe={"slug": "one-pot-garlic-parmesan-pasta"}, sort="newest", page=231)
    assert site == [("recipe", "one-pot-garlic-parmesan-pasta"), ("tips", 2932, "newest", 2760)]
    assert by_slug["recipe"] == {"id": 2932, "name": "One-Pot Garlic Parmesan Pasta",
                                 "slug": "one-pot-garlic-parmesan-pasta",
                                 "link": "https://tasty.co/recipe/one-pot-garlic-parmesan-pasta"}
    assert by_slug["results"] == [] and by_slug["pagination"]["total_count"] == 2758


def test_api_tips_tells_an_unknown_recipe_from_one_without_tips(site):
    quiet = api.recipe_tips(recipe={"id": 9977}, sort="most_helpful", page=1)       # exists, no tips
    assert quiet["results"] == [] and quiet["pagination"]["total_count"] == 0
    with pytest.raises(fetch.TastyNotFound) as e:
        api.recipe_tips(recipe={"id": 99999999}, sort="most_helpful", page=1)
    assert str(e.value) == "recipe 99999999 not found"


def test_api_similar(site):
    answer = api.recipe_similar(recipe={"id": 2932})
    assert answer["count"] == 15 and len(answer["results"]) == 15 and site == [("related", 2932, 15)]
    assert api.recipe_similar(recipe={"id": 9977}) == {
        "recipe": {"id": 9977, "name": None, "slug": None, "link": None}, "count": 0, "results": []}
    with pytest.raises(fetch.TastyNotFound):
        api.recipe_similar(recipe={"id": 99999999})


def test_api_tag_and_ingredient_recipes(site):
    answer = api.tag_recipes(tag="dinner", page=1)
    assert site == [("feed", "tag", "dinner", 0, 500)]
    assert answer["tag"]["id"] == 64486 and answer["tag"]["description"].startswith("It's been a long day")
    assert answer["tag"]["parent"]["name"] == "meal" and len(answer["tag"]["children"]) == 18
    assert len(answer["results"]) == 20
    assert answer["pagination"] == {"page": 1, "items_per_page": 20, "total_pages": 186, "total_count": 3716}
    site.clear()
    assert api.tag_recipes(tag="dinner", page=187)["results"] == []
    assert site == [("feed", "tag", "dinner", 3500, 500)]               # page 187 sits in the window from row 3,500
    with pytest.raises(fetch.TastyNotFound) as e:
        api.tag_recipes(tag="no-such", page=1)
    assert str(e.value) == "tag no-such not found"
    salmon = api.ingredient_recipes(ingredient="salmon", page=1)
    assert salmon["ingredient"] == {"name": "Salmon", "slug": "salmon", "link": "https://tasty.co/ingredient/salmon",
                                    "description": None}
    assert salmon["pagination"]["total_count"] == 128 and len(salmon["results"]) == 20
    with pytest.raises(fetch.TastyNotFound) as e:
        api.ingredient_recipes(ingredient="no-such", page=1)
    assert str(e.value) == "ingredient no-such not found"


def test_api_trending_survives_a_failed_carousel_call(site, monkeypatch):
    full = api.recipes_trending()
    assert (len(full["trending"]), len(full["popular"]), len(full["collections"])) == (3, 6, 4)

    def failing():
        raise fetch.TastyUpstreamError("HTTP 502")
    monkeypatch.setattr(api, "fetch_carousels", failing)
    partial = api.recipes_trending()
    assert len(partial["trending"]) == 3 and partial["popular"] == [] and partial["collections"] == []


def test_api_trending_without_its_carousels_is_not_cached(site, monkeypatch):
    if not hasattr(cache, "storage"):
        pytest.skip("needs the hosted response cache (cache.storage); this cache.py is the kit's stand-in")
    stored = []

    class Store:
        def get(self, namespace, data):
            return None

        def put(self, namespace, data, result, ttl):
            stored.append((namespace, result))
    monkeypatch.setattr(cache, "storage", lambda: Store())
    monkeypatch.setattr(api, "cached_call", cache.cached_call)

    def failing():
        raise fetch.TastyUpstreamError("HTTP 502")
    carousels = api.fetch_carousels
    monkeypatch.setattr(api, "fetch_carousels", failing)
    partial = api.recipes_trending()
    assert len(partial["trending"]) == 3 and partial["popular"] == [] and stored == []
    monkeypatch.setattr(api, "fetch_carousels", carousels)
    full = api.recipes_trending()                               # the next ask reads the carousels again
    assert len(full["popular"]) == 6 and [namespace for namespace, _ in stored] == ["tasty.trending"]
    assert stored[0][1] == full


def test_api_tags_list(site):
    answer = api.tags_list()
    assert answer["count"] == 54 and [g["name"] for g in answer["groups"]][:2] == ["dietary", "meal"]


def test_api_sitemap_links(site):
    everything = api.sitemap_links(type="all", page=1, limit=100)
    assert everything["counts_by_type"] == {"recipes": 8347, "compilations": 2822}
    assert everything["pagination"] == {"page": 1, "items_per_page": 100, "total_pages": 112, "total_count": 11169}
    assert len(everything["results"]) == 100 and everything["sitemap"].endswith("/sitemaps/tasty/sitemap.xml")
    recipes = api.sitemap_links(type="recipes", page=9, limit=1000)
    assert len(recipes["results"]) == 347 and all(r["type"] == "recipe" for r in recipes["results"])
    assert recipes["pagination"]["total_count"] == 8347
    assert api.sitemap_links(type="compilations", page=4, limit=1000)["results"] == []


def test_api_returns_unshown_fields_only_when_the_switch_is_on(site, monkeypatch):
    monkeypatch.setattr(api, "fetch_latest", lambda credit, start, size: load("latest_community.json"))
    rows = api._recipes_latest("community", 1)["results"]
    assert all("user_id" not in a and "image" not in a for r in rows for a in r["authors"])
    monkeypatch.setattr(api.config, "TASTY_UNSHOWN_AUTHOR_FIELDS", True)
    rows = api._recipes_latest("community", 1)["results"]
    assert any(a.get("user_id") for r in rows for a in r["authors"])
    assert refs.LATEST_TYPES["community"] == "community_only"
