# Trace Source Inventory (ns-3.49 + 5G-LENA v5.3)

This inventory documents the existing instrumentation in [simulation/slicing-simulation.cc](../simulation/slicing-simulation.cc) and the trace sources available in **ns-3.49** and **5G-LENA v5.3 (`cttc-lena/nr`)** for event-level instrumentation.

> **Verification Status:** Because the complete `ns-3.49` + `5G-LENA v5.3` installation resides on a separate Ubuntu environment (not in this repository or local Windows/WSL filesystem), the simulator script was inspected directly from [simulation/slicing-simulation.cc](../simulation/slicing-simulation.cc), while the ns-3.49 and 5G-LENA v5.3 trace source names and `TracedCallback` signatures below were cross-checked against upstream ns-3 / `cttc-lena/nr` documentation and must be verified against the installed Ubuntu headers (`src/nr/model/*.h`, `src/applications/model/*.h`, `src/internet/model/*.h`) during Checkpoint 2 compilation.

---

## 1. Existing Simulator Inspection (`simulation/slicing-simulation.cc`)

### 1.1 Topology & Protocol Stack
- **Nodes:**
  - `1` Remote Host (`nrEpcHelper->SetupRemoteHost("100Gb/s", 2500, Seconds(0.000))`) connected via a `PointToPoint` S1-U link (`S1uLinkDelay = 0 ms`) through SGW/PGW to `1` gNB (`gNbNum = 1`, `GridScenarioHelper`).
  - `2` UEs (`ueNumPergNb = 2`):
    - **UE 0 (`ue1flowContainer`, `j % 2 == 0`):** 1 downlink UDP flow.
    - **UE 1 (`ue2flowsContainer`, `j % 2 == 1`):** 2 downlink UDP flows sharing a single UE NetDevice / RNTI.
- **Spectrum / NR Stack:**
  - `1` Operation Band, `1` CC, `1` BWP (`bwpId = 0`), `centralFrequency = 4 GHz`, `bandwidth = 10 MHz`, `numerology = 0`, `totalTxPower = 43 dBm`.
  - RLC mode: `ns3::NrRlcUm` (`MaxTxBufferSize = 999999999`, `EnablePdcpDiscarding` / `DiscardTimerMs` configurable).
  - Error model: `ns3::NrEesmIrT2` (`mcsTable = 2`), `NrAmc::ErrorModel`.
  - Packet checking/printing already enabled (`Packet::EnableChecking()`, `Packet::EnablePrinting()`).

### 1.2 Logical Traffic Groups (Downlink Flows)
| Logical Group | 5QI / `NrQosFlow` | Destination Port | Packet Size | Interval | Target UE |
|---|---|---:|---:|---:|---|
| `eMBB` | 80 (`NGBR_LOW_LAT_EMBB`) | `1234` | `3000 B` (default `priorityTrafficScenario=0`) | `1 ms` | UE 0 (`ue1flowContainer`) |
| `mMTC` | 70 (`NGBR_MC_DATA`) | `1235` | `128 B` | `100 ms` | UE 1 (`ue2flowsContainer`) |
| `URLLC` | 82 (`DGBR_DISCRETE_AUT_SMALL`, `gbrDl = 250 kbps`) | `1236` | `255 B` | `10 ms` | UE 1 (`ue2flowsContainer`) |

Simulation duration: `simTime = 1000 ms`, `udpAppStartTime = 400 ms` (600 ms active traffic window).

### 1.3 Scheduler Configurations
- **PF baseline:** `schedulerType = "PF"`, `enableOfdma = false` (`ns3::NrMacSchedulerTdmaPF`), `enableQoSLcScheduler = false` (`LcRR`).
- **QoS configuration:** `schedulerType = "PF"` or `"Qos"` with `enableQoSLcScheduler = true` (`NrMacSchedulerLcQos`).

