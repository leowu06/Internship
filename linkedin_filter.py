import os
import json
import requests
from bs4 import BeautifulSoup
import re
from datetime import datetime, timedelta, timezone
import time

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

# ---------------------------------------------------------------------------
# KEYWORDS — all matched as whole words/phrases (so "intern" no longer matches
# "international", "ml" no longer matches "html", "risk" is not "risky" etc.)
# ---------------------------------------------------------------------------

# Level gate: the posting must be an internship-type role
LEVEL_KEYWORDS = ["intern", "interns", "internship", "internships", "working student",
                  "werkstudent", "student", "stage", "stagiair", "trainee", "traineeship",
                  "graduate intern", "student job", "studentenbaan", "bijbaan"]

DESC_LEVEL_KEYWORDS = ["internship", "internships", "working student", "werkstudent",
                       "stagiair", "traineeship"]

# CORE: market/financial risk and ALM — what you actually want
CORE_KEYWORDS = [
    "alm", "asset liability", "asset and liability", "asset-liability", "balance sheet management",
    "irrbb", "interest rate risk", "csrbb", "credit spread risk",
    "treasury", "market risk", "financial risk", "liquidity risk", "funding risk",
    "counterparty credit risk", "counterparty risk", "ccr", "xva", "cva", "frtb",
    "hedging", "hedge accounting", "non-maturing deposits", "nmd", "behavioural model",
    "behavioral model", "prepayment", "icaap", "ilaap", "capital management", "stress testing",
    "nii", "eve", "risk appetite",
]

# SUPPORTING: quant/risk signals that help but don't define the role
SUPPORT_KEYWORDS = [
    "risk", "risk management", "risk modelling", "risk modeling", "quantitative", "quant",
    "model validation", "model risk", "credit risk", "ifrs 9", "econometrics", "derivatives",
    "valuation", "pricing", "time series", "monte carlo", "value at risk", "expected shortfall",
]

# Employer looks financial (bonus only — non-financial firms can still match)
FINANCE_FIRMS = [
    "ing", "abn amro", "rabobank", "de volksbank", "bunq", "triodos", "van lanschot",
    "kempen", "nibc", "knab", "nn", "nn group", "aegon", "a.s.r.", "asr", "achmea", "athora",
    "apg", "pggm", "mn", "robeco", "nn investment partners", "goldman sachs asset management",
    "dnb", "de nederlandsche bank", "ecb", "optiver", "imc", "flow traders", "da vinci",
    "zanders", "riskquest", "finalyse", "probability & partners", "ortec finance",
    "deloitte", "kpmg", "ey", "pwc", "bnp paribas", "deutsche bank", "societe generale",
]
FINANCE_DESC_TERMS = ["bank", "banking book", "insurer", "insurance company", "pension fund",
                      "asset manager", "asset management", "trading firm"]

# HARD EXCLUDE on the title — dropped unless the title also has a CORE keyword
# (so "Data Science Intern – Market Risk" survives, "Data Engineering Intern" doesn't)
EXCLUDE_TITLE = [
    # data engineering / BI
    "data engineer", "data engineering", "data platform", "data warehouse", "etl",
    "business intelligence", "bi", "power bi", "tableau", "dashboard", "reporting analyst",
    # software / IT
    "software", "developer", "development engineer", "devops", "cloud", "it", "frontend",
    "front-end", "backend", "back-end", "full stack", "fullstack", "cyber", "security engineer",
    "sap", "salesforce",
    # generic data science / AI
    "data scientist", "data science", "machine learning", "ml engineer", "ai", "artificial intelligence",
    "llm", "genai", "computer vision", "nlp",
    # business / marketing
    "marketing", "sales", "commercial", "business analyst", "business development",
    "operations analyst", "supply chain", "procurement", "hr", "recruitment", "e-commerce",
]

# Alert thresholds
INSTANT_ALERT_SCORE = 70   # 🔥 strong matches → instant Telegram alert
DIGEST_SCORE = 35          # ✅ decent matches → morning digest only


