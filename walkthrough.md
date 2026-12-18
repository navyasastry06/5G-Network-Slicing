# Complete Walkthrough — Performance Analysis of Network Slicing in 5G

This guide explains how the application works end-to-end, what files live where, how data flows from **ns-3.49 + 5G-LENA v5.3** into the **Streamlit dashboard**, and exactly what each of the six dashboard tabs does.

---

## 1. What This Application Is

This project simulates and analyzes **RAN-level QoS flow scheduling** in a single-cell 5G NR network using **ns-3.49 + 5G-LENA v5.3**, then visualizes the results through a Python event-processing pipeline and an interactive Streamlit dashboard.

It consists of three layers:

1. **Simulation Layer (C++ / ns-3 + 5G-LENA):** Runs downlink UDP traffic across three logical QoS flows (eMBB, URLLC-like, mMTC-like), measures aggregate metrics via FlowMonitor, and logs packet, MAC scheduler, and PHY/HARQ events to CSV/JSON files.
2. **Event Processing Layer (Python / pandas / NumPy):** Validates CSV schemas, normalizes nanosecond timestamps, correlates packets across layers, enriches MAC grants with PHY RB counts where matched, flags missing stages explicitly without fabricating data, and builds a replay payload.
3. **Visualization & Replay Layer (Streamlit / Plotly / SVG + JavaScript):** Presents six tabs covering high-level KPIs, per-flow performance, PF vs. QoS scheduler comparison, an animated packet-level simulation replay, topology reference, and raw data inspection/downloads.

> **Important Scope Note:** The three traffic groups are modeled as **logical QoS flows mapped to radio bearers** in a single gNB cell (`1 gNB`, `1 BWP`, `2 UEs`). They are **not** independent end-to-end 5G core network slices, and the project does not claim guaranteed URLLC SLAs.

---

## 2. End-to-End Architecture & Data Flow

```mermaid
flowchart LR
    SIM["ns-3.49 + 5G-LENA v5.3<br/>slicing-simulation.cc"] -->|"FlowMonitor + EventLogger"| FILES["results/&lt;experiment&gt;/<br/>slice_metrics.csv<br/>packet_events.csv<br/>scheduler_events.csv<br/>radio_events.csv<br/>experiment_metadata.json"]
    FILES --> PROC["dashboard/event_processor.py<br/>Validate, normalize, correlate,<br/>build lifecycles &amp; replay payload"]
    PROC --> APP["dashboard/app.py<br/>Streamlit UI + st.cache_data"]
    APP --> VIZ["dashboard/visualizations.py<br/>Plotly charts &amp; summaries"]
    APP --> REP["dashboard/replay_component.py<br/>Client-side SVG + JS animation"]
    APP --> THM["dashboard/theme.py<br/>Light / Dark CSS &amp; tokens"]
```

### How caching works
`dashboard/app.py` computes a file-modification signature (`_dir_signature`) from the `st_mtime_ns` of the five result files in each experiment directory. Both `load_experiment_dataset()` and `build_replay_payload()` are wrapped in `@st.cache_data`, so:
- Navigating between tabs is instant.
- If you re-run a simulation and overwrite a CSV/JSON file on disk, the signature changes and Streamlit automatically reloads the new data without needing a manual cache clear.

---

## 3. Repository Map