### 1.4 Existing Instrumentation
1. **FlowMonitor (`FlowMonitorHelper` + `Ipv4FlowClassifier`):**
   - Installed only on `endpointNodes` (`remoteHost` + UEs), **not** on the gNB.
   - Produces aggregate per-flow stats after `Simulator::Run()`: `slice_metrics.csv`, `Delay*.txt` (histogram-derived bins), `Throughput*.txt`, and `<simTag>`.
   - Provides **no** per-packet timestamps, queue events, MAC scheduling decisions, or PHY events.
2. **NR Helper Traces (`nrHelper->EnableTraces()`):**
   - Gated by `enableNrHelperTraces = false` by default.
   - When enabled, writes standard 5G-LENA flat text files (`NrDlMacStats.txt`, `RxPacketTrace.txt`, `DlDataSinr.txt`, etc.) rather than structured per-experiment event CSVs.

---

## 2. Available Trace Sources by Layer

### 2.1 Application Layer (`ns-3` Applications Module)

| Trace Source | Class & Config Path | Callback Signature | Available Fields | Timestamp |
|---|---|---|---|---|
| `TxWithAddresses` | `ns3::UdpClient`<br>`/NodeList/*/ApplicationList/*/$ns3::UdpClient/TxWithAddresses` | `void (*)(Ptr<const Packet> packet, const Address& srcAddr, const Address& dstAddr)` | `packet->GetUid()`, `packet->GetSize()`, `SeqTsHeader::GetSeq()`, `SeqTsHeader::GetTs()`, `srcAddr`, `dstAddr` (with port via `InetSocketAddress`) | `Simulator::Now()` |
| `RxWithAddresses` | `ns3::UdpServer`<br>`/NodeList/*/ApplicationList/*/$ns3::UdpServer/RxWithAddresses` | `void (*)(Ptr<const Packet> packet, const Address& srcAddr, const Address& dstAddr)` | `packet->GetUid()`, `packet->GetSize()`, `SeqTsHeader::GetSeq()` (via `PeekHeader` before `RemoveHeader`), `SeqTsHeader::GetTs()`, `srcAddr`, `dstAddr` | `Simulator::Now()` |

- **Correlation:** `UdpClient` prepends `SeqTsHeader` (12 bytes: `seq` + `ts`). Because `NrRlcUm` may segment/reassemble large SDUs (such as 3000-byte eMBB packets) and allocate a new `Packet` UID at the receiver, `(destination_port, destination_ip, seq)` from `SeqTsHeader` is the primary reliable end-to-end key between `UdpClient` and `UdpServer`, paired with `packet->GetUid()` on the sender side.
- **Limitations:** `TxWithAddresses` fires in `UdpClient` before `Ipv4FlowClassifier` assigns a FlowMonitor `flowId`. Flow IDs (`1`, `2`, `3` or deterministic mapping by 5-tuple / destination port) must be mapped consistently by destination port (`1234`, `1235`, `1236`) and destination IP.

---

### 2.2 Network & Transport Layer (`ns-3` Internet & Point-to-Point Modules)

| Trace Source | Class & Config Path | Callback Signature | Available Fields | Timestamp |
|---|---|---|---|---|
| `Tx` | `ns3::Ipv4L3Protocol`<br>`/NodeList/<remoteHost>/$ns3::Ipv4L3Protocol/Tx` | `void (*)(Ptr<const Packet> packet, Ptr<Ipv4> ipv4, uint32_t interface)` | `packet->GetUid()`, `packet->GetSize()`, `UdpHeader` (src/dst port via `PeekHeader` on TX before IP header), `SeqTsHeader` (after skipping `UdpHeader`) | `Simulator::Now()` |
| `Rx` | `ns3::Ipv4L3Protocol`<br>`/NodeList/<ue>/$ns3::Ipv4L3Protocol/Rx` | `void (*)(Ptr<const Packet> packet, Ptr<Ipv4> ipv4, uint32_t interface)` | `packet->GetUid()`, `packet->GetSize()`, `Ipv4Header`/`UdpHeader`/`SeqTsHeader` (requires careful header peeking or byte inspection) | `Simulator::Now()` |
| `Drop` | `ns3::Ipv4L3Protocol`<br>`/NodeList/*/$ns3::Ipv4L3Protocol/Drop` | `void (*)(const Ipv4Header& header, Ptr<const Packet> packet, Ipv4L3Protocol::DropReason reason, Ptr<Ipv4> ipv4, uint32_t interface)` | `header` (src/dst IP, protocol), `packet->GetUid()`, `reason` (`DROP_TTL_EXPIRED`, `DROP_NO_ROUTE`, etc.) | `Simulator::Now()` |
| `MacTx` / `PhyRxEnd` | `ns3::PointToPointNetDevice` (S1-U link) | `void (*)(Ptr<const Packet> packet)` | `packet->GetUid()`, `packet->GetSize()` (wrapped in GTP-U on S1-U) | `Simulator::Now()` |

