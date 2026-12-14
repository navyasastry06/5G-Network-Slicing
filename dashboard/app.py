from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
QOS_FILE = ROOT / "results/experiment-1/slice_metrics.csv"
PF_FILE = ROOT / "results/baseline-pf/slice_metrics.csv"

st.set_page_config(
    page_title="5G Network Slicing Analysis",
    page_icon="📡",
    layout="wide",
)

st.markdown("""
<style>
.main {background-color: #0b1220;}
.block-container {padding-top: 1.5rem;}
.metric-card {
    background: #172338;
    border: 1px solid #293b55;
    padding: 18px;
    border-radius: 12px;
}
.metric-label {color: #a9bbd2; font-size: 14px;}
.metric-value {color: #ffffff; font-size: 27px; font-weight: 700;}
.metric-help {color: #91a5bd; font-size: 12px;}
</style>
""", unsafe_allow_html=True)


@st.cache_data
def load_csv(path):
    return pd.read_csv(path)


def load_experiment(path, name):
    if not path.exists():
        st.warning(f"{name} results not found: {path}")
        return None
    df = load_csv(path)
    df["experiment"] = name
    return df


st.title("📡 Performance Analysis of Network Slicing in 5G")
st.caption(
    "ns-3 + 5G-LENA simulation | Logical service groups | "
    "PF scheduler vs QoS scheduler"
)

qos = load_experiment(QOS_FILE, "QoS")
pf = load_experiment(PF_FILE, "PF")

if qos is None:
    st.error("The QoS experiment CSV is missing. Run the simulation first.")
    st.stop()

if pf is None:
    st.info("The PF baseline CSV is missing. Showing the QoS experiment only.")

all_data = pd.concat([x for x in [pf, qos] if x is not None],
                     ignore_index=True)

slice_order = ["eMBB", "URLLC", "mMTC"]
all_data["slice"] = pd.Categorical(
    all_data["slice"], categories=slice_order, ordered=True
)

st.sidebar.header("Dashboard controls")
selected_experiment = st.sidebar.selectbox(
    "Experiment",
    ["QoS", "PF", "Compare both"] if pf is not None else ["QoS"],
)
selected_metric = st.sidebar.selectbox(
    "Metric",
    ["throughput_mbps", "delay_ms", "jitter_ms", "packet_loss_percent"],
    format_func=lambda x: {
        "throughput_mbps": "Throughput (Mbps)",
        "delay_ms": "Mean delay (ms)",
        "jitter_ms": "Jitter (ms)",
        "packet_loss_percent": "Packet loss (%)",
    }[x],
)

if selected_experiment == "QoS":
    view = qos.copy()
elif selected_experiment == "PF" and pf is not None:
    view = pf.copy()
else:
    view = all_data.copy()

# KPI summary
st.subheader("Experiment overview")
k1, k2, k3, k4 = st.columns(4)

total_rx = int(view["rx_packets"].sum())
total_tx = int(view["tx_packets"].sum())
avg_delay = view["delay_ms"].mean()
avg_throughput = view["throughput_mbps"].mean()
loss = (1 - total_rx / total_tx) * 100 if total_tx else 0

for col, label, value, help_text in [
    (k1, "Mean flow throughput", f"{avg_throughput:.3f} Mbps",
     "Average of the three flow throughputs"),
    (k2, "Mean flow delay", f"{avg_delay:.3f} ms",
     "Average of the three flow delays"),
    (k3, "Packets received", f"{total_rx}/{total_tx}",
     "Received packets / transmitted packets"),
    (k4, "Overall packet loss", f"{loss:.3f}%",
     "Calculated from packet totals"),
]:
    with col:
        st.markdown(
            f"""<div class="metric-card">
            <div class="metric-label">{label}</div>
            <div class="metric-value">{value}</div>
            <div class="metric-help">{help_text}</div>
            </div>""",
            unsafe_allow_html=True,
        )

st.divider()

