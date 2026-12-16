"""Job-ad count: which tools do real Data Engineer ads name, in the US and Europe?

THROWAWAY SPIKE. It feeds the cloud decision (step 3 in docs/planning/decisions.md).

Three public sources, no login and no scraping of private pages:
  - Hacker News "Ask HN: Who is hiring?" threads (Algolia API), last 12 months.
    Mostly US and remote companies, many startups.
  - Greenhouse job-board API of about 30 well-known tech companies. Mostly US
    big tech, with some European offices.
  - Arbeitnow job board API. Mostly Germany and nearby countries.

Each ad is checked for tool names with simple word patterns. The numbers are
rough: small samples, and each source has its own bias (see the printed notes).

Run it from the project root:
    uv run python spikes/job_count/count.py
"""

import html
import json
import re
import time
from collections import Counter
from pathlib import Path

import requests

DATA_DIR = Path(__file__).parent / "data"  # git-ignored, can be downloaded again
TIMEOUT_SECONDS = 30

HN_MONTHS = 12  # how many monthly "Who is hiring?" threads to read

# Companies whose job boards run on Greenhouse, which has a public API for career
# pages. A hand-picked list of well-known tech companies: this sample is biased
# towards large tech firms. Names that do not exist are skipped.
GREENHOUSE_BOARDS = [
    "stripe",
    "airbnb",
    "databricks",
    "datadog",
    "cloudflare",
    "instacart",
    "robinhood",
    "reddit",
    "coinbase",
    "figma",
    "mongodb",
    "twilio",
    "lyft",
    "pinterest",
    "dropbox",
    "asana",
    "okta",
    "elastic",
    "gitlab",
    "samsara",
    "squarespace",
    "affirm",
    "brex",
    "carta",
    "discord",
    "duolingo",
    "gusto",
    "webflow",
    "toast",
    "peloton",
    "betterment",
    "chime",
    "vercel",
    "anthropic",
]
ARBEITNOW_PAGES = 10  # 100 jobs per page, we stop earlier if the pages run out

# An ad counts as a Data Engineer ad if its title (or, on HN, its first lines) says so.
DATA_ENGINEER = re.compile(r"data\s+(platform\s+)?engineer|dataengineer", re.IGNORECASE)

# Tool name -> pattern. Cloud groups include their best-known services, because
# many ads write "Redshift" or "BigQuery" and never the cloud's name.
TOOLS = {
    "AWS (any)": r"\baws\b|amazon web services|redshift|athena|\bs3\b|\bemr\b|sagemaker",
    "Azure (any)": r"\bazure\b|synapse|\badls\b",
    "GCP (any)": r"\bgcp\b|google cloud|bigquery|dataproc",
    "Snowflake": r"snowflake",
    "Databricks": r"databricks",
    "Spark": r"\bspark\b|pyspark",
    "Airflow": r"airflow",
    "dbt": r"\bdbt\b",
    "Terraform": r"terraform",
    "Kafka": r"kafka",
    "Docker": r"docker",
    "Kubernetes": r"kubernetes|\bk8s\b",
    "Python": r"python",
    "SQL": r"\bsql\b",
}
TOOL_PATTERNS = {name: re.compile(p, re.IGNORECASE) for name, p in TOOLS.items()}

# Where is the job? Looked up in the first lines of an HN ad, where companies put
# "Company | City | Remote | Role". Rough on purpose.
US_WORDS = re.compile(
    r"\bUS\b|\bUSA\b|U\.S\.|united states|new york|\bNYC\b|san francisco|\bSF\b|bay area"
    r"|seattle|boston|austin|chicago|los angeles|california|texas|colorado|denver|atlanta"
    r"|washington|\bNY\b|\bCA\b|\bTX\b|\bMA\b",
)
EUROPE_WORDS = re.compile(
    r"europe|\bEU\b|\bUK\b|united kingdom|london|germany|berlin|munich|france|paris"
    r"|netherlands|amsterdam|spain|barcelona|madrid|portugal|lisbon|ireland|dublin"
    r"|poland|warsaw|sweden|stockholm|denmark|copenhagen|switzerland|zurich|italy"
    r"|austria|vienna|\bCET\b|\bEMEA\b|\bGMT\b",
    re.IGNORECASE,
)


def clean(text: str) -> str:
    """HTML to plain text."""
    text = html.unescape(text or "")
    return html.unescape(re.sub(r"<[^>]+>", " ", text))


def get_json(url: str) -> dict:
    response = requests.get(url, timeout=TIMEOUT_SECONDS)
    response.raise_for_status()
    return response.json()


