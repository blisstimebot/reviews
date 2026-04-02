# reviews

Amazon product review scraper — fetches **all** reviews for any Amazon product
and saves them to **JSON** and **CSV** files.

## Requirements

* Python 3.10+
* Install dependencies:

```bash
pip install -r requirements.txt
```

## Usage

```bash
# Scrape reviews for a product by ASIN
python scraper.py <ASIN>
```

Example:

```bash
python scraper.py B0DRW3HM8V
```

Output files are written to the current directory:

| File | Description |
|------|-------------|
| `<ASIN>_reviews.json` | All reviews in JSON format (UTF-8, pretty-printed) |
| `<ASIN>_reviews.csv`  | All reviews in CSV format (UTF-8)                  |

## Output fields

| Field | Description |
|-------|-------------|
| `asin` | Product ASIN |
| `review_id` | Amazon internal review ID |
| `title` | Review title |
| `rating` | Star rating (1.0 – 5.0) |
| `author` | Reviewer display name |
| `date` | Review date string as shown on Amazon |
| `verified_purchase` | `true` / `false` |
| `body` | Full review text |
| `helpful_votes` | Number of "helpful" votes |
| `page` | Pagination page the review was collected from |

## Notes

* The scraper adds a randomised delay between requests (default ≥ 2 s) to
  avoid triggering Amazon's rate-limiting.
* Amazon occasionally blocks automated requests; if you encounter persistent
  HTTP 503 / CAPTCHA responses, consider using a proxy or running the scraper
  at a slower pace by increasing the `delay` parameter in `scrape_reviews()`.
* This tool is for personal research use only. Respect Amazon's
  [Conditions of Use](https://www.amazon.com/gp/help/customer/display.html?nodeId=508088).