- **Correlation:** `Ipv4L3Protocol::Tx` on the Remote Host shares the exact `packet->GetUid()` with `UdpClient::TxWithAddresses`.
- **Limitations:** On the S1-U link (`PointToPointNetDevice`), packets are encapsulated in GTP-U (`NrEpcPgwApplication` -> `NrEpcGnbApplication`), so inner `SeqTsHeader` is offset by GTP-U/UDP/IP headers. Since `S1uLinkDelay = 0 ms`, tracing RemoteHost IP `Tx` and UE IP `Rx` provides clean L3 visibility without noisy duplicate S1-U hops, while `Drop` catches any L3 drops.

---

### 2.3 EPC / PDCP / RLC Layers (`5G-LENA` `nr` Module)

| Trace Source | Class & Config Path | Callback Signature | Available Fields | Timestamp |
|---|---|---|---|---|
| `RxFromTun` | `ns3::NrEpcPgwApplication` | `void (*)(Ptr<const Packet> packet, Ipv4Address ipv4Addr)` (or `Epc` callback — verify in local headers) | `packet->GetUid()`, `packet->GetSize()`, UE IP | `Simulator::Now()` |
| `TxPDU` | `ns3::NrPdcp`<br>`/NodeList/*/DeviceList/*/$ns3::NrGnbNetDevice/NrGnbRrc/UeMap/*/DataRadioBearerMap/*/NrPdcp/TxPDU` | `void (*)(uint16_t rnti, uint8_t lcid, uint32_t size)` | `rnti`, `lcid`, PDCP PDU `size` (bytes) | `Simulator::Now()` |
| `RxPDU` | `ns3::NrPdcp`<br>`/NodeList/*/DeviceList/*/$ns3::NrUeNetDevice/NrUeRrc/DataRadioBearerMap/*/NrPdcp/RxPDU` | `void (*)(uint16_t rnti, uint8_t lcid, uint32_t size, uint64_t delay)` | `rnti`, `lcid`, `size`, `delay` (ns, from PDCP timestamp tag) | `Simulator::Now()` |
| `TxPDU` | `ns3::NrRlc` (`NrRlcUm`)<br>`.../DataRadioBearerMap/*/NrRlc/TxPDU` | `void (*)(uint16_t rnti, uint8_t lcid, uint32_t bytes)` | `rnti`, `lcid`, RLC PDU `bytes` notified to MAC | `Simulator::Now()` |
| `RxPDU` | `ns3::NrRlc` (`NrRlcUm`)<br>`.../DataRadioBearerMap/*/NrRlc/RxPDU` | `void (*)(uint16_t rnti, uint8_t lcid, uint32_t bytes, uint64_t delay)` | `rnti`, `lcid`, `bytes`, `delay` (ns) | `Simulator::Now()` |
| `TxDrop` | `ns3::NrRlc`<br>`.../DataRadioBearerMap/*/NrRlc/TxDrop` | `void (*)(Ptr<const Packet> packet)` | `packet->GetUid()`, `packet->GetSize()` (when RLC drops an SDU/PDU before TX) | `Simulator::Now()` |

