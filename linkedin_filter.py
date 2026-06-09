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

# Your exact targeted priority matrix keywords
HIGH_PRIORITY_KEYWORDS = [
    "data science", "machine learning", "ml", "quantitative", "deep learning", 
    "python", "sql", "llm", "rag", "ai agents", "credit risk", "model risk", 
    "validation", "pd", "lgd", "ead", "econometrics", "statistics"
]

def evaluate_job_with_description(title, company, text_blob):
    title_lower = title.lower()
    company_lower = company.lower()
    content_lower = text_blob.lower()
    
    # STEP 1: CHECK POSITION LEVEL (MANDATORY FILTER)
    if not any(level in title_lower for level in LEVEL_KEYWORDS):
        return "IGNORE", 0
        
    # Count specific target keyword frequencies in title and snippet data
    match_count = 0
    for kw in HIGH_PRIORITY_KEYWORDS:
        if kw in title_lower or kw in content_lower:
            match_count += 1

    is_watchlist = any(c in company_lower for c in WATCHLIST)
    
    # STEP 2 & 3: DECISION MATRIX PRIORITY SYSTEM
    if is_watchlist:
        if match_count >= 3:
            return f"NOTIFY [HIGH PRIORITY - WATCHLIST MATCH]", match_count
        return "NOTIFY [WATCHLIST MATCH]", match_count
    
    if match_count >= 3:
        return f"NOTIFY [HIGH PRIORITY MATCH]", match_count
    elif match_count > 0:
        return f"NOTIFY [MEDIUM PRIORITY MATCH]", match_count
        
    return "IGNORE", 0

def fetch_linkedin_unblocked_jobs():
    # The active public unblocked route for the Netherlands endpoint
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
            
            # Scrapes text inside the card containing context about the job
            card_text_blob = card.get_text(" ", strip=True)
            
            if title_tag and company_tag and link_tag:
                title = title_tag.text.strip()
                company = company_tag.text.strip()
                link = link_tag["href"].split("?")[0]
                
                decision, score = evaluate_job_with_description(title, company, card_text_blob)
                
                # STEP 4: CLEAN OUTPUT LOGGING
                print(f"[DECISION: {decision}]")
                print(f"[TITLE: {title}]")
                print(f"[COMPANY: {company}]")
                print(f"[MATCH TRACKER: {score} Keywords Found]\n---")
                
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
