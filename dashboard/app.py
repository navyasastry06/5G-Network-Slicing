"""Streamlit dashboard for 5G Network Slicing simulation analytics and event replay."""

from __future__ import annotations

from html import escape
import json
from pathlib import Path
import sys
from typing import Any

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

DASHBOARD_DIR = Path(__file__).resolve().parent
if str(DASHBOARD_DIR) not in sys.path:
    sys.path.insert(0, str(DASHBOARD_DIR))

from event_processor import (  # noqa: E402
    ExperimentDataset,
    build_replay_payload,
    load_experiment_dataset,
)
from replay_component import render_replay_html  # noqa: E402
from theme import DARK_THEME, LIGHT_THEME, SLICE_COLORS, ThemePalette, build_global_css, get_theme  # noqa: E402
from visualizations import (  # noqa: E402
    METRIC_LABELS,
    build_comparison_table,
    build_radio_summary,
    build_scheduler_grant_summary,
    make_comparison_chart,
    make_radio_resource_chart,
    make_scheduler_timeline_chart,
    make_sinr_chart,
    make_slice_metric_chart,
    make_tx_rx_chart,
)

ROOT = DASHBOARD_DIR.parent
QOS_DIR = ROOT / "results/experiment-1"
PF_DIR = ROOT / "results/baseline-pf"
LOAD_100_DIR = ROOT / "results/repeated/load-test-100"
LOAD_1000_DIR = ROOT / "results/repeated/load-test-1000"

PAGES = (
    "Overview",
    "Performance",
    "Scheduler Comparison",
    "Simulation Replay",
    "Topology",
    "Experiments",
)

st.set_page_config(
    page_title="5G Network Slicing Analytics",
    layout="wide",
    initial_sidebar_state="expanded",
)


def _dir_signature(directory: Path) -> tuple[tuple[str, int], ...]:
    files = (
        "slice_metrics.csv",
        "packet_events.csv",
        "scheduler_events.csv",
        "radio_events.csv",
        "experiment_metadata.json",
    )
    sig: list[tuple[str, int]] = []
    for name in files:
        p = directory / name
        sig.append((name, p.stat().st_mtime_ns if p.exists() else -1))
    return tuple(sig)


@st.cache_data(show_spinner=False)
def _cached_load(dir_str: str, key: str, label: str, sig: tuple[tuple[str, int], ...]) -> ExperimentDataset:
    del sig  # Used strictly for cache invalidation when CSVs change on disk.
    return load_experiment_dataset(Path(dir_str), key, label)


@st.cache_data(show_spinner=False)
def _cached_replay_payload(dir_str: str, key: str, label: str, sig: tuple[tuple[str, int], ...]) -> dict[str, Any]:
    ds = _cached_load(dir_str, key, label, sig)
    return build_replay_payload(ds)


def _format_cell(val: Any) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return "—"
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, int):
        return str(val)
    if isinstance(val, float):
        if val.is_integer():
            return str(int(val))
        return f"{val:.4f}".rstrip("0").rstrip(".")
    return str(val)


def _render_table(df: pd.DataFrame, *, max_height_px: int | None = None) -> None:
    """Render a theme-native HTML table so Light and Dark modes stay perfectly readable."""
    if df.empty:
        st.markdown('<div class="data-table-empty">No rows to display.</div>', unsafe_allow_html=True)
        return

    numeric_cols = {
        col for col in df.columns if pd.api.types.is_numeric_dtype(df[col]) and not pd.api.types.is_bool_dtype(df[col])
    }
    header_cells = "".join(
        f'<th class="{"num" if col in numeric_cols else ""}">{escape(str(col))}</th>' for col in df.columns
    )
    body_rows: list[str] = []
    for row in df.itertuples(index=False, name=None):
        tds = "".join(
            f'<td class="{"num" if col in numeric_cols else ""}">{escape(_format_cell(val))}</td>'
            for col, val in zip(df.columns, row)
        )
        body_rows.append(f"<tr>{tds}</tr>")

    style_attr = f' style="max-height:{max_height_px}px;"' if max_height_px is not None else ""
    table_html = (
        f'<div class="data-table-wrap"{style_attr}>'
        f'<table class="data-table"><thead><tr>{header_cells}</tr></thead>'
        f"<tbody>{''.join(body_rows)}</tbody></table></div>"
    )
    st.markdown(table_html, unsafe_allow_html=True)


