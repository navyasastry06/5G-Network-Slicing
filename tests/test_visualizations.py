"""Unit tests for PF/QoS comparison tables and radio/scheduler visualizations."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "dashboard") not in sys.path:
    sys.path.insert(0, str(ROOT / "dashboard"))

from event_processor import load_experiment_dataset  # noqa: E402
from theme import DARK_THEME, LIGHT_THEME  # noqa: E402
from visualizations import (  # noqa: E402
    build_comparison_table,
    build_radio_summary,
    build_scheduler_grant_summary,
    make_comparison_chart,
    make_radio_resource_chart,
    make_scheduler_timeline_chart,
    make_slice_metric_chart,
    make_tx_rx_chart,
)

SCHED_HEADER = (
    "timestamp_ns,event_id,cell_id,bwp,frame,subframe,slot,symbol_start,"
    "symbol_count,rnti,lcid,flow_id,slice,allocated_rbs,decision_type,"
    "tb_size_bytes,mcs,harq_id,ndi,rv,association_type\n"
)

RADIO_HEADER = (
    "timestamp_ns,event_id,event_type,node_id,cell_id,rnti,bwp,packet_id,"
    "allocated_rbs,mcs,sinr_db,tx_power_dbm,status,frame,subframe,slot,"
    "symbol_start,symbol_count,tb_size_bytes,cqi,tbler,harq_id\n"
)


class VisualizationTests(unittest.TestCase):
    def test_pf_qos_comparison_uses_real_separate_runs(self) -> None:
        qos = load_experiment_dataset(ROOT / "results/experiment-1", "qos", "QoS")
        pf = load_experiment_dataset(ROOT / "results/baseline-pf", "pf", "PF")

        table = build_comparison_table(pf.aggregate_df, qos.aggregate_df, "delay_ms")
        self.assertEqual(list(table["slice"].astype(str)), ["eMBB", "URLLC", "mMTC"])
        self.assertEqual(len(table), 3)

        fig = make_comparison_chart(pf.aggregate_df, qos.aggregate_df, "delay_ms", LIGHT_THEME)
        self.assertEqual(len(fig.data), 2)

        fig_dark = make_slice_metric_chart(qos.aggregate_df, "throughput_mbps", DARK_THEME)
        self.assertEqual(fig_dark.layout.paper_bgcolor, DARK_THEME.card)

        txrx = make_tx_rx_chart(qos.aggregate_df, LIGHT_THEME)
        self.assertEqual(len(txrx.data), 2)

    def test_unavailable_scheduler_and_radio_return_false(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            qos = load_experiment_dataset(Path(tmp), "qos", "QoS")
            self.assertFalse(build_scheduler_grant_summary(qos)["available"])
            self.assertFalse(build_radio_summary(qos)["available"])

    def test_scheduler_and_radio_summaries_with_captured_events(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            exp_dir = Path(tmp)
            (exp_dir / "scheduler_events.csv").write_text(
                SCHED_HEADER
                + "401000000,1,1,0,40,1,0,1,12,1,,1,eMBB,,DL_NEW_TX,3200,15,0,1,0,UNIQUE_RNTI_FLOW\n"
                + "402000000,2,1,0,40,2,0,1,12,2,,,,,DL_RETX,300,10,1,0,1,SHARED_RNTI_MULTI_FLOW\n",
                encoding="utf-8",
            )
            (exp_dir / "radio_events.csv").write_text(
                RADIO_HEADER
                + "401200000,1,PHY_RX,2,1,1,0,,24,15,19.2,,OK,40,1,0,1,12,3200,11,0.0001,0\n"
                + "403000000,2,HARQ_EVENT,1,1,1,0,,,,,,ACK,,,,,,,,,0\n",
                encoding="utf-8",
            )
            ds = load_experiment_dataset(exp_dir, "test", "Test")
            sched_sum = build_scheduler_grant_summary(ds)
            self.assertTrue(sched_sum["available"])
            self.assertEqual(sched_sum["total_grants"], 2)
            self.assertEqual(sched_sum["new_tx_count"], 1)
            self.assertEqual(sched_sum["retx_count"], 1)
            self.assertEqual(sched_sum["phy_matched_rb_count"], 1)

            radio_sum = build_radio_summary(ds)
            self.assertTrue(radio_sum["available"])
            self.assertEqual(radio_sum["phy_rx_count"], 1)
            self.assertEqual(radio_sum["harq_ack_count"], 1)
            self.assertAlmostEqual(radio_sum["mean_rbs"], 24.0)

            self.assertGreaterEqual(len(make_scheduler_timeline_chart(ds, LIGHT_THEME).data), 1)
            self.assertGreaterEqual(len(make_radio_resource_chart(ds, DARK_THEME).data), 1)


if __name__ == "__main__":
    unittest.main()
