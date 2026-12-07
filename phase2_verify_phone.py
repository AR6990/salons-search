import os
import re
import time
import requests
import pandas as pd
from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv("BOXAPI_TOKEN")
INPUT = "salons_search_results_v9_final.csv"
OUTPUT = "salons_verified_final.csv"
MAX_ROWS = 5  # 👈 برای تست روی ۱۰ رکورد

if not TOKEN:
    raise SystemExit("❌ BOXAPI_TOKEN در .env نیست.")

DIGIT_TRANS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

def get_bio_from_boxapi(username):
    url = "https://boxapi.ir/api/instagram/user/get_info_by_username"
    headers = {"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"}
    
    try:
        response = requests.post(url, headers=headers, json={"username": username}, timeout=20)
        if response.status_code == 200:
            data = response.json()
            user_data = data.get("response", {}).get("body", {}).get("user", {})
            return user_data.get("biography", "")
        elif response.status_code == 404:
            return "NOT_FOUND_USER"
        elif response.status_code in (401, 403):
            print("❌ توکن نامعتبر است یا اعتبار تمام شده.")
            return None
        else:
            print(f"⚠️ خطای HTTP {response.status_code} برای {username}")
            return ""
    except Exception as e:
        print(f"⚠️ خطای اتصال برای {username}: {e}")
        return None

def extract_phones_from_text(text):
    if not text or text == "NOT_FOUND_USER":
        return set()
    
    text = str(text).translate(DIGIT_TRANS)
    # 🌟 اصلاح باگ: به جای حذف کامل حروف، هر کاراکتر غیر عددی را به فاصله تبدیل می‌کنیم
    # تا اعداد به هم نچسبند
    text = re.sub(r"[^\d]", " ", text) 
    chunks = text.split()
    
    found_phones = set()
    for chunk in chunks:
        if len(chunk) >= 8:
            found_phones.add(chunk)
            # اگر عددی طولانی بود (مثل 02122578688)، ۸ رقم آخر آن را هم جدا میکنیم
            if len(chunk) > 8:
                found_phones.add(chunk[-8:])
            if len(chunk) > 10:
                found_phones.add(chunk[-10:])
                
    return found_phones

def check_match(target_phone, bio_phones):
    if not target_phone:
        return False
    
    # ۸ رقم آخر شماره تلفن اصلی ما
    target_suffix = re.sub(r"\D", "", str(target_phone).translate(DIGIT_TRANS))[-8:]
    if not target_suffix:
        return False
        
    for p in bio_phones:
        if target_suffix in p:
            return True
    return False

def main():
    df = pd.read_csv(INPUT, encoding="utf-8-sig")
    
    df = df[df["confidence"].isin(["High", "Medium"])]
    df = df[df["found_username"].notna() & (df["found_username"] != "")]
    
    if MAX_ROWS is not None:
        df = df.head(MAX_ROWS)
        
    print(f"📊 تعداد رکوردهای این اجرا: {len(df)}")

    done_ids = set()
    if os.path.exists(OUTPUT):
        prev = pd.read_csv(OUTPUT, encoding="utf-8-sig")
        if "salon_id" in prev.columns:
            done_ids = set(prev["salon_id"].astype(str))
        print(f"↩️ {len(done_ids)} رکورد قبلاً بررسی شده است (رد می‌شوند)")

    verified_count = 0
    
    for idx, row in df.iterrows():
        sid = str(row["salon_id"])
        if sid in done_ids:
            continue
            
        username = str(row["found_username"]).strip()
        target_phone = row["salon_phone"]
        
        print(f"\n[{idx+1}/{len(df)}] بررسی @{username} ...")
        
        bio = get_bio_from_boxapi(username)
        
        if bio is None:
            print(f"⏸️ توقف موقت (مشکل در ارتباط یا اعتبار)")
            time.sleep(5)
            continue
            
        if bio == "NOT_FOUND_USER":
            match_status = "User Not Found"
            bio = ""
            phones = set()
        else:
            phones = extract_phones_from_text(bio)
            if check_match(target_phone, phones):
                match_status = "Verified ✅"
                verified_count += 1
            elif phones:
                match_status = "Mismatch ❌"
            else:
                match_status = "No Phone in Bio ⚠️"
        
        row_dict = row.to_dict()
        row_dict["bio"] = bio.replace("\n", " | ")
        row_dict["extracted_phones"] = ", ".join(phones)
        row_dict["phone_verification"] = match_status
        
        if match_status == "Verified ✅":
            row_dict["status"] = "Verified"
            row_dict["confidence"] = "High"
            
        pd.DataFrame([row_dict]).to_csv(
            OUTPUT, mode="a", header=not os.path.exists(OUTPUT),
            index=False, encoding="utf-8-sig"
        )
        
        if match_status == "Verified ✅":
            print(f"  🟢 تایید شد! تلفن اصلی: {target_phone} | تلفن‌های بایو: {list(phones)}")
        elif match_status == "Mismatch ❌":
            print(f"  🟠 عدم تطابق. تلفن اصلی: {target_phone} | تلفن‌های بایو: {list(phones)}")
        else:
            print(f"  ⚪ وضعیت: {match_status}")
            
        time.sleep(1.5) 

    print(f"\n✅ پایان تست! تعداد تایید شده با شماره تلفن: {verified_count}")
    print(f"💾 خروجی: {OUTPUT}")

if __name__ == "__main__":
    main()
