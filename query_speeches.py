# Other files
# from query_speeches import main
# FORMAT : df_speeches = main("MM-DD_YYYY", "MM-DD_YYYY", "person")
# df_speeches = main("11-09-2016", "11-03-2020", "Trump")

# In terminal:
# python3 speeches.py start_date end_date person(1 word or in "")
# python3 speeches.py 11-09-2016 11-03-2020 Trump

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


def get_person_facet(
    session,
    name: str,
    start_date: str = "",
    end_date: str = "",
    exclude_second_term: bool = True,
) -> str:
    query_words = keywords(name)
    if not query_words:
        return ""
    # Look up APP's internal numeric person2 ID from the Advanced Search dropdown.
    parts = [p.capitalize() for p in name.split()]
    kw = " ".join(dict.fromkeys([parts[0], parts[-1]]))

    params = {
        "field-keywords": kw,
        "field-keywords2": "",
        "field-keywords3": "",
        "from[date]": start_date,
        "to[date]": end_date,
        "person2": "",
        "items_per_page": 5,
    }

    resp = session.get(SEARCH_URL, params=params, timeout=(10, 15))
    soup = BeautifulSoup(resp.text, "html.parser")
    select = soup.select_one("select.facetapi-multiselect-field-docs-person")
    if not select:
        return ""
    for opt in select.find_all("option"):
        val = opt.get("value", "")
        label = opt.get_text(strip=True)
        if exclude_second_term and "2nd term" in label.lower():
            continue
        if val and query_words.issubset(keywords(opt.get_text(strip=True))):
            return val
    return ""

def keywords(text: str) -> set[str]:
    return set("".join(ch if ch.isalnum() else " " for ch in text.lower()).split())

def search_app_speeches(
    start_date: str,            # MM-DD-YYYY, e.g. "08-01-2020"
    end_date: str,              # MM-DD-YYYY, e.g. "11-02-2020"
    # person_name: str = None,    # e.g. "Biden" or "Trump" (for presidents)
    # speaker_filter: str = None, # fallback name filter for non-president candidates
    person: str,
    speeches_only: bool = True,
    max_pages: int = 50,
) -> pd.DataFrame:
    records = []
    with requests.Session(impersonate="chrome") as session:
        person_facet = get_person_facet(session, person, start_date, end_date) if person else ""

        target_words = keywords(person) if (person and not person_facet) else set()

        # kw_filter = ""
        # if person and not person_id:
        #     target_words = keywords(person)
        #     parts = [p.capitalize() for p in person.split()]
        #     kw_filter = " ".join(dict.fromkeys([parts[0], parts[-1]]))

        current_start = start_date
        while True:
            hit_end = False
            last_raw_date = None
            for page in tqdm(range(max_pages), desc="Searching APP", unit="page"):
                params = {
                    "field-keywords": "",
                    "field-keywords2": "",
                    "field-keywords3": "",
                    "from[date]": current_start,
                    "to[date]": end_date,
                    "person2": "",
                    "items_per_page": 100,
                    "order": "field_docs_start_date_time_value",
                    "sort": "asc",
                    "page": page,
                }
                if person_facet:
                    params["f[0]"] = person_facet

                resp = session.get(SEARCH_URL, params=params, timeout=(10, 15))
                if resp is None or resp.status_code != 200:
                    hit_end = True
                    break

                soup = BeautifulSoup(resp.text, "html.parser")
                rows = soup.select("table.views-table tbody tr")
                if not rows:
                    hit_end = True
                    break

                for row in rows:
                    cols = row.find_all("td")
                    if len(cols) < 3:
                        continue

                    date_str = cols[0].get_text(strip=True)
                    last_raw_date = date_str
                    speaker = cols[1].get_text(strip=True)
                    link_tag = cols[2].find("a")
                    if not link_tag:
                        continue

                    if ";" in speaker:
                        continue
                    if target_words and not target_words.issubset(keywords(speaker)):
                        continue

                    title = link_tag.get_text(strip=True)
                    if speeches_only and not any(w in title.lower() for w in SPEECH_WORDS):
                        continue

                    records.append({
                        "date": date_str,
                        "speaker": speaker,
                        "title": title,
                        "url": BASE_URL + link_tag["href"],
                    })

                time.sleep(1)

            if hit_end or not last_raw_date:
                break

            # If the articles continues beyond 100 pages, it picks up from where it got cut off
            next_start = pd.to_datetime(last_raw_date).strftime("%m-%d-%Y")
            if next_start == current_start:
                break
            current_start = next_start

    df = pd.DataFrame(records)
    return df.drop_duplicates(subset=["url"]).reset_index(drop=True) if not df.empty else df

def main(start, end, person,):
    df_links = search_app_speeches(
        start_date=start,   # MM-DD-YYYY
        end_date=end,       # MM-DD-YYYY
        person=person,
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

    args = parser.parse_args()
    main(**vars(args))