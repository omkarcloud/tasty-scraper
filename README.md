# 🚀 Tasty Scraper

Tasty Scraper is a **free and open-source** scraper that gets you **unlimited** recipes, ingredients, nutrition and cooks' tips from Tasty for free.

## ✨ What Can I Get?

- 🍪 **Full recipes for 8,300+ dishes** — ingredients with US and metric amounts, step-by-step instructions, nutrition, prep & cook times, ratings and the video
- 🔍 **54 filter tags and 198 ingredients to search by** — keyword, diet, meal, cuisine, cooking style and difficulty, most popular or newest first
- 💬 **9,677 tips on the Best Chewy Chocolate Chip Cookies alone** — real cooks' tips with the photo, upvotes and date, most helpful or newest first
- 🎬 **2,800+ video compilations & 400 latest articles** — every recipe in each compilation, video links, authors and the full article text

## 🍪 Example: A Full Tasty Recipe

```json
{
  "id": 2088,
  "name": "The Best Chewy Chocolate Chip Cookies",
  "link": "https://tasty.co/recipe/the-best-chewy-chocolate-chip-cookies",
  "description": "There are a few crucial steps to baking the chewiest, tastiest chocolate chip cookies. First, skip using chips and opt for chunks…",
  "image": "https://img.buzzfeed.com/thumbnailer-prod-us-east-1/video-api/assets/62298.jpg",
  "servings": 12,
  "servings_noun": "cookies",
  "times": { "prep_minutes": 20, "cook_minutes": 15, "total_minutes": 65 },
  "category": "Snacks",
  "cuisine": "North American",
  "rating": { "score_percent": 94, "positive_count": 46454, "negative_count": 3274, "total_count": 49728 },
  "nutrition": { "calories": 204, "fat_grams": 6, "carbohydrates_grams": 34, "fiber_grams": 1, "sugar_grams": 24, "protein_grams": 2 },
  "ingredient_sections": [{ "name": null, "ingredients": [
    { "name": "brown sugar", "quantity": "¾", "unit": "cup", "metric_quantity": 165, "metric_unit": "g", "comment": "packed", "text": "¾ cup brown sugar, packed (165 g)" },
    { "name": "dark chocolate chunk", "quantity": "4", "unit": "oz", "metric_quantity": 110, "metric_unit": "g", "comment": "or your preference", "text": "4 oz dark chocolate chunk, or your preference (110 g)" }
  ] }],
  "instructions": [
    { "step": 1, "text": "In a large bowl, whisk together the sugars, salt, and butter until a paste forms with no lumps.", "video_start_seconds": 3.39, "video_end_seconds": 12.88 }
  ],
  "video": { "link": "https://vid.tasty.co/output/33851/mp4_640x640/1497287402", "hls_link": "https://vid.tasty.co/output/33851/low_1497287402.m3u8", "duration_seconds": 84.847 },
  "credit": { "byline": "Alvin Zhou", "role": "Tasty Team" },
  "featured_in": { "name": "Cookies Anyone Can Make", "link": "https://tasty.co/compilation/cookies-anyone-can-make" },
  "created_at": "2017-07-27T00:14:06Z"
}
```

*Trimmed for readability.*

## 🚀 Unlimited Free Tasty Data — Get It in 60 Seconds

1️⃣ Clone and install:
```bash
git clone https://github.com/omkarcloud/tasty-scraper
cd tasty-scraper
python -m pip install -r requirements.txt
```

2️⃣ Start the API:
```bash
python run.py
```

No browser and no proxy needed: Tasty answers your own connection, and every request is plain HTTP.

3️⃣ Get your first data:
```bash
curl "http://localhost:8000/recipes/details?recipe=the-best-chewy-chocolate-chip-cookies"
```

```json
{
  "id": 2088,
  "name": "The Best Chewy Chocolate Chip Cookies",
  "slug": "the-best-chewy-chocolate-chip-cookies",
  "link": "https://tasty.co/recipe/the-best-chewy-chocolate-chip-cookies",
  "servings": 12,
  "servings_noun": "cookies",
  "times": { "prep_minutes": 20, "cook_minutes": 15, "total_minutes": 65 },
  "category": "Snacks",
  "cuisine": "North American",
  "rating": { "score_percent": 94, "total_count": 49728 },
  "nutrition": { "calories": 204, "fat_grams": 6, "carbohydrates_grams": 34, "sugar_grams": 24, "protein_grams": 2 },
  "ingredient_sections": [{ "name": null, "ingredients": [
    { "name": "granulated sugar", "quantity": "½", "unit": "cup", "metric_quantity": 100, "metric_unit": "g", "text": "½ cup granulated sugar (100 g)" },
    { "name": "unsalted butter", "quantity": "½", "unit": "cup", "metric_quantity": 115, "metric_unit": "g", "comment": "melted", "text": "½ cup unsalted butter, melted (115 g)" }
  ] }],
  "instructions": [
    { "step": 2, "text": "Whisk in the egg and vanilla, beating until light ribbons fall off the whisk and remain for a short while before falling back into the mixture." }
  ],
  "has_video": true,
  "credit": { "byline": "Alvin Zhou", "role": "Tasty Team" }
}
```