def _render_json_node(value: Any, indent: int = 0) -> str:
    pad = "  " * indent
    next_pad = "  " * (indent + 1)
    if value is None:
        return '<span class="json-null">null</span>'
    if isinstance(value, bool):
        return f'<span class="json-bool">{"true" if value else "false"}</span>'
    if isinstance(value, (int, float)):
        return f'<span class="json-num">{escape(json.dumps(value))}</span>'
    if isinstance(value, str):
        return f'<span class="json-str">{escape(json.dumps(value))}</span>'
    if isinstance(value, dict):
        if not value:
            return '<span class="json-punct">{}</span>'
        items = [
            f'{next_pad}<span class="json-key">{escape(json.dumps(str(k)))}</span>'
            f'<span class="json-punct">: </span>{_render_json_node(v, indent + 1)}'
            for k, v in value.items()
        ]
        return (
            '<span class="json-punct">{</span>\n'
            + '<span class="json-punct">,</span>\n'.join(items)
            + f'\n{pad}<span class="json-punct">}}</span>'
        )
    if isinstance(value, list):
        if not value:
            return '<span class="json-punct">[]</span>'
        items = [f"{next_pad}{_render_json_node(item, indent + 1)}" for item in value]
        return (
            '<span class="json-punct">[</span>\n'
            + '<span class="json-punct">,</span>\n'.join(items)
            + f'\n{pad}<span class="json-punct">]</span>'
        )
    return f'<span class="json-str">{escape(json.dumps(str(value)))}</span>'


def _render_json(data: Any) -> None:
    """Render syntax-highlighted JSON matching the active Light or Dark theme."""
    st.markdown(f'<pre class="json-viewer">{_render_json_node(data)}</pre>', unsafe_allow_html=True)


def _render_kpi_cards(items: list[tuple[str, str, str]]) -> None:
    cols = st.columns(len(items))
    for col, (label, value, help_text) in zip(cols, items):
        with col:
            st.markdown(
                f"""<div class="kpi-card">
                <div class="kpi-label">{label}</div>
                <div class="kpi-value">{value}</div>
                <div class="kpi-help">{help_text}</div>
                </div>""",
                unsafe_allow_html=True,
            )


def _render_overview(dataset: ExperimentDataset, theme: ThemePalette) -> None:
    df = dataset.aggregate_df
    if df.empty:
        st.warning(f"Aggregate metrics file missing: {dataset.directory / 'slice_metrics.csv'}")
        return

    total_rx = int(df["rx_packets"].sum())
    total_tx = int(df["tx_packets"].sum())
    mean_tp = float(df["throughput_mbps"].mean())
    mean_delay = float(df["delay_ms"].mean())
    mean_jitter = float(df["jitter_ms"].mean())
    loss_pct = (1.0 - (total_rx / total_tx)) * 100.0 if total_tx > 0 else 0.0

    _render_kpi_cards(
        [
            ("Mean Flow Throughput", f"{mean_tp:.3f} Mbps", "Mean across the 3 logical service flows"),
            ("Mean Flow Delay", f"{mean_delay:.3f} ms", "Mean end-to-end FlowMonitor delay"),
            ("Mean Flow Jitter", f"{mean_jitter:.3f} ms", "Mean FlowMonitor jitter"),
            ("Overall Packet Loss", f"{loss_pct:.3f}%", f"{total_rx} / {total_tx} packets received"),
        ]
    )

    st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)
    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(
            make_slice_metric_chart(df, "throughput_mbps", theme, title="Throughput by Service Group (Mbps)"),
            width="stretch",
        )
    with c2:
        with st.expander("Experiment Metadata (JSON)", expanded=False):
                if dataset.metadata:
                    _render_json(dataset.metadata)
                else:
                    st.info("experiment_metadata.json is not captured for this run yet.")

    with st.expander("Measured Flow Summary", expanded=False):
        _render_table(
            df[
                [
                    "slice",
                    "source_port",
                    "destination_port",
                    "throughput_mbps",
                    "delay_ms",
                    "jitter_ms",
                    "tx_packets",
                    "rx_packets",
                    "packet_loss_percent",
                ]
            ]
        )


