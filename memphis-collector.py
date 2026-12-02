
import csv
import json
import re
import time
import urllib.parse
import urllib.request
import urllib.error
from getpass import getpass
from datetime import datetime, timezone

# ==================================================
# COLossUS / MEMPHIS RESEARCH COLLECTOR
# ==================================================

START_DATE = "2024-05-01T00:00:00Z"
END_DATE = "2024-09-01T00:00:00Z"  # Exclusive

MAX_TOTAL_POSTS = 500
MAX_PER_SEARCH = 100
PAGE_SIZE = 100

OUTPUT_ALL = "colossus_all_relevant.csv"
OUTPUT_DIRECT = "colossus_direct.csv"
OUTPUT_INFRA = "colossus_infrastructure.csv"
OUTPUT_COMMUNITY = "colossus_community.csv"

LOGIN_URL = (
    "https://bsky.social/xrpc/"
    "com.atproto.server.createSession"
)

APPVIEW_DID = "did:web:api.bsky.app#bsky_appview"

# ==================================================
# SEARCH TERMS
# ==================================================

SEARCH_TERMS = [
    "Colossus",
    "Colossus Memphis",
    "xAI Memphis",
    "xAI",
    "Memphis data center",
    "Memphis datacenter",
    "AI data center",
    "Boxtown",
    "Whitehaven",
    "South Memphis data center",
    "Memphis supercomputer",
    "Memphis gas turbines",
    "Memphis air pollution",
    "Memphis environmental justice",
    "Memphis Community Against Pollution",
    "xAI turbines",
    "xAI pollution",
    "Colossus emissions",
    "Colossus power"
]

# ==================================================
# RELEVANCE KEYWORDS
# ==================================================

PROJECT_TERMS = [
    "colossus",
    "xai",
    "x.ai"
]

LOCATION_TERMS = [
    "memphis",
    "boxtown",
    "whitehaven",
    "south memphis",
    "shelby county",
    "southwest memphis"
]

INFRASTRUCTURE_TERMS = [
    "data center",
    "datacenter",
    "supercomputer",
    "gpu",
    "computing facility",
    "ai infrastructure",
    "server farm",
    "gas turbine",
    "gas turbines",
    "turbine",
    "power generation",
    "power plant",
    "electric grid",
    "electricity",
    "natural gas"
]

IMPACT_TERMS = [
    "pollution",
    "emissions",
    "air quality",
    "environment",
    "environmental justice",
    "protest",
    "protesting",
    "residents",
    "community",
    "health",
    "asthma",
    "noise",
    "water",
    "electricity",
    "energy",
    "power",
    "permit",
    "permits",
    "zoning",
    "regulation",
    "tax",
    "jobs",
    "economic impact",
    "utility",
    "ratepayer",
    "climate"
]

# ==================================================
# TEXT MATCHING
# ==================================================

def normalize(text):
    text = (text or "").lower()
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"[^a-z0-9\s.]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def contains_any(text, terms):
    return any(
        re.search(
            r"(?<![a-z0-9])" +
            re.escape(normalize(term)) +
            r"(?![a-z0-9])",
            text
        )
        for term in terms
    )


def classify_post(text):

    clean = normalize(text)

    project = contains_any(clean, PROJECT_TERMS)
    location = contains_any(clean, LOCATION_TERMS)
    infrastructure = contains_any(
        clean, INFRASTRUCTURE_TERMS
    )
    impact = contains_any(clean, IMPACT_TERMS)

    # Direct project discussion
    if project and (
        location or infrastructure or impact
    ):
        return "direct_project"

    # Local infrastructure discussion
    if (
        location and infrastructure
    ) or (
        project and infrastructure
    ):
        return "infrastructure"

    # Community and environmental discussion
    if (
        location
        and impact
        and (project or infrastructure)
    ):
        return "community"

    return None


# ==================================================
# API REQUEST
# ==================================================

def api_request(url, method="GET", data=None, headers=None):

    body = None

    if data is not None:
        body = json.dumps(data).encode("utf-8")

    request = urllib.request.Request(
        url,
        data=body,
        method=method,
        headers=headers or {}
    )

    with urllib.request.urlopen(
        request, timeout=45
    ) as response:

        return json.loads(
            response.read().decode("utf-8")
        )


# ==================================================
# AUTHENTICATION
# ==================================================

print("\n====================================")
print("COLossUS MEMPHIS RESEARCH COLLECTOR")
print("====================================\n")

identifier = input(
    "Bluesky username or email: "
).strip()

password = getpass(
    "Bluesky APP password: "
).strip()

print("\nConnecting to Bluesky...")

try:

    session = api_request(
        LOGIN_URL,
        method="POST",
        data={
            "identifier": identifier,
            "password": password
        },
        headers={
            "Content-Type": "application/json"
        }
    )

    access_token = session["accessJwt"]

    print("Login successful!")

except Exception as error:

    print("\nLOGIN FAILED:", error)
    print("Check your username and app password.")
    raise SystemExit


# ==================================================
# FIND PERSONAL DATA SERVER
# ==================================================

pds = "https://bsky.social"

for service in session.get(
    "didDoc", {}
).get("service", []):

    if service.get("type") == "AtprotoPersonalDataServer":
        pds = service["serviceEndpoint"]
        break

SEARCH_URL = (
    pds.rstrip("/") +
    "/xrpc/app.bsky.feed.searchPosts"
)

