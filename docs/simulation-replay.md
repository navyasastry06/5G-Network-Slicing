# Simulation Replay Guide

## 1. How Event Replay Works

The Simulation Replay view in [dashboard/app.py](../dashboard/app.py) is driven by real simulation logs exported by [simulation/slicing-simulation.cc](../simulation/slicing-simulation.cc) and preprocessed once by [dashboard/event_processor.py](../dashboard/event_processor.py).

1. **Preprocessing (Python):**
   - Loads `packet_events.csv`, `scheduler_events.csv`, `radio_events.csv`, and `experiment_metadata.json` for the selected experiment (`QoS` or `PF`) in isolation.
   - Normalizes nanosecond simulation timestamps and correlates end-to-end packets using `(flow_id, seq_num)` from `SeqTsHeader` (falling back to `packet_id` for IP fragments or RLC drops).
   - Marks uncaptured or bearer-only stages explicitly (`MISSING`, `NOT_CORRELATED_PER_PACKET`) without inventing intermediate timestamps.
2. **Client-Side Playback (SVG + JavaScript):**
   - [dashboard/replay_component.py](../dashboard/replay_component.py) renders the RAN topology and packet animation entirely inside the browser using `requestAnimationFrame`.
   - No Streamlit reruns occur on animation frames.
   - Playback state (`timestamp`, `speed`, `selected packet`, `filters`) is persisted in `sessionStorage` so switching between Light and Dark themes does not interrupt inspection.

---

## 2. Controls & Packet Inspection

- **Play / Pause / Restart:** Control simulation time progression (`0.5x`, `1x`, `2x`, `4x` speeds relative to a `10 ms sim / s` base rate).
- **Seek Slider:** Scrub directly to any nanosecond-bounded point in the captured simulation window (`400 ms – 1000 ms` default traffic window).
- **Traffic Group & Event Filters:** Toggle `eMBB`, `URLLC-like`, and `mMTC-like` flows or filter the synchronized event log by layer/stream.
- **Click-to-Inspect:** Clicking any moving packet marker or synchronized event log row pauses playback and displays:
  - Packet ID, Sequence Number, Flow ID, Service Group, Size, Ports, and RNTI
  - Correlation confidence (`EXACT_SEQ_MATCH`, `EXACT_PACKET_UID`, `RNTI_LCID_MAPPED`)
  - Measured end-to-end delay (`rx_ns - gen_ns`)
  - Explicit lifecycle stage chips and per-packet event history

---

## 3. Measured vs. Illustrative Elements

- **Measured:** Event timestamps, packet sizes, sequence numbers, delivery/drop outcomes, MAC DL scheduling grants (`NrGnbMac::DlScheduling`), PHY TB reception & RB counts (`NrSpectrumPhy::RxPacketTraceUe`), DL SINR (`NrUePhy::DlDataSinr`), and HARQ ACK/NACK feedback (`NrGnbMac::DlHarqFeedback`).
- **Illustrative / Conceptual:** Smooth spatial interpolation of packet circles along the SVG link paths between measured timestamps, and the logical topology layout.
- **Unavailable / Not Captured by 5G-LENA Trace APIs:**
  - Per-packet UIDs inside `NrPdcp` / `NrRlc` PDU callbacks (`TxPDU`/`RxPDU` expose `(rnti, lcid, bytes)` only).
  - Exact frequency-domain PRB bitmaps (`RxPacketTraceParams` exposes RB count `m_rbAssignedNum` only).
  - Per-flow separation at MAC/PHY for UE 1, which shares one RNTI across `URLLC-like` (`5QI 82`) and `mMTC-like` (`5QI 70`).
