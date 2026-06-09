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

def fetch_linkedin_recommendations():
    # Targets the internal endpoint for your personalized "Recommended for you" feed
    url = "https://api.linkedin.com/v2/jobCollections/recommended" 
    headers = {
        "Cookie": f"li_at={LI_AT}",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
    }
    
    try:
        response = requests.get(url, headers=headers).json()
        # This loops through LinkedIn's payload elements
        for job in response.get('elements', []):
            title = job.get('title', '')
            company = job.get('companyName', '')
            job_id = job.get('id', '')
            link = f"https://www.linkedin.com/jobs/view/{job_id}"
            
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
    fetch_linkedin_recommendations()