- **Correlation:**
  - `NrPdcp` and `NrRlc` PDU callbacks provide `(rnti, lcid)` and `size`, **not** `packet->GetUid()` or IP/UDP ports.
  - Because UE 1 (`ue2flowsContainer`) hosts **two** flows (`mMTC` port `1235` / 5QI 70 and `URLLC` port `1236` / 5QI 82), `rnti` alone cannot separate them, **but `(rnti, lcid)` can** if the bearer-to-LCID assignment from `NrGnbRrc::UeMap::DataRadioBearerMap` (or `DrbCreated` / `DataRadioBearer` attributes) is recorded.
  - Note on `NrRlc::TxPDU`: fires when RLC hands a PDU to MAC after a scheduling opportunity, **not** when a packet enters the RLC TX queue! `NrPdcp::TxPDU` (gNB side) is the closest standard trace source representing arrival into the gNB RLC TX buffer (`PACKET_ENQUEUED` proxy at RLC input / PDCP-to-RLC handoff, labeled honestly with `layer = "PDCP"` / `status = "PDCP_TO_RLC"`).
- **Limitations:**
  - `DataRadioBearerMap` entries are created dynamically upon RRC/bearer activation (`ActivateDedicatedQosFlow`), so `Config::Connect` must either be called after bearer activation or attached via RRC/bearer creation hooks (`NrBearerStatsConnector` pattern).
  - Exact 1-to-1 correlation between a specific UDP `packet_id` and a specific `NrRlc::TxPDU` call is **not** guaranteed when segmentation/concatenation occurs (e.g., 3000-byte eMBB SDUs split across multiple RLC PDUs). Association at PDCP/RLC must be tagged as `RNTI_LCID_FLOW` / `TEMPORAL_WINDOW`, not `EXACT_PACKET_UID`.

---

### 2.4 MAC & Scheduler Layer (`5G-LENA` `nr` Module)

| Trace Source | Class & Config Path | Callback Signature | Available Fields | Timestamp |
|---|---|---|---|---|
| `DlScheduling` | `ns3::NrGnbMac`<br>`/NodeList/*/DeviceList/*/$ns3::NrGnbNetDevice/BandwidthPartMap/*/NrGnbMac/DlScheduling` | `void (*)(const NrSchedulingCallbackInfo& traceInfo)` (verify value vs const-ref in local `nr-gnb-mac.h`) | `m_frameNum`, `m_subframeNum`, `m_slotNum`, `m_symStart`, `m_numSym`, `m_tbSize`, `m_mcs`, `m_rnti`, `m_bwpId`, `m_harqId`, `m_ndi`, `m_rv` | `Simulator::Now()` |
| `UlScheduling` | `ns3::NrGnbMac` | `void (*)(const NrSchedulingCallbackInfo& traceInfo)` | Same structure for UL grants | `Simulator::Now()` |
| `DlHarqFeedback` | `ns3::NrGnbMac`<br>`.../NrGnbMac/DlHarqFeedback` | `void (*)(const DlHarqInfo& dlHarqInfo)` (verify exact signature in local `nr-gnb-mac.h`) | `m_rnti`, `m_harqProcessId`, `m_harqStatus` (`ACK` / `NACK`), `m_bwpIndex` (if present in v5.3) | `Simulator::Now()` |
| `CsiFeedbackReceived` | `ns3::NrMacSchedulerNs3`<br>`.../BandwidthPartMap/*/MacScheduler/$ns3::NrMacSchedulerNs3/CsiFeedbackReceived` | `NrMacSchedulerNs3::CsiFeedbackReceived::TracedCallback` (verify signature in local `nr-mac-scheduler-ns3.h`) | RNTI, BWP ID, CSI/CQI feedback | `Simulator::Now()` |

- **Correlation:**
  - `DlScheduling` provides `m_rnti`, `m_bwpId`, slot timing (`m_frameNum`, `m_subframeNum`, `m_slotNum`), symbol span (`m_symStart`, `m_numSym`), `m_tbSize`, `m_mcs`, and HARQ fields (`m_harqId`, `m_ndi`, `m_rv`).
