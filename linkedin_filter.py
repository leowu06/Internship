import os
import requests

# Setup variables from environment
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

def fetch_jobs_from_feed():
    # Utilizing an open API endpoint that aggregates remote/on-site postings without bot walls
    url = "https://remotive.com/api/remote-jobs?limit=100"
    
    # Fallback to alternative public job board index if specific data channels throttle
    try:
        response = requests.get(url, headers={"User-Agent": "Mozilla/5.0"})
        data = response.json()
        
        jobs = data.get("jobs", [])
        if not jobs:
            # Let's try secondary open indexing fallback if main feed yields nothing
            fallback_url = "https://arbeitnow.com/api/job-board-api"
            res = requests.get(fallback_url, headers={"User-Agent": "Mozilla/5.0"})
            jobs = res.json().get("data", [])
            
        found_any = False
        for job in jobs:
            title = job.get("title", job.get("role", ""))
            company = job.get("company_name", job.get("company", ""))
            link = job.get("url", "")
            
            if not title or not company:
                continue
                
            found_any = True
            decision = evaluate_job(title, company)
            
            # STEP 4: OUTPUT FORMATTING
            print(f"[DECISION: {decision}]")
            print(f"[TITLE: {title}]")
            print(f"[COMPANY: {company}]\n---")
            
            if decision == "NOTIFY":
                send_alert(title, company, link)
                
        if not found_any:
            print("Job index feed returned empty.")
            
    except Exception as e:
        print(f"Error accessing feed: {e}")

def send_alert(title, company, link):
    msg = f"🚨 *Match Found!*\n\n💼 *Title:* {title}\n🏢 *Company:* {company}\n🔗 [View Position]({link})"
    tg_url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    requests.post(tg_url, json={"chat_id": TELEGRAM_CHAT_ID, "text": msg, "parse_mode": "Markdown"})

if __name__ == "__main__":
    fetch_jobs_from_feed()
