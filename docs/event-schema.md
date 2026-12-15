# Event & Metadata Schemas

This document defines the exact CSV and JSON schemas exported by [simulation/slicing-simulation.cc](../simulation/slicing-simulation.cc) and validated by [dashboard/event_processor.py](../dashboard/event_processor.py).

Every unsupported or layer-unavailable field is left empty (`""`) in CSV exports—never fabricated.

---

## 1. `packet_events.csv`

Emitted when `--enablePacketEvents=true` (default).

| Column | Type | Description |
|---|---|---|
| `timestamp_ns` | `int64` | Simulation timestamp in nanoseconds (`Simulator::Now().GetNanoSeconds()`) |
| `event_id` | `uint64` | Monotonic per-file event ID (`1..N`) |
| `event_type` | `string` | `PACKET_GENERATED`, `PACKET_TRANSMITTED`, `PACKET_ENQUEUED`, `PACKET_DEQUEUED`, `PACKET_RECEIVED`, `PACKET_DROPPED` |
| `flow_id` | `int` / empty | Registered application flow ID (`1=eMBB`, `2=mMTC`, `3=URLLC` in default 2-UE scenario) |
| `slice` | `string` / empty | `eMBB`, `mMTC`, `URLLC`, or `DefaultBearer` |
| `packet_id` | `uint64` / empty | `Packet::GetUid()` where `Ptr<const Packet>` is exposed (APP/IP/RLC-drop); empty for PDCP/RLC PDU traces |
| `source_node` | `uint32` / empty | ns-3 node ID of sender or gNB |
| `destination_node` | `uint32` / empty | ns-3 node ID of receiver UE |
| `source_port` | `uint16` / empty | UDP source port when available |
| `destination_port` | `uint16` / empty | UDP destination port (`1234`, `1235`, `1236`) |
| `packet_size_bytes` | `uint32` | Packet or PDU size in bytes |
| `layer` | `string` | `APP`, `IP`, `PDCP`, or `RLC` |
| `rnti` | `uint16` / empty | UE C-RNTI where available |
| `lcid` | `uint8` / empty | Logical Channel ID at PDCP/RLC layers |
| `bwp` | `uint8` / empty | Reserved; empty at APP/IP/PDCP/RLC |
| `status` | `string` | `GENERATED`, `IP_TX`, `IP_TX_FRAGMENT`, `PDCP_TO_RLC`, `RLC_TO_MAC`, `RLC_TX_DROP`, `RLC_RX_PDU`, `PDCP_RX_PDU`, `IP_RX`, `APP_RX`, `IP_DROP_<reason>` |
| `seq_num` | `uint32` / empty | `SeqTsHeader::GetSeq()` at APP/IP layers (primary end-to-end key across RLC segmentation) |
| `correlation_confidence` | `string` | `EXACT_PACKET_UID`, `EXACT_SEQ_MATCH`, `RNTI_LCID_MAPPED`, or `FLOW_TUPLE` |

---

## 2. `scheduler_events.csv`

Emitted when `--enableSchedulerEvents=true` (default) via `NrGnbMac::DlScheduling` (`NrSchedulingCallbackInfo`).

