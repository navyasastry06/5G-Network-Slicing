# PROJECT: 5G NETWORK SLICING — FULL SIMULATION VISUALIZER AND DASHBOARD REDESIGN

## 1. Project context

I am developing an academic project titled:

**Performance Analysis of Network Slicing in 5G**

The project uses:
- ns-3.49
- 5G-LENA v5.3
- C++ for network simulation
- Python and Pandas for data processing
- Streamlit for the dashboard
- Plotly for analytical charts
- JavaScript and SVG for interactive network visualization

GitHub repository:
https://github.com/navyasastry06/5G-Network-Slicing

Current project structure:

```text
5G-Network-Slicing/
├── dashboard/
│   └── app.py
├── simulation/
│   └── slicing-simulation.cc
├── results/
│   ├── experiment-1/
│   │   └── slice_metrics.csv
│   └── baseline-pf/
│       └── slice_metrics.csv
├── requirements.txt
└── README.md
```

The complete ns-3 installation exists separately on the Ubuntu machine. It is not included in the GitHub repository.

## 2. Existing simulation configuration

The custom simulation is based on:

`cttc-nr-multi-flow-qos-sched.cc`

Three logical service traffic groups are configured:

| Group | 5QI | Packet size | Traffic interval |
|---|---:|---:|---:|
| eMBB | 80 | 3000 bytes | 1 ms |
| URLLC-like | 82 | 255 bytes | 10 ms |
| mMTC-like | 70 | 128 bytes | 100 ms |

These are representative traffic profiles, not complete standardized end-to-end network slices.

Two scheduler configurations are available:

1. Proportional Fair (PF), with QoS LC scheduler disabled.
2. QoS-aware scheduler configuration, with QoS LC scheduler enabled.

Existing aggregate metrics:
- Throughput
- Mean delay
- Jitter
- Transmitted packets
- Received packets
- Packet loss percentage

Existing CSV columns:

```csv
slice,source_port,destination_port,throughput_mbps,delay_ms,jitter_ms,tx_packets,rx_packets,packet_loss_percent
```

Preserve the existing simulation behavior and aggregate output.

## 3. Main objective

Transform the existing Streamlit application into a professional 5G network analytics dashboard.

The major new feature must be a detailed, interactive, event-driven simulation replay.

The replay should visually explain what happens during the simulation:

1. Applications generate packets.
2. Packets enter the network.
3. Packets are classified into logical QoS flows.
4. Packets enter appropriate queues.
5. MAC scheduling decisions occur.
6. Radio transmission takes place.
7. UEs receive packets.
8. Packet errors or drops are recorded.
9. Performance metrics are calculated.

The visualization must use actual exported simulator events wherever available.

Do not fabricate packet events, scheduler decisions, radio allocations, retransmissions, or live network statistics.

Clearly distinguish measured events from conceptual visual explanations.

---

# PHASE 1 — INSPECT THE EXISTING SIMULATOR

Before modifying code:

1. Inspect `simulation/slicing-simulation.cc`.
2. Inspect the exact ns-3.49 and 5G-LENA v5.3 APIs available in the installed source tree.
3. Inspect the existing FlowMonitor instrumentation.
4. Inspect existing trace connections.
5. Identify packet identifiers and timestamps available from the application, IP, MAC and PHY layers.
6. Identify scheduler trace sources available in the installed NR module.
7. Identify PHY transmission, reception, error and HARQ trace sources.
8. Determine which events can be reliably correlated using packet identifiers, flow identifiers, RNTI, LCID, BWP and timestamps.

Do not assume that every layer exposes the same packet identifier.

Document the available trace sources and their callback signatures before implementing instrumentation.

Do not invent callback names or APIs.

Create:

`docs/trace-source-inventory.md`

This document must explain:
- Trace source name.
- Layer.
- Available fields.
- Timestamp availability.
- Correlation possibilities.
- Limitations.

# PHASE 2 — IMPLEMENT EVENT INSTRUMENTATION

Extend the C++ simulation to export structured event records.

Preserve all existing aggregate metric calculations.

Use a centralized event logger where practical.

Each event should contain:

- Simulation timestamp in nanoseconds or microseconds.
- Event type.
- Flow identifier.
- Logical traffic group.
- Packet identifier, where available.
- Source and destination information, where available.
- Node identifier.
- RNTI, LCID and BWP where available.
- Packet size.
- Transmission outcome.
- Additional layer-specific metadata.