All 16 endpoints are now live at `http://localhost:8000`.

## 📚 Endpoints

16 endpoints cover everything you need.

| Endpoint | Path | Returns |
|---|---|---|
| Recipe Details | `/recipes/details` | A whole recipe in one call: ingredients, steps, nutrition, rating, video |
| Search Suggestions | `/search/suggestions` | What Tasty's search box suggests as you type |
| Search Recipes | `/recipes/search` | Every recipe by keyword and tags, most popular or newest first |
| Recipe Tips / Similar Recipes | `/recipes/tips`, `/recipes/similar` | Real cooks' tips with photos, and the recipes Tasty shows next |
| Latest / Trending Recipes | `/recipes/latest`, `/recipes/trending` | The newest recipes, community ones included, and what is hot today |
| Compilation Details | `/compilations/details` | A video compilation with every recipe in it |
| Tags / Tag Recipes | `/tags/list`, `/tags/recipes` | Every filter tag, and every recipe under one |
| Ingredients / Ingredient Recipes | `/ingredients/list`, `/ingredients/recipes` | Every ingredient Tasty lists, and every recipe made with one |
| Articles / Article Details | `/articles/list`, `/articles/details` | The latest guides and articles, and any article in full |
| Home Page | `/home` | Everything on Tasty's home page in one call |
| Sitemap Links | `/sitemap/links` | Every recipe and compilation link, with its last update |

## 🔍 Exploring Parameters

The same API is published on RapidAPI, and its playground is the easiest place to try parameters and see raw responses. Once a request looks right, run it locally for **unlimited free** data.

1. [Subscribe to the free plan](https://rapidapi.com/OmkarCloud/api/best-tasty-scraper-free-1000-calls/pricing) — 1,000 calls/month, no credit card.
2. [Try the endpoints in the playground](https://rapidapi.com/OmkarCloud/api/best-tasty-scraper-free-1000-calls/playground) — every param is pre-filled, so you see real data in one click.
3. Copy the generated code and replace `https://best-tasty-scraper-free-1000-calls.p.rapidapi.com` with `http://localhost:8000`. It will now run against your local API.

```python
import requests

# generated by the playground, host swapped for the local API
response = requests.get(
    "http://localhost:8000/recipes/details",
    params={"recipe": "the-best-chewy-chocolate-chip-cookies"},
)
print(response.json())
```

## 💬 Have Questions? We Have Answers.

You're a developer — we know how hard completing a project can be. So we offer full support: just message us and we'll reply ✅ with a solution within 1 working day.

[![Message Us on WhatsApp about Tasty Scraper](https://raw.githubusercontent.com/omkarcloud/assets/master/images/whatsapp-us.png)](https://www.omkar.cloud/l/tasty-scraper-github-whatsapp)

[![Ask Us by Email about Tasty Scraper](https://raw.githubusercontent.com/omkarcloud/assets/master/images/ask-on-email.png)](mailto:happy.to.help@omkar.cloud?subject=Help%20with%20Tasty%20Scraper%20API&body=I%20need%20help%20using%20the%20Tasty%20Scraper%20API.)

## ⚡ Popular Scrapers by Omkar Cloud

- [**Google Maps Scraper (3,100+ GitHub Stars)**](https://github.com/omkarcloud/google-maps-scraper) — type "dentists in New York", get every business as a ready-to-call lead list: phones, emails, websites & reviews. Up to 100K free leads/month.
- [**G2 Scraper**](https://www.omkar.cloud/tools/g2-scraper) — G2 product details, ratings & AI-found contacts
- [**Website Email Contact Scraper**](https://www.omkar.cloud/tools/website-email-contact-scraper) — emails, phones & socials from any website
- [**AliExpress Scraper**](https://www.omkar.cloud/tools/aliexpress-scraper-api) — live product details, SKU variants, stock & shipping
- [**Booking Scraper**](https://www.omkar.cloud/tools/booking-scraper) — Booking.com hotels: prices, ratings, rooms & amenities
- [**Etsy Scraper**](https://www.omkar.cloud/tools/etsy-scraper) — Etsy products: prices, discounts, shops & variations

## ⭐ Love It? [Star It ⭐!](https://github.com/omkarcloud/tasty-scraper)

Star the repo ⭐ and become my star hero!

It's just 1 click, but it means the world to me.

[![Star us on GitHub](https://raw.githubusercontent.com/omkarcloud/google-maps-scraper/master/screenshots/star-us.png)](https://github.com/omkarcloud/tasty-scraper)