def _render_performance(dataset: ExperimentDataset, theme: ThemePalette) -> None:
    df = dataset.aggregate_df
    if df.empty:
        st.warning(f"Aggregate metrics file missing: {dataset.directory / 'slice_metrics.csv'}")
        return

    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(
            make_slice_metric_chart(df, "throughput_mbps", theme, title="Throughput per Traffic Group (Mbps)"),
            width="stretch",
        )
        st.plotly_chart(
            make_slice_metric_chart(df, "jitter_ms", theme, title="Jitter per Traffic Group (ms)"),
            width="stretch",
        )
    with c2:
        st.plotly_chart(
            make_slice_metric_chart(df, "delay_ms", theme, title="Mean Delay per Traffic Group (ms)"),
            width="stretch",
        )
        st.plotly_chart(
            make_slice_metric_chart(df, "packet_loss_percent", theme, title="Packet Loss per Traffic Group (%)"),
            width="stretch",
        )

    st.plotly_chart(make_tx_rx_chart(df, theme), width="stretch")

    with st.expander("Event-Derived Packet Latency Summary", expanded=False):
        slice_sum = dataset.event_metrics.get("slice_summary", {})
        if slice_sum:
            rows = []
            for sl, vals in slice_sum.items():
                rows.append(
                    {
                        "Slice": sl,
                        "Generated": vals["generated_packets"],
                        "Received": vals["received_packets"],
                        "Dropped": vals["dropped_packets"],
                        "Mean E2E Delay (ms)": round(vals["mean_delay_ms"], 4) if vals["mean_delay_ms"] is not None else "Not captured",
                        "P95 E2E Delay (ms)": round(vals["p95_delay_ms"], 4) if vals["p95_delay_ms"] is not None else "Not captured",
                    }
                )
            _render_table(pd.DataFrame(rows))
        else:
            st.info("packet_events.csv is not captured for this experiment yet; showing FlowMonitor aggregates above.")


def _render_scheduler_comparison(
    pf_ds: ExperimentDataset,
    qos_ds: ExperimentDataset,
    theme: ThemePalette,
) -> None:
    st.markdown(
        '<div class="notice-banner">'
        "Comparison results come from two separate simulation runs (PF baseline vs. QoS LC scheduler). "
        "They reflect measured behavior under this scenario rather than guaranteed URLLC SLAs."
        "</div>",
        unsafe_allow_html=True,
    )

    if pf_ds.aggregate_df.empty or qos_ds.aggregate_df.empty:
        st.warning("Both PF baseline and QoS slice_metrics.csv files are required for comparison.")
        return

    metric = st.selectbox(
        "Comparison Metric",
        list(METRIC_LABELS.keys()),
        format_func=lambda k: METRIC_LABELS[k],
    )

    c1, c2 = st.columns([1.35, 1.0])
    with c1:
        st.plotly_chart(
            make_comparison_chart(pf_ds.aggregate_df, qos_ds.aggregate_df, metric, theme),
            width="stretch",
        )
    with c2:
        with st.container(border=True):
            st.markdown('<div class="section-title">Metric Difference Table</div>', unsafe_allow_html=True)
            diff_df = build_comparison_table(pf_ds.aggregate_df, qos_ds.aggregate_df, metric)
            _render_table(diff_df)

    with st.expander("Captured MAC Scheduling Telemetry", expanded=False):
        col_pf, col_qos = st.columns(2)
        for col, title, ds in [(col_pf, "PF Baseline", pf_ds), (col_qos, "QoS Scheduler", qos_ds)]:
            with col:
                st.markdown(f"**{title}**")
                summary = build_scheduler_grant_summary(ds)
                if not summary["available"]:
                    st.caption("scheduler_events.csv: Not captured")
                else:
                    st.caption(
                        f"Grants: {summary['total_grants']} "
                        f"(New TX: {summary['new_tx_count']}, Retx: {summary['retx_count']}) | "
                        f"Mean MCS: {summary['mean_mcs']:.2f}" if summary["mean_mcs"] is not None else "Mean MCS: Not captured"
                    )
                    _render_table(summary["by_rnti"])
                    st.plotly_chart(make_scheduler_timeline_chart(ds, theme), width="stretch")