| Path | Role |
|---|---|
| `simulation/slicing-simulation.cc` | Instrumented ns-3.49 + 5G-LENA v5.3 simulation source |
| `simulation/backup/slicing-simulation.baseline.cc` | Unmodified baseline C++ simulation copy |
| `ns-3-dev/scratch/slicing-simulation.cc` | Working copy compiled by `./ns3 build` inside `ns-3-dev/` *(note: slightly newer than `simulation/slicing-simulation.cc`—it adds `bool operator==(...) const = default;` on `FlowMetadata` and `BearerMetadata`)* |
| `dashboard/app.py` | Main Streamlit entry point, global controls, caching, and all 6 tab renderers |
| `dashboard/event_processor.py` | CSV/JSON loader, schema validator, timestamp normalizer, packet lifecycle correlator, replay payload builder |
| `dashboard/visualizations.py` | Plotly bar/scatter charts and comparison, scheduler grant, and radio summary helpers |
| `dashboard/replay_component.py` | Self-contained HTML/SVG/JavaScript packet animation and inspection engine (`requestAnimationFrame`) |
| `dashboard/theme.py` | Centralized Light (`#F4F5F7`) / Dark (`#17191D`) color palettes, slice colors, and global CSS |
| `.streamlit/config.toml` | Default Streamlit light theme configuration |
| `results/baseline-pf/` | Proportional Fair baseline run (`enableQoSLcScheduler=false`) |
| `results/experiment-1/` | QoS-aware LC scheduler run (`enableQoSLcScheduler=true`) |
| `results/repeated/load-test-100/` | Low eMBB load run (PF, eMBB at 10 ms interval / 100 pps) |
| `results/repeated/load-test-1000/` | High eMBB load run (PF, eMBB at 1 ms interval / 1000 pps) |
| `results/repeated/{pf,qos}-run-{2,3}/` | Additional repeated simulation runs currently on disk |
| `tests/` | Unit tests for event processing, visualizations, themes, and replay HTML generation |
| `docs/` | Deeper specs: `architecture.md`, `event-schema.md`, `simulation-replay.md`, `trace-source-inventory.md` |

---

## 4. Simulated Network & Traffic Configuration

All experiments share the same single-cell 5G NR radio setup:

- **Radio:** `4 GHz` carrier frequency, `10 MHz` bandwidth, Numerology `0`, `1` component carrier / `BWP 0`, `43 dBm` TX power, `NrEesmIrT2` error model, `1.0 s` total simulation time (`0.4 s – 1.0 s` active UDP traffic window, i.e., `600 ms`).
- **Backhaul:** Remote Host → gNB over a `100 Gb/s` S1-U link (`0 ms` configured delay).
- **RNG defaults:** `rng_seed = 1`, `rng_run = 1`.
- **Two scheduler configurations:**
  - **PF Baseline (`baseline-pf`):** `NrMacSchedulerTdmaPF` with `NrMacSchedulerLcRR` (`enableQoSLcScheduler=false`).
  - **QoS-Aware (`experiment-1`):** `NrMacSchedulerTdmaPF` with `NrMacSchedulerLcQos` (`enableQoSLcScheduler=true`).

### Logical QoS Flows (from `experiment_metadata.json`)

| Slice / Group | Flow ID | 5QI | QoS Class | Dest Port | Packet Size | Default Interval | Target UE | RNTI / LCID |
|---|---:|---:|---|---:|---:|---:|---|---|
| **eMBB** | 1 | 80 | `NGBR_LOW_LAT_EMBB` | `1234` | `3000 B` | `1 ms` *(10 ms in `load-test-100`)* | UE 0 (node 1) | RNTI `1`, LCID `5` |
| **mMTC-like** | 2 | 70 | `NGBR_MC_DATA` | `1235` | `128 B` | `100 ms` | UE 1 (node 2) | RNTI `2`, LCID `5` |
| **URLLC-like** | 3 | 82 | `DGBR_DISCRETE_AUT_SMALL` (250 kbps GBR) | `1236` | `255 B` | `10 ms` | UE 1 (node 2) | RNTI `2`, LCID `6` |

*(Each UE also has a default bearer on LCID `3`, `5QI 9`.)*

Because **URLLC-like and mMTC-like both terminate on UE 1**, they share **RNTI `2`** at the MAC and PHY layers. Whenever the dashboard displays MAC grants or PHY metrics for RNTI `2`, it explicitly labels them as shared/multi-flow rather than attributing them exclusively to one flow.

### Slice Color Coding (used across charts & replay)
- **eMBB:** `#3A7CA5` (blue)
- **URLLC-like:** `#C87A3C` (orange)
- **mMTC-like:** `#4B8B6B` (green)
- **Other / Default:** `#747B84` (slate gray)

---

## 5. Global Controls (Sidebar & Top Bar)

Every tab shares the same navigation shell:

