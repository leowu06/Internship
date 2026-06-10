import os
import requests
from bs4 import BeautifulSoup
import re
from datetime import datetime
import time

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

LEVEL_KEYWORDS = ["intern", "internship", "working student", "trainee", "traineeship"]

TOP_PRIORITY = ["model risk", "modelling", "data", "machine learning", "ml", "data science", "inference", "forecasting", "model", "python", "regression"]
HIGH_PRIORITY = ["quantitative", "quant", "risk", "statistics", "econometrics"]
MEDIUM_PRIORITY = ["analyst", "analytics", "validation", "ifrs 9", "credit risk", "market risk", "pandas", "numpy", "scikit-learn", "sql"]
LOW_PRIORITY = ["trader", "trading", "finance", "financial"]


def get_full_description(job_id):
    url = f"https://www.linkedin.com/jobs-guest/api/v1/jobs/{job_id}"
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    try:
        res = requests.get(url, headers=headers, timeout=8)
        if res.status_code == 200:
            soup = BeautifulSoup(res.text, "html.parser")
            desc_tag = soup.find("div", class_="description__text") or soup.find("section", class_="show-more-less-html")
            if desc_tag:
                return desc_tag.get_text(" ", strip=True).lower()
    except Exception:
        pass
    return ""


def score_job_logic(title, company, full_desc):
    title_lower = title.lower()
    desc_lower = full_desc.lower()

    # STEP 1: MANDATORY LEVEL FILTER
    if not any(level in title_lower or level in desc_lower for level in LEVEL_KEYWORDS):
        return "REJECT", 0, []

    score = 0
    matched_words = []

    for word in TOP_PRIORITY:
        if word in title_lower or word in desc_lower:
            score += 30
            matched_words.append(word)
    for word in HIGH_PRIORITY:
        if word in title_lower or word in desc_lower:
            score += 20
            matched_words.append(word)
    for word in MEDIUM_PRIORITY:
        if word in title_lower or word in desc_lower:
            score += 10
            matched_words.append(word)
    for word in LOW_PRIORITY:
        if word in title_lower or word in desc_lower:
            score += 5
            matched_words.append(word)

    # Auto boost for explicit high-value titles
    auto_boost_terms = ["model risk", "modelling", "data", "machine learning", "data science"]
    if any(term in title_lower for term in auto_boost_terms):
        if score < 80:
            score = 80

    # Pure low priority restriction
    low_priority_titles = ["trader", "trading", "finance", "financial"]
    if any(lp in title_lower for lp in low_priority_titles):
        has_higher_matches = any(w in (TOP_PRIORITY + HIGH_PRIORITY) for w in matched_words)
        if not has_higher_matches:
            return "📋 LOW MATCH", score, matched_words

    if score >= 80:
        return "🔥 HIGH MATCH", score, matched_words
    elif score >= 30:
        return "✅ MEDIUM MATCH", score, matched_words
    elif score >= 10:
        return "📋 LOW MATCH", score, matched_words

    return "REJECT", score, matched_words


def is_within_time_delta(time_string, max_hours):
    t_str = time_string.lower().strip()
    if "minute" in t_str or "second" in t_str or "now" in t_str:
        return True
    if "hour" in t_str:
        hours = re.findall(r'\d+', t_str)
        if hours:
            return int(hours[0]) <= max_hours
    if "day" in t_str:
        days = re.findall(r'\d+', t_str)
        if days:
            return int(days[0]) * 24 <= max_hours
    # Days, weeks, months are outside 3-hour window anyway, so return False
    return False


def pull_batch_window(time_parameter, max_hours_filter=None):
    job_list = []
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Accept-Language": "en-US,en"}

    for start in range(0, 200, 25):
        url = f"https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search?keywords=internship&location=Netherlands&f_TPR={time_parameter}&start={start}"
        try:
            res = requests.get(url, headers=headers)
            if res.status_code != 200:
                print(f"Non-200 response at start={start}: {res.status_code}")
                break
            soup = BeautifulSoup(res.text, "html.parser")
            cards = soup.find_all("li")
            if not cards:
                break

            for card in cards:
                title_tag = card.find("h3", class_="base-search-card__title")
                company_tag = card.find("h4", class_="base-search-card__subtitle")
                link_tag = card.find("a", class_="base-card__full-link")
                time_tag = card.find("time")

                time_text = time_tag.text.strip() if time_tag else "0 hours ago"

                if max_hours_filter and not is_within_time_delta(time_text, max_hours_filter):
                    continue

                if title_tag and company_tag and link_tag:
                    title = title_tag.text.strip()
                    company = company_tag.text.strip()
                    link = link_tag["href"].split("?")[0]
                    job_id = link.split("-")[-1].split("/")[-1].split("?")[0]
                    job_list.append({"title": title, "company": company, "link": link, "id": job_id, "posted": time_text})

        except Exception as e:
            print(f"Extraction exception at start={start}: {e}")
            break
        
        time.sleep(2)  # pause between pages

    print(f"Total listings fetched: {len(job_list)}")
    return job_list