# Per-slice charts
st.subheader("Per-slice performance")
metric_names = {
    "throughput_mbps": "Throughput (Mbps)",
    "delay_ms": "Mean delay (ms)",
    "jitter_ms": "Jitter (ms)",
    "packet_loss_percent": "Packet loss (%)",
}

chart = px.bar(
    view,
    x="slice",
    y=selected_metric,
    color="experiment" if selected_experiment == "Compare both" else "slice",
    barmode="group",
    text_auto=".4f",
    title=metric_names[selected_metric],
)
chart.update_layout(
    template="plotly_dark",
    paper_bgcolor="#0b1220",
    plot_bgcolor="#0b1220",
    legend_title="Experiment",
)
st.plotly_chart(chart, use_container_width=True)

c1, c2 = st.columns(2)

with c1:
    delay_chart = px.bar(
        view, x="slice", y="delay_ms",
        color="experiment" if selected_experiment == "Compare both" else "slice",
        barmode="group", title="Mean delay by slice (ms)",
    )
    delay_chart.update_layout(template="plotly_dark")
    st.plotly_chart(delay_chart, use_container_width=True)

with c2:
    jitter_chart = px.bar(
        view, x="slice", y="jitter_ms",
        color="experiment" if selected_experiment == "Compare both" else "slice",
        barmode="group", title="Jitter by slice (ms)",
    )
    jitter_chart.update_layout(template="plotly_dark")
    st.plotly_chart(jitter_chart, use_container_width=True)

st.divider()

# Scheduler comparison
st.subheader("PF vs QoS scheduler comparison")

if pf is not None:
    comparison = pd.concat([pf, qos], ignore_index=True)
    comparison["slice"] = pd.Categorical(
        comparison["slice"], categories=slice_order, ordered=True
    )

    metric = st.selectbox(
        "Comparison metric",
        ["throughput_mbps", "delay_ms", "jitter_ms", "packet_loss_percent"],
        format_func=lambda x: metric_names[x],
        key="comparison_metric",
    )

    comp_chart = px.bar(
        comparison,
        x="slice",
        y=metric,
        color="experiment",
        barmode="group",
        text_auto=".4f",
        title=f"PF vs QoS — {metric_names[metric]}",
    )
    comp_chart.update_layout(template="plotly_dark")
    st.plotly_chart(comp_chart, use_container_width=True)

    st.markdown("**Numerical comparison**")
    pivot = comparison.pivot(
        index="slice", columns="experiment", values=metric
    ).reset_index()
    st.dataframe(pivot, use_container_width=True, hide_index=True)
else:
    st.info("Run the PF baseline experiment to enable scheduler comparison.")

st.divider()

# Interactive logical topology
st.subheader("Logical 5G network topology")
st.caption(
    "Conceptual representation of the simulated traffic groups. "
    "The groups are not independent end-to-end network slices."
)

fig = go.Figure()

edges = [
    ([0, 2], [3, 3]),
    ([2, 4], [3, 4.5]),
    ([2, 4], [3, 3]),
    ([2, 4], [3, 1.5]),
]
for xs, ys in edges:
    fig.add_trace(go.Scatter(
        x=xs, y=ys, mode="lines",
        line=dict(color="#7186a6", width=3),
        hoverinfo="skip", showlegend=False,
    ))

nodes = [
    (0, 3, "Remote host", "Traffic source"),
    (2, 3, "5G gNB", "Radio access node"),
    (4, 4.5, "eMBB UE", "High-volume data"),
    (4, 3, "URLLC-like UE", "Delay-sensitive automation traffic"),
    (4, 1.5, "mMTC-like UE", "Low-rate IoT telemetry"),
]
for x, y, name, detail in nodes:
    fig.add_trace(go.Scatter(
        x=[x], y=[y], mode="markers+text",
        marker=dict(size=34, color="#2788d8",
                    line=dict(color="white", width=1)),
        text=[name], textposition="bottom center",
        hovertext=[detail], hoverinfo="text",
        showlegend=False,
    ))

