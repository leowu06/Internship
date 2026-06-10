import os
import requests
from bs4 import BeautifulSoup
import re
from datetime import datetime

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

LEVEL_KEYWORDS = ["intern", "internship", "working student", "trainee", "traineeship"]

# Exact point mapping arrays from your reference card
TOP_PRIORITY = ["model risk", "modelling", "data", "machine learning", "ml", "data science", "inference", "forecasting", "model", "python", "regression"]
HIGH_PRIORITY = ["quantitative", "quant", "risk", "statistics", "econometrics"]
MEDIUM_PRIORITY = ["analyst", "analytics", "validation", "ifrs 9", "credit risk", "market risk", "pandas", "numpy", "scikit-learn", "sql"]
LOW_PRIORITY = ["trader", "trading", "finance", "financial"]

def run_job_pipeline():
    current_utc_hour = datetime.utcnow().hour
    is_morning_run = (current_utc_hour == 7)
    
    # ADD THIS — confirms the run fired
    send_telegram_alert(
        "🤖 Pipeline fired", 
        f"UTC hour: {current_utc_hour} | Morning run: {is_morning_run}",
        "https://github.com/leowu06/Internship",
        "INFO", 0, []
    )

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
    
    # Calculate matrix intersections across Title AND Description text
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

    # STEP 4: SPECIAL RULES CORRECTIONS
    # Automatic boost rule for explicit titles
    auto_boost_terms = ["model risk", "modelling", "data", "machine learning", "data science"]
    if any(term in title_lower for term in auto_boost_terms):
        if score < 80: 
            score = 80
            
    # Pure low priority restriction rule
    low_priority_titles = ["trader", "trading", "finance", "financial"]
    if any(lp in title_lower for lp in low_priority_titles):
        has_higher_matches = any(w in (TOP_PRIORITY + HIGH_PRIORITY) for w in matched_words)
        if not has_higher_matches:
            return "📋 LOW MATCH", score, matched_words

    # STEP 3: FINAL MATCH RANKING
    if score >= 80:
        return "🔥 HIGH MATCH", score, matched_words
    elif score >= 30:
        return "✅ MEDIUM MATCH", score, matched_words
    elif score >= 10:
        return "📋 LOW MATCH", score, matched_words
    
    return "REJECT", score, matched_words

def is_within_time_delta(time_string, max_hours):
    """Checks if the LinkedIn friendly listdate matches our window delta restrictions."""
    t_str = time_string.lower().strip()
    if "minute" in t_str or "second" in t_str or "now" in t_str:
        return True
    if "hour" in t_str:
        hours = re.findall(r'\d+', t_str)
        if hours:
            return int(hours[0]) <= max_hours
    return False

def pull_batch_window(time_parameter, max_hours_filter=None):
    job_list = []
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Accept-Language": "en-US,en"}
    
    for start in range(0, 200, 25):  # paginate through 8 pages
        url = f"https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search?keywords=internship&location=Netherlands&f_TPR={time_parameter}&start={start}"
        try:
            res = requests.get(url, headers=headers)
            if res.status_code != 200:
                break
            soup = BeautifulSoup(res.text, "html.parser")
            cards = soup.find_all("li")
            if not cards:
                break  # no more results
            
        for card in cards:
                # ... rest of your card parsing unchanged
            title_tag = card.find("h3", class_="base-search-card__title")
            company_tag = card.find("h4", class_="base-search-card__subtitle")
            link_tag = card.find("a", class_="base-card__full-link")
            time_tag = card.find("time")
            
            time_text = time_tag.text.strip() if time_tag else "0 hours ago"
            
            # If running standard interval, discard stale elements quickly
            if max_hours_filter and not is_within_time_delta(time_text, max_hours_filter):
                continue
                
            if title_tag and company_tag and link_tag:
                title = title_tag.text.strip()
                company = company_tag.text.strip()
                link = link_tag["href"].split("?")[0]
                job_id = link.split("-")[-1].split("/")[-1].split("?")[0]
                
                job_list.append({"title": title, "company": company, "link": link, "id": job_id, "posted": time_text})
    except Exception as e:
        print(f"Extraction exception: {e}")
    return job_list