def region(header: str) -> str:
    """'US', 'Europe', 'both' or 'unknown' from the first lines of an ad."""
    us, europe = bool(US_WORDS.search(header)), bool(EUROPE_WORDS.search(header))
    if us and europe:
        return "both"
    return "US" if us else "Europe" if europe else "unknown"


def load_hn_ads() -> list[dict]:
    ads = []
    found = get_json(
        "https://hn.algolia.com/api/v1/search_by_date?tags=story,author_whoishiring&hitsPerPage=60"
    )["hits"]
    threads = [h for h in found if "who is hiring" in h["title"].lower()][:HN_MONTHS]
    for hit in threads:
        month, story_id = hit["created_at"][:7], hit["objectID"]
        thread = get_json(f"https://hn.algolia.com/api/v1/items/{story_id}")
        top_level = thread.get("children", [])  # one comment = one company's ad
        for comment in top_level:
            text = clean(comment.get("text"))
            header = text[:300]  # the first lines hold company, place and role
            if DATA_ENGINEER.search(header):
                ads.append(
                    {"source": f"HN {month}", "region": region(header), "text": text}
                )
        print(f"  HN {month}: {len(top_level)} ads in the thread")
    return ads


def load_arbeitnow_ads() -> list[dict]:
    ads, seen = [], 0
    for page in range(1, ARBEITNOW_PAGES + 1):
        data = get_json(f"https://www.arbeitnow.com/api/job-board-api?page={page}")
        jobs = data.get("data", [])
        if not jobs:
            break
        seen += len(jobs)
        for job in jobs:
            if DATA_ENGINEER.search(job.get("title", "")):
                text = clean(job.get("description"))
                ads.append(
                    {
                        "source": "Arbeitnow",
                        "region": "Europe",
                        "title": job.get("title"),
                        "text": text,
                    }
                )
        time.sleep(1)  # be polite to a free API
    print(f"  Arbeitnow: {seen} jobs looked at")
    return ads


def load_greenhouse_ads() -> list[dict]:
    ads, boards_found, jobs_seen = [], 0, 0
    for board in GREENHOUSE_BOARDS:
        url = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true"
        try:
            jobs = get_json(url).get("jobs", [])
        except requests.RequestException:
            continue  # this company has no board under that name
        boards_found += 1
        jobs_seen += len(jobs)
        for job in jobs:
            if DATA_ENGINEER.search(job.get("title", "")):
                place = (job.get("location") or {}).get("name", "")
                ads.append(
                    {
                        "source": "Greenhouse",
                        "region": region(place),
                        "title": job.get("title"),
                        "text": clean(job.get("content")),
                    }
                )
        time.sleep(0.5)
    print(f"  Greenhouse: {boards_found} boards, {jobs_seen} jobs looked at")
    return ads


def report(label: str, ads: list[dict]) -> None:
    n = len(ads)
    print(f"\n{label}: {n} Data Engineer ads")
    if n < 10:
        print("  (too few ads for percentages to mean much)")
    counts = Counter()
    for ad in ads:
        for name, pattern in TOOL_PATTERNS.items():
            counts[name] += bool(pattern.search(ad["text"]))
    for name in TOOLS:
        share = 100 * counts[name] / n if n else 0
        print(f"  {name:12} {counts[name]:4}  {share:5.1f}%")
    none = sum(
        not any(
            TOOL_PATTERNS[c].search(ad["text"])
            for c in ("AWS (any)", "Azure (any)", "GCP (any)")
        )
        for ad in ads
    )
    print(f"  no cloud named: {none} ads ({100 * none / n if n else 0:.1f}%)")


def main() -> None:
    print("Downloading ads")
    hn = load_hn_ads()
    arbeitnow = load_arbeitnow_ads()
    greenhouse = load_greenhouse_ads()

    DATA_DIR.mkdir(exist_ok=True)
    (DATA_DIR / "ads.json").write_text(json.dumps(hn + arbeitnow + greenhouse))

    us = [a for a in hn + greenhouse if a["region"] in ("US", "both")]
    europe = [a for a in hn + greenhouse + arbeitnow if a["region"] == "Europe"]
    report("US (HN + Greenhouse; place says US)", us)
    report("Europe (HN + Greenhouse + Arbeitnow; place says Europe)", europe)
    report("  of which Arbeitnow only", arbeitnow)
    report("Everything counted", hn + greenhouse + arbeitnow)
    for name, group in (("HN", hn), ("Greenhouse", greenhouse)):
        print(f"\n{name} ads by region:", dict(Counter(a["region"] for a in group)))
    print(
        "\nNotes: HN is startup-heavy and mostly US/remote; Arbeitnow is Germany-centric and "
        "many ads are in German. A tool counts if its name appears anywhere in the ad."
    )


if __name__ == "__main__":
    main()