Suggested event types:

- PACKET_GENERATED
- PACKET_ENQUEUED
- PACKET_DEQUEUED
- PACKET_SCHEDULED
- PACKET_TRANSMITTED
- PACKET_RECEIVED
- PACKET_DROPPED
- PHY_TX
- PHY_RX
- PHY_ERROR
- HARQ_EVENT

Only emit events when the corresponding real event occurs.

If a callback does not provide a field, leave it empty or null.

Do not infer that an application-level packet reception is identical to a PHY reception.

Do not assume that every event can be correlated end-to-end. Record correlation confidence and source-layer identity where necessary.

### Required output

Create:

`packet_events.csv`

Suggested schema:

```csv
timestamp_ns,event_id,event_type,flow_id,slice,packet_id,source_node,destination_node,source_port,destination_port,packet_size_bytes,layer,rnti,lcid,bwp,status
```

Create:

`scheduler_events.csv`

Suggested schema:

```csv
timestamp_ns,event_id,cell_id,bwp,frame,subframe,slot,symbol_start,symbol_count,rnti,lcid,flow_id,slice,allocated_rbs,decision_type
```

Create:

`radio_events.csv`

Suggested schema:

```csv
timestamp_ns,event_id,event_type,node_id,cell_id,rnti,bwp,packet_id,allocated_rbs,mcs,sinr_db,tx_power_dbm,status
```

Important:

The scheduler and radio schemas are target schemas, not permission to generate invented fields.

Only export fields actually exposed by the relevant trace sources.

Unsupported fields must remain empty.

Where exact packet-to-scheduler correlation is impossible, provide an explicit association type rather than claiming exact correlation.

### Event logging requirements

- Efficient CSV writing.
- Avoid excessive logging overhead.
- No logging to standard output for every packet.
- Correct CSV escaping.
- Consistent timestamps.
- Stable event identifiers.
- Clear experiment metadata.
- Close and flush files correctly after simulation completion.

---

# PHASE 3 — BUILD THE EVENT PROCESSING PIPELINE

Create a Python module:

`dashboard/event_processor.py`

Responsibilities:

1. Load event CSV files.
2. Validate schemas.
3. Normalize timestamps.
4. Sort events by simulation time.
5. Group events by flow.
6. Correlate events where identifiers permit.
7. Identify packet lifecycle stages.
8. Detect missing or incomplete event sequences.
9. Calculate event-derived metrics only where data supports them.
10. Support efficient playback without loading unnecessary data repeatedly.

Create a packet lifecycle representation:

```text
GENERATED
    |
    v
QUEUED
    |
    v
SCHEDULED
    |
    v
TRANSMITTED
    |
    v
RECEIVED / DROPPED
```

Not every packet will have every stage.

Represent missing stages explicitly.

Do not manufacture a complete lifecycle from incomplete traces.

Provide validation warnings for:
- Missing packet IDs.
- Duplicate event IDs.
- Invalid timestamps.
- Events arriving out of order.
- Unmatched transmission/reception events.
- Unsupported scheduler metadata.

Create an experiment metadata file:

`experiment_metadata.json`

Include:
- Experiment ID.
- Scheduler type.
- QoS configuration.
- Simulation duration.
- ns-3 version.
- 5G-LENA version.
- Random seed and run number, if available.
- Traffic profile definitions.
- Output file references.

---

# PHASE 4 — BUILD THE SIMULATION REPLAY ENGINE

Implement an interactive replay system.

Preferred architecture:

- Streamlit for the surrounding application.
- JavaScript for smooth client-side animation.
- SVG for topology and packet paths.
- Python for event loading and preprocessing.
- A clear data interface between Python and the visual component.

Do not use Streamlit reruns for every animation frame.

The animation must run smoothly in the browser.

### Network topology

Display:

REMOTE HOST → 5G gNB → THREE LOGICAL SERVICE GROUPS

The groups are:

1. eMBB UE.
2. URLLC-like UE.
3. mMTC-like UE.

Use a technically clear RAN-level topology.

Do not depict independent 5G cores or independent end-to-end slices because the simulation does not implement them.

### Animated network elements

Show:

- Remote host.
- gNB.
- Logical traffic queues.
- Scheduler area.
- Radio transmission paths.
- UE endpoints.

Animate packets according to their actual event timestamps.

Packet size may be represented visually using relative marker size.

Use three consistent colors:

- eMBB: restrained blue.
- URLLC-like: muted orange.
- mMTC-like: muted green.

Packet movement must correspond to actual event timing and event sequence.

Where the event stream lacks a specific internal stage, display a gap or an explanatory marker rather than inventing that stage.

### Playback controls

Implement:

- Play.
- Pause.
- Restart.
- Timeline slider.
- Current simulation timestamp.
- Playback speeds: 0.5x, 1x, 2x, 4x.
- Select PF or QoS experiment.
- Toggle individual traffic groups.
- Filter event types.
- Select individual packets for inspection.

### Packet inspection panel

On clicking a packet, show:

- Packet ID, if available.
- Flow ID.
- Logical service group.
- Packet size.
- Source and destination.
- Event timeline.
- Queueing time, only if supported by correlated events.
- Transmission time, only if supported.
- Reception outcome.
- Measured end-to-end delay, where available.
- Correlation confidence.

### Event timeline

Display an event log synchronized with playback.

Example:

```text
0.000 ms  PACKET_GENERATED
0.120 ms  PACKET_ENQUEUED
0.410 ms  PACKET_SCHEDULED
0.520 ms  PACKET_TRANSMITTED
3.200 ms  PACKET_RECEIVED
```

These timestamps are illustrative only. The implementation must display actual exported values.

---

# PHASE 5 — SCHEDULER VISUALIZATION

Create a scheduler comparison/replay view.

Allow switching between:

- PF baseline.
- QoS scheduler configuration.

Visualize actual scheduler decisions wherever the installed NR scheduler trace sources expose them.

Show:
- Selected flow or UE.
- Scheduling timestamp.
- Available resource allocation metadata.
- Allocated resource blocks, if available.
- Selected BWP.
- MCS, if exposed.
- Relevant QoS flow metadata.

Do not assume that a 5QI priority value directly determines every scheduling decision.

Do not describe the scheduler as guaranteeing URLLC latency.

If internal scheduling traces are unavailable, clearly mark the relevant visualization as unavailable and show the available application/flow-level evidence instead.

---

# PHASE 6 — RADIO RESOURCE VISUALIZATION

Create a technical radio resource panel.

If supported by actual trace sources, show:

- Time-frequency resource grid.
- BWP.
- Slot and symbol information.
- Allocated resource blocks.
- MCS.
- SINR.
- HARQ outcomes.

The resource grid must only highlight allocations supported by actual scheduler/PHY records.

Do not create artificial PRB allocations to make the diagram look active.

If a metric is not available, display "Not captured".

---

# PHASE 7 — REDESIGN THE DASHBOARD UI

The frontend must follow the supplied Envato Market finance dashboard reference.

The desired aesthetic:

- Clean professional analytics interface.
- White or warm light-grey default background.
- Optional dark mode.
- Charcoal typography.
- Restrained blue accent.
- Thin borders.
- Minimal shadows.
- Generous but controlled spacing.
- Consistent typography.
- Clean chart styling.

Absolutely avoid:

- Glassmorphism.
- Neon.
- Glowing borders.
- Gradient-heavy backgrounds.
- Emoji.
- Decorative icons.
- Marketing copy.
- Unnecessary explanatory paragraphs.
- Fake real-time status indicators.
- Generic AI-generated dashboard wording.

Use a consistent design system for both themes.

### Navigation

Persistent left sidebar:

- Overview
- Performance
- Scheduler Comparison
- Simulation Replay
- Topology
- Experiments

Top bar:
- Project title.
- Current experiment selector.
- Light/dark mode toggle.

### Overview

Display:
- Mean throughput.
- Mean delay.
- Mean jitter.
- Packet loss.

Use actual selected experiment data.

### Performance

Show:
- Throughput per traffic group.
- Delay per traffic group.
- Jitter per traffic group.
- Packet loss.
- Transmitted vs received packets.

### Scheduler Comparison

Show:
- PF vs QoS grouped charts.
- Metric difference table.
- Per-slice comparison.
- Clear indication that results are from individual runs.

### Simulation Replay

Host the complete event-driven animation.