def _has(phrase, text):
    """Whole-word / whole-phrase match, case-insensitive."""
    return re.search(r"(?<![a-z0-9])" + re.escape(phrase) + r"(?![a-z0-9])", text) is not None


def _matches(keywords, text):
    return [k for k in keywords if _has(k, text)]


def get_with_retry(url, params=None, attempts=3, base_wait=20):
    """GET that backs off when LinkedIn rate-limits (429) or has a hiccup (5xx).
    Returns the response, or None if every attempt failed."""
    for attempt in range(1, attempts + 1):
        try:
            res = requests.get(url, params=params, headers=HEADERS, timeout=15)
        except Exception as e:
            print(f"  request error ({e}), attempt {attempt}/{attempts}")
            res = None
        if res is not None and res.status_code == 200:
            return res
        if res is not None and res.status_code not in (429, 500, 502, 503, 504, 999):
            print(f"  HTTP {res.status_code}, not retrying")
            return None
        if attempt < attempts:
            retry_after = res.headers.get("Retry-After") if res is not None else None
            wait = int(retry_after) if retry_after and retry_after.isdigit() else base_wait * attempt
            print(f"  HTTP {res.status_code if res is not None else 'error'}, waiting {wait}s (attempt {attempt}/{attempts})")
            time.sleep(wait)
    return None


def get_full_description(job_id):
    """Returns the lower-cased description, or None if LinkedIn didn't serve it
    (so the caller can retry this job on a later run instead of scoring it blind)."""
    res = get_with_retry(f"https://www.linkedin.com/jobs-guest/api/v1/jobs/{job_id}", attempts=2, base_wait=10)
    if res is None:
        return None
    soup = BeautifulSoup(res.text, "html.parser")
    desc_tag = soup.find("div", class_="description__text") or soup.find("section", class_="show-more-less-html")
    return desc_tag.get_text(" ", strip=True).lower() if desc_tag else ""


def score_job_logic(title, company, full_desc):
    t = title.lower()
    d = full_desc.lower()
    c = company.lower()

    # STEP 1: must be an internship-type role (whole words only).
    # Description check uses only unambiguous terms ("stage" alone would match "early stage").
    if not (_matches(LEVEL_KEYWORDS, t) or _matches(DESC_LEVEL_KEYWORDS, d)):
        return "REJECT", 0, []

    core_title = _matches(CORE_KEYWORDS, t)
    core_desc = [k for k in _matches(CORE_KEYWORDS, d) if k not in core_title]
    sup_title = _matches(SUPPORT_KEYWORDS, t)
    sup_desc = [k for k in _matches(SUPPORT_KEYWORDS, d) if k not in sup_title]

    # STEP 2: hard exclude (data eng / software / generic AI / business),
    # unless the title itself is clearly risk/ALM
    if _matches(EXCLUDE_TITLE, t) and not core_title:
        return "REJECT", 0, _matches(EXCLUDE_TITLE, t)

    # STEP 3: score
    score = 0
    score += 50 * min(len(core_title), 2)    # role is literally ALM/market risk/treasury...
    score += 12 * min(len(core_desc), 4)     # description talks about it
    score += 15 * min(len(sup_title), 2)     # risk / quant in title
    score += 4 * min(len(sup_desc), 5)       # risk / quant in description

    is_finance = bool(_matches(FINANCE_FIRMS, c)) or len(_matches(FINANCE_DESC_TERMS, d)) >= 2
    if is_finance:
        score += 20

    # Nothing risk-related at all → not for you
    if not (core_title or core_desc or sup_title):
        return "REJECT", score, []

    matched = core_title + core_desc + sup_title + sup_desc + (["finance firm"] if is_finance else [])

    if score >= INSTANT_ALERT_SCORE:
        return "🔥 HIGH MATCH", score, matched
    if score >= DIGEST_SCORE:
        return "✅ MEDIUM MATCH", score, matched
    return "REJECT", score, matched