- **Left Sidebar Navigation:** Radio selector switching between the 6 tabs (`Overview`, `Performance`, `Scheduler Comparison`, `Simulation Replay`, `Topology`, `Experiments`).
- **Top Bar — Experiment Selector:** Chooses the active dataset for single-experiment tabs (`Overview`, `Performance`, `Simulation Replay`, `Experiments`):
  1. `QoS (experiment-1)` → `results/experiment-1`
  2. `PF Baseline (baseline-pf)` → `results/baseline-pf`
  3. `Low eMBB Load (100 pps)` → `results/repeated/load-test-100`
  4. `High eMBB Load (1000 pps)` → `results/repeated/load-test-1000`
- **Top Bar — Dark Mode Toggle:** Switches between Light theme (`#F4F5F7` background) and Dark theme (`#17191D` background) globally, updating CSS, Plotly templates, SVG diagrams, and the replay widget.

---

## 6. Walkthrough of Every Tab

### Tab 1: Overview
**Purpose:** Quick executive summary of the currently selected experiment using FlowMonitor aggregate metrics from `slice_metrics.csv`.

What it shows:
- **4 KPI Cards:**
  - **Mean Flow Throughput** (`Mbps`) — unweighted mean across the 3 logical flows.
  - **Mean Flow Delay** (`ms`) — unweighted mean of FlowMonitor end-to-end delay across the 3 flows.
  - **Mean Flow Jitter** (`ms`) — unweighted mean of FlowMonitor jitter across the 3 flows.
  - **Overall Packet Loss** (`%`) — computed across total packets as `(1 - total_rx / total_tx) * 100%`, with exact `rx / tx` count shown underneath.
- **2 Side-by-Side Bar Charts:**
  - `Throughput by Service Group (Mbps)`
  - `Mean Delay by Service Group (ms)`
- **Measured Flow Summary Table:** Raw columns from `slice_metrics.csv` (`slice`, `source_port`, `destination_port`, `throughput_mbps`, `delay_ms`, `jitter_ms`, `tx_packets`, `rx_packets`, `packet_loss_percent`).

*If `slice_metrics.csv` is missing for the selected directory, a warning banner is shown instead.*

---

### Tab 2: Performance
**Purpose:** Detailed per-flow QoS breakdown combining FlowMonitor aggregates with packet-level latency derived from `packet_events.csv`.

What it shows:
- **2×2 Chart Grid:**
  - `Throughput per Traffic Group (Mbps)`
  - `Mean Delay per Traffic Group (ms)`
  - `Jitter per Traffic Group (ms)`
  - `Packet Loss per Traffic Group (%)`
- **Grouped TX vs. RX Packet Count Chart:** Side-by-side comparison of transmitted vs. received packet counts per slice (`Transmitted vs Received Packets`).
- **Event-Derived Packet Latency Summary Table:** Computed directly from correlated events in `packet_events.csv` (independent of FlowMonitor), displaying:
  - `Generated`, `Received`, and `Dropped` packet counts per slice
  - `Mean E2E Delay (ms)` and `P95 E2E Delay (ms)` (shown as `"Not captured"` if unavailable)
  - Gracefully falls back to an info message if `packet_events.csv` is absent.

---

### Tab 3: Scheduler Comparison
**Purpose:** Side-by-side comparison of **PF Baseline (`baseline-pf`)** vs. **QoS Scheduler (`experiment-1`)**, including FlowMonitor metric deltas and MAC downlink scheduling grants.

> **Important quirk:** This tab **always** compares `results/baseline-pf` and `results/experiment-1`. Changing the top-bar Experiment Selector (e.g., to `Low eMBB Load (100 pps)`) does **not** change what is shown on this tab.

What it shows:
- **Honesty Notice Banner:** Explicitly reminds viewers that results come from two separate simulation runs and reflect measured behavior rather than guaranteed URLLC SLAs.
- **Metric Dropdown:** Switch between `Throughput (Mbps)`, `Mean Delay (ms)`, `Jitter (ms)`, and `Packet Loss (%)`.
- **Grouped Comparison Bar Chart:** `PF Baseline` vs. `QoS Scheduler` for each traffic group.
- **Metric Difference Table:** Displays `PF Baseline`, `QoS Scheduler`, `Delta (QoS - PF)`, and `Delta (%)` for each slice.
- **Captured MAC Scheduling Telemetry (`NrGnbMac::DlScheduling`):** Two side-by-side columns (`PF Baseline` and `QoS Scheduler`), each showing:
  - Total grant count, `New TX` vs. `Retx` breakdown, and mean MCS
  - Summary table grouped by `(RNTI, Flow / Slice, BWP)` with grant count, mean TB size (bytes), and mean MCS (UE 1 is labeled `Multi-flow (Shared RNTI)`)
  - Scatter timeline chart: `Captured MAC Downlink Grants (TB Size)` over simulation time

