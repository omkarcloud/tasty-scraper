"""Cache TTL per /tasty/* surface (cache.py, keyed on the validated
params). The site serves its own pages from a cache: 30 minutes for lists
(`maxAge: 1800` in a list page's data), a day for a recipe or an article,
two days for a compilation.
"""
from datetime import timedelta

# recipes/search pages and the 500-row windows behind the default ranking:
# the site caches its search page for 30 minutes
SEARCH_CACHE = timedelta(minutes=30)
# a recipe in full (recipes/details; recipes/tips and recipes/similar read
# its id from it): the site caches the page for a day; ratings move slowly
RECIPE_CACHE = timedelta(hours=12)
# recipes/tips pages: a popular recipe gains a tip every few days
TIPS_CACHE = timedelta(hours=3)
# recipes/similar: the site's related list changes with its catalog
SIMILAR_CACHE = timedelta(hours=24)
# recipes/latest: a handful of new recipes a day
LATEST_CACHE = timedelta(minutes=30)
# recipes/trending: the "Top" carousel is drawn anew on every call of the
# site, the trending box moves over days
TRENDING_CACHE = timedelta(minutes=30)
# search/suggestions: the suggestion index follows the catalog
SUGGESTIONS_CACHE = timedelta(hours=24)
# tags/list (the search filters) and a tag's parent and children: editorial
TAGS_CACHE = timedelta(hours=24)
# tags/recipes and ingredients/recipes windows: the site caches a feed page
# for 30 minutes; a 500-row window is ~770 KB, so it is kept a little longer
FEED_CACHE = timedelta(hours=1)
# ingredients/list: the A-Z index is editorial
INGREDIENTS_CACHE = timedelta(hours=24)
# compilations/details: the site caches the page for two days
COMPILATION_CACHE = timedelta(hours=24)
# articles/list: a few new articles a day
ARTICLES_CACHE = timedelta(minutes=30)
# articles/details: the site caches the page for a day
ARTICLE_CACHE = timedelta(hours=12)
# home: the site caches its home page for 30 minutes
HOME_CACHE = timedelta(minutes=30)
# sitemap/links: one 10.7 MB file, parsed once a day
SITEMAP_CACHE = timedelta(hours=24)