def _render_radio_panel(dataset: ExperimentDataset, theme: ThemePalette) -> None:
    with st.container(border=True):
        st.markdown('<div class="section-title">Radio Resource & PHY Telemetry</div>', unsafe_allow_html=True)
        radio_sum = build_radio_summary(dataset)
        if not radio_sum["available"]:
            st.info("radio_events.csv is not captured for this experiment. All PHY/HARQ fields are marked Not captured.")
            _render_kpi_cards(
                [
                    ("PHY RX / Errors", "Not captured", "NrSpectrumPhy::RxPacketTraceUe"),
                    ("HARQ ACK / NACK", "Not captured", "NrGnbMac::DlHarqFeedback"),
                    ("Mean DL SINR", "Not captured", "NrUePhy::DlDataSinr"),
                    ("Mean Assigned RBs", "Not captured", "PRB count per slot"),
                ]
            )
            return

        sinr_str = f"{radio_sum['mean_sinr_db']:.2f} dB" if radio_sum["mean_sinr_db"] is not None else "Not captured"
        rbs_str = f"{radio_sum['mean_rbs']:.1f}" if radio_sum["mean_rbs"] is not None else "Not captured"
        mcs_str = f"{radio_sum['mean_mcs']:.1f}" if radio_sum["mean_mcs"] is not None else "Not captured"

        _render_kpi_cards(
            [
                ("PHY RX / Errors", f"{radio_sum['phy_rx_count']} / {radio_sum['phy_error_count']}", "RxPacketTraceUe TB outcomes"),
                ("HARQ ACK / NACK", f"{radio_sum['harq_ack_count']} / {radio_sum['harq_nack_count']}", "DlHarqFeedback"),
                ("Mean DL SINR", sinr_str, f"Mean MCS: {mcs_str} | BWP: {', '.join(radio_sum['bwps']) or 'Not captured'}"),
                ("Mean Assigned RBs", rbs_str, "RB count per slot (PRB indices not exposed)"),
            ]
        )

        c1, c2 = st.columns(2)
        with c1:
            st.plotly_chart(make_radio_resource_chart(dataset, theme), width="stretch")
        with c2:
            st.plotly_chart(make_sinr_chart(dataset, theme), width="stretch")


def _render_simulation_replay(dataset: ExperimentDataset, theme: ThemePalette) -> None:
    sig = _dir_signature(dataset.directory)
    payload = _cached_replay_payload(str(dataset.directory), dataset.experiment_key, dataset.label, sig)

    components.html(
        render_replay_html(payload, theme),
        height=920,
        scrolling=False,
    )

    with st.expander("Scheduler & Radio Resource Telemetry (Measured Traces)", expanded=False):
        sched_sum = build_scheduler_grant_summary(dataset)
        if sched_sum["available"]:
            st.plotly_chart(make_scheduler_timeline_chart(dataset, theme), width="stretch")
        else:
            st.caption("MAC scheduler_events.csv: Not captured for this experiment.")
        _render_radio_panel(dataset, theme)


