import os
import requests

# Setup variables from environment
LI_AT = os.environ.get("LINKEDIN_LI_AT")
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

WATCHLIST = [
    "asml", "van lanschot", "kempen", "abn amro", "ing", "rabobank", "dnb", 
    "imc trading", "optiver", "flow traders", "hsbc", "jpmorgan", 
    "goldman sachs", "morgan stanley", "adidas", "simon-kucher", "kraft heinz", "rev'it", "bunq"
]

LEVEL_KEYWORDS = ["intern", "internship", "working student", "trainee", "traineeship"]
TARGET_KEYWORDS = ["data", "machine learning", "ml", "risk", "quantitative"]

def evaluate_job(title, company):
    title_lower = title.lower()
    company_lower = company.lower()
    
    # STEP 1: CHECK POSITION LEVEL
    if not any(level in title_lower for level in LEVEL_KEYWORDS):
        return "IGNORE"
        
    # STEP 2: COMPANY WATCHLIST
    if any(company_name in company_lower for company_name in WATCHLIST):
        return "NOTIFY"
        
    # STEP 3: KEYWORD CHECK
    if any(keyword in title_lower for keyword in TARGET_KEYWORDS):
        return "NOTIFY"
        
    return "IGNORE"

def fetch_linkedin_jobs():
    # Hits the public-facing live search endpoint for the Netherlands (geoId 102890719)
    url = "https://www.linkedin.comvh-api/jobs/v2/search?keywords=Internship&location=Netherlands"
    headers = {
        "Cookie": f"li_at={LI_AT}",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }
    
    try:
        # Fallback to general public search API if internal endpoint shifts
        api_url = "https://www.linkedin.com/jobs-guest/api/v1/search?keywords=internship&location=Netherlands&f_TPR=r86400"
        response = requests.get(api_url, headers=headers)
        
        # We parse the job elements out of the clean search return
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(response.text, "html.parser")
        job_cards = soup.find_all("li")
        
        if not job_cards:
            print("No new jobs found in this batch sweep.")
            return

        for card in job_cards:
            title_tag = card.find("h3", class_="base-search-card__title")
            company_tag = card.find("h4", class_="base-search-card__subtitle")
            link_tag = card.find("a", class_="base-card__full-link")
            
            if title_tag and company_tag and link_tag:
                title = title_tag.text.strip()
                company = company_tag.text.strip()
                link = link_tag["href"].split("?")[0]
                
                decision = evaluate_job(title, company)
                
                # STEP 4: OUTPUT FORMATTING
                print(f"[DECISION: {decision}]")
                print(f"[TITLE: {title}]")
                print(f"[COMPANY: {company}]\n---")
                
                if decision == "NOTIFY":
                    send_alert(title, company, link)
                    
    except Exception as e:
        print(f"Error fetching data: {e}")

def send_alert(title, company, link):
    msg = f"🚨 *Match Found!*\n\n💼 *Title:* {title}\n🏢 *Company:* {company}\n🔗 [View Position]({link})"
    tg_url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    requests.post(tg_url, json={"chat_id": TELEGRAM_CHAT_ID, "text": msg, "parse_mode": "Markdown"})

if __name__ == "__main__":
    fetch_linkedin_jobs()
