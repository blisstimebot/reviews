#!/usr/bin/env python3
"""
Amazon Product Review Scraper
Fetches all reviews for a given Amazon product and saves them to JSON and CSV.

Usage:
    python scraper.py [ASIN]

Example:
    python scraper.py B0DRW3HM8V
"""

import csv
import json
import sys
import time
import random
import logging
from dataclasses import dataclass, asdict
from typing import Optional
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

BASE_URL = "https://www.amazon.com"
REVIEWS_URL_TEMPLATE = "https://www.amazon.com/product-reviews/{asin}/"

# Rotate through several common User-Agent strings to reduce the chance of
# being identified as a bot.
USER_AGENTS = [
    (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/123.0.0.0 Safari/537.36"
    ),
    (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) "
        "Version/17.4.1 Safari/605.1.15"
    ),
    (
        "Mozilla/5.0 (X11; Linux x86_64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
]

DEFAULT_PARAMS = {
    "ie": "UTF8",
    "reviewerType": "all_reviews",
    "sortBy": "recent",
    "pageNumber": "1",
}


@dataclass
class Review:
    asin: str
    review_id: str
    title: str
    rating: Optional[float]
    author: str
    date: str
    verified_purchase: bool
    body: str
    helpful_votes: int
    page: int


def _make_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(
        {
            "Accept-Language": "en-US,en;q=0.9",
            "Accept": (
                "text/html,application/xhtml+xml,"
                "application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8"
            ),
            "Accept-Encoding": "gzip, deflate, br",
            "Connection": "keep-alive",
        }
    )
    return session


def _get_page(
    session: requests.Session,
    asin: str,
    page: int,
    retries: int = 3,
    backoff: float = 4.0,
) -> Optional[BeautifulSoup]:
    """Fetch a single review page and return a BeautifulSoup object."""
    url = REVIEWS_URL_TEMPLATE.format(asin=asin)
    params = {**DEFAULT_PARAMS, "pageNumber": str(page)}
    for attempt in range(1, retries + 1):
        try:
            session.headers["User-Agent"] = random.choice(USER_AGENTS)
            resp = session.get(url, params=params, timeout=15)
            if resp.status_code == 200:
                return BeautifulSoup(resp.text, "lxml")
            logger.warning(
                "Page %d — HTTP %s (attempt %d/%d)",
                page,
                resp.status_code,
                attempt,
                retries,
            )
        except requests.RequestException as exc:
            logger.warning(
                "Page %d — request error: %s (attempt %d/%d)",
                page,
                exc,
                attempt,
                retries,
            )
        if attempt < retries:
            sleep_time = backoff * attempt + random.uniform(0, 2)
            logger.info("Sleeping %.1f s before retry …", sleep_time)
            time.sleep(sleep_time)
    return None


def _parse_reviews(soup: BeautifulSoup, asin: str, page: int) -> list[Review]:
    """Extract review data from a parsed review page."""
    reviews: list[Review] = []

    review_divs = soup.select('[data-hook="review"]')
    for div in review_divs:
        review_id = div.get("id", "")

        # Title
        title_tag = div.select_one('[data-hook="review-title"] span:not(.a-icon-alt)')
        title = title_tag.get_text(strip=True) if title_tag else ""

        # Rating  (e.g. "4.0 out of 5 stars")
        rating_tag = div.select_one('[data-hook="review-star-rating"] .a-icon-alt')
        rating: Optional[float] = None
        if rating_tag:
            try:
                rating = float(rating_tag.get_text(strip=True).split()[0])
            except (ValueError, IndexError):
                pass

        # Author
        author_tag = div.select_one(".a-profile-name")
        author = author_tag.get_text(strip=True) if author_tag else ""

        # Date
        date_tag = div.select_one('[data-hook="review-date"]')
        date = date_tag.get_text(strip=True) if date_tag else ""

        # Verified purchase
        verified_tag = div.select_one('[data-hook="avp-badge"]')
        verified_purchase = verified_tag is not None

        # Body
        body_tag = div.select_one('[data-hook="review-body"] span')
        body = body_tag.get_text(strip=True) if body_tag else ""

        # Helpful votes  (e.g. "42 people found this helpful")
        helpful_tag = div.select_one('[data-hook="helpful-vote-statement"]')
        helpful_votes = 0
        if helpful_tag:
            text = helpful_tag.get_text(strip=True)
            try:
                helpful_votes = int(text.split()[0].replace(",", ""))
            except (ValueError, IndexError):
                pass

        reviews.append(
            Review(
                asin=asin,
                review_id=review_id,
                title=title,
                rating=rating,
                author=author,
                date=date,
                verified_purchase=verified_purchase,
                body=body,
                helpful_votes=helpful_votes,
                page=page,
            )
        )
    return reviews


