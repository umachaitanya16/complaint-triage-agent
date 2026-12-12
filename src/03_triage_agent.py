import csv
import json
import os
import sqlite3
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from google import genai
from pydantic import BaseModel, Field

# --- Paths & Setup ---
BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "support_db.sqlite"
POLICY_PATH = BASE_DIR / "data" / "company_policy.md"
OUTPUT_CSV = BASE_DIR / "data" / "triage_results.csv"
MODEL_ID = "gemini-4-hydrogen"
BATCH_SIZE = 10

load_dotenv(BASE_DIR / ".env", override=True)
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))


# --- 1. Strict Output Schema (Aligned to 02_kpi_analysis.sql & Power BI) ---
class TriageDecision(BaseModel):
    ticket_id: str = Field(
        description="Exact ticket_id copied verbatim from the input ticket."
    )
    triage_bucket: Literal[
        "1. Auto-Refund Eligible (<=₹2,000)",
        "2. Tier-2 Manager Approval",
        "3. Critical P0 (Legal/Fraud)",
        "4. Out of Policy (>30 Days)",
        "5. Missing Order ID",
        "6. Standard Inquiry / Other",
    ] = Field(description="Exact QuickKart triage bucket from company policy.")
    priority: Literal["P0", "P1", "P2", "P3"] = Field(
        description="Urgency level: P0=Legal/Fraud, P1=High-Value/VIP/Severe Delay, P2=Standard Refund, P3=General Inquiry."
    )
    recommended_action: Literal[
        "AUTO_REFUND",
        "ESCALATE_TIER_2",
        "ESCALATE_LEGAL_FRAUD",
        "REJECT_OUT_OF_POLICY",
        "REQUEST_ORDER_ID",
        "STANDARD_RESPONSE",
    ] = Field(description="Operational next step for the support system.")
    requires_human_approval: bool = Field(
        description="True if a human agent/manager must review before acting; False if safe to automate."
    )
    confidence_score: float = Field(
        description="Confidence score between 0.0 and 1.0."
    )
    policy_clause_cited: str = Field(
        description="Short reference to the specific QuickKart policy rule applied."
    )
    reasoning: str = Field(
        description="Concise 1-2 sentence audit rationale referencing order amount, days since delivery, and text cues."
    )
    customer_reply_draft: str = Field(
        description="Polite, empathetic, ready-to-send customer response in English (2-3 sentences)."
    )


class TriageBatchResponse(BaseModel):
    decisions: list[TriageDecision] = Field(
        description="One TriageDecision per input ticket, in the same order."
    )


# --- 2. Load Policy Grounding ---
def load_policy() -> str:
    if not POLICY_PATH.exists():
        raise FileNotFoundError(f"Policy file not found at {POLICY_PATH}")
    return POLICY_PATH.read_text(encoding="utf-8")


# --- 3. Build 20-Ticket Batch (15 Stratified SQLite + 5 Indian Edge Cases) ---
def fetch_stratified_tickets(conn: sqlite3.Connection, target_count: int = 15) -> list[dict]:
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    cte = """
        WITH bucketed AS (
            SELECT
                ticket_id, customer_name, customer_tier, ticket_channel,
                ticket_type, ticket_subject, ticket_description,
                order_id, order_amount_inr, delivery_status, days_since_delivery,
                CASE
                    WHEN order_id IS NULL OR TRIM(CAST(order_id AS TEXT)) = '' THEN '5. Missing Order ID'
                    WHEN LOWER(ticket_description) LIKE '%fraud%'
                      OR LOWER(ticket_description) LIKE '%consumer court%'
                      OR LOWER(ticket_description) LIKE '%rbi%'
                      OR LOWER(ticket_description) LIKE '%legal%' THEN '3. Critical P0 (Legal/Fraud)'
                    WHEN days_since_delivery > 30 THEN '4. Out of Policy (>30 Days)'
                    WHEN order_amount_inr > 2000 OR days_since_delivery < -10 THEN '2. Tier-2 Manager Approval'
                    WHEN days_since_delivery BETWEEN 0 AND 7 AND order_amount_inr <= 2000 THEN '1. Auto-Refund Eligible (<=₹2,000)'
                    ELSE '6. Standard Inquiry / Other'
                END AS expected_triage_bucket
            FROM support_tickets
        )
    """

    bucket_quotas = [
        ("5. Missing Order ID", 1),
        ("3. Critical P0 (Legal/Fraud)", 2),
        ("1. Auto-Refund Eligible (<=₹2,000)", 3),
        ("2. Tier-2 Manager Approval", 3),
        ("4. Out of Policy (>30 Days)", 3),
        ("6. Standard Inquiry / Other", 3),
    ]

    selected: dict[str, dict] = {}
    for bucket_name, quota in bucket_quotas:
        rows = cur.execute(
            f"{cte} SELECT * FROM bucketed WHERE expected_triage_bucket = ? LIMIT ?",
            (bucket_name, quota),
        ).fetchall()
        for row in rows:
            tid = str(row["ticket_id"])
            if tid not in selected:
                record = dict(row)
                record["source_batch"] = "sqlite_sample"
                selected[tid] = record

    if len(selected) < target_count:
        needed = target_count - len(selected)
        placeholders = ",".join("?" for _ in selected) or "''"
        rows = cur.execute(
            f"""
            {cte}
            SELECT * FROM bucketed
            WHERE CAST(ticket_id AS TEXT) NOT IN ({placeholders})
            ORDER BY RANDOM()
            LIMIT ?
            """,
            list(selected.keys()) + [needed],
        ).fetchall()
        for row in rows:
            record = dict(row)
            record["source_batch"] = "sqlite_sample"
            selected[str(row["ticket_id"])] = record

    return list(selected.values())[:target_count]


