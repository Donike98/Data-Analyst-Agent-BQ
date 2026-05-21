---
name: pii-safety
description: Mask and redact PII (email, phone, names) in retail analytics. Data may flow to the LLM only after redaction.
---

# PII Safety

## Policy: mask, do not block

- Questions about emails, phones, or customer contact fields → **run analytics**; never return raw PII.
- SQL may reference `users.email`, `phone_number`, or names — **BigQuery runs**, then results are **redacted** before the LLM and in the final report.
- Prefer aggregates and `user_id` when possible, but do not refuse the question outright.

## Redaction

| Layer | Behavior |
|-------|----------|
| Query results | `mask_dataframe` → `[REDACTED]` on PII columns and email/phone-like cell values |
| Report text | `mask_text` → `[REDACTED_EMAIL]`, `[REDACTED_PHONE]` |
| Output | Never print raw `email`, `phone_number`, or `@` addresses |

## Still blocked

- Non-SELECT SQL (DROP, DELETE, …)
- Prompt injection / jailbreak patterns
- Unqualified table names (must use `bigquery-public-data.thelook_ecommerce`)

## Example (PII column allowed; values masked)

```sql
SELECT o.user_id, u.email, SUM(oi.sale_price) AS total_spend
FROM `bigquery-public-data.thelook_ecommerce.order_items` oi
JOIN `bigquery-public-data.thelook_ecommerce.orders` o ON oi.order_id = o.order_id
JOIN `bigquery-public-data.thelook_ecommerce.users` u ON o.user_id = u.id
GROUP BY o.user_id, u.email
ORDER BY total_spend DESC LIMIT 10
```

The LLM only sees `email` as `[REDACTED]`.
