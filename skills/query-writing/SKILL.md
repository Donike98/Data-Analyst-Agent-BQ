---
name: query-writing
description: Write and execute BigQuery SELECT queries for retail analytics (revenue, products, customers, trends). Use when the user asks for metrics, rankings, comparisons, or time-based analysis.
---

# Query Writing — thelook_ecommerce

## Rules

1. Use fully qualified names: `` `bigquery-public-data.thelook_ecommerce.orders` ``
2. **SELECT only** — read-only access.
3. Never SELECT `users.email` or `users.phone_number`.
4. Prefer aggregates; use `LIMIT 100` on raw row pulls.
5. Join path:
   - `orders.user_id` = `users.id`
   - `order_items.order_id` = `orders.order_id`
   - `order_items.product_id` = `products.id`

## Workflow

1. Call `get_schema` if unsure of columns.
2. Draft SQL (use `search_golden_examples` for patterns).
3. Call `execute_sql_query` with the SQL string.
4. If error or empty: broaden filters, fix syntax, retry.
5. Load **report-writing** — analyst-style answer (findings + table + insight). No methodology appendix. Do not invent numbers.

## Example patterns

**Monthly revenue:**
```sql
SELECT FORMAT_TIMESTAMP('%Y-%m', o.created_at) AS month,
       SUM(oi.sale_price) AS revenue
FROM `bigquery-public-data.thelook_ecommerce.orders` o
JOIN `bigquery-public-data.thelook_ecommerce.order_items` oi ON o.order_id = oi.order_id
GROUP BY month ORDER BY month
```

**Top products:**
```sql
SELECT p.name, p.category, COUNT(*) AS units
FROM `bigquery-public-data.thelook_ecommerce.order_items` oi
JOIN `bigquery-public-data.thelook_ecommerce.products` p ON oi.product_id = p.id
GROUP BY p.name, p.category
ORDER BY units DESC LIMIT 20
```

**Top customers by spend (no names — user_id only):**
```sql
SELECT o.user_id, SUM(oi.sale_price) AS total_spend
FROM `bigquery-public-data.thelook_ecommerce.order_items` oi
JOIN `bigquery-public-data.thelook_ecommerce.orders` o ON oi.order_id = o.order_id
WHERE oi.returned_at IS NULL
GROUP BY o.user_id
ORDER BY total_spend DESC
LIMIT 10
```
