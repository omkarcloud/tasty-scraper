"""Use the scraper straight from Python, no server needed.

    python main.py

Each call validates its params with the same schema the API uses (so the
defaults apply) and returns the same JSON the API does, except that a list
keeps its `pagination` block instead of next / previous links. The results
are written to output/*.json.
"""
import json
import os

from tasty import api, schemas
from schema_fields import load_query

os.makedirs("output", exist_ok=True)


def run(schema_cls, impl, **params):
    data, error = load_query(schema_cls, {k: str(v) for k, v in params.items()})
    if error:
        raise ValueError(error)
    return impl(**data)


def save(name, data):
    path = os.path.join("output", name)
    with open(path, "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"saved {path}")


if __name__ == "__main__":
    # A full recipe: ingredients, steps, nutrition, prep and cook times, rating and the video
    save("recipes_details.json", run(schemas.RecipeDetailsSchema, api.recipe_details, recipe='the-best-chewy-chocolate-chip-cookies'))

    # What Tasty's search box suggests as you type "chick"
    save("search_suggestions.json", run(schemas.SearchSuggestionsSchema, api.search_suggestions, query='chick'))

    # Page 1 of Tasty's most popular chicken recipes (20 a page)
    save("recipes_search.json", run(schemas.RecipesSearchSchema, api.recipes_search, query='chicken'))
