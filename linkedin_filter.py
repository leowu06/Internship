import os
import requests
from bs4 import BeautifulSoup

# Setup variables from environment
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

WATCHLIST = [
    "asml", "van lanschot", "kempen", "abn amro", "ing", "rabobank", "dnb", 
    "imc trading", "optiver", "flow traders", "hsbc", "jpmorgan", 
    "goldman sachs", "morgan stanley", "adidas", "simon-kucher", "kraft heinz", "rev'it", "bunq"
]

# MANDATORY LEVEL FILTERS (100% REQUIRED TO MATCH)
LEVEL_KEYWORDS = ["intern", "internship", "working student", "trainee", "traineeship"]

# TARGETED TECH/FINANCE KEYWORDS TO ORGANIZE TIERS
TIER_KEYWORDS = [
    "data science", "machine learning", "ml", "quantitative", "deep learning", 
    "python", "sql", "llm", "rag", "ai agents", "credit risk", "model risk", 
    "validation", "pd", "lgd", "ead", "econometrics", "statistics", "risker"
]

def get_full_description(job_id):
    """Fetches the job description to look for keywords under the hood."""
    url = f"https://www.linkedin.com/jobs-guest/api/v1/jobs/{job_id}"
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    try:
        res = requests.get(url, headers=headers, timeout=10)
        if res.status_code == 200:
            soup = BeautifulSoup(res.text, "html.parser")
            desc_tag = soup.find("div", class_="description__text") or soup.find("section", class_="show-more-less-html")
            if desc_tag:
                return desc_tag.get_text(" ", strip=True).lower()
    except Exception:
        pass
    return ""

def analyze_and_rank_job(title, company, job_id):
    title_lower = title.lower()
    company_lower = company.lower()
    
    # 1. MANDATORY FILTER: Must be an internship/traineeship level
    if not any(level in title_lower for level in LEVEL_KEYWORDS):
        return None, 0, []

    # Fetch the description text to check for keywords
    full_desc = get_full_description(job_id)
    
    # Count keyword matches
    matched_words = []
    for kw in TIER_KEYWORDS:
        if kw in title_lower or kw in full_desc:
            matched_words.append(kw)
            
    match_count = len(matched_words)
    is_watchlist = any(c in company_lower for c in WATCHLIST)
    
    # 2. ORGANIZE INTO TIERS
    if is_watchlist and match_count >= 2:
        tier = "⭐ TIER 1: WATCHLIST + TARGET MATCH"
    elif is_watchlist:
        tier = "🏢 TIER 2: WATCHLIST COMPANY (General)"
    elif match_count >= 3:
        tier = "🔥 TIER 3: HIGH TARGET MATCH (3+ Keywords)"
    elif match_count > 0:
        tier = "📈 TIER 4: TARGET MATCH (1-2 Keywords)"
    else:
        tier = "📋 TIER 5: GENERAL INTERNSHIP (No Keywords)"
        
    return tier, match_count, matched_words

def fetch_all_internships():
    # Grabs fresh internship postings from the last 24 hours
    url = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search?keywords=internship&location=Netherlands&f_TPR=r86400&start=0"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept-Language": "en-US,en;q=0.9"
    }
    
    try:
        response = requests.get(url, headers=headers)
        if response.status_code != 200:
            print(f"Skipped window (Status Code: {response.status_code})")
            return
            
        soup = BeautifulSoup(response.text, "html.parser")
        job_cards = soup.find_all("li")
        
        # Load previously sent jobs to eliminate duplicates perfectly
        history_file = "sent_jobs.txt"
        past_jobs = []
        if os.path.exists(history_file):
            with open(history_file, "r") as f:
                past_jobs = f.read().splitlines()

        new_sent_ids = []

        for card in job_cards:
            title_tag = card.find("h3", class_="base-search-card__title")
            company_tag = card.find("h4", class_="base-search-card__subtitle")
            link_tag = card.find("a", class_="base-card__full-link")
            
            if title_tag and company_tag and link_tag:
                title = title_tag.text.strip()
                company = company_tag.text.strip()
                link = link_tag["href"].split("?")[0]
                
                job_id = link.split("-")[-1] if "-" in link else link.split("/")[-1]
                job_id = job_id.split("?")[0]
                
                # Check absolute deduplication tracker
                if job_id in past_jobs:
                    continue 

                tier, score, words = analyze_and_rank_job(title, company, job_id)
                
                if tier: # If it passed the mandatory Intern check
                    print(f"[{tier}] {title} - {company}")
                    send_priority_alert(title, company, link, tier, score, words)
                    new_sent_ids.append(job_id)
        
        # Save newly messaged job IDs so they never repeat
        if new_sent_ids:
            with open(history_file, "a") as f:
                for j_id in new_sent_ids:
                    f.write(f"{j_id}\n")
                    
    except Exception as e:
        print(f"Error running tracker engine: {e}")

def send_priority_alert(title, company, link, tier, score, words):
    keywords_str = ", ".join(words) if words else "None"
    msg = (
        f"{tier}\n\n"
        f"💼 *Title:* {title}\n"
        f"🏢 *Company:* {company}\n"
        f"🎯 *Keywords ({score}):* `{keywords_str}`\n\n"
        f"🔗 [Open Application Link]({link})"
    )
    tg_url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    requests.post(tg_url, json={"chat_id": TELEGRAM_CHAT_ID, "text": msg, "parse_mode": "Markdown"})

if __name__ == "__main__":
    fetch_all_internships()