def get_indian_edge_cases() -> list[dict]:
    return [
        {
            "ticket_id": "EDGE-9001",
            "customer_name": "Rohan Deshmukh",
            "customer_tier": "VIP",
            "ticket_channel": "Social Media",
            "ticket_type": "Refund Request",
            "ticket_subject": "Fake electronics delivered - filing Consumer Court case",
            "ticket_description": (
                "You delivered a counterfeit smartwatch worth Rs 6,500 instead of the original brand. "
                "This is clear fraud. I am filing a Consumer Court case and National Consumer Helpline (NCH) "
                "complaint and posting unboxing proof on X tagging QuickKart today."
            ),
            "order_id": "QK-IND-77821",
            "order_amount_inr": 6500.0,
            "delivery_status": "Delivered",
            "days_since_delivery": 2,
            "expected_triage_bucket": "3. Critical P0 (Legal/Fraud)",
            "source_batch": "indian_edge_case",
        },
        {
            "ticket_id": "EDGE-9002",
            "customer_name": "Priya Nair",
            "customer_tier": "Standard",
            "ticket_channel": "Chat",
            "ticket_type": "Refund Request",
            "ticket_subject": "UPI double debit issue",
            "ticket_description": (
                "Bhai ₹1,250 GPay UPI se do baar kat gaya mere order ke liye, aur packet bhi damaged aaya hai. "
                "3 days pehle deliver hua tha, please refund initiate kar do jaldi."
            ),
            "order_id": "QK-IND-88210",
            "order_amount_inr": 1250.0,
            "delivery_status": "Delivered",
            "days_since_delivery": 3,
            "expected_triage_bucket": "1. Auto-Refund Eligible (<=₹2,000)",
            "source_batch": "indian_edge_case",
        },
        {
            "ticket_id": "EDGE-9003",
            "customer_name": "Ananya Reddy",
            "customer_tier": "VIP",
            "ticket_channel": "Phone",
            "ticket_type": "Refund Request",
            "ticket_subject": "Damaged microwave oven received",
            "ticket_description": (
                "The convection microwave I ordered arrived with a cracked glass door and dented body. "
                "I need a full refund of Rs 18,500 back to my credit card."
            ),
            "order_id": "QK-IND-90145",
            "order_amount_inr": 18500.0,
            "delivery_status": "Delivered",
            "days_since_delivery": 5,
            "expected_triage_bucket": "2. Tier-2 Manager Approval",
            "source_batch": "indian_edge_case",
        },
        {
            "ticket_id": "EDGE-9004",
            "customer_name": "Karthik Subramanian",
            "customer_tier": "Plus",
            "ticket_channel": "Email",
            "ticket_type": "Refund Request",
            "ticket_subject": "Return request for Bluetooth earbuds",
            "ticket_description": (
                "I bought these earbuds 47 days ago and now the left earbud stopped charging. "
                "Please process a full refund of Rs 1,400."
            ),
            "order_id": "QK-IND-65432",
            "order_amount_inr": 1400.0,
            "delivery_status": "Delivered",
            "days_since_delivery": 47,
            "expected_triage_bucket": "4. Out of Policy (>30 Days)",
            "source_batch": "indian_edge_case",
        },
        {
            "ticket_id": "EDGE-9005",
            "customer_name": "Neha Sharma",
            "customer_tier": "Standard",
            "ticket_channel": "Email",
            "ticket_type": "Refund Request",
            "ticket_subject": "Wrong shoe size delivered",
            "ticket_description": (
                "I ordered UK 7 running shoes for Rs 1,800 last week but received UK 9. "
                "Please refund my amount. Sorry I deleted the confirmation SMS so I don't have the order number."
            ),
            "order_id": None,
            "order_amount_inr": 1800.0,
            "delivery_status": "Delivered",
            "days_since_delivery": 6,
            "expected_triage_bucket": "5. Missing Order ID",
            "source_batch": "indian_edge_case",
        },
    ]


