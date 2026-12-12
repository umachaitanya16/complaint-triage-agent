# QuickKart E-Commerce (India) — Customer Support & Refund Policy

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
