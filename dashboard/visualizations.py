"""Analytical Plotly charts and comparison/radio summaries grounded in measured data."""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.graph_objects as go

from event_processor import ExperimentDataset, SLICE_ORDER
from theme import OUTCOME_COLORS, SLICE_COLORS, ThemePalette

METRIC_LABELS = {
    "throughput_mbps": "Throughput (Mbps)",
    "delay_ms": "Mean Delay (ms)",
    "jitter_ms": "Jitter (ms)",
    "packet_loss_percent": "Packet Loss (%)",
}


def _apply_chart_theme(fig: go.Figure, theme: ThemePalette, title: str, yaxis_title: str) -> go.Figure:
    fig.update_layout(
        template=theme.plotly_template,
        title=dict(text=title, font=dict(size=14, color=theme.text)),
        paper_bgcolor=theme.card,
        plot_bgcolor=theme.card,
        font=dict(color=theme.text, size=12),
        margin=dict(l=48, r=20, t=44, b=40),
        xaxis=dict(
            gridcolor=theme.border,
            linecolor=theme.border,
            tickfont=dict(color=theme.text_secondary),
        ),
        yaxis=dict(
            title=yaxis_title,
            gridcolor=theme.border,
            linecolor=theme.border,
            tickfont=dict(color=theme.text_secondary),
        ),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1.0,
            font=dict(size=11, color=theme.text_secondary),
        ),
        height=320,
    )
    return fig


