"""Shared user-facing safety messages."""

REJECT_MESSAGE = (
    "I can only help with retail data analysis on the `thelook_ecommerce` dataset "
    "(sales, orders, products, customers, trends, schema). "
    "I can't answer general knowledge or off-topic questions. "
    "Try something like: \"What was monthly revenue in 2023?\" or `/schema`."
)

MIDDLEWARE_REJECT_MESSAGE = (
    "I can help with retail analytics and schema questions only. "
    "Saved-report deletes must go through the preview/confirm API flow."
)
