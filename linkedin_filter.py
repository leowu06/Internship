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

LEVEL_KEYWORDS = ["intern", "internship", "working student", "trainee", "traineeship"]

# The exact core target keywords from your examples
HIGH_PRIORITY_KEYWORDS = [
    "data science", "machine learning", "ml", "quantitative", "deep learning", 
    "python", "sql", "llm", "rag", "ai agents", "credit risk", "model risk", 
    "validation", "pd", "lgd", "ead", "econometrics", "statistics", "risk modeler"
]

def get_full_description(job_id):
    """Safely fetches the full public description text for a specific job ID."""
    url = f"https://www.linkedin.com/jobs-guest/api/v1/jobs/{job_id}"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
    try:
        res = requests.get(url, headers=headers, timeout=10)
        if res.status_code == 200:
            soup = BeautifulSoup(res.text, "html.parser")
            # Find the main text body section of the public job layout
            desc_tag = soup.find("div", class_="description__text") or soup.find("section", class_="show-more-less-html")
            if desc_tag:
                return desc_tag.get_text(" ", strip=True)
    except Exception:
        pass
    return ""

def evaluate_job_with_description(title, company, full_desc):
    title_lower = title.lower()
    company_lower = company.lower()
    desc_lower = full_desc.lower()
    
    # STEP 1: CHECK POSITION LEVEL (MANDATORY FILTER)
    if not any(level in title_lower for level in LEVEL_KEYWORDS):
        return "IGNORE", 0
        
    # Count specific target keyword frequencies across BOTH title and the full description text
    match_count = 0
    matched_words = []
    for kw in HIGH_PRIORITY_KEYWORDS:
        if kw in title_lower or kw in desc_lower:
            match_count += 1
            matched_words.append(kw)

    is_watchlist = any(c in company_lower for c in WATCHLIST)
    
    # STEP 2 & 3: DECISION MATRIX PRIORITY SYSTEM
    if is_watchlist:
        if match_count >= 3:
            return f"NOTIFY [HIGH PRIORITY - WATCHLIST MATCH]", match_count
        return "NOTIFY [WATCHLIST MATCH]", match_count
    
    if match_count >= 4:
        return f"NOTIFY [HIGH PRIORITY MATCH]", match_count
    elif match_count > 0:
        return f"NOTIFY [MEDIUM PRIORITY MATCH]", match_count
        
    return "IGNORE", 0

def fetch_linkedin_unblocked_jobs():
    url = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search?keywords=internship&location=Netherlands&f_TPR=r86400&start=0"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9"
    }
    
    try:
        response = requests.get(url, headers=headers)
        if response.status_code != 200:
            print(f"Bypassing check window (Status Code: {response.status_code})")
            return
            
        soup = BeautifulSoup(response.text, "html.parser")
        job_cards = soup.find_all("li")
        
        if not job_cards:
            print("No new jobs parsed in this specific sweep iteration.")
            return

        for card in job_cards:
            title_tag = card.find("h3", class_="base-search-card__title")
            company_tag = card.find("h4", class_="base-search-card__subtitle")
            link_tag = card.find("a", class_="base-card__full-link")
            
            if title_tag and company_tag and link_tag:
                title = title_tag.text.strip()
                company = company_tag.text.strip()
                link = link_tag["href"].split("?")[0]
                
                # Extract the unique LinkedIn Job ID from the link string
                # Example: linkedin.com/jobs/view/data-intern-at-company-4123456789 -> 4123456789
                job_id = link.split("-")[-1] if "-" in link else link.split("/")[-1]
                job_id = job_id.split("?")[0]
                
                # Fetch the full text description body for this job
                full_desc = get_full_description(job_id)
                
                decision, score = evaluate_job_with_description(title, company, full_desc)
                
                # STEP 4: CLEAN OUTPUT LOGGING WITH DETAILED TRACKING
                print(f"[DECISION: {decision}]")
                print(f"[TITLE: {title}]")
                print(f"[COMPANY: {company}]")
                print(f"[MATCH TRACKER: {score} Keywords Found]")
                if score > 0 and full_desc:
                    print(f"[PREVIEW: {full_desc[:120]}...]")
                print("---")
                
                if "NOTIFY" in decision:
                    send_alert(title, company, link, decision, score)
                    
    except Exception as e:
        print(f"Error executing collection workflow: {e}")

def send_alert(title, company, link, decision, score):
    msg = (
        f"🚨 *Match Found!*\n"
        f"⚡ *Status:* `{decision}`\n"
        f"🎯 *Score:* `{score} Target Keywords Found`\n\n"
        f"💼 *Title:* {title}\n"
        f"🏢 *Company:* {company}\n"
        f"🔗 [View Position]({link})"
    )
    tg_url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    requests.post(tg_url, json={"chat_id": TELEGRAM_CHAT_ID, "text": msg, "parse_mode": "Markdown"})

if __name__ == "__main__":
    fetch_linkedin_unblocked_jobs()