*(Note: in `dashboard/app.py`, the `st.caption` ternary for `mean_mcs` shows only `"Mean MCS: Not captured"` if MCS is missing, otherwise the full grants/New TX/Retx/Mean MCS line.)*

---

### Tab 4: Simulation Replay
**Purpose:** Interactive, browser-side packet lifecycle animation driven by real logged events from the selected experiment. Runs smoothly in SVG + JavaScript via `requestAnimationFrame` with **zero Streamlit reruns per frame**, and saves playback state (`timestamp`, `speed`, `selected packet`, `filters`) in `sessionStorage` so toggling Light/Dark mode preserves your place.

#### Playback & Filter Controls
- **Play / Pause / Restart** buttons
- **Speed selector:** `0.5x`, `1x`, `2x`, `4x` (relative to `10 ms sim / s` base playback rate)
- **Seek Slider + Nanosecond-bounded Time Readout** (`ms`): Scrub anywhere across the captured window (`400 ms – 1000 ms`)
- **Traffic Group Checkboxes:** Independently show/hide `eMBB (5QI 80)`, `URLLC-like (5QI 82)`, and `mMTC-like (5QI 70)`
- **Event Stream Filter:** `All captured events`, `PACKET_GENERATED`, `PACKET_TRANSMITTED`, `PACKET_ENQUEUED (PDCP)`, `PACKET_DEQUEUED (RLC)`, `PACKET_RECEIVED`, `PACKET_DROPPED`, `Scheduler grants`, or `PHY / HARQ events`

#### Visual Topology Canvas (SVG)
- **Remote Host** showing live cumulative `TX` count
- **5G gNB (1 Cell, 1 BWP)** containing:
  - Three logical **PDCP / RLC Queues** (`eMBB Q`, `URLLC Q`, `mMTC Q`) with live counts
  - **MAC Scheduler** panel showing live slot/RNTI grant activity
- **Three Logical Flow Endpoints** (`eMBB UE (UE 0)`, `URLLC-like (UE 1)`, `mMTC-like (UE 1)`) showing live `RX` counts
- **Animated Packet Markers:** Sized relative to packet bytes and color-coded by slice, smoothly interpolated along the link paths between measured timestamps.

#### Bottom Split Panels
- **Synchronized Event Log:** Real-time stream of events around the current playback timestamp, filtered by your active checkboxes and event stream dropdown.
- **Packet Inspection Panel:** Clicking **any moving packet marker or event log row** automatically pauses playback and shows:
  - Packet ID, Sequence Number, Flow ID, Service Group, Size, Ports, and RNTI
  - Correlation confidence (`EXACT_SEQ_MATCH`, `EXACT_PACKET_UID`, `RNTI_LCID_MAPPED`)
  - Measured end-to-end delay (`rx_ns - gen_ns`)
  - Lifecycle stage chips (explicitly flagging uncaptured/missing stages) and full event history for that packet

#### Expandable Section: Scheduler & Radio Resource Telemetry (Measured Traces)
Collapsed by default below the replay widget. Expanding it shows:
- **MAC Downlink Grants Timeline** (`TB Size` over time per RNTI)
- **Radio Resource & PHY Telemetry Panel** (from `radio_events.csv`):
  - **4 KPI Cards:** `PHY RX / Errors`, `HARQ ACK / NACK`, `Mean DL SINR` (with mean MCS & BWP), and `Mean Assigned RBs`
  - **Bar Chart:** `Captured PHY Assigned Resource Block Counts per Slot` (colored by `OK` vs `CORRUPT` outcome)
  - **Line+Marker Chart:** `Captured Downlink SINR (dB)` over time per RNTI
  - If `radio_events.csv` is absent, all four KPI cards explicitly display `"Not captured"`.

