import pandas as pd
import yaml

from src.settings import BQ_PROJECT_ID, DATASET, MAX_RESULT_ROWS, SCHEMA_HINTS_PATH, TABLES
from src.tools.bq_runner import BigQueryRunner


class BigQueryTool:
    def __init__(self) -> None:
        self.runner = BigQueryRunner(project_id=BQ_PROJECT_ID, dataset_id=DATASET)
        self._schema_cache: dict[str, list] | None = None

    def load_schema_hints(self) -> str:
        hints = yaml.safe_load(SCHEMA_HINTS_PATH.read_text(encoding="utf-8"))
        lines = [f"Dataset: {hints.get('dataset', DATASET)}"]
        for name, meta in hints.get("tables", {}).items():
            lines.append(f"- {name}: {meta.get('description', '')}")
            if meta.get("pii_columns"):
                lines.append(f"  PII (never SELECT): {meta['pii_columns']}")
        lines.append(hints.get("join_hints", ""))
        lines.append(hints.get("pii_policy", ""))
        return "\n".join(lines)

    def format_schema_markdown(self) -> str:
        """Full schema report for /schema and planner ROUTE: schema."""
        return (
            "## Database structure\n\n"
            + self.load_schema_hints()
            + "\n\n## Live schemas\n\n"
            + self.get_schemas_text()
        )

    def get_schemas_text(self) -> str:
        if self._schema_cache is None:
            self._schema_cache = {}
            for table in TABLES:
                self._schema_cache[table] = self.runner.get_table_schema(table)
        parts = []
        for table, fields in self._schema_cache.items():
            cols = ", ".join(f"{f['name']} ({f['type']})" for f in fields)
            parts.append(f"{DATASET}.{table}: {cols}")
        return "\n".join(parts)

    def execute(self, sql: str) -> pd.DataFrame:
        df = self.runner.execute_query(sql)
        if len(df) > MAX_RESULT_ROWS:
            df = df.head(MAX_RESULT_ROWS)
        return df

    def dataframe_summary(self, df: pd.DataFrame) -> str:
        if df.empty:
            return "Query returned 0 rows."
        return df.to_markdown(index=False)
