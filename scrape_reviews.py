#!/usr/bin/env python3
"""
Amazon Product Review Scraper

Scrapes all reviews for a given Amazon product (by ASIN or product URL).
Reviews are saved to a JSON file and optionally printed to the console.

Usage:
    python scrape_reviews.py B0DRW3HM8V
    python scrape_reviews.py "https://www.amazon.com/dp/B0DRW3HM8V"
    python scrape_reviews.py B0DRW3HM8V --output reviews.json
    python scrape_reviews.py B0DRW3HM8V --max-pages 5
"""

import argparse
import json
import logging
import re
import sys
import time
from urllib.parse import urlencode, urlparse

import requests
from bs4 import BeautifulSoup

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

# Default headers to mimic a real browser
DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;"
        "q=0.9,image/webp,*/*;q=0.8"
    ),
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
}

AMAZON_BASE_URL = "https://www.amazon.com"


def extract_asin(input_str: str) -> str:
    """Extract ASIN from a URL or return the input if it already looks like an ASIN."""
    # ASIN pattern: 10 alphanumeric characters
    asin_pattern = re.compile(r"^[A-Z0-9]{10}$")
    if asin_pattern.match(input_str.strip()):
        return input_str.strip()

    # Try to extract ASIN from URL patterns like /dp/ASIN or /product-reviews/ASIN
    url_patterns = [
        r"/dp/([A-Z0-9]{10})",
        r"/product-reviews/([A-Z0-9]{10})",
        r"/gp/product/([A-Z0-9]{10})",
    ]
    for pattern in url_patterns:
        match = re.search(pattern, input_str)
        if match:
            return match.group(1)

    raise ValueError(
        f"Could not extract ASIN from input: {input_str!r}. "
        "Please provide a valid ASIN (e.g. B0DRW3HM8V) or Amazon product URL."
    )


def build_review_url(asin: str, page: int = 1, sort_by: str = "recent") -> str:
    """Build the URL for a specific page of reviews."""
    params = {
        "ie": "UTF8",
        "reviewerType": "all_reviews",
        "pageNumber": page,
        "sortBy": sort_by,
    }
    return f"{AMAZON_BASE_URL}/product-reviews/{asin}/?{urlencode(params)}"


def fetch_page(session: requests.Session, url: str, retries: int = 3) -> str:
    """Fetch a page with retry logic and exponential backoff."""
    for attempt in range(1, retries + 1):
        try:
            response = session.get(url, timeout=30)
            response.raise_for_status()

            # Check for CAPTCHA / robot check
            if "api-services-support@amazon.com" in response.text:
                logger.warning(
                    "Amazon CAPTCHA detected. Consider slowing down or using proxies."
                )
                if attempt < retries:
                    wait = 2 ** attempt * 5
                    logger.info("Waiting %d seconds before retry...", wait)
                    time.sleep(wait)
                    continue
                raise RuntimeError(
                    "Amazon is blocking requests (CAPTCHA). "
                    "Try again later or use a different network."
                )

            return response.text

        except requests.RequestException as exc:
            logger.warning("Request failed (attempt %d/%d): %s", attempt, retries, exc)
            if attempt < retries:
                time.sleep(2 ** attempt)
            else:
                raise

    return ""  # unreachable, but keeps type checkers happy


def parse_reviews(html: str) -> list[dict]:
    """Parse review data from an Amazon reviews HTML page."""
    soup = BeautifulSoup(html, "lxml")
    reviews = []

    review_divs = soup.select('div[data-hook="review"]')
    for div in review_divs:
        review = {}

        # Review ID
        review["id"] = div.get("id", "")

        # Profile name
        profile_el = div.select_one("span.a-profile-name")
        review["author"] = profile_el.get_text(strip=True) if profile_el else ""

        # Star rating
        rating_el = div.select_one('i[data-hook="review-star-rating"] span.a-icon-alt')
        if not rating_el:
            rating_el = div.select_one(
                'i[data-hook="cmps-review-star-rating"] span.a-icon-alt'
            )
        if rating_el:
            rating_text = rating_el.get_text(strip=True)
            match = re.search(r"(\d+(\.\d+)?)", rating_text)
            review["rating"] = float(match.group(1)) if match else None
        else:
            review["rating"] = None

        # Review title
        title_el = div.select_one('a[data-hook="review-title"] span')
        if not title_el:
            title_el = div.select_one('span[data-hook="review-title"] span')
        review["title"] = title_el.get_text(strip=True) if title_el else ""

        # Review date
        date_el = div.select_one('span[data-hook="review-date"]')
        review["date"] = date_el.get_text(strip=True) if date_el else ""

        # Verified purchase
        verified_el = div.select_one('span[data-hook="avp-badge"]')
        review["verified_purchase"] = verified_el is not None

        # Review body
        body_el = div.select_one('span[data-hook="review-body"]')
        review["body"] = body_el.get_text(strip=True) if body_el else ""

        # Helpful votes
        helpful_el = div.select_one('span[data-hook="helpful-vote-statement"]')
        if helpful_el:
            helpful_text = helpful_el.get_text(strip=True)
            match = re.search(r"(\d+)", helpful_text)
            review["helpful_votes"] = int(match.group(1)) if match else 1
        else:
            review["helpful_votes"] = 0

        reviews.append(review)

    return reviews