# ---------------------------------------------------------------------------
# SEARCH — several LinkedIn queries, merged and de-duplicated by job id
# (query, max pages of 25 results). Fewer pages for the broad/rare queries
# so we don't hammer LinkedIn.
# ---------------------------------------------------------------------------
SEARCH_QUERIES = [
    ("internship", 8),
    ("intern", 4),
    ("working student", 3),
    ("werkstudent", 3),
    ("stage", 3),
    ("traineeship", 2),
    ("student risk", 2),
    ("student treasury", 1),
]
LOCATION = "Netherlands"
TIME_WINDOW = "r86400"          # last 24 hours

SEEN_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "seen_jobs.json")
SEEN_RETENTION_DAYS = 30        # forget jobs after this, keeps the file small
DIGEST_HOUR_UTC = 7             # first run at/after this hour each day sends the digest

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Accept-Language": "en-US,en"}


def now_utc():
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# SEEN-JOBS STATE  (committed back to the repo by the workflow)
# {"jobs": {id: {...}}, "last_digest_date": "YYYY-MM-DD"}
# ---------------------------------------------------------------------------
def load_state():
    try:
        with open(SEEN_FILE) as f:
            state = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        state = {}
    state.setdefault("jobs", {})
    state.setdefault("last_digest_date", "")
    return state


def save_state(state):
    cutoff = (now_utc() - timedelta(days=SEEN_RETENTION_DAYS)).isoformat()
    state["jobs"] = {k: v for k, v in state["jobs"].items() if v.get("first_seen", "") >= cutoff}
    with open(SEEN_FILE, "w") as f:
        json.dump(state, f, indent=1, ensure_ascii=False, sort_keys=True)


# ---------------------------------------------------------------------------
# FETCH
# ---------------------------------------------------------------------------
def pull_query(keywords, max_pages):
    jobs = []
    for page in range(max_pages):
        start = page * 25
        try:
            res = get_with_retry(
                "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search",
                params={"keywords": keywords, "location": LOCATION, "f_TPR": TIME_WINDOW, "start": start},
            )
            if res is None:
                print(f"[{keywords}] gave up at start={start}")
                break
            cards = BeautifulSoup(res.text, "html.parser").find_all("li")
            if not cards:
                break
            for card in cards:
                title_tag = card.find("h3", class_="base-search-card__title")
                company_tag = card.find("h4", class_="base-search-card__subtitle")
                link_tag = card.find("a", class_="base-card__full-link")
                if not (title_tag and company_tag and link_tag):
                    continue
                link = link_tag["href"].split("?")[0]
                job_id = link.rstrip("/").split("-")[-1].split("/")[-1]
                jobs.append({"title": title_tag.text.strip(), "company": company_tag.text.strip(),
                             "link": link, "id": job_id})
        except Exception as e:
            print(f"[{keywords}] exception at start={start}: {e}")
            break
        time.sleep(4)   # pause between pages
    return jobs


def pull_all_listings():
    merged = {}
    for keywords, pages in SEARCH_QUERIES:
        found = pull_query(keywords, pages)
        new = 0
        for job in found:
            if job["id"] not in merged:
                merged[job["id"]] = job
                new += 1
        print(f"Query '{keywords}': {len(found)} listings, {new} not seen in earlier queries")
        time.sleep(10)   # pause between searches — LinkedIn throttles bursts from GitHub's servers
    print(f"Total unique listings (last 24h): {len(merged)}")
    return list(merged.values())


def title_could_match(job):
    """Cheap title-only check so we only fetch descriptions worth fetching."""
    t = job["title"].lower()
    if _matches(EXCLUDE_TITLE, t) and not _matches(CORE_KEYWORDS, t):
        return False
    return True


# ---------------------------------------------------------------------------
# TELEGRAM
# ---------------------------------------------------------------------------
def _md(text):
    # Telegram Markdown breaks on stray _ * [ ` in titles/companies
    return re.sub(r"([_*\[`])", r"\\\1", text)


def send_telegram(text):
    tg_url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    return requests.post(tg_url, json={"chat_id": TELEGRAM_CHAT_ID, "text": text,
                                       "parse_mode": "Markdown", "disable_web_page_preview": True})


