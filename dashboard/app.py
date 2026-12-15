"""Integrated Streamlit dashboard - Predictive Maintenance Intelligence.

Halaman: Overview | Operational Analysis | Failure Prediction | Pipeline Monitoring.
Seluruh data dibaca dari DuckDB, artefak model, dan log eksekusi hasil pipeline.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import duckdb
import joblib
import pandas as pd
import plotly.express as px
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import MODEL_FEATURES, NUMERIC_FEATURES, TASK_ORDER, Paths  # noqa: E402
from src.monitoring.run_log import read_runs  # noqa: E402

PATHS = Paths.from_env()
COLORS = {"Normal": "#1f4e94", "Failure": "#d9534f"}

st.set_page_config(page_title="Predictive Maintenance Intelligence", page_icon="🛠️", layout="wide")


# ----------------------------------------------------------------------- helpers
def query(sql: str) -> pd.DataFrame:
    """Koneksi read-only singkat agar tidak menahan lock saat pipeline menulis."""
    con = duckdb.connect(str(PATHS.duckdb_path), read_only=True)
    try:
        return con.execute(sql).df()
    finally:
        con.close()


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


@st.cache_resource
def load_model(mtime: float):
    return joblib.load(PATHS.model_path)


def require_database() -> bool:
    if PATHS.duckdb_path.exists():
        return True
    st.warning("Database belum tersedia. Jalankan pipeline terlebih dahulu "
               "(`python scripts/run_pipeline.py` atau trigger DAG di Airflow).")
    return False


# ------------------------------------------------------------------------ pages
def page_overview() -> None:
    st.title("Overview")
    if not require_database():
        return
    s = query("SELECT * FROM vw_failure_summary").iloc[0]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total observasi", f"{int(s.total_observations):,}")
    c2.metric("Observasi failure", f"{int(s.total_failures):,}")
    c3.metric("Observasi normal", f"{int(s.total_normal):,}")
    c4.metric("Failure rate", f"{s.failure_rate_pct:.2f}%")
    st.caption("Dataset sangat tidak seimbang; accuracy saja menyesatkan, gunakan Recall/Precision/PR-AUC.")

    left, right = st.columns(2)
    dist = pd.DataFrame({"status": ["Normal", "Failure"],
                         "jumlah": [int(s.total_normal), int(s.total_failures)]})
    left.plotly_chart(px.bar(dist, x="status", y="jumlah", color="status", color_discrete_map=COLORS,
                             text="jumlah", title="Distribusi kelas"))
    by_type = query("SELECT * FROM vw_failure_by_product_type")
    right.plotly_chart(px.bar(by_type, x="type_code", y="failure_rate_pct", text="failure_rate_pct",
                              title="Failure rate (%) per tipe produk",
                              labels={"type_code": "Tipe", "failure_rate_pct": "Failure rate (%)"}))
    modes = query("SELECT * FROM vw_failure_mode_summary")
    st.plotly_chart(px.bar(modes, x="failure_mode", y="occurrences", hover_data=["description"],
                           text="occurrences", title="Jumlah kejadian per mode kegagalan"))
    st.caption("Catatan: satu observasi dapat memiliki lebih dari satu mode kegagalan.")
    st.dataframe(by_type, hide_index=True)


def page_operational() -> None:
    st.title("Operational Analysis")
    if not require_database():
        return
    df = query("""
        SELECT f.udi, pt.type_code AS type, fs.failure_status, f.air_temperature,
               f.process_temperature, f.rotational_speed, f.torque, f.tool_wear
        FROM fact_machine_observation f
        JOIN dim_product_type pt USING (product_type_key)
        JOIN dim_failure_status fs USING (failure_status_key)""")
    var = st.selectbox("Variabel operasional", NUMERIC_FEATURES, index=3)
    types = st.multiselect("Tipe produk", ["L", "M", "H"], default=["L", "M", "H"])
    view = df[df["type"].isin(types)]
    a, b = st.columns(2)
    a.plotly_chart(px.histogram(view, x=var, color="failure_status", barmode="overlay", nbins=40,
                                opacity=0.65, histnorm="probability density",
                                color_discrete_map=COLORS, title=f"Distribusi {var}"))
    b.plotly_chart(px.box(view, x="failure_status", y=var, color="failure_status",
                          color_discrete_map=COLORS, title=f"{var}: Normal vs Failure"))
    st.subheader("Statistik operasional per status")
    st.dataframe(query("SELECT * FROM vw_operational_statistics"), hide_index=True)
    st.subheader("Profil operasi dengan failure rate tertinggi (min. 30 observasi)")
    st.dataframe(query("SELECT * FROM vw_failure_by_operation_profile "
                       "WHERE total_observations >= 30 LIMIT 10"), hide_index=True)
    analytics = load_json(PATHS.analytics_json)
    if analytics:
        st.subheader("Perbandingan Normal vs Failure (uji Mann-Whitney)")
        st.dataframe(pd.DataFrame(analytics["feature_comparison_normal_vs_failure"]), hide_index=True)


def page_prediction() -> None:
    st.title("Failure Prediction")
    metrics = load_json(PATHS.metrics_path)
    if not PATHS.model_path.exists() or not metrics:
        st.warning("Model belum tersedia. Jalankan pipeline hingga task train_model.")
        return
    model = load_model(PATHS.model_path.stat().st_mtime)
    threshold = metrics["threshold"]

    stats = query("SELECT MIN(air_temperature) a0, MAX(air_temperature) a1, MIN(process_temperature) p0, "
                  "MAX(process_temperature) p1, MIN(rotational_speed) r0, MAX(rotational_speed) r1, "
                  "MIN(torque) t0, MAX(torque) t1, MIN(tool_wear) w0, MAX(tool_wear) w1 "
                  "FROM fact_machine_observation").iloc[0] if PATHS.duckdb_path.exists() else None
    dflt = dict(a=(295.0, 305.0, 300.0), p=(305.0, 314.0, 310.0), r=(1000, 3000, 1500),
                t=(3.0, 80.0, 40.0), w=(0, 260, 100))
    if stats is not None:
        dflt = dict(a=(stats.a0, stats.a1, 300.0), p=(stats.p0, stats.p1, 310.0),
                    r=(int(stats.r0), int(stats.r1), 1500), t=(stats.t0, stats.t1, 40.0),
                    w=(int(stats.w0), int(stats.w1), 100))

    with st.form("predict"):
        c1, c2 = st.columns(2)
        ptype = c1.selectbox("Tipe produk (kualitas)", ["L", "M", "H"])
        air = c1.number_input("Air temperature [K]", float(dflt["a"][0]), float(dflt["a"][1]), float(dflt["a"][2]), 0.1)
        proc = c1.number_input("Process temperature [K]", float(dflt["p"][0]), float(dflt["p"][1]), float(dflt["p"][2]), 0.1)
        rpm = c2.number_input("Rotational speed [rpm]", int(dflt["r"][0]), int(dflt["r"][1]), int(dflt["r"][2]), 10)
        torque = c2.number_input("Torque [Nm]", float(dflt["t"][0]), float(dflt["t"][1]), float(dflt["t"][2]), 0.1)
        wear = c2.number_input("Tool wear [min]", int(dflt["w"][0]), int(dflt["w"][1]), int(dflt["w"][2]), 1)
        submitted = st.form_submit_button("Prediksi")
    if submitted:
        row = pd.DataFrame([{"type": ptype, "air_temperature": air, "process_temperature": proc,
                             "rotational_speed": rpm, "torque": torque, "tool_wear": wear}])[MODEL_FEATURES]
        proba = float(model.predict_proba(row)[0, 1])
        failed = proba >= threshold
        (st.error if failed else st.success)(
            f"Predicted status: **{'FAILURE' if failed else 'NORMAL'}**")
        m1, m2 = st.columns(2)
        m1.metric("Probability of failure", f"{proba:.1%}")
        m2.metric("Classification threshold", f"{threshold:.3f}")
    st.info("Hasil ini adalah **estimasi model** berdasarkan data sintetis AI4I 2020, bukan diagnosis "
            "kerusakan mesin aktual dan bukan prediksi waktu kerusakan.")

    st.subheader("Performa model")
    cols = st.columns(5)
    for col, key in zip(cols, ["accuracy", "precision", "recall", "f1", "pr_auc"], strict=True):
        col.metric(key.upper().replace("_", "-"), f"{metrics['test'][key]:.3f}")
    st.caption(f"Dievaluasi pada data uji dengan threshold {threshold:.3f} (dipilih dari validation set).")
    if PATHS.confusion_matrix_png.exists():
        st.image(str(PATHS.confusion_matrix_png), width=380)
    st.dataframe(pd.DataFrame(metrics["feature_importance"]), hide_index=True)


def page_monitoring() -> None:
    st.title("Pipeline Monitoring")
    runs = read_runs()
    if not runs:
        st.warning("Belum ada log eksekusi pipeline (reports/pipeline_runs.jsonl).")
    else:
        df = pd.DataFrame(runs)
        order = df.groupby("run_id")["started_at"].min().sort_values(ascending=False).index.tolist()
        run_id = st.selectbox("Run ID", order[:30])
        run = df[df.run_id == run_id].set_index("task")
        rows = []
        for task in TASK_ORDER:
            if task in run.index:
                r = run.loc[task] if not isinstance(run.loc[task], pd.DataFrame) else run.loc[task].iloc[-1]
                rows.append({"task": task, "status": r.status, "durasi (s)": r.duration_s,
                             "selesai": r.finished_at,
                             "detail": r.message or json.dumps(r.metrics, default=str)})
            else:
                rows.append({"task": task, "status": "not_executed", "durasi (s)": None,
                             "selesai": None, "detail": "Tidak dijalankan (upstream gagal / belum dieksekusi)"})
        table = pd.DataFrame(rows)
        failed = (table.status == "failed").any()
        (st.error if failed else st.success)("Run ini GAGAL." if failed else "Seluruh task yang dijalankan berhasil.")
        st.dataframe(table, hide_index=True)
        history = (df.groupby("run_id").agg(mulai=("started_at", "min"),
                                            gagal=("status", lambda s: int((s == "failed").sum())),
                                            task_sukses=("status", lambda s: int((s == "success").sum())))
                   .sort_values("mulai", ascending=False).head(10).reset_index())
        st.subheader("Riwayat run terbaru")
        st.dataframe(history, hide_index=True)

    st.subheader("Data quality")
    dq = load_json(PATHS.dq_report)
    if dq:
        c = st.columns(4)
        c[0].metric("Status", dq["status"])
        c[1].metric("Baris masuk", f"{dq['rows_in']:,}")
        c[2].metric("Baris valid", f"{dq.get('rows_valid', 0):,}")
        c[3].metric("Baris ditolak", f"{dq.get('rows_rejected', 0):,}")
        if dq.get("errors"):
            st.error("; ".join(dq["errors"]))
        with st.expander("Detail laporan kualitas data"):
            st.json(dq)
    else:
        st.info("Laporan kualitas data belum tersedia.")

    st.subheader("Riwayat pemuatan DuckDB")
    if PATHS.duckdb_path.exists():
        st.dataframe(query("SELECT * FROM etl_load_audit ORDER BY load_timestamp DESC LIMIT 10"), hide_index=True)
    st.subheader("Alert terbaru")
    if PATHS.alerts_log.exists():
        st.code("\n".join(PATHS.alerts_log.read_text(encoding="utf-8").splitlines()[-10:]), language="text")
    else:
        st.caption("Belum ada alert.")


PAGES = {"Overview": page_overview, "Operational Analysis": page_operational,
         "Failure Prediction": page_prediction, "Pipeline Monitoring": page_monitoring}

st.sidebar.title("🛠️ Predictive Maintenance")
choice = st.sidebar.radio("Halaman", list(PAGES))
st.sidebar.caption("Dataset: AI4I 2020 (sintetis, UCI ML Repository, CC BY 4.0)")
PAGES[choice]()
