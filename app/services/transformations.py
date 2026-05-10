from datetime import datetime, timezone

import pandas as pd

from app.models.transformation import TransformationLevel


def _bronze_transform(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    bronze_df = df.copy()
    bronze_df["source_schema"] = ",".join(map(str, df.columns.tolist()))
    bronze_df["ingest_timestamp"] = datetime.now(timezone.utc).isoformat()
    return bronze_df, {"rows": int(len(bronze_df)), "columns": int(len(bronze_df.columns))}


def _silver_transform(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    silver_df = df.copy()
    rows_before = len(silver_df)

    silver_df = silver_df.drop_duplicates()

    for col in silver_df.select_dtypes(include=["object"]).columns:
        silver_df[col] = silver_df[col].astype(str).str.strip()
        silver_df[col] = silver_df[col].replace({"": None, "nan": None, "None": None})

    for col in silver_df.select_dtypes(include=["number"]).columns:
        if silver_df[col].isnull().any():
            silver_df[col] = silver_df[col].fillna(silver_df[col].median())

    silver_df = silver_df.dropna(how="all")
    silver_df["dq_passed"] = silver_df.isnull().sum(axis=1) == 0

    metrics = {
        "rows_before": int(rows_before),
        "rows_after": int(len(silver_df)),
        "dropped_rows": int(rows_before - len(silver_df)),
        "null_cells": int(silver_df.isnull().sum().sum()),
        "dq_pass_rate": float(silver_df["dq_passed"].mean()) if len(silver_df) > 0 else 0.0,
    }
    return silver_df, metrics


def _gold_transform(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    metrics_rows: list[dict] = []
    total_cells = len(df) * len(df.columns) if len(df.columns) > 0 else 0

    metrics_rows.append({"metric": "row_count", "value": int(len(df))})
    metrics_rows.append({"metric": "column_count", "value": int(len(df.columns))})
    metrics_rows.append({"metric": "null_cells", "value": int(df.isnull().sum().sum())})
    metrics_rows.append(
        {
            "metric": "null_pct",
            "value": float((df.isnull().sum().sum() / total_cells) * 100) if total_cells else 0.0,
        }
    )

    numeric_df = df.select_dtypes(include=["number"])
    for col in numeric_df.columns:
        metrics_rows.extend(
            [
                {"metric": f"{col}_sum", "value": float(numeric_df[col].sum())},
                {"metric": f"{col}_avg", "value": float(numeric_df[col].mean())},
                {"metric": f"{col}_min", "value": float(numeric_df[col].min())},
                {"metric": f"{col}_max", "value": float(numeric_df[col].max())},
            ]
        )

    if "status" in df.columns:
        status_counts = df["status"].astype(str).value_counts().to_dict()
        for status_label, count in status_counts.items():
            metrics_rows.append({"metric": f"status_{status_label}_count", "value": int(count)})

    gold_df = pd.DataFrame(metrics_rows)
    summary = {
        "kpi_count": int(len(gold_df)),
        "has_numeric_columns": bool(len(numeric_df.columns)),
    }
    return gold_df, summary


def apply_transformation(df: pd.DataFrame, level: TransformationLevel) -> tuple[pd.DataFrame, dict]:
    if level == TransformationLevel.bronze:
        return _bronze_transform(df)
    if level == TransformationLevel.silver:
        return _silver_transform(df)
    if level == TransformationLevel.gold:
        return _gold_transform(df)
    raise ValueError("Unsupported transformation level")