def get_total_review_count(html: str) -> int | None:
    """Try to extract the total review count from the page."""
    soup = BeautifulSoup(html, "lxml")

    # Look for "X total ratings, Y with reviews"
    count_el = soup.select_one('div[data-hook="cr-filter-info-review-rating-count"]')
    if count_el:
        text = count_el.get_text(strip=True)
        # Pattern: "... X total ratings, Y with reviews"
        match = re.search(r"([\d,]+)\s+with reviews", text)
        if match:
            return int(match.group(1).replace(",", ""))
        # Fallback: just grab the last number
        numbers = re.findall(r"[\d,]+", text)
        if numbers:
            return int(numbers[-1].replace(",", ""))

    return None


def has_next_page(html: str) -> bool:
    """Check if there is a next page of reviews."""
    soup = BeautifulSoup(html, "lxml")
    next_btn = soup.select_one("li.a-last a")
    return next_btn is not None


def scrape_all_reviews(
    asin: str,
    sort_by: str = "recent",
    max_pages: int | None = None,
    delay: float = 2.0,
) -> list[dict]:
    """
    Scrape all reviews for a given ASIN.

    Args:
        asin: The Amazon product ASIN.
        sort_by: Sort order – "recent" or "helpful".
        max_pages: Maximum number of pages to scrape. None means all pages.
        delay: Delay in seconds between page requests.

    Returns:
        A list of review dictionaries.
    """
    session = requests.Session()
    session.headers.update(DEFAULT_HEADERS)

    all_reviews: list[dict] = []
    page = 1

    # Fetch first page to get total count
    url = build_review_url(asin, page=1, sort_by=sort_by)
    logger.info("Fetching page 1: %s", url)
    html = fetch_page(session, url)
    total = get_total_review_count(html)
    if total is not None:
        logger.info("Total reviews reported by Amazon: %d", total)

    page_reviews = parse_reviews(html)
    all_reviews.extend(page_reviews)
    logger.info("Page 1: found %d reviews (total so far: %d)", len(page_reviews), len(all_reviews))

    if not page_reviews:
        logger.warning("No reviews found on the first page. The product may have no reviews.")
        return all_reviews

    page = 2
    while True:
        if max_pages is not None and page > max_pages:
            logger.info("Reached max pages limit (%d).", max_pages)
            break

        if not has_next_page(html):
            logger.info("No more pages available.")
            break

        time.sleep(delay)

        url = build_review_url(asin, page=page, sort_by=sort_by)
        logger.info("Fetching page %d: %s", page, url)
        html = fetch_page(session, url)

        page_reviews = parse_reviews(html)
        if not page_reviews:
            logger.info("No reviews found on page %d. Stopping.", page)
            break

        all_reviews.extend(page_reviews)
        logger.info(
            "Page %d: found %d reviews (total so far: %d)",
            page,
            len(page_reviews),
            len(all_reviews),
        )
        page += 1

    # Deduplicate by review ID
    seen_ids: set[str] = set()
    unique_reviews: list[dict] = []
    for review in all_reviews:
        rid = review.get("id", "")
        if rid and rid in seen_ids:
            continue
        seen_ids.add(rid)
        unique_reviews.append(review)

    logger.info(
        "Scraping complete. %d unique reviews collected.", len(unique_reviews)
    )
    return unique_reviews


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Scrape all reviews for an Amazon product."
    )
    parser.add_argument(
        "product",
        help="Amazon ASIN (e.g. B0DRW3HM8V) or product URL.",
    )
    parser.add_argument(
        "--output",
        "-o",
        default=None,
        help="Output JSON file path. Defaults to <ASIN>_reviews.json.",
    )
    parser.add_argument(
        "--sort-by",
        choices=["recent", "helpful"],
        default="recent",
        help="Sort order for reviews (default: recent).",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=None,
        help="Maximum number of review pages to scrape.",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=2.0,
        help="Delay in seconds between page requests (default: 2.0).",
    )
    parser.add_argument(
        "--print",
        action="store_true",
        dest="print_reviews",
        help="Also print reviews to stdout.",
    )

    args = parser.parse_args()

    try:
        asin = extract_asin(args.product)
    except ValueError as exc:
        logger.error(str(exc))
        sys.exit(1)

    logger.info("Scraping reviews for ASIN: %s", asin)

    reviews = scrape_all_reviews(
        asin=asin,
        sort_by=args.sort_by,
        max_pages=args.max_pages,
        delay=args.delay,
    )

    output_path = args.output or f"{asin}_reviews.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(reviews, f, ensure_ascii=False, indent=2)
    logger.info("Reviews saved to %s", output_path)

    if args.print_reviews:
        for review in reviews:
            print(f"\n{'='*60}")
            print(f"Author:   {review['author']}")
            print(f"Rating:   {review['rating']}")
            print(f"Title:    {review['title']}")
            print(f"Date:     {review['date']}")
            print(f"Verified: {review['verified_purchase']}")
            print(f"Helpful:  {review['helpful_votes']}")
            print(f"Body:     {review['body']}")

    print(f"\nTotal reviews scraped: {len(reviews)}")
    print(f"Output file: {output_path}")


if __name__ == "__main__":
    main()