def send_telegram_alert(title, company, link, judgment, score, keywords):
    kw_str = ", ".join(keywords) if keywords else "None"
    msg = (
        f"🎯 *New Job Alert!*\n"
        f"⚡ *Verdict:* `{judgment}`\n"
        f"💯 *Score:* `{score} points`\n\n"
        f"💼 *Title:* {title}\n"
        f"🏢 *Company:* {company}\n"
        f"🏷️ *Keywords:* `{kw_str}`\n\n"
        f"🔗 [Apply Here]({link})"
    )
    tg_url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    return requests.post(tg_url, json={"chat_id": TELEGRAM_CHAT_ID, "text": msg, "parse_mode": "Markdown"})


def run_job_pipeline():
    current_utc_hour = datetime.utcnow().hour
    is_morning_run = current_utc_hour == 7

    lookback_hours = 12 if is_morning_run else 3
    print(f"Pipeline fired. UTC hour: {current_utc_hour} | Morning run: {is_morning_run} | Lookback: {lookback_hours}h")

    # FETCH ONCE — reuse for both fresh alerts and weekly digest
    all_listings = pull_batch_window(time_parameter="r86400")

    # FRESH ALERTS — filter by time in memory, no second HTTP call
    fresh_listings = [
        job for job in all_listings
        if is_within_time_delta(job["posted"], lookback_hours)
    ]
    print(f"Fresh listings after time filter: {len(fresh_listings)}")

    for job in fresh_listings:
        full_desc = get_full_description(job["id"])
        time.sleep(0.5)
        judgment, score, keywords = score_job_logic(job["title"], job["company"], full_desc)


        if judgment in ["🔥 HIGH MATCH", "✅ MEDIUM MATCH", "📋 LOW MATCH"]:
            title_match = any(kw in job["title"].lower() for kw in (TOP_PRIORITY + HIGH_PRIORITY + MEDIUM_PRIORITY + LOW_PRIORITY))
            if not title_match and len(keywords) < 2:
                continue
            print(f"[{judgment}] {job['title']} at {job['company']} (Score: {score})")
            response = send_telegram_alert(job["title"], job["company"], job["link"], judgment, score, keywords)
            print(f"Telegram alert response: {response.status_code}")
        
    # WEEKLY TOP 5 DIGEST — uses same all_listings, no extra HTTP call
    if is_morning_run:
        print("Compiling weekly top 5 digest...")

        # STEP 1: title-only pre-filter
        title_filtered = []
        for job in all_listings:
            title_lower = job["title"].lower()
            if not any(level in title_lower for level in LEVEL_KEYWORDS):
                continue
            all_keywords = TOP_PRIORITY + HIGH_PRIORITY + MEDIUM_PRIORITY + LOW_PRIORITY
            if any(kw in title_lower for kw in all_keywords):
                title_filtered.append(job)

        print(f"Title pre-filter: {len(all_listings)} → {len(title_filtered)} jobs")

        # STEP 2: fetch descriptions only for title-filtered jobs
        scored_weekly = []
        for job in title_filtered[:50]:
            full_desc = get_full_description(job["id"])
            judgment, score, keywords = score_job_logic(job["title"], job["company"], full_desc)
            if judgment in ["🔥 HIGH MATCH", "✅ MEDIUM MATCH", "📋 LOW MATCH"]:
                scored_weekly.append((score, job, keywords))

        scored_weekly.sort(key=lambda x: x[0], reverse=True)
        top_5 = scored_weekly[:5]
        print(f"Weekly scored pool: {len(scored_weekly)} jobs. Sending top {len(top_5)}.")

        if top_5:
            digest_msg = "📊 *WEEKLY TOP 5 INTERNSHIPS*\n_Best matches from the past 7 days:_\n\n"
            for rank, (score, job, keywords) in enumerate(top_5, 1):
                kw_str = ", ".join(keywords) if keywords else "None"
                digest_msg += f"{rank}️⃣ *{job['title']}*\n🏢 {job['company']}\n💯 Score: `{score}` | Tags: `{kw_str}`\n🔗 [Apply Here]({job['link']})\n\n"

            tg_url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
            response = requests.post(tg_url, json={"chat_id": TELEGRAM_CHAT_ID, "text": digest_msg, "parse_mode": "Markdown", "disable_web_page_preview": True})
            print(f"Telegram digest response: {response.status_code} | {response.text}")
        else:
            print("No jobs passed scoring for digest.")

if __name__ == "__main__":
    run_job_pipeline()