| Column | Type | Description |
|---|---|---|
| `timestamp_ns` | `int64` | Simulation timestamp in nanoseconds |
| `event_id` | `uint64` | Monotonic per-file event ID |
| `cell_id` | `uint16` | Serving cell ID |
| `bwp` | `uint8` | Bandwidth Part ID (`m_bwpId`) |
| `frame` | `uint16` | NR frame number (`m_frameNum`) |
| `subframe` | `uint8` | Subframe index (`m_subframeNum`) |
| `slot` | `uint16` | Slot index (`m_slotNum`) |
| `symbol_start` | `uint8` | Starting OFDM symbol (`m_symStart`) |
| `symbol_count` | `uint8` | Allocated OFDM symbols (`m_numSym`) |
| `rnti` | `uint16` | Scheduled UE C-RNTI (`m_rnti`) |
| `lcid` | empty | Not exposed by `NrSchedulingCallbackInfo`; always empty |
| `flow_id` | `int` / empty | Populated only when RNTI maps uniquely to 1 flow (`UNIQUE_RNTI_FLOW`); empty for multi-flow UE |
| `slice` | `string` / empty | `eMBB` for UE 0 (`UNIQUE_RNTI_FLOW`); empty for multi-flow UE 1 |
| `allocated_rbs` | empty | Not exposed by `NrSchedulingCallbackInfo`; always empty (join with `radio_events.csv` `allocated_rbs` by slot/RNTI if needed) |
| `decision_type` | `string` | `DL_NEW_TX` (`m_ndi == 1`) or `DL_RETX` (`m_ndi == 0`) |
| `tb_size_bytes` | `uint32` | Transport block size (`m_tbSize`) |
| `mcs` | `uint8` | Modulation and Coding Scheme (`m_mcs`) |
| `harq_id` | `uint8` | HARQ process ID (`m_harqId`) |
| `ndi` | `uint8` | New Data Indicator (`m_ndi`) |
| `rv` | `uint8` | Redundancy Version (`m_rv`) |
| `association_type` | `string` | `UNIQUE_RNTI_FLOW`, `SHARED_RNTI_MULTI_FLOW`, or `UNMAPPED_RNTI` |

---

## 3. `radio_events.csv`

Emitted when `--enableRadioEvents=true` (default) from `NrSpectrumPhy::RxPacketTraceUe`, `NrGnbMac::DlHarqFeedback`, `NrUePhy::DlDataSinr`, and `NrGnbPhy::SlotDataStats`.

| Column | Type | Description |
|---|---|---|
| `timestamp_ns` | `int64` | Simulation timestamp in nanoseconds |
| `event_id` | `uint64` | Monotonic per-file event ID |
| `event_type` | `string` | `PHY_RX`, `PHY_ERROR`, `HARQ_EVENT`, `PHY_SINR`, `SLOT_STATS` |
| `node_id` | `uint32` | Reporting UE or gNB node ID |
| `cell_id` | `uint16` | Cell ID |
| `rnti` | `uint16` / empty | UE C-RNTI (empty on cell-wide `SLOT_STATS`) |
| `bwp` | `uint16` / empty | Bandwidth Part ID |
| `packet_id` | empty | Not exposed by PHY/HARQ traces; always empty |
| `allocated_rbs` | `uint32` / empty | Count of assigned RBs (`m_rbAssignedNum`) on `PHY_RX`/`PHY_ERROR` |
| `mcs` | `uint8` / empty | MCS index on `PHY_RX`/`PHY_ERROR` |
| `sinr_db` | `double` / empty | Effective SINR converted via $10\log_{10}(\text{linear})$ on `PHY_RX`/`PHY_ERROR`/`PHY_SINR` |
| `tx_power_dbm` | empty | Not emitted per TB; always empty |
| `status` | `string` | `OK`, `CORRUPT`, `ACK`, `NACK`, `DL_DATA_SINR`, or `SLOT_STATS` summary |
| `frame` | `uint32` / empty | Radio frame number |
| `subframe` | `uint8` / empty | Subframe index |
| `slot` | `uint16` / empty | Slot index |
| `symbol_start` | `uint8` / empty | Starting symbol index |
| `symbol_count` | `uint8` / empty | Allocated/used symbols |
| `tb_size_bytes` | `uint32` / empty | Transport block size in bytes |
| `cqi` | `uint8` / empty | CQI reported in `RxPacketTraceParams` |
| `tbler` | `double` / empty | Transport Block Error Rate (`m_tbler`) |
| `harq_id` | `uint8` / empty | HARQ process ID |

---

## 4. `experiment_metadata.json`

Records `experiment_id`, `scheduler_type`, `mac_duplex_mode`, `qos_lc_scheduler_enabled`, `qos_configuration`, `simulation_duration_s`, `app_start_time_s`, `ns3_version`, `fiveg_lena_version`, RF parameters, `rng_seed`, `rng_run`, `traffic_profiles`, `rnti_bearer_mappings`, `output_files`, and emitted event counts.