def run_job_pipeline():
    current_utc_hour = datetime.utcnow().hour
    
    # 07:05 UTC is 09:05 Netherlands Local Time
    is_morning_run = True#(current_utc_hour == 7)
    
    # Define strict boundary tracking lookback windows
    lookback_hours = 12 if is_morning_run else 3
    print(f"Executing active scan loop. Morning Handshake: {is_morning_run}. Tracking Delta Window: {lookback_hours} hours.")
    
    # FETCH FRESH RESULTS (Nocturnal or standard interval batch)
    fresh_listings = pull_batch_window(time_parameter="r86400", max_hours_filter=lookback_hours)
    
    for job in fresh_listings:
        full_desc = get_full_description(job["id"])
        judgment, score, keywords = score_job_logic(job["title"], job["company"], full_desc)
        
        if judgment != "REJECT":
            # Extra verification rule: keyword must be explicitly in title OR description has 2+ keywords
            title_match = any(kw in job["title"].lower() for kw in (TOP_PRIORITY + HIGH_PRIORITY + MEDIUM_PRIORITY + LOW_PRIORITY))
            if not title_match and len(keywords) < 2:
                continue
                
            print(f"[{judgment}] Found fresh role: {job['title']} at {job['company']} (Score: {score})")
            send_telegram_alert(job['title'], job['company'], job['link'], judgment, score, keywords)
            
    # WEEKLY TOP 5 DIGEST (Executed only during the 09:05 AM morning execution block)
    if is_morning_run:
        print("Compiling weekly top 5 scoring digest profile positions...")
        weekly_listings = pull_batch_window(time_parameter="r604800") # Grab past 7 days
        scored_weekly = []
        
        # Keep an eye on performance: analyze up to the first 40 entries to avoid runner connection limits
        for job in weekly_listings:
            full_desc = get_full_description(job["id"])
            judgment, score, keywords = score_job_logic(job["title"], job["company"], full_desc)
            if judgment in ["🔥 HIGH MATCH", "✅ MEDIUM MATCH", "📋 LOW MATCH"]:
                scored_weekly.append((score, job, keywords))
                
        # Sort descending by calculated index score numbers and slice the top 5
        scored_weekly.sort(key=lambda x: x[0], reverse=True)
        top_5 = scored_weekly[:5]
        
        if top_5:
            digest_msg = "📊 *WEEKLY TOP 5 INTERNSHIPS DIGEST*\n_Highest scoring listings compiled over the past 7 days:_\n\n"
            for rank, (score, job, keywords) in enumerate(top_5, 1):
                kw_str = ", ".join(keywords) if keywords else "None"
                digest_msg += f"{rank}️⃣ *{job['title']}*\n🏢 {job['company']}\n💯 Score: `{score}` | Tags: `{kw_str}`\n🔗 [Apply Here]({job['link']})\n\n"
            
            tg_url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
            requests.post(tg_url, json={"chat_id": TELEGRAM_CHAT_ID, "text": digest_msg, "parse_mode": "Markdown", "disable_web_page_preview": True})

def send_telegram_alert(title, company, link, judgment, score, keywords):
    kw_str = ", ".join(keywords) if keywords else "None"
    msg = (
        f"🎯 *New Job Update Found!*\n"
        f"⚡ *Verdict:* `{judgment}`\n"
        f"💯 *Calculated Score:* `{score} points`\n\n"
        f"💼 *Title:* {title}\n"
        f"🏢 *Company:* {company}\n"
        f"🏷️ *Detected Keywords:* `{kw_str}`\n\n"
        f"🔗 [Open Application Link]({link})"
    )
    tg_url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    requests.post(tg_url, json={"chat_id": TELEGRAM_CHAT_ID, "text": msg, "parse_mode": "Markdown"})

if __name__ == "__main__":
    run_job_pipeline()
