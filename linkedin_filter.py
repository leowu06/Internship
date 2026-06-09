import os
import requests
import xml.etree.ElementTree as ET

# Setup variables from environment
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

WATCHLIST = [
    "asml", "van lanschot", "kempen", "abn amro", "ing", "rabobank", "dnb", 
    "imc trading", "optiver", "flow traders", "hsbc", "jpmorgan", 
    "goldman sachs", "morgan stanley", "adidas", "simon-kucher", "kraft heinz", "rev'it", "bunq"
]

LEVEL_KEYWORDS = ["intern", "internship", "working student", "trainee", "traineeship"]

# Your updated prioritised keywords list
HIGH_PRIORITY_KEYWORDS = [
    "data science", "machine learning", "ml", "quantitative", "deep learning", 
    "python", "credit risk", "model risk", "risk", "data",
    "validation", "pd", "lgd", "ead", "econometrics", "statistics"
]

def evaluate_job_with_description(title, company, description):
    title_lower = title.lower()
    company_lower = company.lower()
    desc_lower = description.lower()
    
    # STEP 1: CHECK POSITION LEVEL (MANDATORY)
    if not any(level in title_lower for level in LEVEL_KEYWORDS):
        return "IGNORE", 0
        
    # Count keyword matches across title AND description to establish priority rank
    match_count = 0
    for kw in HIGH_PRIORITY_KEYWORDS:
        if kw in title_lower or kw in desc_lower:
            match_count += 1

    # STEP 2 & 3: DECISION LOGIC MATRIX WITH PRIORITY SCORING
    is_watchlist = any(c in company_lower for c in WATCHLIST)
    
    if is_watchlist:
        if match_count >= 4:
            return "NOTIFY [HIGH PRIORITY - WATCHLIST MATCH]", match_count
        return "NOTIFY [WATCHLIST MATCH]", match_count
    
    if match_count >= 4:
        return "NOTIFY [HIGH PRIORITY MATCH]", match_count
    elif match_count > 0:
        return "NOTIFY [MEDIUM PRIORITY MATCH]", match_count
        
    return "IGNORE", 0

def fetch_linkedin_rss_with_descriptions():
    rss_url = "https://nl.linkedin.com/jobs/rss?keywords=internship&location=Netherlands&f_TPR=r86400"
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    
    try:
        response = requests.get(rss_url, headers=headers)
        if response.status_code != 200:
            print(f"Feed check skipped temporary throttling (Status: {response.status_code})")
            return
            
        root = ET.fromstring(response.content)
        channel = root.find("channel")
        items = channel.findall("item") if channel is not None else []
        
        if not items:
            print("No new jobs listed in this specific time window.")
            return

        for item in items:
            raw_title = item.find("title").text if item.find("title") is not None else ""
            link = item.find("link").text if item.find("link") is not None else ""
            
            # The RSS feed includes a short summary description inside the <description> tag!
            description = item.find("description").text if item.find("description") is not None else ""
            
            if " at " in raw_title:
                title, company = raw_title.rsplit(" at ", 1)
            else:
                title = raw_title
                company = "Unknown Company"
                
            decision, score = evaluate_job_with_description(title, company, description)
            
            # STEP 4: OUTPUT FORMATTING WITH DESCRIPTION METRICS
            print(f"[DECISION: {decision}]")
            print(f"[TITLE: {title.strip()}]")
            print(f"[COMPANY: {company.strip()}]")
            print(f"[KEYWORD SCORE: {score} Matches]")
            print(f"[SUMMARY: {description[:120].strip()}...]\n---")
            
            if "NOTIFY" in decision:
                send_alert(title.strip(), company.strip(), link, decision, score)
                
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
    fetch_linkedin_rss_with_descriptions()