- **Critical Limitations (Must NOT be fabricated):**
  1. `NrSchedulingCallbackInfo` does **NOT** contain `lcid`, `flow_id`, `slice`, or `packet_id`. For UE 1 (which carries both `mMTC` and `URLLC` on the same `rnti`), a MAC DL grant is **per-UE (`rnti`)**, not per-flow! Therefore, `scheduler_events.csv` must map single-flow UE 0 (`rnti` of UE 0) to `eMBB` (`association = "UNIQUE_RNTI_FLOW"`) and multi-flow UE 1 (`rnti` of UE 1) with `flow_id = ""`, `slice = "UE_MULTI_FLOW"` (or `association = "SHARED_RNTI_AMBIGUOUS"`), rather than guessing which flow used the TB!
  2. `NrSchedulingCallbackInfo` does **NOT** expose exact PRB index bitmaps or `allocated_rbs` directly. If `allocated_rbs` is not exposed by `DlScheduling`, `scheduler_events.csv` must leave `allocated_rbs` empty (or cross-reference `RxPacketTraceParams::m_rbAssignedNum` in `radio_events.csv` only as a PHY-reported RB count, never inventing PRB frequency indices).
  3. Internal PF metric scores and `NrMacSchedulerLcQos` per-LC byte-allocation weights are **not** exposed as trace sources by default; scheduler comparison must rely on real `DlScheduling` grants, `SlotDataStats`, `RxPacketTraceUe`, `NrPdcp`/`NrRlc` PDU traces, and FlowMonitor outcomes.

---

### 2.5 PHY & Spectrum Layer (`5G-LENA` `nr` Module)

| Trace Source | Class & Config Path | Callback Signature | Available Fields | Timestamp |
|---|---|---|---|---|
| `RxPacketTraceUe` | `ns3::NrSpectrumPhy`<br>`/NodeList/*/DeviceList/*/$ns3::NrUeNetDevice/ComponentCarrierMapUe/*/NrUePhy/NrSpectrumPhy/RxPacketTraceUe` (verify exact object path in local `nr-helper.cc`) | `void (*)(RxPacketTraceParams params)` | `m_cellId`, `m_bwpId`, `m_rnti`, `m_frameNum`, `m_subframeNum`, `m_slotNum`, `m_symStart`, `m_numSym`, `m_rbAssignedNum`, `m_tbSize`, `m_mcs`, `m_cqi`, `m_sinr` (linear), `m_sinrMin`, `m_tbler`, `m_corrupt` (bool) | `Simulator::Now()` |
| `RxPacketTraceGnb` | `ns3::NrSpectrumPhy` (gNB side) | `void (*)(RxPacketTraceParams params)` | Same structure for UL PHY receptions | `Simulator::Now()` |
| `SlotDataStats` | `ns3::NrGnbPhy`<br>`/NodeList/*/DeviceList/*/$ns3::NrGnbNetDevice/BandwidthPartMap/*/NrGnbPhy/SlotDataStats` | `void (*)(const SfnSf& sfnSf, uint32_t scheduledUe, uint32_t usedReg, uint32_t usedSym, uint32_t availableRb, uint32_t availableSym, uint16_t bwpId, uint16_t cellId)` | `sfnSf` (frame/subframe/slot), `scheduledUe`, `usedReg`, `usedSym`, `availableRb`, `availableSym`, `bwpId`, `cellId` | `Simulator::Now()` |
| `DlDataSinr` | `ns3::NrUePhy`<br>`.../NrUePhy/DlDataSinr` | `void (*)(uint16_t cellId, uint16_t rnti, double sinrLinear, uint16_t bwpId)` | `cellId`, `rnti`, `sinrLinear` (convert via $10 \log_{10}(\text{sinr})$), `bwpId` | `Simulator::Now()` |
| `TxDataTrace` | `ns3::NrSpectrumPhy` | `void (*)(Time duration)` | Channel occupancy duration for data transmission | `Simulator::Now()` |

