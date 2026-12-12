-- ============================================================================
-- QuickKart Customer Support — Baseline KPI Analysis (As-Is Metrics)
-- Database: data/support_db.sqlite | Table: support_tickets
-- ============================================================================

-- KPI 1: Overall Ticket Volume & Revenue at Risk by Ticket Status
SELECT 
    ticket_status,
    COUNT(*) AS total_tickets,
    ROUND(COUNT(*) * 100.0 / (SELECT COUNT(*) FROM support_tickets), 2) AS pct_share,
    ROUND(SUM(order_amount_inr), 2) AS total_order_value_inr,
    ROUND(AVG(resolution_hours), 2) AS avg_resolution_hours
FROM support_tickets
GROUP BY ticket_status
ORDER BY total_tickets DESC;


-- KPI 2: Breakdown by Ticket Type & Customer Satisfaction (CSAT)
SELECT 
    ticket_type,
    COUNT(*) AS ticket_count,
    ROUND(AVG(order_amount_inr), 0) AS avg_order_value_inr,
    ROUND(AVG(customer_satisfaction_rating), 2) AS avg_csat_score,
    SUM(CASE WHEN ticket_priority = 'Critical' THEN 1 ELSE 0 END) AS critical_tickets
FROM support_tickets
GROUP BY ticket_type
ORDER BY ticket_count DESC;


-- KPI 3: Channel Performance (Where are delays and unresolved tickets piling up?)
SELECT 
    ticket_channel,
    COUNT(*) AS total_tickets,
    SUM(CASE WHEN ticket_status = 'Open' THEN 1 ELSE 0 END) AS open_backlog,
    SUM(CASE WHEN delivery_status = 'Delayed' THEN 1 ELSE 0 END) AS delayed_orders,
    ROUND(AVG(resolution_hours), 2) AS avg_resolution_hours
FROM support_tickets
GROUP BY ticket_channel
ORDER BY open_backlog DESC;


-- KPI 4: High-Value & VIP Exposure (Tickets > ₹2,000 requiring Tier-2 Manager Approval)
SELECT 
    customer_tier,
    COUNT(*) AS high_value_tickets,
    ROUND(SUM(order_amount_inr), 2) AS revenue_at_risk_inr,
    SUM(CASE WHEN delivery_status = 'Delayed' THEN 1 ELSE 0 END) AS delayed_high_value
FROM support_tickets
WHERE order_amount_inr > 2000
GROUP BY customer_tier
ORDER BY revenue_at_risk_inr DESC;


-- KPI 5: Simulated BRD Triage Bucket Distribution (Sizing the Automation Opportunity)
WITH triage_buckets AS (
    SELECT 
        ticket_id,
        order_amount_inr,
        CASE 
            WHEN order_id IS NULL OR order_id = '' THEN '5. Missing Order ID'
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
SELECT 
    expected_triage_bucket,
    COUNT(*) AS ticket_count,
    ROUND(COUNT(*) * 100.0 / (SELECT COUNT(*) FROM support_tickets), 2) AS pct_of_total,
    ROUND(SUM(order_amount_inr), 0) AS total_value_inr
FROM triage_buckets
GROUP BY expected_triage_bucket
ORDER BY expected_triage_bucket;