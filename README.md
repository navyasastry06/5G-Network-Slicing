# Performance Analysis of Network Slicing in 5G

An academic project analyzing RAN-level QoS flow scheduling and packet lifecycles in **ns-3.49 + 5G-LENA v5.3**, paired with a Python event processor and an interactive Streamlit analytics and simulation replay dashboard.

## Traffic Groups (Logical QoS Flows)
- **eMBB (`5QI 80`, Port `1234`):** High-volume data (`3000 B`, `1 ms` interval) targeting UE 0.
- **URLLC-like (`5QI 82`, Port `1236`):** Small delay-sensitive DC-GBR flow (`255 B`, `10 ms` interval, `250 kbps` GBR) targeting UE 1.
- **mMTC-like (`5QI 70`, Port `1235`):** Low-rate non-GBR telemetry (`128 B`, `100 ms` interval) sharing UE 1's RNTI.

## Scheduler Configurations
- **Proportional Fair Baseline (`baseline-pf`):** `NrMacSchedulerTdmaPF` with `NrMacSchedulerLcRR` (`enableQoSLcScheduler=false`).
- **QoS-Aware Scheduler (`experiment-1`):** `NrMacSchedulerTdmaPF` with `NrMacSchedulerLcQos` (`enableQoSLcScheduler=true`).

## Project Structure
- [simulation/slicing-simulation.cc](simulation/slicing-simulation.cc): Instrumented ns-3.49 + 5G-LENA v5.3 simulation exporting `slice_metrics.csv`, `packet_events.csv`, `scheduler_events.csv`, `radio_events.csv`, and `experiment_metadata.json`.
- [simulation/backup/slicing-simulation.baseline.cc](simulation/backup/slicing-simulation.baseline.cc): Unmodified baseline C++ simulation copy.
- [dashboard/app.py](dashboard/app.py): Multi-page Light/Dark Streamlit dashboard (`Overview`, `Performance`, `Scheduler Comparison`, `Simulation Replay`, `Topology`, `Experiments`).
- [dashboard/event_processor.py](dashboard/event_processor.py): Schema validator, timestamp normalizer, packet lifecycle correlator, and replay indexer.
- [dashboard/replay_component.py](dashboard/replay_component.py): Client-side SVG + JavaScript `requestAnimationFrame` replay engine.
- [dashboard/visualizations.py](dashboard/visualizations.py): Plotly comparison and radio resource charts.
- [dashboard/theme.py](dashboard/theme.py): Centralized Light (`#F4F5F7`) / Dark (`#17191D`) theme tokens.
- [tests/](tests/): Automated unit tests (`python -m unittest discover -s tests -v`).
- [docs/](docs/): [architecture.md](docs/architecture.md), [trace-source-inventory.md](docs/trace-source-inventory.md), [event-schema.md](docs/event-schema.md), and [simulation-replay.md](docs/simulation-replay.md).

## Rebuild & Generate Event Files (Ubuntu: ns-3.49 + 5G-LENA v5.3)
Copy `simulation/slicing-simulation.cc` into your `ns-3` `scratch/` directory, then build and run both experiments:

```bash
./ns3 build

# PF baseline run
./ns3 run "scratch/slicing-simulation --enableQoSLcScheduler=false --experimentId=baseline-pf --simTag=baseline-pf --outputDir=./results/baseline-pf/"

# QoS experiment run
./ns3 run "scratch/slicing-simulation --enableQoSLcScheduler=true --experimentId=experiment-1-qos --simTag=experiment-1 --outputDir=./results/experiment-1/"
```

Copy the generated `packet_events.csv`, `scheduler_events.csv`, `radio_events.csv`, `experiment_metadata.json`, and `slice_metrics.csv` into `results/baseline-pf/` and `results/experiment-1/`.

## Run the Dashboard & Tests
```bash
pip install -r requirements.txt
python -m unittest discover -s tests -v
streamlit run dashboard/app.py
```

## Limitations & Technical Honesty
- This simulation models RAN-level logical QoS flows in a single cell (`1 gNB`, `1 BWP`, `2 UEs`). It does not implement independent end-to-end 5G core slices or guarantee URLLC service levels.
- `baseline-pf` and `experiment-1` represent individual simulation runs rather than multi-seed statistical averages.
- The dashboard never fabricates missing trace stages, per-packet PDCP/RLC UIDs, or frequency-domain PRB bitmaps; unavailable telemetry is explicitly labeled `"Not captured"`.