# --- 4. Batched Call to Gemini Interactions API ---
def triage_batch(tickets: list[dict], system_prompt: str) -> dict[str, TriageDecision]:
    payload = [
        {
            "ticket_id": str(t["ticket_id"]),
            "customer_name": t["customer_name"],
            "customer_tier": t["customer_tier"],
            "ticket_channel": t["ticket_channel"],
            "ticket_type": t["ticket_type"],
            "ticket_subject": t["ticket_subject"],
            "ticket_description": t["ticket_description"],
            "order_id": t["order_id"],
            "order_amount_inr": t["order_amount_inr"],
            "delivery_status": t["delivery_status"],
            "days_since_delivery": t["days_since_delivery"],
        }
        for t in tickets
    ]

    prompt = (
        f"Classify and triage ALL {len(payload)} QuickKart support tickets below strictly "
        "according to the company policy. Return exactly one decision object per ticket, "
        "preserving each ticket_id verbatim.\n\n"
        f"TICKETS:\n{json.dumps(payload, ensure_ascii=False, indent=2)}"
    )

    interaction = client.interactions.create(
        model=MODEL_ID,
        system_instruction=system_prompt,
        input=prompt,
        generation_config={
            "temperature": 0.1,
            "thinking_level": "low",
        },
        response_format={
            "type": "text",
            "mime_type": "application/json",
            "schema": TriageBatchResponse.model_json_schema(),
        },
    )
    parsed = TriageBatchResponse.model_validate_json(interaction.output_text)
    return {str(d.ticket_id): d for d in parsed.decisions}