def _has_next_page(soup: BeautifulSoup) -> bool:
    """Return True when a 'Next page' link is present on the current page."""
    next_btn = soup.select_one('li.a-last:not(.a-disabled) a')
    return next_btn is not None


def scrape_reviews(
    asin: str,
    max_pages: Optional[int] = None,
    delay: float = 2.0,
) -> list[Review]:
    """
    Scrape all reviews for *asin* from Amazon.

    Parameters
    ----------
    asin:
        Amazon Standard Identification Number (e.g. ``B0DRW3HM8V``).
    max_pages:
        Stop after this many pages (``None`` = no limit).
    delay:
        Minimum seconds to wait between page requests.

    Returns
    -------
    list[Review]
        All scraped reviews, in the order they were retrieved.
    """
    session = _make_session()
    all_reviews: list[Review] = []
    page = 1

    while True:
        logger.info("Fetching page %d for ASIN %s …", page, asin)
        soup = _get_page(session, asin, page)

        if soup is None:
            logger.error("Could not retrieve page %d — stopping.", page)
            break

        page_reviews = _parse_reviews(soup, asin, page)
        if not page_reviews:
            logger.info("No reviews found on page %d — reached the end.", page)
            break

        all_reviews.extend(page_reviews)
        logger.info(
            "  → %d review(s) collected on page %d (total so far: %d)",
            len(page_reviews),
            page,
            len(all_reviews),
        )

        if max_pages and page >= max_pages:
            logger.info("Reached max_pages limit (%d).", max_pages)
            break

        if not _has_next_page(soup):
            logger.info("No more pages — done.")
            break

        page += 1
        sleep_time = delay + random.uniform(0, 1.5)
        time.sleep(sleep_time)

    return all_reviews


def save_json(reviews: list[Review], path: str) -> None:
    try:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump([asdict(r) for r in reviews], fh, ensure_ascii=False, indent=2)
        logger.info("Saved %d reviews to %s", len(reviews), path)
    except OSError as exc:
        logger.error("Failed to write JSON file %s: %s", path, exc)
        raise


def save_csv(reviews: list[Review], path: str) -> None:
    if not reviews:
        logger.warning("No reviews to save.")
        return
    fieldnames = list(asdict(reviews[0]).keys())
    try:
        with open(path, "w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(asdict(r) for r in reviews)
        logger.info("Saved %d reviews to %s", len(reviews), path)
    except OSError as exc:
        logger.error("Failed to write CSV file %s: %s", path, exc)
        raise


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python scraper.py <ASIN>")
        print("Example: python scraper.py B0DRW3HM8V")
        sys.exit(1)
    asin = sys.argv[1]
    logger.info("Starting review scraper for ASIN: %s", asin)

    reviews = scrape_reviews(asin)

    if not reviews:
        logger.warning("No reviews were scraped.")
        sys.exit(1)

    json_path = f"{asin}_reviews.json"
    csv_path = f"{asin}_reviews.csv"
    save_json(reviews, json_path)
    save_csv(reviews, csv_path)

    logger.info("Done! Total reviews collected: %d", len(reviews))


if __name__ == "__main__":
    main()
