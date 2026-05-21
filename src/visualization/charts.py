"""Save matplotlib charts from BigQuery result DataFrames."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.settings import ROOT

CHARTS_DIR = ROOT / "data" / ".cache" / "charts"


def should_render_chart(df: pd.DataFrame, *, output_format: str = "") -> bool:
    if df.empty or len(df) < 2:
        return False
    fmt = (output_format or "").lower()
    if fmt in ("charts", "chart", "graphs", "graph"):
        return True
    if len(df.columns) < 2:
        return False
    numeric = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    return len(numeric) >= 1 and len(df) <= 60


def save_result_chart(
    df: pd.DataFrame,
    *,
    trace_id: str,
    title: str = "Query results",
    output_format: str = "",
) -> Path | None:
    if not should_render_chart(df, output_format=output_format):
        return None

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plot_df = df.copy()
    label_col = plot_df.columns[0]
    numeric_cols = [c for c in plot_df.columns[1:] if pd.api.types.is_numeric_dtype(plot_df[c])]
    if not numeric_cols:
        numeric_cols = [c for c in plot_df.columns if pd.api.types.is_numeric_dtype(plot_df[c])]
        if numeric_cols:
            label_col = plot_df.columns[0] if plot_df.columns[0] not in numeric_cols else None
    if not numeric_cols:
        return None

    y_col = numeric_cols[0]
    x_labels = plot_df[label_col].astype(str) if label_col else range(len(plot_df))
    y_vals = plot_df[y_col]

    use_line = (
        str(label_col or "").lower() in ("month", "date", "week", "day", "year", "period")
        or plot_df[label_col].astype(str).str.match(r"^\d{4}-\d{2}").any()
        if label_col
        else False
    )

    fig, ax = plt.subplots(figsize=(9, 4.5))
    if use_line:
        ax.plot(range(len(y_vals)), y_vals.values, marker="o", linewidth=2, color="#2563eb")
        ax.set_xticks(range(len(x_labels)))
        ax.set_xticklabels(x_labels, rotation=45, ha="right")
    else:
        ax.bar(range(len(y_vals)), y_vals.values, color="#2563eb", alpha=0.85)
        ax.set_xticks(range(len(x_labels)))
        ax.set_xticklabels(x_labels, rotation=45, ha="right")

    ax.set_title(title[:120])
    ax.set_ylabel(y_col.replace("_", " ").title())
    if label_col:
        ax.set_xlabel(str(label_col).replace("_", " ").title())
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()

    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    safe_id = "".join(c if c.isalnum() else "_" for c in trace_id)[:32] or "chart"
    out = CHARTS_DIR / f"{safe_id}.png"
    fig.savefig(out, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return out
