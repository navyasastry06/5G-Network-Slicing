"""Unit tests for dashboard.event_processor covering schema, correlation, seeking, and isolation."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "dashboard") not in sys.path:
    sys.path.insert(0, str(ROOT / "dashboard"))

from event_processor import (  # noqa: E402
    build_replay_payload,
    clamp_seek_ns,
    load_experiment_dataset,
    seek_packets_at_time,
    slice_timeline_window,
)

SLICE_METRICS_HEADER = (
    "slice,source_port,destination_port,throughput_mbps,delay_ms,"
    "jitter_ms,tx_packets,rx_packets,packet_loss_percent\n"
)

PACKET_HEADER = (
    "timestamp_ns,event_id,event_type,flow_id,slice,packet_id,source_node,"
    "destination_node,source_port,destination_port,packet_size_bytes,layer,"
    "rnti,lcid,bwp,status,seq_num,correlation_confidence\n"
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


class EventProcessorTests(unittest.TestCase):
    def test_missing_schema_columns_emits_error_warning(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            exp_dir = Path(tmp)
            (exp_dir / "packet_events.csv").write_text(
                "timestamp_ns,event_id\n400000000,1\n", encoding="utf-8"
            )
            ds = load_experiment_dataset(exp_dir, "bad", "Bad Schema")
            self.assertTrue(ds.packet_df.empty)
            codes = {w.code for w in ds.warnings}
            self.assertIn("MISSING_COLUMNS", codes)

    def test_out_of_order_invalid_timestamp_and_duplicate_id_warnings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            exp_dir = Path(tmp)
            rows = [
                "402000000,2,PACKET_RECEIVED,1,eMBB,99,0,2,49153,1234,3000,APP,1,,0,APP_RX,0,EXACT_SEQ_MATCH",
                "400000000,1,PACKET_GENERATED,1,eMBB,10,0,2,49153,1234,3000,APP,,,0,GENERATED,0,EXACT_PACKET_UID",
                "bad_ts,3,PACKET_GENERATED,1,eMBB,11,0,2,49153,1234,3000,APP,,,0,GENERATED,1,EXACT_PACKET_UID",
                "401000000,1,PACKET_TRANSMITTED,1,eMBB,10,0,2,49153,1234,3028,IP,,,0,IP_TX,0,EXACT_PACKET_UID",
            ]
            (exp_dir / "packet_events.csv").write_text(
                PACKET_HEADER + "\n".join(rows) + "\n", encoding="utf-8"
            )
            ds = load_experiment_dataset(exp_dir, "test", "Test")
            codes = {w.code for w in ds.warnings}
            self.assertIn("INVALID_TIMESTAMPS", codes)
            self.assertIn("DUPLICATE_EVENT_IDS", codes)
            self.assertIn("OUT_OF_ORDER_TIMESTAMPS", codes)
            self.assertTrue(ds.packet_df["timestamp_ns"].is_monotonic_increasing)
            self.assertEqual(list(ds.packet_df["timestamp_ns"]), [400000000, 401000000, 402000000])

    def test_packet_correlation_across_uid_change_and_missing_stages(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            exp_dir = Path(tmp)
            # Note: receiver UID (777) differs from sender UID (10) due to RLC reassembly,
            # but seq_num=0 + flow_id=1 correlates them cleanly.
            pkt_rows = [
                "400000000,1,PACKET_GENERATED,1,eMBB,10,0,2,49153,1234,3000,APP,,,0,GENERATED,0,EXACT_PACKET_UID",
                "400100000,2,PACKET_TRANSMITTED,1,eMBB,10,0,2,49153,1234,3028,IP,,,0,IP_TX,0,EXACT_PACKET_UID",
                "400200000,3,PACKET_ENQUEUED,1,eMBB,,1,2,,1234,3000,PDCP,1,4,,PDCP_TO_RLC,,RNTI_LCID_MAPPED",
                "403000000,4,PACKET_RECEIVED,1,eMBB,777,0,2,49153,1234,3000,APP,1,,,APP_RX,0,EXACT_SEQ_MATCH",
                # Second packet generated with no reception or drop
                "405000000,5,PACKET_GENERATED,3,URLLC,20,0,3,49155,1236,255,APP,,,0,GENERATED,0,EXACT_PACKET_UID",
            ]
            (exp_dir / "packet_events.csv").write_text(
                PACKET_HEADER + "\n".join(pkt_rows) + "\n", encoding="utf-8"
            )
            ds = load_experiment_dataset(exp_dir, "corr", "Correlation Test")
            self.assertEqual(len(ds.packets), 2)

            p0 = ds.packets[0]
            self.assertEqual(p0["outcome"], "RECEIVED")
            self.assertAlmostEqual(p0["e2e_delay_ms"], 3.0, places=4)
            self.assertEqual(p0["stages"]["GENERATED"], "PRESENT")
            self.assertEqual(p0["stages"]["TRANSMITTED"], "PRESENT")
            self.assertEqual(p0["stages"]["QUEUED"], "NOT_CORRELATED_PER_PACKET")
            self.assertEqual(p0["stages"]["SCHEDULED"], "MISSING")
            self.assertIsNone(p0["queueing_time_ms"])

            p1 = ds.packets[1]
            self.assertEqual(p1["outcome"], "IN_FLIGHT_OR_UNMATCHED")
            self.assertEqual(p1["stages"]["RECEIVED_OR_DROPPED"], "MISSING")
            self.assertIsNone(p1["e2e_delay_ms"])
            self.assertIn("UNMATCHED_TX_PACKETS", {w.code for w in ds.warnings})

    def test_scheduler_and_radio_phy_join_without_faked_rbs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            exp_dir = Path(tmp)
            sched_rows = [
                "401000000,1,1,0,40,1,0,1,12,1,,1,eMBB,,DL_NEW_TX,3200,15,0,1,0,UNIQUE_RNTI_FLOW",
                "402000000,2,1,0,40,2,0,1,12,2,,,,,DL_NEW_TX,300,12,1,1,0,SHARED_RNTI_MULTI_FLOW",
            ]
            radio_rows = [
                "401200000,1,PHY_RX,2,1,1,0,,24,15,18.5,,OK,40,1,0,1,12,3200,11,0.000100,0",
            ]
            (exp_dir / "scheduler_events.csv").write_text(
                SCHED_HEADER + "\n".join(sched_rows) + "\n", encoding="utf-8"
            )
            (exp_dir / "radio_events.csv").write_text(
                RADIO_HEADER + "\n".join(radio_rows) + "\n", encoding="utf-8"
            )
            ds = load_experiment_dataset(exp_dir, "sched", "Sched Test")
            self.assertEqual(ds.scheduler_df.loc[0, "rb_source"], "PHY_MATCHED")
            self.assertEqual(ds.scheduler_df.loc[0, "phy_rb_assigned"], 24)
            self.assertEqual(ds.scheduler_df.loc[1, "rb_source"], "NOT_CAPTURED")
            self.assertIsNone(ds.scheduler_df.loc[1, "phy_rb_assigned"])
            self.assertEqual(ds.scheduler_df.loc[1, "slice"], "")

    def test_replay_seeking_and_boundaries(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            exp_dir = Path(tmp)
            pkt_rows = [
                "400000000,1,PACKET_GENERATED,1,eMBB,10,0,2,49153,1234,3000,APP,,,0,GENERATED,0,EXACT_PACKET_UID",
                "405000000,2,PACKET_RECEIVED,1,eMBB,10,0,2,49153,1234,3000,APP,1,,,APP_RX,0,EXACT_SEQ_MATCH",
                "410000000,3,PACKET_GENERATED,3,URLLC,11,0,3,49155,1236,255,APP,,,0,GENERATED,0,EXACT_PACKET_UID",
                "412000000,4,PACKET_DROPPED,3,URLLC,11,1,3,,1236,255,RLC,2,5,,RLC_TX_DROP,,RNTI_LCID_MAPPED",
            ]
            (exp_dir / "packet_events.csv").write_text(
                PACKET_HEADER + "\n".join(pkt_rows) + "\n", encoding="utf-8"
            )
            ds = load_experiment_dataset(exp_dir, "seek", "Seek Test")
            self.assertEqual(ds.time_bounds_ns, (400000000, 412000000))
            self.assertEqual(clamp_seek_ns(ds, 100), 400000000)
            self.assertEqual(clamp_seek_ns(ds, 999999999), 412000000)

            mid = seek_packets_at_time(ds, 403000000)
            self.assertEqual(len(mid["active_packets"]), 1)
            self.assertEqual(mid["completed_count"], 0)

            end = seek_packets_at_time(ds, 999999999)
            self.assertEqual(end["completed_count"], 1)
            self.assertEqual(end["dropped_count"], 1)

            win = slice_timeline_window(ds, 404000000, 411000000)
            self.assertEqual(len(win), 2)

            payload = build_replay_payload(ds)
            self.assertEqual(len(payload["packets"]), 2)
            self.assertEqual(payload["t_min_ns"], 400000000)
            self.assertEqual(payload["t_max_ns"], 412000000)

    def test_aggregate_consistency_and_pf_qos_isolation(self) -> None:
        qos = load_experiment_dataset(ROOT / "results/experiment-1", "qos", "QoS")
        pf = load_experiment_dataset(ROOT / "results/baseline-pf", "pf", "PF")
        self.assertTrue(qos.availability["slice_metrics"])
        self.assertTrue(pf.availability["slice_metrics"])
        self.assertEqual(len(qos.aggregate_df), 3)
        self.assertEqual(len(pf.aggregate_df), 3)
        self.assertNotEqual(
            float(qos.aggregate_df.loc[qos.aggregate_df["slice"] == "URLLC", "delay_ms"].iloc[0]),
            float(pf.aggregate_df.loc[pf.aggregate_df["slice"] == "URLLC", "delay_ms"].iloc[0]),
        )

        # Verify mismatch warning when synthetic aggregate disagrees with packet events.
        with tempfile.TemporaryDirectory() as tmp:
            exp_dir = Path(tmp)
            (exp_dir / "slice_metrics.csv").write_text(
                SLICE_METRICS_HEADER + "eMBB,49153,1234,20.0,5.0,0.1,10,10,0\n",
                encoding="utf-8",
            )
            (exp_dir / "packet_events.csv").write_text(
                PACKET_HEADER
                + "400000000,1,PACKET_GENERATED,1,eMBB,10,0,2,49153,1234,3000,APP,,,0,GENERATED,0,EXACT_PACKET_UID\n",
                encoding="utf-8",
            )
            ds = load_experiment_dataset(exp_dir, "mismatch", "Mismatch")
            self.assertIn("AGGREGATE_EVENT_COUNT_MISMATCH", {w.code for w in ds.warnings})

    def test_graceful_degradation_when_event_files_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            qos = load_experiment_dataset(Path(tmp), "qos", "QoS")
            self.assertEqual(qos.time_bounds_ns, (0, 0))
            self.assertEqual(clamp_seek_ns(qos, 500), 0)
            seek_res = seek_packets_at_time(qos, 500)
            self.assertEqual(seek_res["active_packets"], [])
            self.assertTrue(slice_timeline_window(qos, 0, 100).empty)
            payload = build_replay_payload(qos)
            self.assertEqual(payload["packets"], [])
            self.assertFalse(payload["availability"]["packet_events"])


if __name__ == "__main__":
    unittest.main()
