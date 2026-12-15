# System Architecture — 5G Network Slicing Simulation Visualizer

## 1. End-to-End Data Flow

```text
+-------------------------------------------------------------------+
| 1. ns-3.49 + 5G-LENA v5.3 Simulation (Ubuntu)                     |
|    simulation/slicing-simulation.cc                               |
|                                                                   |
|  - Existing FlowMonitor -> slice_metrics.csv (preserved)          |
|  - Centralized EventLogger (enabled via CLI flags) ->             |
|      * packet_events.csv                                          |
|      * scheduler_events.csv                                       |
|      * radio_events.csv                                           |
|      * experiment_metadata.json                                   |
+-------------------------------------------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
| 2. Python Event Processing Pipeline                               |
|    dashboard/event_processor.py                                   |
|                                                                   |
|  - Validates CSV schemas & experiment metadata                    |
|  - Normalizes nanosecond timestamps & checks monotonic ordering   |
|  - Correlates packets across APP / IP (seq_num + packet_uid)      |
|  - Links PDCP/RLC/MAC/PHY via (rnti, lcid, slot, tb_size)         |
|  - Builds explicit packet lifecycles (explicit MISSING stages)    |
|  - Emits validation warnings (never fabricates missing events)    |
|  - Indexes & caches timeline JSON payload for browser replay      |
+-------------------------------------------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
| 3. Streamlit Dashboard + Client-Side Replay Engine                |
|    dashboard/app.py + theme.py + components (SVG / JS)            |
|                                                                   |
|  - Left sidebar navigation:                                       |
|      Overview | Performance | Scheduler Comparison |              |
|      Simulation Replay | Topology | Experiments                   |
|  - Top bar: experiment selector (QoS / PF) + Light/Dark toggle    |
|  - Browser-side requestAnimationFrame SVG/JS replay (no per-frame |
|    Streamlit reruns) with Play/Pause/Restart/Seek/Speed/Inspect   |
+-------------------------------------------------------------------+
```

---

## 2. Separation of Measured Telemetry vs. Conceptual Visuals

To maintain technical accuracy for academic evaluation:

| Layer / Visual Element | Measured Source | Conceptual / Illustrative Boundary |
|---|---|---|
| **Packet Generation & Delivery** | `UdpClient::TxWithAddresses`, `UdpServer::RxWithAddresses` (`SeqTsHeader` seq + timestamp) | Path transit animation between Remote Host -> gNB -> UE interpolates screen coordinates between measured event timestamps. |
| **Network / IP Forwarding** | `Ipv4L3Protocol::Tx` (Remote Host), `Ipv4L3Protocol::Rx` / `Drop` | S1-U link (`0 ms` configured delay) is represented structurally as the backhaul hop to the gNB. |
| **PDCP / RLC Buffering** | `NrPdcp::TxPDU`, `NrRlc::TxPDU`, `NrRlc::RxPDU`, `NrRlc::TxDrop` | Because PDU traces report `(rnti, lcid, bytes)` without `packet->GetUid()`, per-packet queue transit is correlated at flow/bearer granularity (`RNTI_LCID_MAPPED`), not per-UID. |
| **MAC Scheduling** | `NrGnbMac::DlScheduling` (`NrSchedulingCallbackInfo`) | Displays actual slot/symbol grants (`frame, subframe, slot, sym_start, num_sym, mcs, tb_size, rnti`). Does **not** invent PRB indices or claim strict 5QI priority guarantees. UE 1 (`mMTC` + `URLLC`) shares one RNTI at MAC/PHY and is labeled accordingly. |
| **PHY / Radio Resources** | `NrSpectrumPhy::RxPacketTraceUe`, `NrUePhy::DlDataSinr`, `NrGnbMac::DlHarqFeedback`, `NrGnbPhy::SlotDataStats` | Displays measured `rb_assigned_num` (RB count), `mcs`, `sinr_db`, `corrupt` flag, and HARQ `ACK`/`NACK`. Does **not** fabricate exact frequency-domain PRB bitmaps. |
| **Aggregate KPIs** | Existing `slice_metrics.csv` from FlowMonitor | Preserved verbatim per experiment (`experiment-1` QoS and `baseline-pf` PF). |

---

## 3. Experiment Isolation & Directory Layout

PF and QoS runs remain strictly separated by experiment directory:

```text
results/
├── experiment-1/                  # QoS-aware configuration
│   ├── slice_metrics.csv          # Existing aggregate FlowMonitor output
│   ├── packet_events.csv          # Exported packet & bearer events
│   ├── scheduler_events.csv       # Exported MAC DL scheduling grants
│   ├── radio_events.csv           # Exported PHY/HARQ radio events
│   └── experiment_metadata.json   # Run configuration & file manifest
└── baseline-pf/                   # Proportional Fair baseline
    ├── slice_metrics.csv
    ├── packet_events.csv
    ├── scheduler_events.csv
    ├── radio_events.csv
    └── experiment_metadata.json
```

The dashboard and event processor degrade gracefully when optional event files are absent (e.g., showing aggregate CSV views and marking replay/radio views as awaiting event export).

---

## 4. Phased Implementation Plan (Checkpoints)

1. **Checkpoint 1 (Current):** Trace source inventory ([docs/trace-source-inventory.md](./trace-source-inventory.md)) and architecture ([docs/architecture.md](./architecture.md)).
2. **Checkpoint 2:** Create a dedicated git branch (`feature/event-instrumentation`) to preserve `main`, implement centralized `EventLogger`, `packet_events.csv`, and `experiment_metadata.json` in `simulation/slicing-simulation.cc`, and verify compilation/execution on Ubuntu (`ns-3.49` + `5G-LENA v5.3`) while keeping `slice_metrics.csv` identical.
3. **Checkpoint 3:** Add `scheduler_events.csv` (`DlScheduling`, bearer-to-LCID map) and `radio_events.csv` (`RxPacketTraceUe`, `DlHarqFeedback`, `DlDataSinr`, `SlotDataStats`), then rebuild and validate on Ubuntu.
4. **Checkpoint 4:** Implement `dashboard/event_processor.py` and unit tests (`tests/test_event_processor.py`) covering schema validation, timestamp ordering, lifecycle construction, missing-stage detection, and PF/QoS separation.
5. **Checkpoint 5:** Build the client-side SVG + JavaScript `Simulation Replay` component (Play/Pause/Restart/Seek/0.5x–4x speed, slice/event filters, synchronized event log, packet inspector).
6. **Checkpoint 6:** Implement `Scheduler Comparison` and `Radio Resource` views driven strictly by measured data (honoring "Not captured" where fields are unavailable).
7. **Checkpoint 7:** Complete the clean Light/Dark theme system (`#F4F5F7` / `#17191D`), full multi-page navigation (`Overview`, `Performance`, `Scheduler Comparison`, `Simulation Replay`, `Topology`, `Experiments`), tests, and final documentation (`README.md`, `docs/event-schema.md`, `docs/simulation-replay.md`).
