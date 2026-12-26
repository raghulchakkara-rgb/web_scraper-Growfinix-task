# PropScrape — Automated Property Listings Web Scraper

**Month 1 — Task 1:** Core Scripting, Automation & Data Handling  
**Tech Stack:** Python, `requests`, `beautifulsoup4`, `csv`, Flask

This project works both as a **command-line script** (`scraper.py`) and as an **interactive web application** (`app.py`) where you enter a public listings URL, fetch and clean the data automatically, inspect it in a table or cards view, and download a neat CSV file.

## Project Structure
```text
property_scraper/
├── app.py                # Flask web server & API endpoints
├── scraper.py            # Core scraper (fetch, clean, auto-detect, CSV export)
├── sample_listings.html  # Practice HTML page with messy data for testing
├── properties.csv        # Sample generated CSV file
├── requirements.txt      # Python dependencies
├── .gitignore            # Keeps venv/ and cache files out of Git
├── templates/
│   └── index.html        # Web interface HTML
└── static/
    ├── style.css         # Stylesheet
    └── app.js            # Frontend interactions (fetch, filter, sort, CSV modal)
```

## Setup

```bash
cd property_scraper
python3 -m venv venv
source venv/bin/activate      # On Windows: venv\Scripts\activate
pip install -r requirements.txt
```

## Option A: Run the Web App (Recommended Demo)

```bash
python app.py
```

Open `http://localhost:5000` in your browser:
1. Click **Try Sample Page** to test instantly with the built-in practice HTML (or paste any static public listings URL).
2. Filter, sort, and switch between **Table** and **Cards** views.
3. Click **Preview CSV** to inspect the raw CSV text or **Download CSV** to save `properties.csv`.
4. Expand **Advanced Options** to switch to **Custom CSS Selectors** or scrape multiple pages (`?page={page}`).

> Built-in demo HTML is also served at `http://localhost:5000/sample`.

## Option B: Run the CLI Script Directly

```bash
# Practice sample HTML
python scraper.py

# Live public URL
python scraper.py --url "https://example.com/properties" --output properties.csv

# Multiple pages with polite delay
python scraper.py --url "https://example.com/properties?page={page}" --pages 3 --delay 2
```

## Notes for Real Websites
- Check the site's `robots.txt` and Terms of Service before scraping.
- Sites that render listings strictly with JavaScript or use bot protection (HTTP 403/429) cannot be scraped with plain `requests` + `BeautifulSoup4`.
- In **Auto-Detect** mode, the scraper tries `.property-card` selectors first, then `schema.org` JSON-LD structured data, and finally common HTML card patterns. For precise extraction on any specific site, inspect the page in browser DevTools and enter its selectors under **Advanced Options**.