fig.update_layout(
    template="plotly_dark",
    height=420,
    xaxis=dict(visible=False, range=[-0.8, 5.3]),
    yaxis=dict(visible=False, range=[0.5, 5.3]),
    margin=dict(l=10, r=10, t=20, b=30),
    paper_bgcolor="#0b1220",
    plot_bgcolor="#0b1220",
)
st.plotly_chart(fig, use_container_width=True)

# Animated illustrative traffic packets
st.subheader("Traffic-flow animation")
st.caption(
    "Illustrative packet movement from the remote host through the gNB "
    "toward the three service groups. This is not a live packet trace."
)

packet_positions = [
    (0, 3), (0.5, 3), (1, 3), (1.5, 3), (2, 3),
    (2.5, 3.5), (3, 4), (3.5, 4.5), (4, 4.5),
]
fig_anim = go.Figure()

# Background paths
for xs, ys in [
    ([0, 2, 4], [3, 3, 4.5]),
    ([0, 2, 4], [3, 3, 3]),
    ([0, 2, 4], [3, 3, 1.5]),
]:
    fig_anim.add_trace(go.Scatter(
        x=xs, y=ys, mode="lines",
        line=dict(color="#526783", width=3),
        hoverinfo="skip", showlegend=False,
    ))

fig_anim.add_trace(go.Scatter(
    x=[0], y=[3], mode="markers",
    marker=dict(size=18, color="#f4c542"),
    name="Illustrative packet",
))

frames = []
for i, (x, y) in enumerate(packet_positions):
    frames.append(go.Frame(
        data=[go.Scatter(
            x=[x], y=[y], mode="markers",
            marker=dict(size=18, color="#f4c542"),
        )],
        name=str(i),
    ))

fig_anim.frames = frames
fig_anim.update_layout(
    template="plotly_dark",
    height=300,
    xaxis=dict(visible=False, range=[-0.3, 4.5]),
    yaxis=dict(visible=False, range=[1, 5]),
    paper_bgcolor="#0b1220",
    plot_bgcolor="#0b1220",
    updatemenus=[dict(
        type="buttons",
        showactive=False,
        buttons=[
            dict(
                label="▶ Play",
                method="animate",
                args=[None, {
                    "frame": {"duration": 450, "redraw": True},
                    "fromcurrent": True,
                    "transition": {"duration": 200},
                }],
            ),
            dict(
                label="❚❚ Pause",
                method="animate",
                args=[[None], {
                    "frame": {"duration": 0, "redraw": False},
                    "mode": "immediate",
                    "transition": {"duration": 0},
                }],
            ),
        ],
    )],
)
st.plotly_chart(fig_anim, use_container_width=True)

st.divider()

st.subheader("Simulation data")
st.dataframe(
    view[
        ["slice", "throughput_mbps", "delay_ms", "jitter_ms",
         "tx_packets", "rx_packets", "packet_loss_percent"]
    ],
    use_container_width=True,
    hide_index=True,
)

st.download_button(
    "Download displayed data as CSV",
    data=view.to_csv(index=False).encode("utf-8"),
    file_name="5g_slicing_metrics.csv",
    mime="text/csv",
)

with st.expander("Methodology and interpretation"):
    st.markdown("""
    - **eMBB:** high-volume data traffic, represented by the 5QI 80 flow.
    - **URLLC-like:** small, delay-sensitive automation traffic, represented
      by the 5QI 82 flow.
    - **mMTC-like:** low-rate periodic telemetry, represented by a 5QI 70
      non-GBR data flow. This is an approximation, not a standardized
      mMTC slice profile.
    - **PF:** Proportional Fair scheduler baseline.
    - **QoS:** QoS-aware scheduler configuration used in the experiment.

    These results represent RAN-level traffic and scheduling behavior in
    ns-3/5G-LENA. They do not demonstrate complete end-to-end 5G slicing,
    hard isolation, or guaranteed URLLC service-level performance.

    The displayed results are from individual simulation runs. Multiple
    seeds and repeated runs would be needed for statistical conclusions.
    """)
