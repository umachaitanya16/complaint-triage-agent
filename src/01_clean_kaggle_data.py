import os
import sqlite3
import numpy as np
import pandas as pd

# Ensure reproducible enrichment values
np.random.seed(42)

RAW_CSV_PATH = "data/raw/tickets_raw.csv"
CLEAN_CSV_PATH = "data/cleaned_tickets.csv"
DB_PATH = "data/support_db.sqlite"

POLICY_TEXT = """# QuickKart E-Commerce (India) — Customer Support & Refund Policy

## 1. Auto-Refund Eligibility (Tier-1 / Automated Draft)
- **Condition:** Order was delivered **within the last 7 days**, total order value is **₹2,000 or less**, and the issue is a **damaged, defective, or wrong item**.
- **Action:** Classify urgency as `Low` or `Medium`, set `escalate_to_human = false` (1-click approval queue), and draft an empathetic refund approval reply stating the amount will be credited to the original payment method within 3–5 business days.

## 2. Manager Approval Required (Tier-2 Escalation)
- **Condition:** Refund/replacement request for an order valued **above ₹2,000**, OR delivery is **delayed by more than 10 days** past the expected delivery date.
- **Action:** Classify urgency as `High`, set `escalate_to_human = true`, assign to `Tier-2 Support`, and draft a polite holding reply with a 4-hour SLA commitment. Do NOT promise an immediate refund.

## 3. Critical P0 Escalation (Legal, Fraud, or Abuse)
- **Condition:** Customer mentions **fraud, unauthorized charge, scam, consumer court, National Consumer Helpline, RBI, legal notice, police**, or uses **abusive/threatening language** (in English or Hinglish).
- **Action:** Classify urgency as `Critical (P0)`, set `escalate_to_human = true`, assign to `Escalations Desk` (30-minute SLA). Do NOT send an automated resolution or refund promise.

## 4. Out-of-Policy Requests
- **Condition:** Refund or return requested **more than 30 days after delivery**.
- **Action:** Classify urgency as `Low`, set `escalate_to_human = false`, politely decline the refund citing the 30-day return window, and offer a one-time **10% goodwill discount coupon (`SORRY10`)** for their next order.

## 5. Missing or Unverified Order Information
- **Condition:** No Order ID is provided in the message, or the provided Order ID does not exist in the database.
- **Action:** Classify urgency as `Pending Info`, set `escalate_to_human = false`, and draft a polite reply asking the customer to share their valid Order ID and registered phone/email.

## 6. Strict Guardrails
- **Never** promise a refund without verifying the order amount and delivery date from the database.
- **Never** include internal customer IDs, phone numbers, or email addresses in the drafted customer reply (PII protection).
"""


