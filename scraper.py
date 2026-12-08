# To use this file from other files, import the file then call the main funtion:
# from scraper import main
# df_scraped = main("news", "data/20261202_gdelt_us.csv", "optional parent dir path")

# In terminal with specific output directory, else disregard --out-dir...:
# python3 scraper.py speeches ./query_speeches/trump_speeches.csv --out-dir ./query_speeches
# Output: Saved 67 articles to query_speeches/trump_speeches_scraped.csv

import argparse
import pandas as pd
import trafilatura
from urllib.parse import urlparse
from curl_cffi import requests
from pathlib import Path
from tqdm.auto import tqdm

BLOCK_PHRASES = (
    "you have been blocked",        "cloudflare ray id",            "just a moment...",
    "verify you are human",         "access denied",                "article was archived",
    "article has been archived",    "this content is archived",     "no longer available",
    "this page requires",           "premium content",
    "please enable it in your browser settings",
)

JUNK_PHRASES = (
    "like us on",                   "follow us on",                 "subscribe to our",
    "sign up for our",              "share this article",           "all rights reserved",
    "getty images",                 "ap photo",                     "file photo",
    "photo by",                     "image credit",                 "published:",
    "updated:",                     "last updated",                 "all rights reserved",
    "copyright",                    "for subscribers",              "click here",
    "let us know",
)

END_PHRASES = (
    "suggested Reading",            "support from readers",         "stay informed and connected",
    "copy article link",            "most popular\s+articles",      "videos sponsored by:",
    "sign up for our\s+\w+\s+newsletter",                           "subscribe to\s+the\s+",
)

GENERIC_PATHS = {"", "home", "index", "index.html", "news", "404", "error"}

pol_codes = {'GOV', 'LEG', 'OPP', 'ELI', 'JUD', 'MIL', 'REB', 'UAF'}

def filter_data(df):
    # Filter to only politics related articles
    df = df[
        (df['Actor1Code'].str.contains('USA', na=False) & 
        df['Actor1Code'].str.contains('|'.join(pol_codes), na=False)) |
        (df['Actor2Code'].str.contains('USA', na=False) & 
        df['Actor2Code'].str.contains('|'.join(pol_codes), na=False))
    ]
    urls = df[['SQLDATE', 'SOURCEURL']]
    urls = urls.drop_duplicates(subset=['SOURCEURL'], ignore_index=True)
    urls.columns = ['date', 'url']
    return urls

def clean_line(lines):
    clean_lines = []
    for line in lines.splitlines():
        line = line.strip()
        if not line:
            continue
        if any(p in line.lower() for p in JUNK_PHRASES):
            continue
        clean_lines.append(line)
    return clean_lines


def scrape_text(urls):
    pbar = tqdm(
        zip(urls['date'], urls['url']),
        total=len(urls),
        desc="Scraping URLs",
        unit="url",
        bar_format="{l_bar}{bar}| {n_fmt}/{total_fmt} [{elapsed}<{remaining}, {rate_inv_fmt}{postfix}]",
    )
    # Iterate through all websites, scrape it and output the title, url and text to a csv file
    rows = []
    with requests.Session(impersonate="chrome") as session:
        for date, url in pbar:
            try:
                resp = session.get(url, timeout=(3, 5))
                if resp.status_code != 200:
                    continue

                # Skip homepage redirects and archive pages
                final_path = urlparse(resp.url).path.strip("/").lower()
                if final_path in GENERIC_PATHS or "/archive" in resp.url.lower():
                    continue

                doc = trafilatura.bare_extraction(
                    resp.text,
                    url=resp.url,
                    target_language="en",
                    with_metadata=True,
                    favor_precision=True,
                    include_comments=False,
                    include_tables=False,
                )

                if not (doc and doc.text and len(doc.text.strip()) > 150):
                    continue

                title = doc.title or ""
                combined = f"{title} {doc.text[:1000]}".lower()
                if any(p in combined for p in BLOCK_PHRASES):
                    continue

                clean_title = " ".join(title.split())
                clean_lines = clean_line(doc.text)
                clean_text = " ".join(clean_lines)
                rows.append({"date": date, "title": clean_title, "url": resp.url, "text": clean_text})

            except Exception:
                continue

    results = pd.DataFrame(rows)

    # Dropping duplicates by title, assuming the actual article has be archived and redircts to the same link
    results = results.drop_duplicates(subset=["title"], keep=False)
    return results

# def speeches(df):
#     urls = df[['date', 'url']]
#     urls.columns = ['date', 'url']
#     return urls

def save_text(file, name=None, out_dir="./scraped_texts"):
    out_path = Path(out_dir)
    # Only for use to saving the file to a different directory other than scraped_texts
    out_path.mkdir(parents=True, exist_ok=True)

    save_file = out_path / f"{name or Path(file).stem}_scraped.csv"
    file.to_csv(save_file, index=False)
    print(f"Saved {len(file)} articles to {save_file}")

def main(article, file, out_dir="./scraped_texts"):
    df = pd.read_csv(file)
    if article == "news":
        urls = filter_data(df)
    elif article == "speeches":
        urls = df[['date', 'url']]
        # urls.columns = ['date', 'url']
    results = scrape_text(urls)

    name = Path(file).stem
    save_text(results, name, out_dir)

    return results

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Scrape article text from a CSV.")
    parser.add_argument("article", help="Article type: news/speeches")
    parser.add_argument("file", help="Path to the input CSV file")
    parser.add_argument("--out-dir", default="./scraped_texts", help="Output folder")
    # parser.add_argument("--limit", type=int, default=None, help="Max rows to process")

    args = parser.parse_args()
    main(**vars(args))