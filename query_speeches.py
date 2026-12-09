# Other files
# from query_speeches import main
# FORMAT : df_speeches = main("MM-DD_YYYY", "MM-DD_YYYY", "person", is_president_ever)
# df_speeches = main("11-09-2016", "11-03-2020", "Trump", True)

# In terminal:
# python3 speeches.py start_date end_date person(1 word) president_ever?(True/false)
# python3 speeches.py 11-09-2016 11-03-2020 Trump True

# election dates
# November 6, 2012
# November 8, 2016      11-07-2012 11-08-2016   Donald Trump + Hillary Clinton
# November 3, 2020      11-09-2016 11-03-2020   Joe Biden + Donald Trump
# November 5, 2024      11-04-2020 11-05-2024   Donald Trump + Kamala Harris



import argparse
import time
import pandas as pd
from bs4 import BeautifulSoup
from curl_cffi import requests
from tqdm.auto import tqdm

BASE_URL = "https://www.presidency.ucsb.edu"
SEARCH_URL = f"{BASE_URL}/advanced-search"
SPEECH_WORDS = ("remarks", "address", "speech", "debate")


def get_person_id(session, name_query: str) -> str:
    """Look up APP's internal numeric person2 ID from the Advanced Search dropdown."""
    soup = BeautifulSoup(session.get(SEARCH_URL, timeout=10).text, "html.parser")
    select = soup.find("select", {"name": "person2"})
    if not select:
        return ""
    for opt in select.find_all("option"):
        if name_query.lower() in opt.get_text(strip=True).lower():
            return opt["value"]
    # raise ValueError(f"'{name_query}' not found in Presidents dropdown (try speaker filter instead).")
    return ""

def _tokens(text: str) -> set[str]:
    return set("".join(ch if ch.isalnum() else " " for ch in text.lower()).split())

def search_app_speeches(
    start_date: str,            # MM-DD-YYYY, e.g. "08-01-2020"
    end_date: str,              # MM-DD-YYYY, e.g. "11-02-2020"
    person_name: str = None,    # e.g. "Biden" or "Trump" (for presidents)
    speaker_filter: str = None, # fallback name filter for non-president candidates
    speeches_only: bool = True,
    max_pages: int = 100,
) -> pd.DataFrame:
    records = []
    with requests.Session(impersonate="chrome") as session:
        if person_name:
            person_id = get_person_id(session, person_name) if person_name else ""

        target_tokens = _tokens(speaker_filter) if speaker_filter else set()
        kw_filter = ""
        if not person_id and speaker_filter:
            parts = [p.capitalize() for p in speaker_filter.split()]
            kw_filter = " ".join(dict.fromkeys([parts[0], parts[-1]]))

        for page in tqdm(range(max_pages), desc="Searching APP", unit="page"):
            params = {
                "field-keywords": kw_filter,
                "field-keywords2": "",
                "field-keywords3": "",
                "from[date]": start_date,
                "to[date]": end_date,
                "person2": person_id,
                "items_per_page": 100,
                "page": page,
            }
            resp = session.get(SEARCH_URL, params=params, timeout=(10, 15))
            if resp is None or resp.status_code != 200:
                break

            soup = BeautifulSoup(resp.text, "html.parser")
            rows = soup.select("table.views-table tbody tr")
            if not rows:
                break

            for row in rows:
                cols = row.find_all("td")
                if len(cols) < 3:
                    continue

                date_str = cols[0].get_text(strip=True)
                speaker = cols[1].get_text(strip=True)
                link_tag = cols[2].find("a")
                if not link_tag:
                    continue

                title = link_tag.get_text(strip=True)
                if target_tokens and not target_tokens.issubset(_tokens(speaker)):
                    continue
                if speeches_only and not any(w in title.lower() for w in SPEECH_WORDS):
                    continue

                records.append({
                    "date": date_str,
                    "speaker": speaker,
                    "title": title,
                    "url": BASE_URL + link_tag["href"],
                })

            time.sleep(1.5)

    return pd.DataFrame(records)

def main(start, end, person, is_president=False):
    # Presidents search
    if is_president:
        df_links = search_app_speeches(
            start_date=start,   # MM-DD-YYYY
            end_date=end,       # MM-DD-YYYY
            person_name=person,
        )
    else:
        # Non-presidents search
        df_links = search_app_speeches(
            start_date=start,
            end_date=end,
            speaker_filter=person,
        )

    save_file = f"./speeches/{person}_{start}_{end}_speeches.csv"
    df_links.to_csv(save_file, index=False)
    print(f"Saved {len(df_links)} speeches to {save_file}")
    return df_links

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Scrape article text from a CSV.")
    parser.add_argument("start", help="Start date for querying speeches")
    parser.add_argument("end", help="End date for querying speeches")
    parser.add_argument("person", help="Person for querying speeches")
    parser.add_argument("is_president", help="Is the person to query a president? True/False")

    args = parser.parse_args()
    main(**vars(args))