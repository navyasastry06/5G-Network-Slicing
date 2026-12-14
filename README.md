# Performance Analysis of Network Slicing in 5G

An academic project using ns-3, 5G-LENA, Python and Streamlit.

## Traffic Groups
- eMBB: High-volume broadband traffic.
- URLLC-like: Delay-sensitive automation traffic.
- mMTC-like: Low-rate IoT telemetry.

## Scheduler Comparison
- Proportional Fair (PF)
- QoS-aware scheduler

## Performance Metrics
- Throughput
- Mean delay
- Jitter
- Packet loss
- Transmitted and received packets

## Technologies
- C++
- ns-3.49
- 5G-LENA v5.3
- Python, Pandas, Streamlit and Plotly

## Project Structure
- simulation/: Custom C++ simulation
- dashboard/: Interactive Streamlit dashboard
- results/: Experiment CSV files

## Run Dashboard
Install dependencies with `pip install -r requirements.txt` and launch using `streamlit run dashboard/app.py`.

## Limitations
This project models RAN-level traffic and scheduling behavior using logical service groups. It does not implement complete end-to-end network slicing or guaranteed URLLC performance. Results represent individual simulation runs, not statistical averages.