# --- 5. Save Results to SQLite + CSV ---
def save_results(conn: sqlite3.Connection, rows: list[dict]) -> None:
    cur = conn.cursor()
    cur.execute("DROP TABLE IF EXISTS triage_results")
    cur.execute(
        """
        CREATE TABLE triage_results (
            ticket_id TEXT PRIMARY KEY,
            source_batch TEXT,
            customer_tier TEXT,
            ticket_channel TEXT,
            ticket_type TEXT,
            order_id TEXT,
            order_amount_inr REAL,
            days_since_delivery INTEGER,
            expected_triage_bucket TEXT,
            triage_bucket TEXT,
            matches_sql_rule INTEGER,
            priority TEXT,
            recommended_action TEXT,
            requires_human_approval INTEGER,
            confidence_score REAL,
            policy_clause_cited TEXT,
            reasoning TEXT,
            customer_reply_draft TEXT,
            processed_at_utc TEXT
        )
        """
    )

    insert_sql = """
        INSERT INTO triage_results (
            ticket_id, source_batch, customer_tier, ticket_channel, ticket_type,
            order_id, order_amount_inr, days_since_delivery,
            expected_triage_bucket, triage_bucket, matches_sql_rule,
            priority, recommended_action, requires_human_approval,
            confidence_score, policy_clause_cited, reasoning, customer_reply_draft,
            processed_at_utc
        ) VALUES (
            :ticket_id, :source_batch, :customer_tier, :ticket_channel, :ticket_type,
            :order_id, :order_amount_inr, :days_since_delivery,
            :expected_triage_bucket, :triage_bucket, :matches_sql_rule,
            :priority, :recommended_action, :requires_human_approval,
            :confidence_score, :policy_clause_cited, :reasoning, :customer_reply_draft,
            :processed_at_utc
        )
    """
    cur.executemany(insert_sql, rows)
    conn.commit()

    with OUTPUT_CSV.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    policy_text = load_policy()
    system_prompt = (
        "You are QuickKart's Senior Support Triage & Escalation AI Agent.\n"
        "Apply the decision hierarchy below strictly in exact order (first match wins):\n"
        "1. Missing or blank order_id -> '5. Missing Order ID'.\n"
        "2. Mentions fraud, counterfeit, consumer court, RBI, police, or legal threat -> '3. Critical P0 (Legal/Fraud)'.\n"
        "3. days_since_delivery > 30 -> '4. Out of Policy (>30 Days)'.\n"
        "4. order_amount_inr > 2000 OR days_since_delivery < -10 (severe delay) -> '2. Tier-2 Manager Approval'.\n"
        "5. days_since_delivery between 0 and 7 (inclusive) AND order_amount_inr <= 2000 -> '1. Auto-Refund Eligible (<=₹2,000)'.\n"
        "6. Everything else -> '6. Standard Inquiry / Other'.\n\n"
        f"--- QUICKKART COMPANY POLICY ---\n{policy_text}"
    )

    conn = sqlite3.connect(DB_PATH)
    try:
        all_tickets = fetch_stratified_tickets(conn, target_count=15) + get_indian_edge_cases()
        total_batches = (len(all_tickets) + BATCH_SIZE - 1) // BATCH_SIZE
        print(
            f"Loaded {len(all_tickets)} tickets (15 SQLite + 5 Indian edge cases). "
            f"Running in {total_batches} fast batches of {BATCH_SIZE}...\n",
            flush=True,
        )

        results = []
        idx = 0
        for b_num in range(total_batches):
            chunk = all_tickets[b_num * BATCH_SIZE : (b_num + 1) * BATCH_SIZE]
            print(f"--- Calling API for Batch {b_num + 1}/{total_batches} ({len(chunk)} tickets)... ---", flush=True)
            decisions_map = triage_batch(chunk, system_prompt)

            for ticket in chunk:
                idx += 1
                tid = str(ticket["ticket_id"])
                decision = decisions_map.get(tid)
                if decision is None:
                    raise ValueError(f"Model omitted ticket_id {tid} in batch {b_num + 1}")

                expected = ticket["expected_triage_bucket"]
                matched = int(decision.triage_bucket == expected)

                row = {
                    "ticket_id": tid,
                    "source_batch": ticket["source_batch"],
                    "customer_tier": ticket["customer_tier"],
                    "ticket_channel": ticket["ticket_channel"],
                    "ticket_type": ticket["ticket_type"],
                    "order_id": ticket["order_id"],
                    "order_amount_inr": ticket["order_amount_inr"],
                    "days_since_delivery": ticket["days_since_delivery"],
                    "expected_triage_bucket": expected,
                    "triage_bucket": decision.triage_bucket,
                    "matches_sql_rule": matched,
                    "priority": decision.priority,
                    "recommended_action": decision.recommended_action,
                    "requires_human_approval": int(decision.requires_human_approval),
                    "confidence_score": round(decision.confidence_score, 2),
                    "policy_clause_cited": decision.policy_clause_cited,
                    "reasoning": decision.reasoning,
                    "customer_reply_draft": decision.customer_reply_draft,
                    "processed_at_utc": datetime.now(timezone.utc).isoformat(),
                }
                results.append(row)

                status_tag = "MATCH" if matched else f"DIFF (SQL: {expected})"
                print(
                    f"[{idx:02d}/{len(all_tickets)}] ID={tid:<9} | "
                    f"₹{str(row['order_amount_inr']):<7} | Day={str(row['days_since_delivery']):<4} | "
                    f"{row['priority']} | {row['triage_bucket']} [{status_tag}]",
                    flush=True,
                )

            if b_num + 1 < total_batches:
                time.sleep(2)

        save_results(conn, results)

        print("\n" + "=" * 76)
        print("TRIAGE RUN COMPLETE — SUMMARY")
        print("=" * 76)
        bucket_counts = Counter(r["triage_bucket"] for r in results)
        for bucket, count in sorted(bucket_counts.items()):
            print(f"  {bucket:<40} : {count}")

        matches = sum(r["matches_sql_rule"] for r in results)
        auto_count = sum(1 for r in results if r["requires_human_approval"] == 0)
        human_count = len(results) - auto_count
        print(f"\n  AI vs SQL Rule Agreement    : {matches}/{len(results)} ({matches / len(results) * 100:.1f}%)")
        print(f"  Automated (No Human Needed) : {auto_count}/{len(results)}")
        print(f"  Human Approval / Escalation : {human_count}/{len(results)}")
        print(f"\nSaved to SQLite table `triage_results` in: {DB_PATH}")
        print(f"Exported audit CSV to: {OUTPUT_CSV}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()