def send_telegram_alert(title, company, link, judgment, score, keywords):
    kw_str = ", ".join(keywords) if keywords else "None"
    msg = (
        f"🎯 *New Job Alert!*\n"
        f"⚡ *Verdict:* `{judgment}`\n"
        f"💯 *Score:* `{score} points`\n\n"
        f"💼 *Title:* {_md(title)}\n"
        f"🏢 *Company:* {_md(company)}\n"
        f"🏷️ *Keywords:* `{kw_str}`\n\n"
        f"🔗 [Apply Here]({link})"
    )
    return send_telegram(msg)


# ---------------------------------------------------------------------------
# PIPELINE
# ---------------------------------------------------------------------------
def run_job_pipeline():
    state = load_state()
    seen = state["jobs"]
    now = now_utc()
    print(f"Pipeline fired at {now.isoformat()} | {len(seen)} jobs in memory")

    listings = pull_all_listings()
    new_jobs = [j for j in listings if j["id"] not in seen]
    print(f"New (never seen before): {len(new_jobs)}")

    for job in new_jobs:
        record = {"title": job["title"], "company": job["company"], "link": job["link"],
                  "first_seen": now.isoformat(), "judgment": "REJECT", "score": 0,
                  "keywords": [], "alerted": False, "in_digest": False}
        if not title_could_match(job):
            seen[job["id"]] = record   # clearly irrelevant title: remember it, never fetch it
            continue
        full_desc = get_full_description(job["id"])
        time.sleep(1.5)
        if full_desc is None:
            # LinkedIn blocked the description — don't mark as seen, try again next run
            print(f"  description blocked for '{job['title']}' — will retry next run")
            continue
        seen[job["id"]] = record   # scored with its description: never re-fetch
        judgment, score, keywords = score_job_logic(job["title"], job["company"], full_desc)
        record.update(judgment=judgment, score=score, keywords=keywords)

        if judgment == "🔥 HIGH MATCH":
            print(f"[{judgment}] {job['title']} at {job['company']} (Score: {score})")
            response = send_telegram_alert(job["title"], job["company"], job["link"], judgment, score, keywords)
            print(f"Telegram alert response: {response.status_code}")
            record["alerted"] = response.status_code == 200
        elif judgment == "✅ MEDIUM MATCH":
            print(f"[{judgment}] {job['title']} at {job['company']} (Score: {score}) → digest")

    # DAILY DIGEST — once per day, first run at/after DIGEST_HOUR_UTC.
    # Only jobs that were NOT already sent as an instant alert or in an earlier digest.
    today = now.date().isoformat()
    if now.hour >= DIGEST_HOUR_UTC and state["last_digest_date"] != today:
        since = (now - timedelta(hours=24)).isoformat()
        pool = [(jid, j) for jid, j in seen.items()
                if j.get("first_seen", "") >= since
                and j.get("judgment") in ("🔥 HIGH MATCH", "✅ MEDIUM MATCH")
                and not j.get("alerted") and not j.get("in_digest")]
        pool.sort(key=lambda x: x[1]["score"], reverse=True)
        top_5 = pool[:5]
        print(f"Digest pool: {len(pool)} jobs. Sending top {len(top_5)}.")

        if top_5:
            msg = "📊 *DAILY TOP 5 RISK/ALM INTERNSHIPS*\n_New matches from the past 24 hours you haven't been alerted about:_\n\n"
            for rank, (jid, j) in enumerate(top_5, 1):
                kw_str = ", ".join(j["keywords"]) if j["keywords"] else "None"
                msg += (f"{rank}️⃣ *{_md(j['title'])}*\n🏢 {_md(j['company'])}\n"
                        f"💯 Score: `{j['score']}` | Tags: `{kw_str}`\n🔗 [Apply Here]({j['link']})\n\n")
            response = send_telegram(msg)
            print(f"Telegram digest response: {response.status_code} | {response.text}")
            if response.status_code == 200:
                for jid, _ in top_5:
                    seen[jid]["in_digest"] = True
        else:
            print("No new matches for the digest.")
        state["last_digest_date"] = today

    save_state(state)
    print(f"Saved {len(state['jobs'])} jobs to {SEEN_FILE}")


if __name__ == "__main__":
    run_job_pipeline()
