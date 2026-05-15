"""
scraper.py
Ekantipur.com data extraction script using Playwright.

Tasks:
  1. Extract top 5 entertainment news articles from the मनोरञ्जन section.
  2. Extract the "Cartoon of the Day" (व्यंग्यचित्र / सम्पादकीय कार्टुन) section.

Run with:
    uv run python scraper.py
"""

import json
import re
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

# ─────────────────────────────────────────────
# Constants
# ─────────────────────────────────────────────
BASE_URL = "https://ekantipur.com"
ENTERTAINMENT_URL = f"{BASE_URL}/entertainment"
CARTOON_URL = f"{BASE_URL}/cartoon"
OUTPUT_FILE = "output.json"


def make_absolute(url: str) -> str | None:
    """
    Ensure a URL is absolute.
    Ekantipur sometimes serves relative paths like /path/to/image.jpg
    """
    if not url:
        return None
    url = url.strip()
    if url.startswith("http"):
        return url
    if url.startswith("//"):
        return "https:" + url
    if url.startswith("/"):
        return BASE_URL + url
    return url


def safe_text(element, selector: str) -> str | None:
    """
    Safely extract text from a child element.
    Returns None if the element or child is missing.
    """
    try:
        child = element.query_selector(selector)
        if child:
            text = child.text_content().strip()
            return text if text else None
        return None
    except Exception:
        return None


def extract_image_url(element) -> str | None:
    """
    Extract image URL from an element.
    Checks data-src, data-lazy-src, data-original before falling back to src.
    Filters out placeholder/base64 values.
    """
    img = element.query_selector("figure img, .cartoon-image img, img")
    if not img:
        return None
    for attr in ("data-src", "data-lazy-src", "data-original", "src"):
        val = img.get_attribute(attr)
        if val and "data:image" not in val and "placeholder" not in val:
            return make_absolute(val)
    return None


# ─────────────────────────────────────────────
# Task 1: Entertainment News
# ─────────────────────────────────────────────

def extract_entertainment_news(page) -> list[dict]:
    """
    Navigate to the entertainment section and extract the top 5 articles.

    Selector strategy based on inspecting ekantipur.com/entertainment:
    - Cards are div.category elements
    - Title is in h2 > a inside .category-description
    - Author is in .author-name
    - Category defaults to मनोरञ्जन (section name)
    """
    print(f"[→] Navigating to {ENTERTAINMENT_URL} ...")
    page.goto(ENTERTAINMENT_URL, wait_until="domcontentloaded", timeout=30_000)

    # Wait for news cards to appear
    try:
        page.wait_for_selector("div.category", timeout=10_000)
        print("[✓] Found news cards using selector: 'div.category'")
    except PlaywrightTimeoutError:
        print("[!] Could not find news cards.")
        return []

    # Scroll to trigger lazy-loaded images
    page.evaluate("window.scrollBy(0, 400)")
    page.wait_for_timeout(1_500)

    cards = page.query_selector_all("div.category")
    print(f"[i] Found {len(cards)} card(s) total. Extracting top 5 ...")

    articles = []

    for card in cards[:5]:
        # ── Title ──────────────────────────────────────────────
        title = (
            safe_text(card, ".category-description h2 a")
            or safe_text(card, "h2 a")
            or safe_text(card, "h2")
        )

        # ── Image URL ──────────────────────────────────────────
        image_url = extract_image_url(card)

        # ── Category ───────────────────────────────────────────
        category = "मनोरञ्जन"

        # ── Author ─────────────────────────────────────────────
        author = (
            safe_text(card, ".author-name")
            or safe_text(card, ".byline")
        )
        if author:
            author = re.sub(r"^(by|By)\s+", "", author).strip() or None

        articles.append({
            "title": title,
            "image_url": image_url,
            "category": category,
            "author": author,
        })
        print(f"  [✓] Article: {title!r} | category={category!r} | author={author!r}")

    return articles


# ─────────────────────────────────────────────
# Task 2: Cartoon of the Day
# ─────────────────────────────────────────────

def extract_cartoon_of_the_day(page) -> dict:
    """
    Navigate to ekantipur.com/cartoon and extract the first (latest) cartoon.

    Selector strategy based on inspecting ekantipur.com/cartoon:
    - Main wrapper: section.cartoon-main-wrapper
    - First card: div.cartoon-wrapper (first one = latest cartoon)
    - Image: div.cartoon-image figure img (src attribute)
    - Description: div.cartoon-description (contains title and author)
    - Caption format: "गजब छ बा! - अविन" where left = title, right = author
    """
    print(f"[→] Navigating to {CARTOON_URL} ...")
    page.goto(CARTOON_URL, wait_until="domcontentloaded", timeout=30_000)

    try:
        page.wait_for_selector("section.cartoon-main-wrapper", timeout=10_000)
        print("[✓] Found cartoon section")
    except PlaywrightTimeoutError:
        print("[!] Could not find cartoon section.")
        return {"title": None, "image_url": None, "author": None}

    page.wait_for_timeout(1_500)

    # Get the first cartoon card (latest cartoon of the day)
    first_card = page.query_selector("div.cartoon-wrapper")

    if not first_card:
        print("[!] Could not find cartoon card.")
        return {"title": None, "image_url": None, "author": None}

    image_url = extract_image_url(first_card)

    description_el = first_card.query_selector("div.cartoon-description")
    caption_text = description_el.text_content().strip() if description_el else ""

    # Use image alt text as title if available
    img_el = first_card.query_selector("div.cartoon-image figure img")
    alt_text = img_el.get_attribute("alt").strip() if img_el else ""

    title = alt_text if alt_text else (caption_text.split("-")[0].strip() if caption_text else "व्यंग्यचित्र")

    # Extract author: appears after " - " in caption e.g. "गजब छ बा! - अविन"
    author = None
    if " - " in caption_text:
        parts = caption_text.split(" - ")
        potential_author = parts[-1].strip()
        # Filter out date strings (contain Nepali digits)
        if potential_author and not any(char in "०१२३४५६७८९0123456789" for char in potential_author):
            author = potential_author

    print(f"  [✓] Cartoon: {title!r} | image={image_url!r} | author={author!r}")

    return {
        "title": title,
        "image_url": image_url,
        "author": author,
    }

def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=False,
            slow_mo=200,
        )
        context = browser.new_context(
            viewport={"width": 1280, "height": 800},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
        )
        page = context.new_page()

        print("\n━━━ Task 1: Entertainment News ━━━")
        entertainment_news = extract_entertainment_news(page)

        print("\n━━━ Task 2: Cartoon of the Day ━━━")
        cartoon = extract_cartoon_of_the_day(page)

        browser.close()

    output = {
        "entertainment_news": entertainment_news,
        "cartoon_of_the_day": cartoon,
    }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"\n[✓] Data saved to {OUTPUT_FILE}")
    print(f"    Entertainment articles: {len(entertainment_news)}")
    print(f"    Cartoon title: {cartoon.get('title')!r}")
    print(f"    Cartoon author: {cartoon.get('author')!r}")
    print(f"    Cartoon image: {cartoon.get('image_url')!r}")


if __name__ == "__main__":
    main()