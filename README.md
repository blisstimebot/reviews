# Amazon Product Review Scraper

Scrapes **all** reviews for a given Amazon product by ASIN or product URL.  
Reviews are saved as a structured JSON file.

## Requirements

- Python 3.10+
- Dependencies: `requests`, `beautifulsoup4`, `lxml`

## Setup

```bash
pip install -r requirements.txt
```

## Usage

### Basic – scrape by ASIN

```bash
python scrape_reviews.py B0DRW3HM8V
```

### Scrape by full URL

```bash
python scrape_reviews.py "https://www.amazon.com/dp/B0DRW3HM8V"
```

### Options

| Flag | Description | Default |
|---|---|---|
| `--output` / `-o` | Output JSON file path | `<ASIN>_reviews.json` |
| `--sort-by` | Sort order: `recent` or `helpful` | `recent` |
| `--max-pages` | Limit the number of pages to scrape | all pages |
| `--delay` | Seconds to wait between page requests | `2.0` |
| `--print` | Also print reviews to stdout | off |

### Examples

```bash
# Save to a custom file
python scrape_reviews.py B0DRW3HM8V -o my_reviews.json

# Only scrape the first 5 pages, sorted by helpfulness
python scrape_reviews.py B0DRW3HM8V --max-pages 5 --sort-by helpful

# Print reviews to the terminal as well
python scrape_reviews.py B0DRW3HM8V --print
```

## Output Format

Reviews are saved as a JSON array. Each review object contains:

```json
{
  "id": "R3EXAMPLE123",
  "author": "John D.",
  "rating": 5.0,
  "title": "Great product!",
  "date": "Reviewed in the United States on March 15, 2025",
  "verified_purchase": true,
  "body": "This product exceeded my expectations...",
  "helpful_votes": 12
}
```

## Notes

- Amazon may block requests if too many are made in a short period (CAPTCHA).  
  Increase `--delay` if you encounter issues.
- This tool is intended for personal, non-commercial research use only.  
  Respect Amazon's Terms of Service.