- **Correlation:** `RxPacketTraceUe` shares `(m_bwpId, m_rnti, m_frameNum, m_subframeNum, m_slotNum, m_symStart, m_numSym, m_tbSize, m_mcs)` with `NrGnbMac::DlScheduling`! This enables **high-confidence MAC-grant-to-PHY-TB correlation** via `(rnti, bwp, frame, subframe, slot, harq/tbSize)`.
- **Limitations:**
  - `RxPacketTraceParams::m_rbAssignedNum` gives the **count** of RBs assigned, not the specific RB index range (`[rb_start..rb_end]`). Any time-frequency visualization must represent RB counts/slot-symbol occupancy honestly and **must not** fabricate specific PRB grid indices.
  - `tx_power_dbm` is configured statically at gNB PHY (`43 dBm`) and is not emitted per-TB in `RxPacketTraceParams`; leave `tx_power_dbm` empty in `radio_events.csv` unless captured from a real per-TX trace.

---

## 3. Correlation & Integrity Strategy

1. **Packet-Level Spine (`packet_events.csv`):**
   - **Stage 1 (`PACKET_GENERATED`):** `UdpClient::TxWithAddresses` -> records `timestamp_ns`, `packet_id` (`packet->GetUid()`), `seq_num` (`SeqTsHeader::GetSeq()`), `flow_id`, `slice`, `src_node`, `dst_node`, `src_port`, `dst_port`, `packet_size_bytes`, `layer = "APP"`, `correlation_key = flow+seq`.
   - **Stage 2 (`PACKET_ENQUEUED` / IP Forwarding):** `Ipv4L3Protocol::Tx` on RemoteHost (`layer = "IP"`) and `NrPdcp::TxPDU` on gNB (`layer = "PDCP"`, keyed by `(rnti, lcid)`). Note: IP `Tx` uses exact `packet->GetUid()`; PDCP `TxPDU` uses `(rnti, lcid)` correlation.
   - **Stage 3 (`PACKET_DEQUEUED` / RLC-to-MAC):** `NrRlc::TxPDU` on gNB (`layer = "RLC"`, `(rnti, lcid, bytes)`).
   - **Stage 4 (`PACKET_RECEIVED` / `PACKET_DROPPED`):**
     - `UdpServer::RxWithAddresses` -> `PACKET_RECEIVED` (`layer = "APP"`, matched to `PACKET_GENERATED` via `(dst_port, dst_node, seq_num)` from `SeqTsHeader` — robust even when RLC segments/reassembles!).
     - `NrRlc::TxDrop` / `Ipv4L3Protocol::Drop` -> `PACKET_DROPPED`.
2. **Scheduler Spine (`scheduler_events.csv`):**
   - `NrGnbMac::DlScheduling` -> emits `DL_GRANT` with exact `frame, subframe, slot, sym_start, symbol_count, rnti, bwp, mcs, tb_size, harq_id, ndi, rv`.
   - `allocated_rbs` populated **only** if joined with matching `(rnti, bwp, frame, subframe, slot)` PHY record or left empty in raw scheduler export and enriched transparently in Python.
   - `flow_id` / `slice` populated only when `rnti` maps uniquely to one flow (UE 0 -> `eMBB`); left explicit as multi-flow/ambiguous for UE 1 (`mMTC` + `URLLC`).
3. **Radio Spine (`radio_events.csv`):**
   - `NrSpectrumPhy::RxPacketTraceUe` -> `PHY_RX` (or `PHY_ERROR` when `m_corrupt == true`), with `cell_id, rnti, bwp, allocated_rbs (m_rbAssignedNum), mcs, sinr_db (10*log10(m_sinr)), status (OK/CORRUPT), tbler`.
   - `NrGnbMac::DlHarqFeedback` -> `HARQ_EVENT` (`ACK` / `NACK`, `rnti`, `harq_id`).
   - `NrGnbPhy::SlotDataStats` -> optional slot utilization summary (`SLOT_STATS`).
4. **Honesty Rules:**
   - Every event record tracks its source `layer` and correlation confidence (`EXACT_SEQ_MATCH`, `EXACT_PACKET_UID`, `RNTI_LCID_MAPPED`, `RNTI_ONLY_MULTI_FLOW`, `UNCORRELATED`).
   - Missing lifecycle stages on any packet are preserved as `MISSING` in `event_processor.py` and visually marked as uncaptured rather than interpolated.