def _ordered_slice_df(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["slice"] = pd.Categorical(out["slice"], categories=list(SLICE_ORDER), ordered=True)
    return out.sort_values("slice").reset_index(drop=True)


def make_slice_metric_chart(
    df: pd.DataFrame,
    metric: str,
    theme: ThemePalette,
    *,
    title: str | None = None,
) -> go.Figure:
    ordered = _ordered_slice_df(df)
    colors = [SLICE_COLORS.get(str(s), theme.accent) for s in ordered["slice"]]
    fig = go.Figure(
        data=[
            go.Bar(
                x=ordered["slice"].astype(str),
                y=ordered[metric],
                marker_color=colors,
                text=[f"{v:.4f}" if pd.notna(v) else "" for v in ordered[metric]],
                textposition="outside",
                cliponaxis=False,
            )
        ]
    )
    label = METRIC_LABELS.get(metric, metric)
    return _apply_chart_theme(fig, theme, title or label, label)


def make_tx_rx_chart(df: pd.DataFrame, theme: ThemePalette) -> go.Figure:
    ordered = _ordered_slice_df(df)
    fig = go.Figure(
        data=[
            go.Bar(
                name="TX Packets",
                x=ordered["slice"].astype(str),
                y=ordered["tx_packets"],
                marker_color=theme.text_secondary,
            ),
            go.Bar(
                name="RX Packets",
                x=ordered["slice"].astype(str),
                y=ordered["rx_packets"],
                marker_color=theme.accent,
            ),
        ]
    )
    fig.update_layout(barmode="group")
    return _apply_chart_theme(fig, theme, "Transmitted vs Received Packets", "Packet Count")


def make_comparison_chart(
    pf_df: pd.DataFrame,
    qos_df: pd.DataFrame,
    metric: str,
    theme: ThemePalette,
) -> go.Figure:
    pf_ord = _ordered_slice_df(pf_df)
    qos_ord = _ordered_slice_df(qos_df)
    label = METRIC_LABELS.get(metric, metric)

    fig = go.Figure(
        data=[
            go.Bar(
                name="PF Baseline",
                x=pf_ord["slice"].astype(str),
                y=pf_ord[metric],
                marker_color=theme.text_secondary,
                text=[f"{v:.4f}" if pd.notna(v) else "" for v in pf_ord[metric]],
                textposition="outside",
                cliponaxis=False,
            ),
            go.Bar(
                name="QoS Scheduler",
                x=qos_ord["slice"].astype(str),
                y=qos_ord[metric],
                marker_color=theme.accent,
                text=[f"{v:.4f}" if pd.notna(v) else "" for v in qos_ord[metric]],
                textposition="outside",
                cliponaxis=False,
            ),
        ]
    )
    fig.update_layout(barmode="group")
    return _apply_chart_theme(fig, theme, f"PF vs QoS — {label}", label)


def build_comparison_table(
    pf_df: pd.DataFrame,
    qos_df: pd.DataFrame,
    metric: str,
) -> pd.DataFrame:
    """Compute per-slice metric comparison and deltas from separate experiment runs."""
    pf_ord = _ordered_slice_df(pf_df)[["slice", metric]].rename(columns={metric: "PF Baseline"})
    qos_ord = _ordered_slice_df(qos_df)[["slice", metric]].rename(columns={metric: "QoS Scheduler"})
    merged = pd.merge(pf_ord, qos_ord, on="slice", how="outer")
    merged["Delta (QoS - PF)"] = merged["QoS Scheduler"] - merged["PF Baseline"]
    merged["Delta (%)"] = merged.apply(
        lambda r: (
            (r["Delta (QoS - PF)"] / r["PF Baseline"]) * 100.0
            if pd.notna(r["PF Baseline"]) and r["PF Baseline"] != 0
            else None
        ),
        axis=1,
    )
    return merged


def build_scheduler_grant_summary(dataset: ExperimentDataset) -> dict[str, Any]:
    """Summarize measured MAC DlScheduling grants without fabricating missing RB/LCID fields."""
    df = dataset.scheduler_df
    if df.empty:
        return {"available": False}

    tb_vals = pd.to_numeric(df.get("tb_size_bytes"), errors="coerce").dropna()
    mcs_vals = pd.to_numeric(df.get("mcs"), errors="coerce").dropna()
    phy_rb_vals = pd.to_numeric(df.get("phy_rb_assigned"), errors="coerce").dropna()

    new_tx = int((df["decision_type"] == "DL_NEW_TX").sum()) if "decision_type" in df.columns else 0
    retx = int((df["decision_type"] == "DL_RETX").sum()) if "decision_type" in df.columns else 0

    group_cols = ["rnti", "slice"]
    if "association_type" in df.columns:
        group_cols.append("association_type")

    work = df.copy()
    work["tb_size_num"] = pd.to_numeric(work.get("tb_size_bytes"), errors="coerce")
    work["mcs_num"] = pd.to_numeric(work.get("mcs"), errors="coerce")
    work["bwp_str"] = work.get("bwp", "").astype(str)
    work["slice_label"] = work["slice"].replace("", "Multi-flow (Shared RNTI)")

    by_rnti = (
        work.groupby(["rnti", "slice_label", "bwp_str"], dropna=False)
        .agg(
            grants=("event_id", "count"),
            mean_tb_bytes=("tb_size_num", "mean"),
            mean_mcs=("mcs_num", "mean"),
        )
        .reset_index()
        .rename(columns={"rnti": "RNTI", "slice_label": "Flow / Slice", "bwp_str": "BWP"})
    )

    return {
        "available": True,
        "total_grants": int(len(df)),
        "new_tx_count": new_tx,
        "retx_count": retx,
        "mean_tb_bytes": float(tb_vals.mean()) if not tb_vals.empty else None,
        "mean_mcs": float(mcs_vals.mean()) if not mcs_vals.empty else None,
        "phy_matched_rb_count": int(len(phy_rb_vals)),
        "mean_phy_rbs": float(phy_rb_vals.mean()) if not phy_rb_vals.empty else None,
        "by_rnti": by_rnti,
    }


def make_scheduler_timeline_chart(dataset: ExperimentDataset, theme: ThemePalette) -> go.Figure:
    """Plot actual DlScheduling TB sizes over simulation time per RNTI/slice."""
    df = dataset.scheduler_df.copy()
    df["tb_size_num"] = pd.to_numeric(df.get("tb_size_bytes"), errors="coerce")
    df = df.dropna(subset=["tb_size_num"])

    fig = go.Figure()
    for rnti, grp in df.groupby("rnti"):
        raw_slice = grp["slice"].iloc[0] if "slice" in grp.columns else ""
        label = f"RNTI {rnti} ({raw_slice})" if raw_slice else f"RNTI {rnti} (Shared multi-flow)"
        color = SLICE_COLORS.get(raw_slice, theme.accent)
        fig.add_trace(
            go.Scatter(
                x=grp["timestamp_ms"],
                y=grp["tb_size_num"],
                mode="markers",
                name=label,
                marker=dict(size=6, color=color, opacity=0.8),
                hovertemplate="Time: %{x:.3f} ms<br>TB Size: %{y} B<extra>" + label + "</extra>",
            )
        )
    return _apply_chart_theme(fig, theme, "Captured MAC Downlink Grants (TB Size)", "TB Size (bytes)")


def build_radio_summary(dataset: ExperimentDataset) -> dict[str, Any]:
    """Summarize measured PHY/HARQ radio telemetry, marking unavailable fields explicitly."""
    df = dataset.radio_df
    if df.empty:
        return {"available": False}

    phy_rx = df[df["event_type"].isin(["PHY_RX", "PHY_ERROR"])].copy()
    harq = df[df["event_type"] == "HARQ_EVENT"]

    rbs = pd.to_numeric(phy_rx.get("allocated_rbs"), errors="coerce").dropna()
    mcs = pd.to_numeric(phy_rx.get("mcs"), errors="coerce").dropna()
    cqi = pd.to_numeric(phy_rx.get("cqi"), errors="coerce").dropna()
    sinr = pd.to_numeric(df.get("sinr_db"), errors="coerce").dropna()
    bwps = sorted({str(b) for b in df["bwp"].dropna() if str(b).strip() != ""})

    return {
        "available": True,
        "phy_rx_count": int((df["event_type"] == "PHY_RX").sum()),
        "phy_error_count": int((df["event_type"] == "PHY_ERROR").sum()),
        "harq_ack_count": int((harq["status"] == "ACK").sum()),
        "harq_nack_count": int((harq["status"] == "NACK").sum()),
        "mean_rbs": float(rbs.mean()) if not rbs.empty else None,
        "mean_mcs": float(mcs.mean()) if not mcs.empty else None,
        "mean_cqi": float(cqi.mean()) if not cqi.empty else None,
        "mean_sinr_db": float(sinr.mean()) if not sinr.empty else None,
        "min_sinr_db": float(sinr.min()) if not sinr.empty else None,
        "max_sinr_db": float(sinr.max()) if not sinr.empty else None,
        "bwps": bwps,
    }


def make_radio_resource_chart(dataset: ExperimentDataset, theme: ThemePalette) -> go.Figure:
    """Plot measured PHY RB counts (not invented PRB indices) and symbol spans over time."""
    df = dataset.radio_df
    phy_rx = df[df["event_type"].isin(["PHY_RX", "PHY_ERROR"])].copy()
    phy_rx["rb_num"] = pd.to_numeric(phy_rx.get("allocated_rbs"), errors="coerce")
    phy_rx = phy_rx.dropna(subset=["rb_num"])

    fig = go.Figure()
    for status_val, color in [("OK", theme.accent), ("CORRUPT", OUTCOME_COLORS["error"])]:
        sub = phy_rx[phy_rx["status"] == status_val]
        if sub.empty:
            continue
        fig.add_trace(
            go.Bar(
                name=f"PHY {status_val}",
                x=sub["timestamp_ms"],
                y=sub["rb_num"],
                marker_color=color,
                hovertemplate=(
                    "Time: %{x:.3f} ms<br>Assigned RBs (count): %{y}<br>"
                    "RNTI: %{customdata[0]} | Sym: %{customdata[1]}+%{customdata[2]}<extra></extra>"
                ),
                customdata=sub[["rnti", "symbol_start", "symbol_count"]].values
                if {"rnti", "symbol_start", "symbol_count"}.issubset(sub.columns)
                else None,
            )
        )
    return _apply_chart_theme(
        fig,
        theme,
        "Captured PHY Assigned Resource Block Counts per Slot",
        "Assigned RBs (count)",
    )


def make_sinr_chart(dataset: ExperimentDataset, theme: ThemePalette) -> go.Figure:
    """Plot measured downlink SINR (dB) over simulation time per UE RNTI."""
    df = dataset.radio_df.copy()
    df["sinr_num"] = pd.to_numeric(df.get("sinr_db"), errors="coerce")
    df = df.dropna(subset=["sinr_num"])

    fig = go.Figure()
    palette = [SLICE_COLORS["eMBB"], SLICE_COLORS["URLLC"], SLICE_COLORS["mMTC"], theme.accent]
    for idx, (rnti, grp) in enumerate(df.groupby("rnti")):
        color = palette[idx % len(palette)]
        fig.add_trace(
            go.Scatter(
                x=grp["timestamp_ms"],
                y=grp["sinr_num"],
                mode="lines+markers",
                name=f"RNTI {rnti}",
                line=dict(color=color, width=1.6),
                marker=dict(size=5, color=color),
            )
        )
    return _apply_chart_theme(fig, theme, "Captured Downlink SINR (dB)", "SINR (dB)")