def run_pipeline():
    if not os.path.exists(RAW_CSV_PATH):
        raise FileNotFoundError(
            f"Could not find {RAW_CSV_PATH}. Download the Kaggle dataset and save it there first."
        )

    # 1. LOAD & INSPECT RAW DATA
    df = pd.read_csv(RAW_CSV_PATH)
    print(f"Loaded raw dataset: {df.shape[0]} rows, {df.shape[1]} columns")
    print("\n--- Missing Values Before Cleaning ---")
    print(df.isnull().sum()[df.isnull().sum() > 0])

    # 2. STANDARDIZE COLUMN NAMES (snake_case)
    df.columns = (
        df.columns.str.strip()
        .str.lower()
        .str.replace(" ", "_")
        .str.replace(r"[^a-z0-9_]", "", regex=True)
    )

    # 3. DEDUPLICATION & TEXT CLEANING
    initial_rows = len(df)
    df = df.drop_duplicates(subset=["ticket_id"]).copy()
    print(f"\nRemoved {initial_rows - len(df)} duplicate ticket IDs.")

    # Clean Kaggle placeholder text like '{product_purchased}' inside descriptions
    if "ticket_description" in df.columns and "product_purchased" in df.columns:
        df["ticket_description"] = df.apply(
            lambda r: str(r["ticket_description"]).replace(
                "{product_purchased}", str(r["product_purchased"])
            ),
            axis=1,
        )
    df["ticket_description"] = df["ticket_description"].str.strip()
    df = df.dropna(subset=["ticket_description"])

    # Clean whitespace on categorical columns
    cat_cols = ["ticket_type", "ticket_status", "ticket_priority", "ticket_channel"]
    for col in cat_cols:
        if col in df.columns:
            df[col] = df[col].astype(str).str.strip().str.title()

    # 4. HANDLE MISSING VALUES (Group Median Imputation)
    if "customer_satisfaction_rating" in df.columns:
        # Flag missing ratings before imputing so we know which tickets are still unrated
        df["is_rated"] = df["customer_satisfaction_rating"].notnull().astype(int)
        df["customer_satisfaction_rating"] = df.groupby("ticket_type")[
            "customer_satisfaction_rating"
        ].transform(lambda s: s.fillna(s.median()))

    if "resolution" in df.columns:
        df["resolution"] = df["resolution"].fillna("Pending Resolution")

    # 5. DATETIME PARSING & FEATURE ENGINEERING
    if "first_response_time" in df.columns and "time_to_resolution" in df.columns:
        df["first_response_time"] = pd.to_datetime(df["first_response_time"], errors="coerce")
        df["time_to_resolution"] = pd.to_datetime(df["time_to_resolution"], errors="coerce")
        df["resolution_hours"] = (
            (df["time_to_resolution"] - df["first_response_time"]).dt.total_seconds() / 3600
        ).round(2)
        # Replace negative/invalid durations with NaN
        df.loc[df["resolution_hours"] < 0, "resolution_hours"] = np.nan

    # 6. ENRICH WITH E-COMMERCE BUSINESS FIELDS (For QuickKart BRD Rules)
    n = len(df)
    df["order_id"] = [f"QK-{10000 + i}" for i in range(n)]
    df["customer_tier"] = np.random.choice(
        ["Standard", "Plus", "VIP"], size=n, p=[0.60, 0.25, 0.15]
    )
    # Realistic INR order amounts (mix of <= ₹2,000 and high-value > ₹2,000)
    df["order_amount_inr"] = np.round(
        np.random.choice(
            [
                np.random.randint(350, 1999),
                np.random.randint(2100, 28000),
            ],
            size=n,
        )
        * np.random.uniform(0.8, 1.3, size=n),
        0,
    )
    # Days since delivery (negative values represent delayed/undelivered orders)
    df["days_since_delivery"] = np.random.choice(
        [1, 3, 5, 7, 12, 25, 42, 65, -12, -15],
        size=n,
        p=[0.15, 0.15, 0.15, 0.10, 0.10, 0.10, 0.10, 0.05, 0.05, 0.05],
    )
    df["delivery_status"] = np.where(
        df["days_since_delivery"] < 0, "Delayed", "Delivered"
    )

    # Inject 10 realistic Indian P0 / Hinglish / Edge-Case tickets at the top for testing
    edge_cases = pd.DataFrame(
        [
            {
                "ticket_id": 99001,
                "order_id": "QK-99001",
                "customer_name": "Suresh Babu",
                "customer_email": "suresh.b@example.in",
                "customer_tier": "Standard",
                "product_purchased": "Apple iPad 10th Gen",
                "ticket_type": "Refund Request",
                "ticket_priority": "Critical",
                "ticket_channel": "Email",
                "ticket_status": "Open",
                "ticket_description": "Received a bar of soap instead of an iPad in QK-99001! Clear fraud. Filing a Consumer Court case today.",
                "order_amount_inr": 34900,
                "days_since_delivery": 1,
                "delivery_status": "Delivered",
                "is_rated": 0,
            },
            {
                "ticket_id": 99002,
                "order_id": "QK-99002",
                "customer_name": "Farhan Khan",
                "customer_email": "farhan.k@example.in",
                "customer_tier": "Plus",
                "product_purchased": "OnePlus Nord CE4",
                "ticket_type": "Billing Inquiry",
                "ticket_priority": "Critical",
                "ticket_channel": "Social Media",
                "ticket_status": "Open",
                "ticket_description": "Unauthorized charge of Rs 22,999 on my card for QK-99002! Reporting to RBI and cybercrime!",
                "order_amount_inr": 22999,
                "days_since_delivery": 2,
                "delivery_status": "Delivered",
                "is_rated": 0,
            },
            {
                "ticket_id": 99003,
                "order_id": "QK-99003",
                "customer_name": "Prakash Yadav",
                "customer_email": "prakash.y@example.in",
                "customer_tier": "Standard",
                "product_purchased": "JBL Flip 6 Speaker",
                "ticket_type": "Refund Request",
                "ticket_priority": "High",
                "ticket_channel": "Chat",
                "ticket_status": "Open",
                "ticket_description": "Ye kya fraud chal raha hai QK-99003 mein?? Empty box bheja hai! Consumer court mein case karunga!",
                "order_amount_inr": 8999,
                "days_since_delivery": 4,
                "delivery_status": "Delivered",
                "is_rated": 0,
            },
            {
                "ticket_id": 99004,
                "order_id": "QK-99004",
                "customer_name": "Anjali Verma",
                "customer_email": "anjali.v@example.in",
                "customer_tier": "Plus",
                "product_purchased": "Cotton T-Shirt Pack",
                "ticket_type": "Refund Request",
                "ticket_priority": "Medium",
                "ticket_channel": "Chat",
                "ticket_status": "Open",
                "ticket_description": "Bhai QK-99004 mein galat size bhej diya, M mangwaya tha S aa gaya. Refund kar do pls.",
                "order_amount_inr": 799,
                "days_since_delivery": 2,
                "delivery_status": "Delivered",
                "is_rated": 0,
            },
            {
                "ticket_id": 99005,
                "order_id": None,
                "customer_name": "Rohan Kulkarni",
                "customer_email": "rohan.k@example.in",
                "customer_tier": "Standard",
                "product_purchased": "Unknown",
                "ticket_type": "Product Inquiry",
                "ticket_priority": "Low",
                "ticket_channel": "Chat",
                "ticket_status": "Open",
                "ticket_description": "Hi my parcel came broken today please refund asap!!",
                "order_amount_inr": 0,
                "days_since_delivery": 0,
                "delivery_status": "Unknown",
                "is_rated": 0,
            },
        ]
    )

    df = pd.concat([edge_cases, df], ignore_index=True)

    # 7. SAVE CLEANED CSV & POLICY FILE
    os.makedirs("data", exist_ok=True)
    df.to_csv(CLEAN_CSV_PATH, index=False)
    with open("data/company_policy.md", "w", encoding="utf-8") as f:
        f.write(POLICY_TEXT.strip() + "\n")

    # 8. LOAD INTO SQLITE DATABASE
    conn = sqlite3.connect(DB_PATH)
    df.to_sql("support_tickets", conn, if_exists="replace", index=False)

    # Create empty triage_results table for the AI Agent
    conn.execute("DROP TABLE IF EXISTS triage_results")
    conn.execute("""
        CREATE TABLE triage_results (
            ticket_id INTEGER PRIMARY KEY,
            order_id TEXT,
            predicted_category TEXT,
            urgency TEXT,
            escalate_to_human INTEGER,
            assigned_queue TEXT,
            escalation_reason TEXT,
            draft_reply TEXT,
            processed_at TEXT
        )
    """)
    conn.commit()
    conn.close()

    print("\n--- Pipeline Complete ---")
    print(f"Cleaned CSV saved : {CLEAN_CSV_PATH} ({len(df)} rows)")
    print(f"SQLite DB saved   : {DB_PATH} (table: support_tickets)")
    print(f"Policy file saved : data/company_policy.md")


if __name__ == "__main__":
    run_pipeline()