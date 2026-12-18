"""Event loading, validation, correlation, and replay indexing for 5G slicing experiments."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

SLICE_ORDER = ("eMBB", "URLLC", "mMTC")

AGGREGATE_REQUIRED_COLUMNS = (
    "slice",
    "source_port",
    "destination_port",
    "throughput_mbps",
    "delay_ms",
    "jitter_ms",
    "tx_packets",
    "rx_packets",
    "packet_loss_percent",
)

PACKET_EVENT_REQUIRED_COLUMNS = (
    "timestamp_ns",
    "event_id",
    "event_type",
    "flow_id",
    "slice",
    "packet_id",
    "source_node",
    "destination_node",
    "source_port",
    "destination_port",
    "packet_size_bytes",
    "layer",
    "rnti",
    "lcid",
    "bwp",
    "status",
)

SCHEDULER_EVENT_REQUIRED_COLUMNS = (
    "timestamp_ns",
    "event_id",
    "cell_id",
    "bwp",
    "frame",
    "subframe",
    "slot",
    "symbol_start",
    "symbol_count",
    "rnti",
    "lcid",
    "flow_id",
    "slice",
    "allocated_rbs",
    "decision_type",
)

RADIO_EVENT_REQUIRED_COLUMNS = (
    "timestamp_ns",
    "event_id",
    "event_type",
    "node_id",
    "cell_id",
    "rnti",
    "bwp",
    "packet_id",
    "allocated_rbs",
    "mcs",
    "sinr_db",
    "tx_power_dbm",
    "status",
)

CANONICAL_STAGES = (
    "GENERATED",
    "QUEUED",
    "SCHEDULED",
    "TRANSMITTED",
    "RECEIVED_OR_DROPPED",
)


@dataclass(frozen=True)
class ValidationWarning:
    """Structured validation diagnostic without mutating or inventing trace values."""

    code: str
    severity: str  # "info" | "warning" | "error"
    source_file: str
    message: str
    count: int = 1


@dataclass
class ExperimentDataset:
    """Isolated dataset container for a single simulation experiment run."""

    experiment_key: str
    label: str
    directory: Path
    metadata: dict[str, Any] = field(default_factory=dict)
    aggregate_df: pd.DataFrame = field(default_factory=pd.DataFrame)
    packet_df: pd.DataFrame = field(default_factory=pd.DataFrame)
    scheduler_df: pd.DataFrame = field(default_factory=pd.DataFrame)
    radio_df: pd.DataFrame = field(default_factory=pd.DataFrame)
    timeline_df: pd.DataFrame = field(default_factory=pd.DataFrame)
    packets: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[ValidationWarning] = field(default_factory=list)
    availability: dict[str, bool] = field(default_factory=dict)
    time_bounds_ns: tuple[int, int] = (0, 0)
    event_metrics: dict[str, Any] = field(default_factory=dict)

    @property
    def has_events(self) -> bool:
        return not self.packet_df.empty or not self.scheduler_df.empty or not self.radio_df.empty


def _safe_int(val: Any) -> int | None:
    if val is None or pd.isna(val):
        return None
    if isinstance(val, (int, np.integer)):
        return int(val)
    text = str(val).strip()
    if text == "" or text.lower() in {"nan", "none", "null"}:
        return None
    try:
        return int(float(text))
    except (ValueError, TypeError):
        return None


def _safe_float(val: Any) -> float | None:
    if val is None or pd.isna(val):
        return None
    try:
        num = float(val)
    except (ValueError, TypeError):
        return None
    if not np.isfinite(num):
        return None
    return num


def _safe_str(val: Any) -> str:
    if val is None or pd.isna(val):
        return ""
    text = str(val).strip()
    return "" if text.lower() in {"nan", "none", "null"} else text


def _load_and_validate_csv(
    path: Path,
    required_columns: tuple[str, ...],
    source_name: str,
    warnings: list[ValidationWarning],
    *,
    sort_by_time: bool = True,
) -> pd.DataFrame:
    """Load a CSV, verify required columns, normalize timestamps, and record warnings."""
    if not path.exists():
        return pd.DataFrame()

    try:
        df = pd.read_csv(path, dtype=str, keep_default_na=False)
    except Exception as exc:  # pragma: no cover - defensive IO guard
        warnings.append(
            ValidationWarning(
                code="CSV_READ_ERROR",
                severity="error",
                source_file=source_name,
                message=f"Failed to read {source_name}: {exc}",
            )
        )
        return pd.DataFrame()

    missing_cols = [col for col in required_columns if col not in df.columns]
    if missing_cols:
        warnings.append(
            ValidationWarning(
                code="MISSING_COLUMNS",
                severity="error",
                source_file=source_name,
                message=f"{source_name} is missing required columns: {', '.join(missing_cols)}",
                count=len(missing_cols),
            )
        )
        return pd.DataFrame()

    if df.empty or not sort_by_time:
        return df

    # Validate timestamps and event IDs before sorting.
    raw_ts = pd.to_numeric(df["timestamp_ns"], errors="coerce")
    invalid_ts_mask = raw_ts.isna() | (raw_ts < 0)
    invalid_ts_count = int(invalid_ts_mask.sum())
    if invalid_ts_count > 0:
        warnings.append(
            ValidationWarning(
                code="INVALID_TIMESTAMPS",
                severity="warning",
                source_file=source_name,
                message=f"{invalid_ts_count} row(s) had invalid or negative timestamp_ns and were dropped.",
                count=invalid_ts_count,
            )
        )
        df = df.loc[~invalid_ts_mask].copy()
        raw_ts = raw_ts.loc[~invalid_ts_mask]

    if df.empty:
        return df

    df["timestamp_ns"] = raw_ts.astype("int64")
    df["event_id_num"] = pd.to_numeric(df["event_id"], errors="coerce")
    invalid_eid_count = int(df["event_id_num"].isna().sum())
    if invalid_eid_count > 0:
        warnings.append(
            ValidationWarning(
                code="INVALID_EVENT_IDS",
                severity="warning",
                source_file=source_name,
                message=f"{invalid_eid_count} row(s) had non-numeric event_id values.",
                count=invalid_eid_count,
            )
        )

    dup_eid_count = int(df["event_id"].duplicated().sum())
    if dup_eid_count > 0:
        warnings.append(
            ValidationWarning(
                code="DUPLICATE_EVENT_IDS",
                severity="warning",
                source_file=source_name,
                message=f"{dup_eid_count} duplicate event_id value(s) detected in {source_name}.",
                count=dup_eid_count,
            )
        )

    if not df["timestamp_ns"].is_monotonic_increasing:
        out_of_order = int((df["timestamp_ns"].diff().fillna(0) < 0).sum())
        warnings.append(
            ValidationWarning(
                code="OUT_OF_ORDER_TIMESTAMPS",
                severity="warning",
                source_file=source_name,
                message=f"{out_of_order} event(s) arrived out of timestamp order and were sorted.",
                count=out_of_order,
            )
        )

    df = df.sort_values(["timestamp_ns", "event_id_num"], kind="mergesort", na_position="last")
    df = df.reset_index(drop=True)
    df["timestamp_ms"] = df["timestamp_ns"] / 1_000_000.0
    return df


def _load_aggregate_metrics(path: Path, warnings: list[ValidationWarning]) -> pd.DataFrame:
    df = _load_and_validate_csv(
        path,
        AGGREGATE_REQUIRED_COLUMNS,
        "slice_metrics.csv",
        warnings,
        sort_by_time=False,
    )
    if df.empty:
        return df

    numeric_cols = (
        "source_port",
        "destination_port",
        "throughput_mbps",
        "delay_ms",
        "jitter_ms",
        "tx_packets",
        "rx_packets",
        "packet_loss_percent",
    )
    for col in numeric_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def _validate_packet_fields(packet_df: pd.DataFrame, warnings: list[ValidationWarning]) -> None:
    if packet_df.empty:
        return

    app_ip_mask = packet_df["layer"].isin(["APP", "IP"])
    missing_pid = int((app_ip_mask & (packet_df["packet_id"].str.strip() == "")).sum())
    if missing_pid > 0:
        warnings.append(
            ValidationWarning(
                code="MISSING_PACKET_IDS_APP_IP",
                severity="warning",
                source_file="packet_events.csv",
                message=f"{missing_pid} APP/IP event(s) are missing packet_id.",
                count=missing_pid,
            )
        )

    bearer_mask = packet_df["layer"].isin(["PDCP", "RLC"])
    bearer_no_pid = int((bearer_mask & (packet_df["packet_id"].str.strip() == "")).sum())
    if bearer_no_pid > 0:
        warnings.append(
            ValidationWarning(
                code="BEARER_PDU_WITHOUT_PACKET_ID",
                severity="info",
                source_file="packet_events.csv",
                message=(
                    f"{bearer_no_pid} PDCP/RLC PDU event(s) do not expose packet_id in 5G-LENA "
                    "and are correlated at (rnti, lcid) bearer granularity."
                ),
                count=bearer_no_pid,
            )
        )


def _validate_scheduler_and_radio(
    scheduler_df: pd.DataFrame,
    radio_df: pd.DataFrame,
    warnings: list[ValidationWarning],
) -> None:
    if not scheduler_df.empty:
        missing_rbs = int((scheduler_df["allocated_rbs"].str.strip() == "").sum())
        if missing_rbs == len(scheduler_df):
            warnings.append(
                ValidationWarning(
                    code="UNSUPPORTED_SCHEDULER_RB_FIELD",
                    severity="info",
                    source_file="scheduler_events.csv",
                    message=(
                        "NrGnbMac::DlScheduling does not expose per-PRB allocated_rbs directly; "
                        "RB counts are only enriched when matched to PHY RxPacketTraceUe records."
                    ),
                    count=missing_rbs,
                )
            )
        if "association_type" in scheduler_df.columns:
            ambiguous = int((scheduler_df["association_type"] == "SHARED_RNTI_MULTI_FLOW").sum())
            if ambiguous > 0:
                warnings.append(
                    ValidationWarning(
                        code="SHARED_RNTI_MULTI_FLOW",
                        severity="info",
                        source_file="scheduler_events.csv",
                        message=(
                            f"{ambiguous} DL grant(s) target a multi-flow UE RNTI (mMTC + URLLC); "
                            "flow_id/slice are intentionally left empty at MAC granularity."
                        ),
                        count=ambiguous,
                    )
                )

    if scheduler_df.empty:
        warnings.append(
            ValidationWarning(
                code="MISSING_SCHEDULER_EVENTS",
                severity="info",
                source_file="scheduler_events.csv",
                message="scheduler_events.csv not found; MAC scheduling timeline is unavailable.",
            )
        )
    if radio_df.empty:
        warnings.append(
            ValidationWarning(
                code="MISSING_RADIO_EVENTS",
                severity="info",
                source_file="radio_events.csv",
                message="radio_events.csv not found; PHY/HARQ telemetry is unavailable.",
            )
        )


def _enrich_scheduler_with_phy(
    scheduler_df: pd.DataFrame,
    radio_df: pd.DataFrame,
) -> pd.DataFrame:
    """Attach exact slot+RNTI+TB_size matched PHY RB counts and SINR without fabricating RBs."""
    if scheduler_df.empty:
        return scheduler_df

    enriched = scheduler_df.copy()
    enriched["phy_rb_assigned"] = None
    enriched["phy_sinr_db"] = None
    enriched["phy_corrupt"] = None
    enriched["rb_source"] = "NOT_CAPTURED"

    if radio_df.empty:
        return enriched

    needed = {"frame", "subframe", "slot", "rnti", "bwp", "tb_size_bytes"}
    if not needed.issubset(radio_df.columns) or "tb_size_bytes" not in enriched.columns:
        return enriched

    phy_rx = radio_df[radio_df["event_type"].isin(["PHY_RX", "PHY_ERROR"])].copy()
    if phy_rx.empty:
        return enriched

    lookup: dict[tuple[str, str, str, str, str, str], dict[str, Any]] = {}
    for _, row in phy_rx.iterrows():
        key = (
            _safe_str(row.get("rnti")),
            _safe_str(row.get("bwp")),
            _safe_str(row.get("frame")),
            _safe_str(row.get("subframe")),
            _safe_str(row.get("slot")),
            _safe_str(row.get("tb_size_bytes")),
        )
        if "" in key or key in lookup:
            continue
        lookup[key] = {
            "rb": _safe_int(row.get("allocated_rbs")),
            "sinr": _safe_float(row.get("sinr_db")),
            "corrupt": _safe_str(row.get("status")) == "CORRUPT",
        }

    for idx, row in enriched.iterrows():
        key = (
            _safe_str(row.get("rnti")),
            _safe_str(row.get("bwp")),
            _safe_str(row.get("frame")),
            _safe_str(row.get("subframe")),
            _safe_str(row.get("slot")),
            _safe_str(row.get("tb_size_bytes")),
        )
        match = lookup.get(key)
        if match is not None:
            enriched.at[idx, "phy_rb_assigned"] = match["rb"]
            enriched.at[idx, "phy_sinr_db"] = match["sinr"]
            enriched.at[idx, "phy_corrupt"] = match["corrupt"]
            enriched.at[idx, "rb_source"] = "PHY_MATCHED"

    return enriched


def _packet_correlation_key(row: pd.Series) -> str | None:
    """Return a deterministic per-packet correlation key for APP/IP/RLC-drop events."""
    layer = _safe_str(row.get("layer"))
    if layer in {"PDCP", "RLC"} and _safe_str(row.get("event_type")) != "PACKET_DROPPED":
        return None

    flow_id = _safe_str(row.get("flow_id"))
    seq_num = _safe_str(row.get("seq_num")) if "seq_num" in row.index else ""
    packet_id = _safe_str(row.get("packet_id"))

    if flow_id and packet_id:
        return f"flow:{flow_id}:uid:{packet_id}"
    if packet_id:
        return f"uid:{packet_id}"
    if flow_id and seq_num:
        return f"flow:{flow_id}:seq:{seq_num}"

    return None


def _build_packet_lifecycles(
    packet_df: pd.DataFrame,
    scheduler_df: pd.DataFrame,
    warnings: list[ValidationWarning],
) -> list[dict[str, Any]]:
    """Group correlated packet events into explicit lifecycles without inventing missing stages."""
    if packet_df.empty:
        return []

    has_bearer_events = bool(packet_df["layer"].isin(["PDCP", "RLC"]).any())
    has_sched_events = not scheduler_df.empty

    # Packet UID is primary. Use sequence fallback only when unique within a flow.
    seq_uid_candidates: dict[tuple[str, str], set[str]] = {}
    for _, row in packet_df.iterrows():
        if _safe_str(row.get("event_type")) != "PACKET_GENERATED":
            continue
        flow = _safe_str(row.get("flow_id"))
        seq = _safe_str(row.get("seq_num"))
        uid = _safe_str(row.get("packet_id"))
        if flow and seq and uid:
            seq_uid_candidates.setdefault((flow, seq), set()).add(uid)

    unique_seq_to_uid = {
        key: next(iter(uids))
        for key, uids in seq_uid_candidates.items()
        if len(uids) == 1
    }

    grouped: dict[str, list[dict[str, Any]]] = {}
    for _, row in packet_df.iterrows():
        key = _packet_correlation_key(row)
        if key is None:
            continue

        flow = _safe_str(row.get("flow_id"))
        seq = _safe_str(row.get("seq_num"))
        packet_id = _safe_str(row.get("packet_id"))
        matched_uid = unique_seq_to_uid.get((flow, seq))

        # A different UID may represent the same packet after reassembly.
        # Only merge it when this flow/sequence identifies one generated UID.
        if matched_uid and packet_id != matched_uid:
            key = f"flow:{flow}:uid:{matched_uid}"

        grouped.setdefault(key, []).append(
            {
                "timestamp_ns": int(row["timestamp_ns"]),
                "timestamp_ms": float(row["timestamp_ms"]),
                "event_id": _safe_int(row.get("event_id")),
                "event_type": _safe_str(row.get("event_type")),
                "flow_id": _safe_int(row.get("flow_id")),
                "slice": _safe_str(row.get("slice")),
                "packet_id": _safe_int(row.get("packet_id")),
                "source_node": _safe_int(row.get("source_node")),
                "destination_node": _safe_int(row.get("destination_node")),
                "source_port": _safe_int(row.get("source_port")),
                "destination_port": _safe_int(row.get("destination_port")),
                "packet_size_bytes": _safe_int(row.get("packet_size_bytes")),
                "layer": _safe_str(row.get("layer")),
                "rnti": _safe_int(row.get("rnti")),
                "lcid": _safe_int(row.get("lcid")),
                "status": _safe_str(row.get("status")),
                "seq_num": _safe_int(row.get("seq_num")) if "seq_num" in row.index else None,
                "correlation_confidence": (
                    _safe_str(row.get("correlation_confidence"))
                    if "correlation_confidence" in row.index
                    else ""
                ),
            }
        )

    lifecycles: list[dict[str, Any]] = []
    unmatched_tx = 0
    unmatched_rx = 0

    for key, evs in grouped.items():
        evs.sort(key=lambda e: (e["timestamp_ns"], e["event_id"] or 0))
        gen_ev = next((e for e in evs if e["event_type"] == "PACKET_GENERATED"), None)
        ip_tx_ev = next(
            (e for e in evs if e["event_type"] == "PACKET_TRANSMITTED" and e["layer"] == "IP"),
            None,
        )
        enq_ev = next((e for e in evs if e["event_type"] == "PACKET_ENQUEUED"), None)
        sched_ev = next((e for e in evs if e["event_type"] == "PACKET_SCHEDULED"), None)
        app_rx_ev = next(
            (e for e in evs if e["event_type"] == "PACKET_RECEIVED" and e["layer"] == "APP"),
            None,
        )
        ip_rx_ev = next(
            (e for e in evs if e["event_type"] == "PACKET_RECEIVED" and e["layer"] == "IP"),
            None,
        )
        rx_ev = app_rx_ev or ip_rx_ev
        drop_ev = next((e for e in evs if e["event_type"] == "PACKET_DROPPED"), None)

        if gen_ev is not None and rx_ev is None and drop_ev is None:
            unmatched_tx += 1
        if rx_ev is not None and gen_ev is None and ip_tx_ev is None:
            unmatched_rx += 1

        stages = {
            "GENERATED": "PRESENT" if gen_ev else "MISSING",
            "QUEUED": (
                "PRESENT"
                if enq_ev
                else ("NOT_CORRELATED_PER_PACKET" if has_bearer_events else "MISSING")
            ),
            "SCHEDULED": (
                "PRESENT"
                if sched_ev
                else ("NOT_CORRELATED_PER_PACKET" if has_sched_events else "MISSING")
            ),
            "TRANSMITTED": "PRESENT" if ip_tx_ev else "MISSING",
            "RECEIVED_OR_DROPPED": (
                "RECEIVED" if rx_ev else ("DROPPED" if drop_ev else "MISSING")
            ),
        }

        missing_stages = [
            name for name, state in stages.items() if state in {"MISSING", "NOT_CORRELATED_PER_PACKET"}
        ]

        first_ev = gen_ev or evs[0]
        last_ev = rx_ev or drop_ev or evs[-1]

        e2e_delay_ms: float | None = None
        if gen_ev and app_rx_ev:
            e2e_delay_ms = (app_rx_ev["timestamp_ns"] - gen_ev["timestamp_ns"]) / 1_000_000.0
        elif gen_ev and ip_rx_ev:
            e2e_delay_ms = (ip_rx_ev["timestamp_ns"] - gen_ev["timestamp_ns"]) / 1_000_000.0

        queueing_time_ms: float | None = None
        if enq_ev and sched_ev:
            queueing_time_ms = (sched_ev["timestamp_ns"] - enq_ev["timestamp_ns"]) / 1_000_000.0

        tx_time_ms: float | None = None
        if ip_tx_ev and rx_ev:
            tx_time_ms = (rx_ev["timestamp_ns"] - ip_tx_ev["timestamp_ns"]) / 1_000_000.0

        outcome = "RECEIVED" if rx_ev else ("DROPPED" if drop_ev else "IN_FLIGHT_OR_UNMATCHED")

        confidences = [e["correlation_confidence"] for e in evs if e["correlation_confidence"]]
        if app_rx_ev and gen_ev and seq_num_present(evs):
            overall_confidence = "EXACT_SEQ_MATCH"
        elif confidences:
            overall_confidence = confidences[-1]
        else:
            overall_confidence = "FLOW_TUPLE"

        # Prefer APP payload size from generator/receiver over IP-header-wrapped size.
        size_source = gen_ev or app_rx_ev or first_ev
        slice_name = next((e["slice"] for e in evs if e["slice"]), "")
        flow_id = next((e["flow_id"] for e in evs if e["flow_id"] is not None), None)
        rnti = next((e["rnti"] for e in evs if e["rnti"] is not None), None)
        src_port = next((e["source_port"] for e in evs if e["source_port"] is not None), None)
        dst_port = next((e["destination_port"] for e in evs if e["destination_port"] is not None), None)
        seq_num = next((e["seq_num"] for e in evs if e["seq_num"] is not None), None)

        lifecycles.append(
            {
                "packet_key": key,
                "packet_id": first_ev["packet_id"],
                "seq_num": seq_num,
                "flow_id": flow_id,
                "slice": slice_name,
                "source_node": first_ev["source_node"],
                "destination_node": next(
                    (e["destination_node"] for e in evs if e["destination_node"] is not None),
                    None,
                ),
                "source_port": src_port,
                "destination_port": dst_port,
                "packet_size_bytes": size_source["packet_size_bytes"],
                "rnti": rnti,
                "start_ns": first_ev["timestamp_ns"],
                "end_ns": last_ev["timestamp_ns"],
                "generated_ns": gen_ev["timestamp_ns"] if gen_ev else None,
                "ip_tx_ns": ip_tx_ev["timestamp_ns"] if ip_tx_ev else None,
                "ip_rx_ns": ip_rx_ev["timestamp_ns"] if ip_rx_ev else None,
                "received_ns": rx_ev["timestamp_ns"] if rx_ev else None,
                "dropped_ns": drop_ev["timestamp_ns"] if drop_ev else None,
                "e2e_delay_ms": e2e_delay_ms,
                "queueing_time_ms": queueing_time_ms,
                "tx_time_ms": tx_time_ms,
                "outcome": outcome,
                "stages": stages,
                "missing_stages": missing_stages,
                "correlation_confidence": overall_confidence,
                "events": evs,
            }
        )

    lifecycles.sort(key=lambda p: (p["start_ns"], p["seq_num"] or 0, p["packet_key"]))

    if unmatched_tx > 0:
        warnings.append(
            ValidationWarning(
                code="UNMATCHED_TX_PACKETS",
                severity="warning",
                source_file="packet_events.csv",
                message=f"{unmatched_tx} generated packet(s) have no recorded reception or drop event.",
                count=unmatched_tx,
            )
        )
    if unmatched_rx > 0:
        warnings.append(
            ValidationWarning(
                code="UNMATCHED_RX_PACKETS",
                severity="warning",
                source_file="packet_events.csv",
                message=f"{unmatched_rx} received packet(s) have no matching generation/TX event.",
                count=unmatched_rx,
            )
        )

    return lifecycles


def seq_num_present(events: list[dict[str, Any]]) -> bool:
    return any(e.get("seq_num") is not None for e in events)


def _build_unified_timeline(
    packet_df: pd.DataFrame,
    scheduler_df: pd.DataFrame,
    radio_df: pd.DataFrame,
) -> pd.DataFrame:
    """Create a single sorted event index across packet, scheduler, and radio CSVs."""
    frames: list[pd.DataFrame] = []

    if not packet_df.empty:
        p = pd.DataFrame(
            {
                "timestamp_ns": packet_df["timestamp_ns"],
                "timestamp_ms": packet_df["timestamp_ms"],
                "stream": "packet",
                "event_type": packet_df["event_type"],
                "slice": packet_df["slice"],
                "flow_id": packet_df["flow_id"],
                "layer": packet_df["layer"],
                "packet_key": packet_df.apply(_packet_correlation_key, axis=1).fillna(""),
                "rnti": packet_df["rnti"],
                "lcid": packet_df["lcid"],
                "size_bytes": packet_df["packet_size_bytes"],
                "status": packet_df["status"],
            }
        )
        frames.append(p)

    if not scheduler_df.empty:
        s = pd.DataFrame(
            {
                "timestamp_ns": scheduler_df["timestamp_ns"],
                "timestamp_ms": scheduler_df["timestamp_ms"],
                "stream": "scheduler",
                "event_type": scheduler_df["decision_type"],
                "slice": scheduler_df["slice"],
                "flow_id": scheduler_df["flow_id"],
                "layer": "MAC",
                "packet_key": "",
                "rnti": scheduler_df["rnti"],
                "lcid": scheduler_df["lcid"],
                "size_bytes": scheduler_df["tb_size_bytes"]
                if "tb_size_bytes" in scheduler_df.columns
                else "",
                "status": scheduler_df["association_type"]
                if "association_type" in scheduler_df.columns
                else "",
            }
        )
        frames.append(s)

    if not radio_df.empty:
        r = pd.DataFrame(
            {
                "timestamp_ns": radio_df["timestamp_ns"],
                "timestamp_ms": radio_df["timestamp_ms"],
                "stream": "radio",
                "event_type": radio_df["event_type"],
                "slice": "",
                "flow_id": "",
                "layer": "PHY",
                "packet_key": "",
                "rnti": radio_df["rnti"],
                "lcid": "",
                "size_bytes": radio_df["tb_size_bytes"]
                if "tb_size_bytes" in radio_df.columns
                else "",
                "status": radio_df["status"],
            }
        )
        frames.append(r)

    if not frames:
        return pd.DataFrame()

    timeline = pd.concat(frames, ignore_index=True)
    timeline = timeline.sort_values(["timestamp_ns", "stream"], kind="mergesort").reset_index(
        drop=True
    )
    return timeline


def _compute_event_metrics(
    aggregate_df: pd.DataFrame,
    packets: list[dict[str, Any]],
    scheduler_df: pd.DataFrame,
    radio_df: pd.DataFrame,
    warnings: list[ValidationWarning],
) -> dict[str, Any]:
    """Compute metrics strictly supported by captured events and check consistency."""
    per_slice: dict[str, dict[str, Any]] = {}
    for pkt in packets:
        sl = pkt["slice"] or "Other"
        bucket = per_slice.setdefault(
            sl,
            {"generated": 0, "received": 0, "dropped": 0, "delays_ms": []},
        )
        if pkt["generated_ns"] is not None:
            bucket["generated"] += 1
        if pkt["outcome"] == "RECEIVED":
            bucket["received"] += 1
        elif pkt["outcome"] == "DROPPED":
            bucket["dropped"] += 1
        if pkt["e2e_delay_ms"] is not None:
            bucket["delays_ms"].append(pkt["e2e_delay_ms"])

    slice_summary: dict[str, dict[str, Any]] = {}
    for sl, bucket in per_slice.items():
        delays = bucket["delays_ms"]
        slice_summary[sl] = {
            "generated_packets": bucket["generated"],
            "received_packets": bucket["received"],
            "dropped_packets": bucket["dropped"],
            "mean_delay_ms": float(np.mean(delays)) if delays else None,
            "p95_delay_ms": float(np.percentile(delays, 95)) if delays else None,
        }

    # Verify aggregate CSV consistency if both aggregate and packet events exist.
    if not aggregate_df.empty and slice_summary:
        for _, row in aggregate_df.iterrows():
            sl = _safe_str(row.get("slice"))
            agg_tx = _safe_int(row.get("tx_packets"))
            agg_rx = _safe_int(row.get("rx_packets"))
            if sl in slice_summary and agg_tx is not None and agg_rx is not None:
                ev_gen = slice_summary[sl]["generated_packets"]
                ev_rx = slice_summary[sl]["received_packets"]
                if ev_gen != agg_tx or ev_rx != agg_rx:
                    warnings.append(
                        ValidationWarning(
                            code="AGGREGATE_EVENT_COUNT_MISMATCH",
                            severity="warning",
                            source_file="packet_events.csv",
                            message=(
                                f"Slice {sl}: event counts (gen={ev_gen}, rx={ev_rx}) differ from "
                                f"slice_metrics.csv (tx={agg_tx}, rx={agg_rx})."
                            ),
                        )
                    )

    harq_ack = 0
    harq_nack = 0
    phy_errors = 0
    mean_sinr_db: float | None = None
    if not radio_df.empty:
        harq = radio_df[radio_df["event_type"] == "HARQ_EVENT"]
        harq_ack = int((harq["status"] == "ACK").sum())
        harq_nack = int((harq["status"] == "NACK").sum())
        phy_errors = int((radio_df["event_type"] == "PHY_ERROR").sum())
        sinr_vals = pd.to_numeric(radio_df["sinr_db"], errors="coerce").dropna()
        if not sinr_vals.empty:
            mean_sinr_db = float(sinr_vals.mean())

    return {
        "slice_summary": slice_summary,
        "total_scheduler_grants": int(len(scheduler_df)),
        "total_radio_events": int(len(radio_df)),
        "harq_ack_count": harq_ack,
        "harq_nack_count": harq_nack,
        "phy_error_count": phy_errors,
        "mean_sinr_db": mean_sinr_db,
    }


def load_experiment_dataset(
    directory: Path | str,
    experiment_key: str,
    label: str,
) -> ExperimentDataset:
    """Load, validate, correlate, and index all data files for one experiment."""
    exp_dir = Path(directory)
    warnings: list[ValidationWarning] = []

    metadata: dict[str, Any] = {}
    meta_path = exp_dir / "experiment_metadata.json"
    if meta_path.exists():
        try:
            metadata = json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception as exc:
            warnings.append(
                ValidationWarning(
                    code="METADATA_READ_ERROR",
                    severity="warning",
                    source_file="experiment_metadata.json",
                    message=f"Could not parse experiment_metadata.json: {exc}",
                )
            )

    aggregate_df = _load_aggregate_metrics(exp_dir / "slice_metrics.csv", warnings)
    packet_df = _load_and_validate_csv(
        exp_dir / "packet_events.csv",
        PACKET_EVENT_REQUIRED_COLUMNS,
        "packet_events.csv",
        warnings,
    )
    scheduler_df = _load_and_validate_csv(
        exp_dir / "scheduler_events.csv",
        SCHEDULER_EVENT_REQUIRED_COLUMNS,
        "scheduler_events.csv",
        warnings,
    )
    radio_df = _load_and_validate_csv(
        exp_dir / "radio_events.csv",
        RADIO_EVENT_REQUIRED_COLUMNS,
        "radio_events.csv",
        warnings,
    )

    _validate_packet_fields(packet_df, warnings)
    _validate_scheduler_and_radio(scheduler_df, radio_df, warnings)

    scheduler_df = _enrich_scheduler_with_phy(scheduler_df, radio_df)
    packets = _build_packet_lifecycles(packet_df, scheduler_df, warnings)
    timeline_df = _build_unified_timeline(packet_df, scheduler_df, radio_df)

    if not timeline_df.empty:
        t_min = int(timeline_df["timestamp_ns"].iloc[0])
        t_max = int(timeline_df["timestamp_ns"].iloc[-1])
    else:
        t_min, t_max = (0, 0)

    event_metrics = _compute_event_metrics(
        aggregate_df, packets, scheduler_df, radio_df, warnings
    )

    availability = {
        "slice_metrics": not aggregate_df.empty,
        "packet_events": not packet_df.empty,
        "scheduler_events": not scheduler_df.empty,
        "radio_events": not radio_df.empty,
        "metadata": bool(metadata),
    }

    return ExperimentDataset(
        experiment_key=experiment_key,
        label=label,
        directory=exp_dir,
        metadata=metadata,
        aggregate_df=aggregate_df,
        packet_df=packet_df,
        scheduler_df=scheduler_df,
        radio_df=radio_df,
        timeline_df=timeline_df,
        packets=packets,
        warnings=warnings,
        availability=availability,
        time_bounds_ns=(t_min, t_max),
        event_metrics=event_metrics,
    )


def clamp_seek_ns(dataset: ExperimentDataset, target_ns: int) -> int:
    """Clamp a requested seek timestamp to valid dataset replay boundaries."""
    t_min, t_max = dataset.time_bounds_ns
    if t_max <= t_min:
        return t_min
    return max(t_min, min(t_max, int(target_ns)))


def slice_timeline_window(
    dataset: ExperimentDataset,
    start_ns: int,
    end_ns: int,
) -> pd.DataFrame:
    """Return events within [start_ns, end_ns] using binary search on sorted timestamps."""
    if dataset.timeline_df.empty or end_ns < start_ns:
        return pd.DataFrame(columns=dataset.timeline_df.columns)
    ts_col = dataset.timeline_df["timestamp_ns"].to_numpy()
    lo = bisect_left(ts_col, int(start_ns))
    hi = bisect_right(ts_col, int(end_ns))
    return dataset.timeline_df.iloc[lo:hi].copy()


def seek_packets_at_time(
    dataset: ExperimentDataset,
    target_ns: int,
) -> dict[str, Any]:
    """Compute active and completed packets at a clamped simulation timestamp."""
    clamped_ns = clamp_seek_ns(dataset, target_ns)
    active: list[dict[str, Any]] = []
    completed = 0
    dropped = 0
    for pkt in dataset.packets:
        if pkt["start_ns"] > clamped_ns:
            break
        if pkt["end_ns"] <= clamped_ns:
            if pkt["outcome"] == "DROPPED":
                dropped += 1
            else:
                completed += 1
        else:
            active.append(pkt)
    return {
        "timestamp_ns": clamped_ns,
        "timestamp_ms": clamped_ns / 1_000_000.0,
        "active_packets": active,
        "completed_count": completed,
        "dropped_count": dropped,
    }


def build_replay_payload(
    dataset: ExperimentDataset,
    max_timeline_events: int = 8000,
) -> dict[str, Any]:
    """Build a compact JSON-serializable payload for client-side SVG/JS replay."""
    t_min, t_max = dataset.time_bounds_ns

    compact_packets: list[dict[str, Any]] = []
    for pkt in dataset.packets:
        compact_packets.append(
            {
                "key": pkt["packet_key"],
                "packet_id": pkt["packet_id"],
                "seq_num": pkt["seq_num"],
                "flow_id": pkt["flow_id"],
                "slice": pkt["slice"],
                "src": pkt["source_node"],
                "dst": pkt["destination_node"],
                "src_port": pkt["source_port"],
                "dst_port": pkt["destination_port"],
                "size": pkt["packet_size_bytes"],
                "rnti": pkt["rnti"],
                "start_ns": pkt["start_ns"],
                "end_ns": pkt["end_ns"],
                "gen_ns": pkt["generated_ns"],
                "ip_tx_ns": pkt["ip_tx_ns"],
                "ip_rx_ns": pkt["ip_rx_ns"],
                "rx_ns": pkt["received_ns"],
                "drop_ns": pkt["dropped_ns"],
                "delay_ms": round(pkt["e2e_delay_ms"], 4) if pkt["e2e_delay_ms"] is not None else None,
                "queue_ms": (
                    round(pkt["queueing_time_ms"], 4)
                    if pkt["queueing_time_ms"] is not None
                    else None
                ),
                "tx_ms": round(pkt["tx_time_ms"], 4) if pkt["tx_time_ms"] is not None else None,
                "outcome": pkt["outcome"],
                "stages": pkt["stages"],
                "missing_stages": pkt["missing_stages"],
                "confidence": pkt["correlation_confidence"],
                "events": [
                    {
                        "t_ns": e["timestamp_ns"],
                        "t_ms": round(e["timestamp_ms"], 4),
                        "type": e["event_type"],
                        "layer": e["layer"],
                        "status": e["status"],
                        "rnti": e["rnti"],
                        "lcid": e["lcid"],
                    }
                    for e in pkt["events"]
                ],
            }
        )

    timeline_records: list[dict[str, Any]] = []
    if not dataset.timeline_df.empty:
        tl = dataset.timeline_df.head(max_timeline_events)
        for _, row in tl.iterrows():
            timeline_records.append(
                {
                    "t_ns": int(row["timestamp_ns"]),
                    "t_ms": round(float(row["timestamp_ms"]), 4),
                    "stream": _safe_str(row["stream"]),
                    "type": _safe_str(row["event_type"]),
                    "slice": _safe_str(row["slice"]),
                    "flow_id": _safe_str(row["flow_id"]),
                    "layer": _safe_str(row["layer"]),
                    "packet_key": _safe_str(row["packet_key"]),
                    "rnti": _safe_str(row["rnti"]),
                    "lcid": _safe_str(row["lcid"]),
                    "size": _safe_str(row["size_bytes"]),
                    "status": _safe_str(row["status"]),
                }
            )

    sched_records: list[dict[str, Any]] = []
    if not dataset.scheduler_df.empty:
        for _, row in dataset.scheduler_df.head(max_timeline_events).iterrows():
            sched_records.append(
                {
                    "t_ns": int(row["timestamp_ns"]),
                    "t_ms": round(float(row["timestamp_ms"]), 4),
                    "bwp": _safe_int(row.get("bwp")),
                    "frame": _safe_int(row.get("frame")),
                    "subframe": _safe_int(row.get("subframe")),
                    "slot": _safe_int(row.get("slot")),
                    "sym_start": _safe_int(row.get("symbol_start")),
                    "sym_count": _safe_int(row.get("symbol_count")),
                    "rnti": _safe_int(row.get("rnti")),
                    "slice": _safe_str(row.get("slice")),
                    "decision": _safe_str(row.get("decision_type")),
                    "tb_bytes": _safe_int(row.get("tb_size_bytes")),
                    "mcs": _safe_int(row.get("mcs")),
                    "rbs": _safe_int(row.get("phy_rb_assigned")),
                    "rb_source": _safe_str(row.get("rb_source")),
                    "assoc": _safe_str(row.get("association_type")),
                }
            )

    return {
        "experiment_key": dataset.experiment_key,
        "label": dataset.label,
        "t_min_ns": t_min,
        "t_max_ns": t_max,
        "t_min_ms": round(t_min / 1_000_000.0, 4),
        "t_max_ms": round(t_max / 1_000_000.0, 4),
        "availability": dataset.availability,
        "packets": compact_packets,
        "timeline": timeline_records,
        "timeline_truncated": bool(
            not dataset.timeline_df.empty and len(dataset.timeline_df) > max_timeline_events
        ),
        "scheduler": sched_records,
        "warnings": [asdict(w) for w in dataset.warnings],
    }