def _render_topology(theme: ThemePalette) -> None:
    with st.container(border=True):
        st.markdown('<div class="section-title">Simulated 5G NR RAN Topology</div>', unsafe_allow_html=True)
        st.caption(
            "Single-cell 5G-LENA topology configured in simulation/slicing-simulation.cc. "
            "The three traffic groups represent logical QoS flows mapped to radio bearers on two UEs, "
            "not independent end-to-end 5G core slices."
        )
        svg_html = f"""<!DOCTYPE html>
<html><body style="margin:0;padding:0;background:transparent;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;">
<svg viewBox="0 0 960 320" width="100%" height="316" style="background:{theme.bg};border:1px solid {theme.border};border-radius:8px;display:block;">
  <line x1="170" y1="160" x2="310" y2="160" stroke="{theme.border}" stroke-width="3" />
  <line x1="600" y1="105" x2="740" y2="66" stroke="{theme.border}" stroke-width="2.5" />
  <line x1="600" y1="160" x2="740" y2="160" stroke="{theme.border}" stroke-width="2.5" />
  <line x1="600" y1="215" x2="740" y2="254" stroke="{theme.border}" stroke-width="2.5" />
  <rect x="30" y="105" width="140" height="110" rx="8" fill="{theme.card}" stroke="{theme.border}" stroke-width="1.5"/>
  <text x="100" y="148" text-anchor="middle" fill="{theme.text}" font-size="13" font-weight="600">Remote Host</text>
  <text x="100" y="168" text-anchor="middle" fill="{theme.text_secondary}" font-size="11">3 UDP Clients</text>
  <text x="100" y="186" text-anchor="middle" fill="{theme.text_secondary}" font-size="10">100 Gb/s S1-U (0 ms)</text>
  <rect x="310" y="38" width="290" height="244" rx="10" fill="{theme.card}" stroke="{theme.accent}" stroke-width="1.5"/>
  <text x="455" y="62" text-anchor="middle" fill="{theme.text}" font-size="13" font-weight="600">5G gNB (4 GHz, 10 MHz, Numerology 0)</text>
  <rect x="328" y="80" width="122" height="184" rx="6" fill="{theme.card_alt}" stroke="{theme.border}"/>
  <text x="389" y="102" text-anchor="middle" fill="{theme.text_secondary}" font-size="11" font-weight="600">PDCP + RLC UM</text>
  <text x="389" y="136" text-anchor="middle" fill="{SLICE_COLORS['eMBB']}" font-size="11" font-weight="600">5QI 80 Bearer</text>
  <text x="389" y="176" text-anchor="middle" fill="{SLICE_COLORS['URLLC']}" font-size="11" font-weight="600">5QI 82 Bearer</text>
  <text x="389" y="216" text-anchor="middle" fill="{SLICE_COLORS['mMTC']}" font-size="11" font-weight="600">5QI 70 Bearer</text>
  <rect x="464" y="80" width="118" height="184" rx="6" fill="{theme.card_alt}" stroke="{theme.border}"/>
  <text x="523" y="102" text-anchor="middle" fill="{theme.text_secondary}" font-size="11" font-weight="600">MAC + PHY</text>
  <text x="523" y="140" text-anchor="middle" fill="{theme.text}" font-size="11">TdmaPF / LcRR</text>
  <text x="523" y="160" text-anchor="middle" fill="{theme.text_secondary}" font-size="10">vs</text>
  <text x="523" y="180" text-anchor="middle" fill="{theme.accent}" font-size="11">TdmaPF / LcQos</text>
  <text x="523" y="218" text-anchor="middle" fill="{theme.text_secondary}" font-size="10">1 CC / BWP 0</text>
  <text x="523" y="236" text-anchor="middle" fill="{theme.text_secondary}" font-size="10">43 dBm | NrEesmIrT2</text>
  <rect x="740" y="34" width="190" height="64" rx="8" fill="{theme.card}" stroke="{SLICE_COLORS['eMBB']}" stroke-width="1.5"/>
  <text x="754" y="58" fill="{theme.text}" font-size="12.5" font-weight="600">UE 0 — eMBB Flow</text>
  <text x="754" y="76" fill="{theme.text_secondary}" font-size="11">Port 1234 | 3000 B / 1 ms</text>
  <rect x="740" y="128" width="190" height="64" rx="8" fill="{theme.card}" stroke="{SLICE_COLORS['URLLC']}" stroke-width="1.5"/>
  <text x="754" y="152" fill="{theme.text}" font-size="12.5" font-weight="600">UE 1 — URLLC-like Flow</text>
  <text x="754" y="170" fill="{theme.text_secondary}" font-size="11">Port 1236 | 255 B / 10 ms</text>
  <rect x="740" y="222" width="190" height="64" rx="8" fill="{theme.card}" stroke="{SLICE_COLORS['mMTC']}" stroke-width="1.5"/>
  <text x="754" y="246" fill="{theme.text}" font-size="12.5" font-weight="600">UE 1 — mMTC-like Flow</text>
  <text x="754" y="264" fill="{theme.text_secondary}" font-size="11">Port 1235 | 128 B / 100 ms</text>
</svg></body></html>"""
        components.html(svg_html, height=326, scrolling=False)

    profiles = pd.DataFrame(
        [
            {"Group": "eMBB", "5QI": 80, "QoS Class": "NGBR_LOW_LAT_EMBB", "Port": 1234, "Packet Size (B)": 3000, "Interval (ms)": 1, "Target UE": "UE 0"},
            {"Group": "URLLC-like", "5QI": 82, "QoS Class": "DGBR_DISCRETE_AUT_SMALL (250 kbps GBR)", "Port": 1236, "Packet Size (B)": 255, "Interval (ms)": 10, "Target UE": "UE 1 (shared RNTI)"},
            {"Group": "mMTC-like", "5QI": 70, "QoS Class": "NGBR_MC_DATA", "Port": 1235, "Packet Size (B)": 128, "Interval (ms)": 100, "Target UE": "UE 1 (shared RNTI)"},
        ]
    )
    _render_table(profiles)