### Topology

Provide an expanded network view.

### Experiments

Show:
- Experiment metadata.
- CSV data.
- Event file availability.
- Data validation status.
- Download controls.

---

# PHASE 8 — LIGHT AND DARK THEMES

Create a centralized theme system.

Light theme:
- Background: #F4F5F7
- Cards: #FFFFFF
- Text: #17191D
- Secondary text: #747B84
- Borders: #E3E6EA
- Accent: #527C9C

Dark theme:
- Background: #17191D
- Cards: #24282F
- Text: #F1F3F5
- Secondary text: #A8ADB5
- Borders: #383D45
- Accent: #789DBB

Both themes must preserve:
- Identical layout.
- Chart readability.
- Packet colors.
- Correct contrast.
- Consistent spacing.

The theme switch must work without breaking playback state.

---

# PHASE 9 — DATA ACCURACY AND VALIDATION

Critical requirements:

1. All aggregate metrics must continue to load from existing CSV files.
2. Event playback must use actual event files.
3. The PF and QoS datasets must remain separate.
4. Never combine events from different experiment runs.
5. Never fabricate missing packet events.
6. Never claim illustrative animation is live telemetry.
7. Never present unsupported radio allocations as actual.
8. Handle incomplete event files gracefully.
9. Display the source and timestamp of measured information.
10. Preserve existing simulation results.

Add tests for:
- CSV schema validation.
- Timestamp sorting.
- Packet event correlation.
- Missing lifecycle stages.
- PF/QoS experiment separation.
- Replay seeking.
- Playback boundaries.
- Aggregate metric consistency.

---

# PHASE 10 — PERFORMANCE AND RESPONSIVENESS

The visualization should support larger event files.

Requirements:

- Avoid reloading CSVs on every animation frame.
- Preprocess events once.
- Use browser-side playback.
- Use efficient event indexing.
- Avoid excessive Streamlit reruns.
- Use pagination or virtualized event tables for large logs.
- Keep the UI responsive on desktop and laptop screens.
- Avoid memory-heavy copies of event datasets.

---

# PHASE 11 — DOCUMENTATION

Update:

README.md

Create:

- docs/architecture.md
- docs/trace-source-inventory.md
- docs/event-schema.md
- docs/simulation-replay.md

Explain:
- How to rebuild the simulation.
- How to generate event files.
- How to run the dashboard.
- How the event replay works.
- Which metrics are measured.
- Which visualizations are illustrative.
- Which trace sources are unavailable.

---

# IMPLEMENTATION RULES

1. First inspect the existing code and installed ns-3/5G-LENA source.
2. Do not rewrite the simulation blindly.
3. Preserve the existing working aggregate results.
4. Make changes in small, testable stages.
5. Build and run after each C++ instrumentation stage.
6. Verify trace callback signatures against actual installed source.
7. Never invent trace source names or callback arguments.
8. Never invent packet events or radio measurements.
9. Do not replace existing data with sample data.
10. Keep the code maintainable and modular.
11. Add comments only where they explain technical decisions.
12. Do not introduce unnecessary dependencies.
13. Do not modify Git history or push automatically.
14. Preserve the current GitHub repository structure where possible.

## FINAL ACCEPTANCE CRITERIA

The project is complete when:

- The existing PF and QoS simulations still run.
- Aggregate metrics remain correct.
- Actual packet event files are generated.
- Available scheduler and radio events are exported.
- The event processor validates and correlates records.
- The replay shows actual packet lifecycle events.
- Playback supports pause, resume, restart and seeking.
- PF and QoS can be replayed independently.
- Packet inspection works.
- The clean light/dark dashboard works.
- The dashboard remains usable with missing optional trace files.
- No unsupported internal network behaviour is presented as measured fact.

## DEVELOPMENT PRIORITY

Implement in this order:

1. Simulator inspection and trace-source inventory.
2. Packet event instrumentation.
3. Scheduler instrumentation.
4. PHY/radio instrumentation.
5. Event processor.
6. Replay engine.
7. Scheduler comparison.
8. Radio resource visualization.
9. Dashboard redesign.
10. Tests and documentation.

Do not attempt to implement all stages in one large code change.

Start with Phase 1 and report the available trace sources, their callback signatures and the implementation strategy before modifying the C++ simulator.