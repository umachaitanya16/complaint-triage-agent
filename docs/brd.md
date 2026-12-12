# Business Requirements Document (BRD)
**Project:** Automated Customer Complaint Triage & Escalation Agent  
**Company (Simulated):** QuickKart E-Commerce (India)  
**Version:** 1.0  

---

## 1. Business Problem (As-Is)
QuickKart’s support team processes ~500 daily customer complaints manually. Agents spend 60% of their time reading unstructured messages, looking up order details in the database, checking refund eligibility, and routing high-risk tickets to managers. This causes:
- Average first-response time of **18 hours** (SLA target: under 2 hours).
- **High-risk tickets** (fraud, legal threats, high-value disputes) getting buried in the general queue.
- Inconsistent refund decisions across agents.

## 2. Objective (To-Be)
Build an AI-assisted triage workflow that reads incoming complaints, cross-references the order database and company policy, classifies urgency, drafts a policy-compliant response, and automatically escalates high-risk or out-of-policy cases to human agents.

## 3. Business Rules & Escalation Matrix
| Ticket Type | Conditions (from Order DB & Message) | Action | SLA |
| :--- | :--- | :--- | :--- |
| **Auto-Refund Eligible** | Delivered within 7 days AND order value up to ₹2,000 AND damaged/wrong item | Classify as `Low/Medium`, draft refund approval reply, flag for 1-click approval | 2 hrs |
| **Manager Approval** | Refund request above ₹2,000 OR delivery delayed more than 10 days | Classify as `High`, escalate to `Tier-2 Support`, draft holding reply | 4 hrs |
| **P0 Legal / Fraud** | Mentions *fraud, unauthorized charge, consumer court, RBI, legal notice,* or abusive language | Classify as `Critical (P0)`, bypass auto-reply, route immediately to `Escalations Desk` | 30 mins |
| **Out of Policy** | Refund requested more than 30 days after delivery | Classify as `Low`, draft polite rejection + 10% goodwill coupon offer | 12 hrs |
| **Missing Info** | No valid Order ID found in message or database | Classify as `Pending Info`, draft reply asking for Order ID | 2 hrs |

## 4. Guardrails & Edge Cases
- **No Unverified Promises:** The agent must never promise a refund without verifying the order date and amount in the database.
- **No PII Leaks:** Output responses must not expose internal customer IDs, phone numbers, or email addresses.
- **Multilingual / Hinglish Handling:** Must accurately detect P0 escalation keywords even in Hinglish or informal phrasing.
- **Human-in-the-Loop:** The agent drafts replies and recommends actions; it does not directly execute financial payouts in V1.

## 5. Success Metrics (KPIs)
- **Triage Classification Accuracy:** At least 90% on a 25-case edge-case evaluation set.
- **P0 Escalation Recall:** 100% (zero missed fraud or legal-threat tickets).
- **Policy Faithfulness:** At least 95% of drafted replies strictly follow `company_policy.md` without hallucinations.
- **Operational Impact:** Reduce manual triage time per ticket from ~8 minutes to under 1 minute.

## 6. Out of Scope (V1)
- Direct integration with payment gateways (Razorpay/UPI) for automated payouts.
- Voice/call-center transcription.
- Live CRM integration (Zendesk/Freshdesk); V1 uses a local SQLite database and Streamlit UI.