def _render_experiments(dataset: ExperimentDataset) -> None:
    with st.container(border=True):
        st.markdown('<div class="section-title">File Availability & Validation</div>', unsafe_allow_html=True)
        avail_rows = [
            {"Artifact": "slice_metrics.csv", "Status": "Available" if dataset.availability.get("slice_metrics") else "Missing"},
            {"Artifact": "packet_events.csv", "Status": "Available" if dataset.availability.get("packet_events") else "Not captured"},
            {"Artifact": "scheduler_events.csv", "Status": "Available" if dataset.availability.get("scheduler_events") else "Not captured"},
            {"Artifact": "radio_events.csv", "Status": "Available" if dataset.availability.get("radio_events") else "Not captured"},
            {"Artifact": "experiment_metadata.json", "Status": "Available" if dataset.availability.get("metadata") else "Not captured"},
        ]
        c1, c2 = st.columns([1, 1.4])
        with c1:
            _render_table(pd.DataFrame(avail_rows))
        with c2:
            if dataset.metadata:
                _render_json(dataset.metadata)
            else:
                st.info("experiment_metadata.json is not captured for this run yet.")

    with st.container(border=True):
        st.markdown('<div class="section-title">Data Validation Diagnostics</div>', unsafe_allow_html=True)
        if dataset.warnings:
            warn_df = pd.DataFrame(
                [
                    {"Severity": w.severity.upper(), "Code": w.code, "Source": w.source_file, "Count": w.count, "Message": w.message}
                    for w in dataset.warnings
                ]
            )
            _render_table(warn_df)
        else:
            st.success("No validation warnings.")

        if not dataset.timeline_df.empty:
            with st.expander("Paginated Event Log Preview", expanded=False):
                page_size = 50
                total_rows = len(dataset.timeline_df)
                max_page = max(1, (total_rows + page_size - 1) // page_size)
                page_num = st.number_input("Page", min_value=1, max_value=max_page, value=1, step=1)
                start = (page_num - 1) * page_size
                st.caption(f"Showing rows {start + 1}–{min(total_rows, start + page_size)} of {total_rows}")
                _render_table(dataset.timeline_df.iloc[start : start + page_size], max_height_px=440)

    with st.container(border=True):
        st.markdown('<div class="section-title">Export & Downloads</div>', unsafe_allow_html=True)
        dl_cols = st.columns(4)
        file_specs = [
            ("slice_metrics.csv", "text/csv"),
            ("packet_events.csv", "text/csv"),
            ("scheduler_events.csv", "text/csv"),
            ("radio_events.csv", "text/csv"),
        ]
        for col, (fname, mime) in zip(dl_cols, file_specs):
            fpath = dataset.directory / fname
            with col:
                if fpath.exists():
                    st.download_button(
                        f"Download {fname}",
                        data=fpath.read_bytes(),
                        file_name=f"{dataset.experiment_key}_{fname}",
                        mime=mime,
                        width="stretch",
                    )
                else:
                    st.button(f"{fname} (unavailable)", disabled=True, width="stretch")


def main() -> None:
    if "theme_mode" not in st.session_state:
        st.session_state["theme_mode"] = "light"

    with st.sidebar:
        st.markdown("### 5G Slicing Analytics")
        nav_page = st.radio("Navigation", PAGES, label_visibility="collapsed")
        st.divider()
        st.caption("ns-3.49 + 5G-LENA v5.3")
        st.caption("RAN-level QoS flow analysis")

    # Top bar controls: Project title | Experiment selector | Light/Dark toggle
    tb1, tb2, tb3 = st.columns([2.2, 1.2, 0.8])
    with tb1:
        st.markdown(
            '<div style="padding-top:4px;"><div class="topbar-title">Performance Analysis of Network Slicing in 5G</div>'
            '<div class="topbar-sub">ns-3.49 + 5G-LENA v5.3 | Individual simulation runs (PF baseline vs. QoS scheduler)</div></div>',
            unsafe_allow_html=True,
        )
    with tb2:
        experiment_options = [
            "QoS (experiment-1)",
            "PF Baseline (baseline-pf)",
            "Low eMBB Load (100 pps)",
            "High eMBB Load (1000 pps)",
        ]
        selected_exp = st.selectbox(
            "Experiment",
            experiment_options,
            label_visibility="collapsed",
        )
    with tb3:
        dark_on = st.toggle(
            "Dark mode",
            value=(st.session_state["theme_mode"] == "dark"),
            key="theme_toggle_widget",
        )
        st.session_state["theme_mode"] = "dark" if dark_on else "light"

    theme = get_theme(st.session_state["theme_mode"])
    st.markdown(build_global_css(theme), unsafe_allow_html=True)

    qos_ds = _cached_load(str(QOS_DIR), "experiment-1", "QoS (experiment-1)", _dir_signature(QOS_DIR))
    pf_ds = _cached_load(str(PF_DIR), "baseline-pf", "PF Baseline (baseline-pf)", _dir_signature(PF_DIR))
    load_100_ds = _cached_load(str(LOAD_100_DIR), "load-test-100", "Low eMBB Load (100 pps)", _dir_signature(LOAD_100_DIR))
    load_1000_ds = _cached_load(str(LOAD_1000_DIR), "load-test-1000", "High eMBB Load (1000 pps)", _dir_signature(LOAD_1000_DIR))

    active_datasets = {
        "QoS (experiment-1)": qos_ds,
        "PF Baseline (baseline-pf)": pf_ds,
        "Low eMBB Load (100 pps)": load_100_ds,
        "High eMBB Load (1000 pps)": load_1000_ds,
    }
    active_ds = active_datasets[selected_exp]

    if nav_page == "Overview":
        _render_overview(active_ds, theme)
    elif nav_page == "Performance":
        _render_performance(active_ds, theme)
    elif nav_page == "Scheduler Comparison":
        _render_scheduler_comparison(pf_ds, qos_ds, theme)
    elif nav_page == "Simulation Replay":
        _render_simulation_replay(active_ds, theme)
    elif nav_page == "Topology":
        _render_topology(theme)
    elif nav_page == "Experiments":
        _render_experiments(active_ds)


if __name__ == "__main__":
    main()
