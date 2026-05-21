"""BigQuery client for read-only analytics queries."""

from __future__ import annotations

import logging
from typing import Any

import pandas as pd
from google.cloud import bigquery


class BigQueryRunner:
    """Execute SQL and return DataFrame results."""

    def __init__(
        self,
        project_id: str | None = None,
        dataset_id: str = "bigquery-public-data.thelook_ecommerce",
    ) -> None:
        logging.info("Initializing BigQuery client")
        self.client = bigquery.Client(project=project_id)
        self.dataset_id = dataset_id

    def execute_query(self, sql_query: str) -> pd.DataFrame:
        query_job = self.client.query(sql_query)
        rows = query_job.result()
        return self._result_to_dataframe(rows)

    @staticmethod
    def _result_to_dataframe(rows) -> pd.DataFrame:
        try:
            from google.cloud import bigquery_storage

            storage_client = bigquery_storage.BigQueryReadClient()
            return rows.to_dataframe(bqstorage_client=storage_client)
        except ImportError:
            return rows.to_dataframe()

    def get_table_schema(self, table_name: str) -> list[dict[str, Any]]:
        table_ref = f"{self.dataset_id}.{table_name}"
        table = self.client.get_table(table_ref)
        return [
            {
                "name": field.name,
                "type": field.field_type,
                "mode": field.mode,
                "description": field.description or "",
            }
            for field in table.schema
        ]
