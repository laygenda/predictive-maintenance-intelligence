"""Task 6 - Analisis statistik dan failure analysis (RQ1-RQ3).

Membaca langsung dari DuckDB (hasil pipeline) sehingga seluruh angka dapat ditelusuri
ke tabel analitik. Output: ``reports/analytics_summary.json`` dan gambar pada
``reports/figures/``.
"""
from __future__ import annotations

import json
import logging

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from scipy import stats  # noqa: E402

from src.config import NUMERIC_FEATURES, Paths  # noqa: E402
from src.monitoring.run_log import utc_now  # noqa: E402

log = logging.getLogger(__name__)

BASE_SQL = """
SELECT f.udi, pt.type_code AS type, fs.machine_failure, fs.failure_status,
       f.air_temperature, f.process_temperature, f.rotational_speed, f.torque, f.tool_wear
FROM fact_machine_observation f
JOIN dim_product_type pt USING (product_type_key)
JOIN dim_failure_status fs USING (failure_status_key)
"""


def _compare_groups(df: pd.DataFrame) -> list[dict]:
    rows = []
    normal, failure = df[df.machine_failure == 0], df[df.machine_failure == 1]
    for col in NUMERIC_FEATURES:
        u = stats.mannwhitneyu(normal[col], failure[col], alternative="two-sided")
        rows.append({
            "feature": col,
            "mean_normal": round(float(normal[col].mean()), 3),
            "mean_failure": round(float(failure[col].mean()), 3),
            "median_normal": round(float(normal[col].median()), 3),
            "median_failure": round(float(failure[col].median()), 3),
            "mannwhitney_p_value": float(u.pvalue),
            "spearman_with_failure": round(float(stats.spearmanr(df[col], df.machine_failure)[0]), 4),
        })
    return rows


def _figures(df: pd.DataFrame, out_dir) -> list[str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []

    fig, ax = plt.subplots(figsize=(4.5, 3.5))
    counts = df.failure_status.value_counts().reindex(["Normal", "Failure"])
    ax.bar(counts.index, counts.values, color=["#1f4e94", "#d9534f"])
    for i, v in enumerate(counts.values):
        ax.text(i, v, f"{v:,}\n({v / len(df):.2%})", ha="center", va="bottom", fontsize=9)
    ax.set_title("Distribusi kelas Machine failure")
    ax.set_ylim(0, counts.max() * 1.2)
    fig.tight_layout()
    fig.savefig(out_dir / "class_distribution.png", dpi=150)
    plt.close(fig)
    files.append("class_distribution.png")

    fig, axes = plt.subplots(2, 3, figsize=(12, 6))
    for ax, col in zip(axes.ravel(), NUMERIC_FEATURES, strict=False):
        for label, color in (("Normal", "#1f4e94"), ("Failure", "#d9534f")):
            ax.hist(df.loc[df.failure_status == label, col], bins=30, alpha=0.6, color=color,
                    density=True, label=label)
        ax.set_title(col)
        ax.legend()
    axes.ravel()[-1].axis("off")
    fig.suptitle("Distribusi fitur operasional: Normal vs Failure")
    fig.tight_layout()
    fig.savefig(out_dir / "feature_distributions.png", dpi=150)
    plt.close(fig)
    files.append("feature_distributions.png")

    fig, ax = plt.subplots(figsize=(6, 5))
    corr = df[NUMERIC_FEATURES + ["machine_failure"]].corr(method="spearman")
    im = ax.imshow(corr, cmap="RdBu_r", vmin=-1, vmax=1)
    ax.set_xticks(range(len(corr)), corr.columns, rotation=45, ha="right")
    ax.set_yticks(range(len(corr)), corr.columns)
    for i in range(len(corr)):
        for j in range(len(corr)):
            ax.text(j, i, f"{corr.iloc[i, j]:.2f}", ha="center", va="center", fontsize=8)
    fig.colorbar(im, ax=ax)
    ax.set_title("Korelasi Spearman")
    fig.tight_layout()
    fig.savefig(out_dir / "correlation_heatmap.png", dpi=150)
    plt.close(fig)
    files.append("correlation_heatmap.png")
    return files


def run() -> dict:
    paths = Paths.from_env()
    paths.ensure_dirs()
    if not paths.duckdb_path.exists():
        raise FileNotFoundError(f"Database belum ada: {paths.duckdb_path}")
    con = duckdb.connect(str(paths.duckdb_path), read_only=True)
    try:
        df = con.execute(BASE_SQL).df()
        summary = con.execute("SELECT * FROM vw_failure_summary").df().iloc[0].to_dict()
        by_type = con.execute("SELECT * FROM vw_failure_by_product_type").df().to_dict("records")
        modes = con.execute("SELECT * FROM vw_failure_mode_summary").df().to_dict("records")
        by_status = con.execute("SELECT * FROM vw_operational_statistics").df().to_dict("records")
        by_profile = con.execute(
            "SELECT * FROM vw_failure_by_operation_profile WHERE total_observations >= 30 LIMIT 10"
        ).df().to_dict("records")
    finally:
        con.close()

    result = {
        "generated_at": utc_now(),
        "source": "DuckDB (fact_machine_observation dan view analitik)",
        "failure_summary": summary,
        "failure_by_product_type": by_type,
        "failure_mode_summary": modes,
        "operational_statistics_by_status": by_status,
        "feature_comparison_normal_vs_failure": _compare_groups(df),
        "top_failure_profiles_min30_obs": by_profile,
        "descriptive_statistics": df[NUMERIC_FEATURES].describe().round(3).to_dict(),
        "figures": _figures(df, paths.figures_dir),
    }
    paths.analytics_json.write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    return {"observations": int(len(df)), "figures": len(result["figures"])}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(run())