---

### Tab 5: Topology
**Purpose:** Static architectural reference for the simulated 5G NR RAN setup.

What it shows:
- **Theme-aware SVG Diagram** of the single-cell setup:
  - `Remote Host` (3 UDP Clients, `100 Gb/s` S1-U link, `0 ms` delay)
  - `5G gNB` (`4 GHz`, `10 MHz`, Numerology `0`, `PDCP + RLC UM` bearers for `5QI 80/82/70`, `MAC + PHY` showing `TdmaPF / LcRR` vs `TdmaPF / LcQos`, `1 CC / BWP 0`, `43 dBm`, `NrEesmIrT2`)
  - `UE 0 — eMBB Flow` (Port `1234`, `3000 B / 1 ms`)
  - `UE 1 — URLLC-like Flow` (Port `1236`, `255 B / 10 ms`)
  - `UE 1 — mMTC-like Flow` (Port `1235`, `128 B / 100 ms`)
- **Flow Profile Table:** Summarizes Group, `5QI`, QoS Class, Port, Packet Size, Interval, and Target UE (calling out UE 1's shared RNTI).

---

### Tab 6: Experiments
**Purpose:** Data provenance, validation auditing, raw event browsing, and CSV export for the currently selected experiment.

What it shows:
- **File Availability & Validation:** Table showing whether each of the 5 artifacts (`slice_metrics.csv`, `packet_events.csv`, `scheduler_events.csv`, `radio_events.csv`, `experiment_metadata.json`) is `Available` or `Missing` / `Not captured`, alongside the full formatted JSON metadata viewer.
- **Data Validation Diagnostics:** Lists any warnings/errors emitted by `event_processor.py` (`Severity`, `Code`, `Source`, `Count`, `Message`)—for example missing schema columns, invalid/out-of-order timestamps, or duplicate event IDs. Shows a green `"No validation warnings."` banner when clean.
- **Paginated Event Log Preview:** Displays the unified event timeline 50 rows at a time with a numeric `Page` input and row range counter.
- **Export & Downloads:** Four download buttons (`slice_metrics.csv`, `packet_events.csv`, `scheduler_events.csv`, `radio_events.csv`) prefixed with `<experiment_key>_`. Unavailable files appear as disabled buttons.

---

## 7. Measured Results Snapshot (Currently on Disk)

These numbers come directly from each experiment's `slice_metrics.csv`:

| Experiment | Scheduler | eMBB TP (Mbps) | eMBB Delay (ms) | eMBB Loss (%) | URLLC Delay (ms) | URLLC Jitter (ms) | mMTC Delay (ms) | mMTC Jitter (ms) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `baseline-pf` | PF / `LcRR` | 23.8203 | 10.0269 | 1.667% (`590/600`) | 3.3155 | 0.0726 | 3.8024 | 0.5595 |
| `experiment-1` | PF / `LcQos` | 23.8203 | 10.0269 | 1.667% (`590/600`) | 3.3988 | 0.2393 | 4.0881 | 0.8452 |
| `load-test-100` | PF / `LcRR` (eMBB 100 pps) | 2.4224 | 4.4012 | 0% (`60/60`) | 3.3155 | 0.0726 | 3.8024 | 0.5595 |
| `load-test-1000` | PF / `LcRR` (eMBB 1000 pps) | 23.8203 | 10.0269 | 1.667% (`590/600`) | 3.3155 | 0.0726 | 3.8024 | 0.5595 |

Notice why the **Scheduler Comparison** and **Load Test** presets are informative:
- Under heavy eMBB traffic (`1000 pps`), eMBB experiences queuing delay (`10.03 ms` vs `4.40 ms` at `100 pps`) and `1.67%` packet loss (`10` packets still in flight or dropped at the `1.0 s` end of simulation).
- URLLC-like (`226.4 kbps`, `60/60` received) and mMTC-like (`12.48 kbps`, `6/6` received) experience **0% loss** in all four runs.
- In `experiment-1`, enabling `NrMacSchedulerLcQos` does not meaningfully alter eMBB throughput/delay in this light multi-UE cell and actually slightly increases single-run mean delay and jitter on UE 1's shared flows—a good example of why the UI intentionally avoids claiming guaranteed QoS gains.

---

## 8. Exported File Formats (Summary)

Full column definitions live in [docs/event-schema.md](docs/event-schema.md) and [docs/trace-source-inventory.md](docs/trace-source-inventory.md).

| File | Producer | Contents |
|---|---|---|
| `slice_metrics.csv` | FlowMonitor | Per-slice aggregate throughput, delay, jitter, TX/RX counts, packet loss % |
| `packet_events.csv` | `EventLogger` | Packet generation, IP TX/RX/drop, PDCP/RLC PDU events, UDP RX (`7,113` events in `experiment-1`) |
| `scheduler_events.csv` | `EventLogger` | `NrGnbMac::DlScheduling` grant records (`frame`, `subframe`, `slot`, `sym_start`, `num_sym`, `mcs`, `tb_size`, `rnti`) (`669` events in `experiment-1`) |
| `radio_events.csv` | `EventLogger` | PHY TB RX/errors, HARQ ACK/NACK, DL SINR, RB counts (`2,617` events in `experiment-1`) |
| `experiment_metadata.json` | `EventLogger` | Scheduler flags, ns-3/5G-LENA versions, radio config, RNG seed/run, traffic profiles, RNTI-to-LCID bearer map, emitted event counts |

---

## 9. How to Run

### Launch the dashboard (from project root)
```bash
cd /home/navya/5G-Network-Slicing
source venv/bin/activate
streamlit run dashboard/app.py
```

### Run the automated unit tests
With `venv` activated (covers 12 tests across `test_event_processor.py`, `test_replay_and_theme.py`, and `test_visualizations.py`):
```bash
python -m unittest discover -s tests -v
```

### Re-run the ns-3 + 5G-LENA simulations (optional)
`./ns3` lives inside `ns-3-dev/`, not the project root:
```bash
cd /home/navya/5G-Network-Slicing/ns-3-dev
./ns3 build

# PF baseline
./ns3 run "scratch/slicing-simulation --enableQoSLcScheduler=false --experimentId=baseline-pf --simTag=baseline-pf --outputDir=../results/baseline-pf/"

# QoS-aware scheduler
./ns3 run "scratch/slicing-simulation --enableQoSLcScheduler=true --experimentId=experiment-1-qos --simTag=experiment-1 --outputDir=../results/experiment-1/"
```

---

## 10. Known Limitations & Technical Honesty

1. **No independent 5G core slicing:** Models RAN-level QoS flows/bearers inside a single cell (`1 gNB`, `1 BWP`, `2 UEs`).
2. **Single-seed default comparisons:** `baseline-pf` and `experiment-1` are individual simulation runs (`rng_seed=1, rng_run=1`), not multi-seed statistical averages.
3. **No per-packet PDCP/RLC UIDs:** 5G-LENA's `TxPDU`/`RxPDU` trace callbacks expose `(rnti, lcid, bytes)` without `packet->GetUid()`, so queue transit is correlated at flow/bearer level (`RNTI_LCID_MAPPED`), never faked per packet.
4. **No frequency-domain PRB bitmaps:** `RxPacketTraceParams` exposes only the assigned RB count (`m_rbAssignedNum`), not exact PRB indices.
5. **Shared RNTI at UE 1:** `URLLC-like` (`5QI 82`) and `mMTC-like` (`5QI 70`) share RNTI `2`, so MAC/PHY traces cannot always be separated per flow.
6. **Hardcoded comparison targets:** `Scheduler Comparison` always compares `results/baseline-pf` vs. `results/experiment-1`, independent of the top-bar experiment dropdown.
7. **Smooth replay motion is illustrative:** Event timestamps, outcomes, sizes, and radio stats are real measured telemetry; only the smooth spatial movement of packet dots along the SVG links between timestamps is interpolated for readability.
8. **Sync note on C++ source:** `ns-3-dev/scratch/slicing-simulation.cc` has a small C++ fix (`operator==` defaulted on `FlowMetadata` and `BearerMetadata`) not yet mirrored back to `simulation/slicing-simulation.cc`. Avoid overwriting the scratch copy before rebuilding.
