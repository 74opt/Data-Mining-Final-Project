import pandas as pd
import textwrap
import trafilatura
from urllib.parse import urlparse
from curl_cffi import requests
from pathlib import Path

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
    "let us know.",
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
    urls = df['SOURCEURL'].drop_duplicates(ignore_index=True)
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
    # Iterate through all websites, scrape it and output the title, url and text to a csv file
    rows = []
    with requests.Session(impersonate="chrome") as session:
        for url in urls:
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
                    # favor_recall=True,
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

                # results.loc[len(results)] = [clean_title, resp.url, clean_text]
                rows.append({"title": clean_title, "url": resp.url, "text": clean_text})

            except Exception:
                continue

    results = pd.DataFrame(rows)

    # Dropping duplicates by title, assuming the actual article has be archived
    results = results.drop_duplicates(subset=["title"], keep=False)
    return results

def main(file):
    df = pd.read_csv(file)
    name = Path(file).stem
    urls = filter_data(df)
    results = scrape_text(urls)
    results.to_csv(f"./scraped_texts/{name}_scraped.csv", index=False)
    return results