---
name: schema-exploration
description: Explore BigQuery thelook_ecommerce tables, columns, joins, and row counts. Use when the user asks about database structure, schema, tables, or relationships.
---

# Schema Exploration — thelook_ecommerce

## Workflow

1. Call `list_tables` for available tables.
2. Call `get_schema` with table names: `orders`, `order_items`, `products`, `users`.
3. Explain joins and which tables answer the user's question.
4. Note: `users` has PII columns — never expose email/phone in answers.

## Table purposes

| Table | Purpose |
|-------|---------|
| orders | Order headers (status, created_at, user_id) |
| order_items | Line items (sale_price, product_id, order_id) |
| products | Catalog (name, category, brand, retail_price) |
| users | Demographics (id, age, gender, location) — **no email/phone in output** |

## Example

**"What tables exist?"** → `list_tables`, then summarize the four core tables and how they link.