HEADERS = {
    "Authorization": "Bearer " + access_token,
    "atproto-proxy": APPVIEW_DID
}

# ==================================================
# SEARCH POSTS
# ==================================================

all_posts = {}
search_errors = []

def search_posts(term):

    cursor = None
    found_for_term = 0

    while (
        found_for_term < MAX_PER_SEARCH
        and len(all_posts) < MAX_TOTAL_POSTS
    ):

        params = {
            "q": term,
            "since": START_DATE,
            "until": END_DATE,
            "lang": "en",
            "sort": "latest",
            "limit": PAGE_SIZE
        }

        if cursor:
            params["cursor"] = cursor

        url = (
            SEARCH_URL + "?" +
            urllib.parse.urlencode(params)
        )

        try:

            data = api_request(
                url,
                headers=HEADERS
            )

        except urllib.error.HTTPError as error:

            message = error.read().decode(
                "utf-8", errors="replace"
            )

            print(
                f"\nAPI ERROR {error.code}: {term}"
            )
            print(message[:400])

            search_errors.append({
                "term": term,
                "error": str(error.code),
                "message": message[:400]
            })

            break

        except Exception as error:

            print(
                f"\nCONNECTION ERROR: {error}"
            )

            search_errors.append({
                "term": term,
                "error": "connection",
                "message": str(error)
            })

            break

        results = data.get("posts", [])

        if not results:
            break

        for item in results:

            record = item.get("record", {})
            uri = item.get("uri", "")

            if not uri or uri in all_posts:
                continue

            created = record.get("createdAt", "")

            try:
                post_date = datetime.fromisoformat(
                    created.replace("Z", "+00:00")
                )

                start = datetime(
                    2024, 5, 1, tzinfo=timezone.utc
                )

                end = datetime(
                    2024, 9, 1, tzinfo=timezone.utc
                )

                if not (start <= post_date < end):
                    continue

            except (ValueError, TypeError):
                continue

            text = record.get("text", "")

            category = classify_post(text)

            # Exclude unrelated search results
            if not category:
                continue

            author = item.get("author", {})
            handle = author.get("handle", "")

            post = {
                "post_id": uri,
                "date_time_utc": created,
                "post_text": text,
                "author": handle,
                "platform": "Bluesky",
                "search_term": term,
                "research_category": category,
                "project_relevance": "Relevant keyword match",
                "geographic_status":
                    "Memphis mentioned or contextually referenced; "
                    "physical location unverified",
                "latitude": "",
                "longitude": "",
                "post_url":
                    "https://bsky.app/profile/" +
                    handle +
                    "/post/" +
                    uri.split("/")[-1]
            }

            all_posts[uri] = post
            found_for_term += 1

            if len(all_posts) >= MAX_TOTAL_POSTS:
                break

        cursor = data.get("cursor")

        if not cursor:
            break

        time.sleep(0.5)

    print(
        f"  Relevant unique posts: {found_for_term}"
    )


# ==================================================
# RUN COLLECTION
# ==================================================

print("\nStarting historical collection...")
print("Research period: May-August 2024")
print("Maximum records:", MAX_TOTAL_POSTS)

for index, term in enumerate(SEARCH_TERMS, 1):

    if len(all_posts) >= MAX_TOTAL_POSTS:
        print("\nMaximum collection size reached.")
        break

    print(
        f"\n[{index}/{len(SEARCH_TERMS)}] Searching: {term}"
    )

    search_posts(term)

    print(
        "Total unique relevant posts:",
        len(all_posts)
    )


# ==================================================
# PREPARE DATASETS
# ==================================================

records = list(all_posts.values())

records.sort(
    key=lambda p: p["date_time_utc"]
)

direct = [
    p for p in records
    if p["research_category"] == "direct_project"
]

infrastructure = [
    p for p in records
    if p["research_category"] == "infrastructure"
]

community = [
    p for p in records
    if p["research_category"] == "community"
]


# ==================================================
# CSV EXPORT
# ==================================================

def save_csv(filename, data):

    if not data:
        print("No records to save:", filename)
        return

    with open(
        filename,
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=data[0].keys()
        )

        writer.writeheader()
        writer.writerows(data)

    print("Saved:", filename)


print("\n====================================")
print("COLLECTION COMPLETE")
print("====================================")

save_csv(OUTPUT_ALL, records)
save_csv(OUTPUT_DIRECT, direct)
save_csv(OUTPUT_INFRA, infrastructure)
save_csv(OUTPUT_COMMUNITY, community)

# Save API errors separately
if search_errors:

    with open(
        "colossus_search_errors.csv",
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=[
                "term", "error", "message"
            ]
        )

        writer.writeheader()
        writer.writerows(search_errors)

# ==================================================
# SUMMARY
# ==================================================

print("\nRESEARCH SUMMARY")
print("------------------------------------")
print("Total relevant posts:", len(records))
print("Direct project posts:", len(direct))
print("Infrastructure posts:", len(infrastructure))
print("Community posts:", len(community))
print("Search errors:", len(search_errors))
print("------------------------------------")

if records:
    print(
        "First post:",
        records[0]["date_time_utc"]
    )
    print(
        "Last post:",
        records[-1]["date_time_utc"]
    )

print("\nOriginal source data was not modified.")
print("Review the CSV files before analysis.")

access_token = None
password = None
