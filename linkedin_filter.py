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

# The core target keywords from your examples
HIGH_PRIORITY_KEYWORDS = [
    "data science", "machine learning", "ml", "quantitative", "deep learning", 
    "python", "sql", "llm", "rag", "ai agents", "credit risk", "model risk", 
    "validation", "pd", "lgd", "ead", "econometrics", "statistics"
]

def evaluate_job_with_description(title, company, summary_text):
    title_lower = title.lower()
    company_lower = company.lower()
    summary_lower = summary_text.lower()
    
    # STEP 1: CHECK POSITION LEVEL (MANDATORY)
    if not any(level in title_lower for level in LEVEL_KEYWORDS):
        return "IGNORE", 0
        
    # Count keyword matches across title AND summary text
    match_count = 0
    matched_words = []
    for kw in HIGH_PRIORITY_KEYWORDS:
        if kw in title_lower or kw in summary_lower:
            match_count += 1
            matched_words.append(kw)

    # Check if the company is on your watchlist
    is_watchlist = any(c in company_lower for c in WATCHLIST)
    
    # STEP 2 & 3: DECISION LOGIC MATRIX WITH PRIORITY SCORING
    if is_watchlist:
        if match_count >= 3:
            return f"NOTIFY [HIGH PRIORITY - WATCHLIST + {match_count} KEYWORDS]", match_count
        return "NOTIFY [WATCHLIST MATCH]", match_count
    
    if match_count >= 3:
        return f"NOTIFY [HIGH PRIORITY - {match_count} KEYWORDS]", match_count
    elif match_count > 0:
        return f"NOTIFY [MEDIUM PRIORITY - {match_count} KEYWORDS]", match_count
        
    return "IGNORE", 0

def fetch_linkedin_guest_jobs():
    # Targets live Netherlands internship listings posted in the past 24h
    url = "https://www.linkedin.com/jobs-guest/api/v1/search?keywords=internship&location=Netherlands&f_TPR=r86400"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
    
    try:
        response = requests.get(url, headers=headers)
        if response.status_code != 200:
            print(f"Bypassing check window (Status Code: {response.status_code})")
            return
            
        soup = BeautifulSoup(response.text, "html.parser")
        job_cards = soup.find_all("div", class_="base-search-card") or soup.find_all("li")
        
        if not job_cards:
            print("No jobs visible in this batch window.")
            return

        for card in job_cards:
            title_tag = card.find("h3", class_="base-search-card__title") or card.find("h3")
            company_tag = card.find("h4", class_="base-search-card__subtitle") or card.find("h4")
            link_tag = card.find("a", class_="base-card__full-link") or card.find("a")
            
            # Extracts metadata snippets from the card layout if full description text is blocked
            meta_text = card.get_text(" ", strip=True) 
            
            if title_tag and company_tag and link_tag:
                title = title_tag.text.strip()
                company = company_tag.text.strip()
                link = link_tag["href"].split("?")[0] if "href" in link_tag.attrs else ""
                
                if not link or "jobs" not in link:
                    continue
                    
                decision, score = evaluate_job_with_description(title, company, meta_text)
                
                # STEP 4: OUTPUT FORMATTING
                print(f"[DECISION: {decision}]")
                print(f"[TITLE: {title}]")
                print(f"[COMPANY: {company}]")
                print(f"[MATCH SCORE: {score} Keywords Found]\n---")
                
                if "NOTIFY" in decision:
                    send_alert(title, company, link, decision, score)
                    
    except Exception as e:
        print(f"Error accessing feed layout: {e}")

def send_alert(title, company, link, decision, score):
    msg = (
        f"🚨 *Match Found!*\n"
        f"⚡ *Status:* `{decision}`\n"
        f"🎯 *Score:* `{score} Core Keywords Found`\n\n"
        f"💼 *Title:* {title}\n"
        f"🏢 *Company:* {company}\n"
        f"🔗 [View Position]({link})"
    )
    tg_url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    requests.post(tg_url, json={"chat_id": TELEGRAM_CHAT_ID, "text": msg, "parse_mode": "Markdown"})

if __name__ == "__main__":
    fetch_linkedin_guest_jobs()
