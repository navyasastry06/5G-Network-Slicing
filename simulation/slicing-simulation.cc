// Copyright (c) 2022 Centre Tecnologic de Telecomunicacions de Catalunya (CTTC)
//
// SPDX-License-Identifier: GPL-2.0-only

/**
 * @ingroup examples
 * @file cttc-nr-multi-flow-qos-sched.cc
 * @brief This example allows testing the performance of the QoS scheduler
 *        (nr-mac-scheduler-ofdma/tdma-qos) in conjunction with the LC QoS
 *        scheduler versus other schedulers, such as the RR and PF in
 *        conjunction with the LC RR scheduler.
 *        The example has been designed to test the E2E delay and throughput
 *        in a single-cell scenario with 2 UEs, where 1 UE has a NON-GBR flow
 *        and the other UE has 2 flows. One NON-GBR flow, and 1 DC-GBR with
 *        its gbr requirements set (erabGuaranteedBitRate).
 *
 * \code{.unparsed}
$ ./ns3 run "cttc-nr-multi-flow-qos-sched --PrintHelp"
    \endcode
 *
 */

#include "ns3/antenna-module.h"
#include "ns3/applications-module.h"
#include "ns3/buildings-module.h"
#include "ns3/config-store-module.h"
#include "ns3/core-module.h"
#include "ns3/flow-monitor-module.h"
#include "ns3/internet-apps-module.h"
#include "ns3/internet-module.h"
#include "ns3/mobility-module.h"
#include "ns3/nr-module.h"
#include "ns3/point-to-point-module.h"

#include <cmath>
#include <cstdint>
#include <fstream>
#include <iomanip>
#include <map>
#include <sstream>
#include <string>
#include <vector>

using namespace ns3;

NS_LOG_COMPONENT_DEFINE("CttcNrSimpleQosSched");

namespace
{

struct FlowMetadata
{
    uint32_t flowId{0};
    std::string slice;
    uint32_t srcNodeId{0};
    uint32_t dstNodeId{0};
    Ipv4Address dstIp;
    uint16_t dstPort{0};
    uint16_t fiveQi{0};
    uint32_t packetSizeBytes{0};
    double intervalMs{0.0};
};

struct BearerMetadata
{
    uint16_t rnti{0};
    uint8_t lcid{0};
    uint32_t ueNodeId{0};
    uint32_t flowId{0};
    std::string slice;
    uint16_t fiveQi{0};
};

class EventLogger : public Object
{
  public:
    static TypeId GetTypeId()
    {
        static TypeId tid = TypeId("ns3::SlicingEventLogger")
                                .SetParent<Object>()
                                .SetGroupName("Nr");
        return tid;
    }

    bool Open(const std::string& outputDir,
              bool enablePacketEvents,
              bool enableSchedulerEvents,
              bool enableRadioEvents)
    {
        m_packetEnabled = enablePacketEvents;
        m_schedulerEnabled = enableSchedulerEvents;
        m_radioEnabled = enableRadioEvents;
        if (!m_packetEnabled && !m_schedulerEnabled && !m_radioEnabled)
        {
            return true;
        }

        std::string baseDir = outputDir.empty() ? "." : outputDir;
        if (baseDir.back() != '/' && baseDir.back() != '\\')
        {
            baseDir += "/";
        }
        m_packetEventsPath = baseDir + "packet_events.csv";
        m_schedulerEventsPath = baseDir + "scheduler_events.csv";
        m_radioEventsPath = baseDir + "radio_events.csv";
        m_metadataPath = baseDir + "experiment_metadata.json";

        if (m_packetEnabled)
        {
            m_packetFile.open(m_packetEventsPath, std::ofstream::out | std::ofstream::trunc);
            if (!m_packetFile.is_open())
            {
                return false;
            }
            m_packetFile << "timestamp_ns,event_id,event_type,flow_id,slice,packet_id,"
                            "source_node,destination_node,source_port,destination_port,"
                            "packet_size_bytes,layer,rnti,lcid,bwp,status,seq_num,"
                            "correlation_confidence\n";
        }
        if (m_schedulerEnabled)
        {
            m_schedulerFile.open(m_schedulerEventsPath, std::ofstream::out | std::ofstream::trunc);
            if (!m_schedulerFile.is_open())
            {
                return false;
            }
            m_schedulerFile << "timestamp_ns,event_id,cell_id,bwp,frame,subframe,slot,"
                               "symbol_start,symbol_count,rnti,lcid,flow_id,slice,"
                               "allocated_rbs,decision_type,tb_size_bytes,mcs,harq_id,"
                               "ndi,rv,association_type\n";
        }
        if (m_radioEnabled)
        {
            m_radioFile.open(m_radioEventsPath, std::ofstream::out | std::ofstream::trunc);
            if (!m_radioFile.is_open())
            {
                return false;
            }
            m_radioFile << "timestamp_ns,event_id,event_type,node_id,cell_id,rnti,bwp,"
                           "packet_id,allocated_rbs,mcs,sinr_db,tx_power_dbm,status,"
                           "frame,subframe,slot,symbol_start,symbol_count,tb_size_bytes,"
                           "cqi,tbler,harq_id\n";
        }
        return true;
    }

    void Close()
    {
        if (m_packetFile.is_open())
        {
            m_packetFile.flush();
            m_packetFile.close();
        }
        if (m_schedulerFile.is_open())
        {
            m_schedulerFile.flush();
            m_schedulerFile.close();
        }
        if (m_radioFile.is_open())
        {
            m_radioFile.flush();
            m_radioFile.close();
        }
    }

    void RegisterFlow(const FlowMetadata& flow)
    {
        m_flows.push_back(flow);
        m_ipPortToFlow[{flow.dstIp.Get(), flow.dstPort}] = flow;
        m_dstIpToNode[flow.dstIp.Get()] = flow.dstNodeId;
        m_ueNodeFlowCounts[flow.dstNodeId]++;
        if (m_ueNodeFlowCounts[flow.dstNodeId] == 1)
        {
            m_ueNodeUniqueFlow[flow.dstNodeId] = flow;
        }
        else
        {
            m_ueNodeUniqueFlow.erase(flow.dstNodeId);
        }
    }

    void RegisterUeNode(uint32_t nodeId, Ptr<NrUeNetDevice> ueDev)
    {
        m_ueEntries.push_back({nodeId, ueDev});
    }

    void SetGnbNode(uint32_t gnbNodeId, Ptr<NrGnbNetDevice> gnbDev)
    {
        m_gnbNodeId = gnbNodeId;
        m_gnbDev = gnbDev;
    }

    static void AppTxWithAddressesCb(Ptr<EventLogger> logger,
                                     FlowMetadata flow,
                                     Ptr<const Packet> packet,
                                     const Address& srcAddress,
                                     const Address& dstAddress)
    {
        logger->OnAppTxWithAddresses(flow, packet, srcAddress, dstAddress);
    }

    static void AppTxFallbackCb(Ptr<EventLogger> logger,
                                FlowMetadata flow,
                                Ptr<const Packet> packet)
    {
        logger->OnAppTxFallback(flow, packet);
    }

    static void AppRxWithAddressesCb(Ptr<EventLogger> logger,
                                     FlowMetadata flow,
                                     Ptr<const Packet> packet,
                                     const Address& srcAddress,
                                     const Address& dstAddress)
    {
        logger->OnAppRxWithAddresses(flow, packet, srcAddress, dstAddress);
    }

    static void AppRxFallbackCb(Ptr<EventLogger> logger,
                                FlowMetadata flow,
                                Ptr<const Packet> packet)
    {
        logger->OnAppRxFallback(flow, packet);
    }

    static void Ipv4TxCb(Ptr<EventLogger> logger,
                         uint32_t nodeId,
                         Ptr<const Packet> packet,
                         Ptr<Ipv4> ipv4,
                         uint32_t interface)
    {
        logger->OnIpv4Tx(nodeId, true, packet, ipv4, interface);
    }

    static void Ipv4RxCb(Ptr<EventLogger> logger,
                         uint32_t ueNodeId,
                         Ptr<const Packet> packet,
                         Ptr<Ipv4> ipv4,
                         uint32_t interface)
    {
        logger->OnIpv4Rx(ueNodeId, packet, ipv4, interface);
    }

    static void Ipv4DropCb(Ptr<EventLogger> logger,
                           uint32_t nodeId,
                           const Ipv4Header& ipHdr,
                           Ptr<const Packet> packet,
                           Ipv4L3Protocol::DropReason reason,
                           Ptr<Ipv4> ipv4,
                           uint32_t interface)
    {
        logger->OnIpv4Drop(nodeId, ipHdr, packet, reason, ipv4, interface);
    }

    static void PdcpTxPduCb(Ptr<EventLogger> logger,
                            BearerMetadata meta,
                            uint16_t rnti,
                            uint8_t lcid,
                            uint32_t size)
    {
        logger->OnPdcpTxPdu(meta, rnti, lcid, size);
    }

    static void RlcTxPduCb(Ptr<EventLogger> logger,
                           BearerMetadata meta,
                           uint16_t rnti,
                           uint8_t lcid,
                           uint32_t bytes)
    {
        logger->OnRlcTxPdu(meta, rnti, lcid, bytes);
    }

    static void RlcTxDropCb(Ptr<EventLogger> logger,
                            BearerMetadata meta,
                            Ptr<const Packet> packet)
    {
        logger->OnRlcTxDrop(meta, packet);
    }

    static void RlcRxPduCb(Ptr<EventLogger> logger,
                           BearerMetadata meta,
                           uint16_t rnti,
                           uint8_t lcid,
                           uint32_t bytes,
                           uint64_t delayNs)
    {
        logger->OnRlcRxPdu(meta, rnti, lcid, bytes, delayNs);
    }

    static void PdcpRxPduCb(Ptr<EventLogger> logger,
                            BearerMetadata meta,
                            uint16_t rnti,
                            uint8_t lcid,
                            uint32_t size,
                            uint64_t delayNs)
    {
        logger->OnPdcpRxPdu(meta, rnti, lcid, size, delayNs);
    }

    static void DlSchedulingCb(Ptr<EventLogger> logger,
                               uint16_t cellId,
                               NrSchedulingCallbackInfo traceInfo)
    {
        logger->OnDlScheduling(cellId, traceInfo);
    }

    static void DlHarqFeedbackCb(Ptr<EventLogger> logger,
                                 uint16_t cellId,
                                 const DlHarqInfo& harqInfo)
    {
        logger->OnDlHarqFeedback(cellId, harqInfo);
    }

    static void RxPacketTraceUeCb(Ptr<EventLogger> logger,
                                  uint32_t ueNodeId,
                                  RxPacketTraceParams params)
    {
        logger->OnRxPacketTraceUe(ueNodeId, params);
    }

    static void DlDataSinrCb(Ptr<EventLogger> logger,
                             uint32_t ueNodeId,
                             uint16_t cellId,
                             uint16_t rnti,
                             double sinrLinear,
                             uint16_t bwpId)
    {
        logger->OnDlDataSinr(ueNodeId, cellId, rnti, sinrLinear, bwpId);
    }

    static void SlotDataStatsCb(Ptr<EventLogger> logger,
                                const SfnSf& sfnSf,
                                uint32_t scheduledUe,
                                uint32_t usedReg,
                                uint32_t usedSym,
                                uint32_t availableRb,
                                uint32_t availableSym,
                                uint16_t bwpId,
                                uint16_t cellId)
    {
        logger->OnSlotDataStats(sfnSf,
                                scheduledUe,
                                usedReg,
                                usedSym,
                                availableRb,
                                availableSym,
                                bwpId,
                                cellId);
    }

    void OnAppTxWithAddresses(FlowMetadata flow,
                              Ptr<const Packet> packet,
                              const Address& srcAddress,
                              const Address& dstAddress)
    {
        if (!m_packetEnabled || !packet)
        {
            return;
        }
        uint16_t srcPort = 0;
        uint16_t dstPort = flow.dstPort;
        if (InetSocketAddress::IsMatchingType(srcAddress))
        {
            srcPort = InetSocketAddress::ConvertFrom(srcAddress).GetPort();
        }
        if (InetSocketAddress::IsMatchingType(dstAddress))
        {
            uint16_t p = InetSocketAddress::ConvertFrom(dstAddress).GetPort();
            if (p != 0)
            {
                dstPort = p;
            }
        }
        std::string seqStr;
        SeqTsHeader seqTs;
        if (packet->GetSize() >= seqTs.GetSerializedSize() && packet->PeekHeader(seqTs) > 0)
        {
            seqStr = std::to_string(seqTs.GetSeq());
        }
        WritePacketEvent("PACKET_GENERATED",
                         std::to_string(flow.flowId),
                         flow.slice,
                         std::to_string(packet->GetUid()),
                         std::to_string(flow.srcNodeId),
                         std::to_string(flow.dstNodeId),
                         srcPort > 0 ? std::to_string(srcPort) : "",
                         std::to_string(dstPort),
                         std::to_string(packet->GetSize()),
                         "APP",
                         "",
                         "",
                         "",
                         "GENERATED",
                         seqStr,
                         "EXACT_PACKET_UID");
    }

    void OnAppTxFallback(FlowMetadata flow, Ptr<const Packet> packet)
    {
        OnAppTxWithAddresses(flow, packet, Address(), Address());
    }

    void OnAppRxWithAddresses(FlowMetadata flow,
                              Ptr<const Packet> packet,
                              const Address& srcAddress,
                              const Address& dstAddress)
    {
        if (!m_packetEnabled || !packet)
        {
            return;
        }
        uint16_t srcPort = 0;
        uint16_t dstPort = flow.dstPort;
        if (InetSocketAddress::IsMatchingType(srcAddress))
        {
            srcPort = InetSocketAddress::ConvertFrom(srcAddress).GetPort();
        }
        if (InetSocketAddress::IsMatchingType(dstAddress))
        {
            uint16_t p = InetSocketAddress::ConvertFrom(dstAddress).GetPort();
            if (p != 0)
            {
                dstPort = p;
            }
        }
        std::string seqStr;
        SeqTsHeader seqTs;
        if (packet->GetSize() >= seqTs.GetSerializedSize() && packet->PeekHeader(seqTs) > 0)
        {
            seqStr = std::to_string(seqTs.GetSeq());
        }
        auto rntiIt = m_ueNodeToRnti.find(flow.dstNodeId);
        std::string rntiStr = rntiIt != m_ueNodeToRnti.end() ? std::to_string(rntiIt->second) : "";
        WritePacketEvent("PACKET_RECEIVED",
                         std::to_string(flow.flowId),
                         flow.slice,
                         std::to_string(packet->GetUid()),
                         std::to_string(flow.srcNodeId),
                         std::to_string(flow.dstNodeId),
                         srcPort > 0 ? std::to_string(srcPort) : "",
                         std::to_string(dstPort),
                         std::to_string(packet->GetSize()),
                         "APP",
                         rntiStr,
                         "",
                         "",
                         "APP_RX",
                         seqStr,
                         seqStr.empty() ? "FLOW_TUPLE" : "EXACT_SEQ_MATCH");
    }

    void OnAppRxFallback(FlowMetadata flow, Ptr<const Packet> packet)
    {
        OnAppRxWithAddresses(flow, packet, Address(), Address());
    }

    void OnIpv4Tx(uint32_t nodeId,
                  bool isRemoteHost,
                  Ptr<const Packet> packet,
                  Ptr<Ipv4> /* ipv4 */,
                  uint32_t /* interface */)
    {
        if (!m_packetEnabled || !packet)
        {
            return;
        }
        Ptr<Packet> copy = packet->Copy();
        Ipv4Header ipHdr;
        if (!copy->RemoveHeader(ipHdr) || ipHdr.GetProtocol() != 17)
        {
            return;
        }
        std::string flowIdStr;
        std::string sliceStr;
        std::string dstNodeStr;
        std::string srcPortStr;
        std::string dstPortStr;
        std::string seqStr;
        std::string status = "IP_TX";

        if (ipHdr.GetFragmentOffset() == 0 && copy->GetSize() >= 8)
        {
            UdpHeader udpHdr;
            copy->RemoveHeader(udpHdr);
            uint16_t srcPort = udpHdr.GetSourcePort();
            uint16_t dstPort = udpHdr.GetDestinationPort();
            auto it = m_ipPortToFlow.find({ipHdr.GetDestination().Get(), dstPort});
            if (it == m_ipPortToFlow.end())
            {
                return;
            }
            flowIdStr = std::to_string(it->second.flowId);
            sliceStr = it->second.slice;
            dstNodeStr = std::to_string(it->second.dstNodeId);
            srcPortStr = std::to_string(srcPort);
            dstPortStr = std::to_string(dstPort);

            SeqTsHeader seqTs;
            if (copy->GetSize() >= seqTs.GetSerializedSize() && copy->PeekHeader(seqTs) > 0)
            {
                seqStr = std::to_string(seqTs.GetSeq());
            }
        }
        else if (ipHdr.GetFragmentOffset() > 0)
        {
            auto ipIt = m_dstIpToNode.find(ipHdr.GetDestination().Get());
            if (ipIt == m_dstIpToNode.end())
            {
                return;
            }
            dstNodeStr = std::to_string(ipIt->second);
            status = "IP_TX_FRAGMENT";
        }
        else
        {
            return;
        }

        WritePacketEvent(isRemoteHost ? "PACKET_TRANSMITTED" : "PACKET_FORWARDED",
                         flowIdStr,
                         sliceStr,
                         std::to_string(packet->GetUid()),
                         std::to_string(nodeId),
                         dstNodeStr,
                         srcPortStr,
                         dstPortStr,
                         std::to_string(packet->GetSize()),
                         "IP",
                         "",
                         "",
                         "",
                         status,
                         seqStr,
                         "EXACT_PACKET_UID");
    }

    void OnIpv4Rx(uint32_t ueNodeId,
                  Ptr<const Packet> packet,
                  Ptr<Ipv4> /* ipv4 */,
                  uint32_t /* interface */)
    {
        if (!m_packetEnabled || !packet)
        {
            return;
        }
        Ptr<Packet> copy = packet->Copy();
        Ipv4Header ipHdr;
        if (!copy->RemoveHeader(ipHdr) || ipHdr.GetProtocol() != 17)
        {
            return;
        }
        if (ipHdr.GetFragmentOffset() != 0 || copy->GetSize() < 8)
        {
            return;
        }
        UdpHeader udpHdr;
        copy->RemoveHeader(udpHdr);
        uint16_t srcPort = udpHdr.GetSourcePort();
        uint16_t dstPort = udpHdr.GetDestinationPort();
        auto it = m_ipPortToFlow.find({ipHdr.GetDestination().Get(), dstPort});
        if (it == m_ipPortToFlow.end())
        {
            return;
        }
        std::string seqStr;
        SeqTsHeader seqTs;
        if (copy->GetSize() >= seqTs.GetSerializedSize() && copy->PeekHeader(seqTs) > 0)
        {
            seqStr = std::to_string(seqTs.GetSeq());
        }
        auto rntiIt = m_ueNodeToRnti.find(ueNodeId);
        std::string rntiStr = rntiIt != m_ueNodeToRnti.end() ? std::to_string(rntiIt->second) : "";
        WritePacketEvent("PACKET_RECEIVED",
                         std::to_string(it->second.flowId),
                         it->second.slice,
                         std::to_string(packet->GetUid()),
                         std::to_string(it->second.srcNodeId),
                         std::to_string(ueNodeId),
                         std::to_string(srcPort),
                         std::to_string(dstPort),
                         std::to_string(packet->GetSize()),
                         "IP",
                         rntiStr,
                         "",
                         "",
                         "IP_RX",
                         seqStr,
                         seqStr.empty() ? "EXACT_PACKET_UID" : "EXACT_SEQ_MATCH");
    }

    void OnIpv4Drop(uint32_t nodeId,
                    const Ipv4Header& ipHdr,
                    Ptr<const Packet> packet,
                    Ipv4L3Protocol::DropReason reason,
                    Ptr<Ipv4> /* ipv4 */,
                    uint32_t /* interface */)
    {
        if (!m_packetEnabled || !packet || ipHdr.GetProtocol() != 17)
        {
            return;
        }
        std::string flowIdStr;
        std::string sliceStr;
        std::string dstNodeStr;
        std::string srcPortStr;
        std::string dstPortStr;
        std::string seqStr;

        if (ipHdr.GetFragmentOffset() == 0 && packet->GetSize() >= 8)
        {
            Ptr<Packet> copy = packet->Copy();
            UdpHeader udpHdr;
            copy->RemoveHeader(udpHdr);
            uint16_t dstPort = udpHdr.GetDestinationPort();
            auto it = m_ipPortToFlow.find({ipHdr.GetDestination().Get(), dstPort});
            if (it != m_ipPortToFlow.end())
            {
                flowIdStr = std::to_string(it->second.flowId);
                sliceStr = it->second.slice;
                dstNodeStr = std::to_string(it->second.dstNodeId);
            }
            srcPortStr = std::to_string(udpHdr.GetSourcePort());
            dstPortStr = std::to_string(dstPort);
            SeqTsHeader seqTs;
            if (copy->GetSize() >= seqTs.GetSerializedSize() && copy->PeekHeader(seqTs) > 0)
            {
                seqStr = std::to_string(seqTs.GetSeq());
            }
        }
        WritePacketEvent("PACKET_DROPPED",
                         flowIdStr,
                         sliceStr,
                         std::to_string(packet->GetUid()),
                         std::to_string(nodeId),
                         dstNodeStr,
                         srcPortStr,
                         dstPortStr,
                         std::to_string(packet->GetSize()),
                         "IP",
                         "",
                         "",
                         "",
                         "IP_DROP_" + std::to_string(static_cast<int>(reason)),
                         seqStr,
                         "EXACT_PACKET_UID");
    }

    void ConnectBearerTraces()
    {
        if (!m_gnbDev || (!m_packetEnabled && !m_schedulerEnabled && !m_radioEnabled))
        {
            return;
        }
        for (const auto& flow : m_flows)
        {
            m_dstIpToNode[flow.dstIp.Get()] = flow.dstNodeId;
        }

        Ptr<NrGnbRrc> gnbRrc = m_gnbDev->GetRrc();
        for (const auto& ueEntry : m_ueEntries)
        {
            if (!ueEntry.ueDev || !ueEntry.ueDev->GetRrc())
            {
                continue;
            }
            uint16_t rnti = ueEntry.ueDev->GetRrc()->GetRnti();
            if (rnti == 0)
            {
                continue;
            }
            m_ueNodeToRnti[ueEntry.nodeId] = rnti;
            auto uniqueIt = m_ueNodeUniqueFlow.find(ueEntry.nodeId);
            if (uniqueIt != m_ueNodeUniqueFlow.end())
            {
                m_rntiToUniqueFlow[rnti] = uniqueIt->second;
            }
            auto cntIt = m_ueNodeFlowCounts.find(ueEntry.nodeId);
            if (cntIt != m_ueNodeFlowCounts.end())
            {
                m_rntiToFlowCount[rnti] = cntIt->second;
            }

            if (!m_packetEnabled)
            {
                continue;
            }

            // Connect gNB-side PDCP/RLC traces per DataRadioBearer for this UE.
            if (gnbRrc)
            {
                Ptr<NrUeManager> ueMgr = gnbRrc->GetUeManager(rnti);
                ObjectPtrContainerValue drbMap;
                if (ueMgr && ueMgr->GetAttributeFailSafe("DataRadioBearerMap", drbMap))
                {
                    for (auto it = drbMap.Begin(); it != drbMap.End(); ++it)
                    {
                        Ptr<NrDataRadioBearerInfo> drb =
                            DynamicCast<NrDataRadioBearerInfo>(it->second);
                        if (!drb)
                        {
                            continue;
                        }
                        BearerMetadata meta = BuildBearerMeta(rnti, ueEntry.nodeId, drb);
                        m_bearers.push_back(meta);
                        m_bearerMap[{rnti, meta.lcid}] = meta;

                        if (drb->m_pdcp)
                        {
                            drb->m_pdcp->TraceConnectWithoutContext(
                                "TxPDU",
                                MakeBoundCallback(&EventLogger::PdcpTxPduCb,
                                                  Ptr<EventLogger>(this),
                                                  meta));
                        }
                        if (drb->m_rlc)
                        {
                            drb->m_rlc->TraceConnectWithoutContext(
                                "TxPDU",
                                MakeBoundCallback(&EventLogger::RlcTxPduCb,
                                                  Ptr<EventLogger>(this),
                                                  meta));
                            drb->m_rlc->TraceConnectWithoutContext(
                                "TxDrop",
                                MakeBoundCallback(&EventLogger::RlcTxDropCb,
                                                  Ptr<EventLogger>(this),
                                                  meta));
                        }
                    }
                }
            }

            // Connect UE-side PDCP/RLC RX traces.
            Ptr<NrUeRrc> ueRrc = ueEntry.ueDev->GetRrc();
            ObjectPtrContainerValue ueDrbMap;
            if (ueRrc && ueRrc->GetAttributeFailSafe("DataRadioBearerMap", ueDrbMap))
            {
                for (auto it = ueDrbMap.Begin(); it != ueDrbMap.End(); ++it)
                {
                    Ptr<NrDataRadioBearerInfo> drb = DynamicCast<NrDataRadioBearerInfo>(it->second);
                    if (!drb)
                    {
                        continue;
                    }
                    BearerMetadata meta = ResolveBearerMeta(rnti, ueEntry.nodeId, drb);
                    if (drb->m_rlc)
                    {
                        drb->m_rlc->TraceConnectWithoutContext(
                            "RxPDU",
                            MakeBoundCallback(&EventLogger::RlcRxPduCb,
                                              Ptr<EventLogger>(this),
                                              meta));
                    }
                    if (drb->m_pdcp)
                    {
                        drb->m_pdcp->TraceConnectWithoutContext(
                            "RxPDU",
                            MakeBoundCallback(&EventLogger::PdcpRxPduCb,
                                              Ptr<EventLogger>(this),
                                              meta));
                    }
                }
            }
        }
    }

    void OnPdcpTxPdu(BearerMetadata meta, uint16_t rnti, uint8_t lcid, uint32_t size)
    {
        if (!m_packetEnabled)
        {
            return;
        }
        WritePacketEvent("PACKET_ENQUEUED",
                         meta.flowId > 0 ? std::to_string(meta.flowId) : "",
                         meta.slice,
                         "",
                         std::to_string(m_gnbNodeId),
                         std::to_string(meta.ueNodeId),
                         "",
                         PortForSlice(meta.slice),
                         std::to_string(size),
                         "PDCP",
                         std::to_string(rnti),
                         std::to_string(static_cast<uint32_t>(lcid)),
                         "",
                         "PDCP_TO_RLC",
                         "",
                         "RNTI_LCID_MAPPED");
    }

    void OnRlcTxPdu(BearerMetadata meta, uint16_t rnti, uint8_t lcid, uint32_t bytes)
    {
        if (!m_packetEnabled)
        {
            return;
        }
        WritePacketEvent("PACKET_DEQUEUED",
                         meta.flowId > 0 ? std::to_string(meta.flowId) : "",
                         meta.slice,
                         "",
                         std::to_string(m_gnbNodeId),
                         std::to_string(meta.ueNodeId),
                         "",
                         PortForSlice(meta.slice),
                         std::to_string(bytes),
                         "RLC",
                         std::to_string(rnti),
                         std::to_string(static_cast<uint32_t>(lcid)),
                         "",
                         "RLC_TO_MAC",
                         "",
                         "RNTI_LCID_MAPPED");
    }

    void OnRlcTxDrop(BearerMetadata meta, Ptr<const Packet> packet)
    {
        if (!m_packetEnabled || !packet)
        {
            return;
        }
        WritePacketEvent("PACKET_DROPPED",
                         meta.flowId > 0 ? std::to_string(meta.flowId) : "",
                         meta.slice,
                         std::to_string(packet->GetUid()),
                         std::to_string(m_gnbNodeId),
                         std::to_string(meta.ueNodeId),
                         "",
                         PortForSlice(meta.slice),
                         std::to_string(packet->GetSize()),
                         "RLC",
                         std::to_string(meta.rnti),
                         std::to_string(static_cast<uint32_t>(meta.lcid)),
                         "",
                         "RLC_TX_DROP",
                         "",
                         "RNTI_LCID_MAPPED");
    }

    void OnRlcRxPdu(BearerMetadata meta,
                    uint16_t rnti,
                    uint8_t lcid,
                    uint32_t bytes,
                    uint64_t /* delayNs */)
    {
        if (!m_packetEnabled)
        {
            return;
        }
        WritePacketEvent("PACKET_RECEIVED",
                         meta.flowId > 0 ? std::to_string(meta.flowId) : "",
                         meta.slice,
                         "",
                         std::to_string(m_gnbNodeId),
                         std::to_string(meta.ueNodeId),
                         "",
                         PortForSlice(meta.slice),
                         std::to_string(bytes),
                         "RLC",
                         std::to_string(rnti),
                         std::to_string(static_cast<uint32_t>(lcid)),
                         "",
                         "RLC_RX_PDU",
                         "",
                         "RNTI_LCID_MAPPED");
    }

    void OnPdcpRxPdu(BearerMetadata meta,
                     uint16_t rnti,
                     uint8_t lcid,
                     uint32_t size,
                     uint64_t /* delayNs */)
    {
        if (!m_packetEnabled)
        {
            return;
        }
        WritePacketEvent("PACKET_RECEIVED",
                         meta.flowId > 0 ? std::to_string(meta.flowId) : "",
                         meta.slice,
                         "",
                         std::to_string(m_gnbNodeId),
                         std::to_string(meta.ueNodeId),
                         "",
                         PortForSlice(meta.slice),
                         std::to_string(size),
                         "PDCP",
                         std::to_string(rnti),
                         std::to_string(static_cast<uint32_t>(lcid)),
                         "",
                         "PDCP_RX_PDU",
                         "",
                         "RNTI_LCID_MAPPED");
    }

    void OnDlScheduling(uint16_t cellId, const NrSchedulingCallbackInfo& traceInfo)
    {
        if (!m_schedulerEnabled || !m_schedulerFile.is_open())
        {
            return;
        }
        std::string flowIdStr;
        std::string sliceStr;
        std::string associationType = "UNMAPPED_RNTI";

        auto uniqueIt = m_rntiToUniqueFlow.find(traceInfo.m_rnti);
        if (uniqueIt != m_rntiToUniqueFlow.end())
        {
            flowIdStr = std::to_string(uniqueIt->second.flowId);
            sliceStr = uniqueIt->second.slice;
            associationType = "UNIQUE_RNTI_FLOW";
        }
        else
        {
            auto cntIt = m_rntiToFlowCount.find(traceInfo.m_rnti);
            if (cntIt != m_rntiToFlowCount.end() && cntIt->second > 1)
            {
                associationType = "SHARED_RNTI_MULTI_FLOW";
            }
        }

        std::string decisionType = traceInfo.m_ndi == 1 ? "DL_NEW_TX" : "DL_RETX";
        m_schedulerFile << Simulator::Now().GetNanoSeconds() << ',' << m_nextSchedulerEventId++
                        << ',' << cellId << ',' << static_cast<uint32_t>(traceInfo.m_bwpId) << ','
                        << traceInfo.m_frameNum << ','
                        << static_cast<uint32_t>(traceInfo.m_subframeNum) << ','
                        << traceInfo.m_slotNum << ',' << static_cast<uint32_t>(traceInfo.m_symStart)
                        << ',' << static_cast<uint32_t>(traceInfo.m_numSym) << ','
                        << traceInfo.m_rnti << ',' << /* lcid not exposed */ "" << ','
                        << EscapeCsv(flowIdStr) << ',' << EscapeCsv(sliceStr) << ','
                        << /* allocated_rbs not exposed in NrSchedulingCallbackInfo */ "" << ','
                        << EscapeCsv(decisionType) << ',' << traceInfo.m_tbSize << ','
                        << static_cast<uint32_t>(traceInfo.m_mcs) << ','
                        << static_cast<uint32_t>(traceInfo.m_harqId) << ','
                        << static_cast<uint32_t>(traceInfo.m_ndi) << ','
                        << static_cast<uint32_t>(traceInfo.m_rv) << ','
                        << EscapeCsv(associationType) << '\n';
    }

    void OnDlHarqFeedback(uint16_t cellId, const DlHarqInfo& harqInfo)
    {
        if (!m_radioEnabled || !m_radioFile.is_open())
        {
            return;
        }
        std::string bwpStr = harqInfo.m_bwpIndex != UINT8_MAX
                                 ? std::to_string(static_cast<uint32_t>(harqInfo.m_bwpIndex))
                                 : "";
        std::string status = harqInfo.IsReceivedOk() ? "ACK" : "NACK";
        WriteRadioEvent("HARQ_EVENT",
                        std::to_string(m_gnbNodeId),
                        std::to_string(cellId),
                        std::to_string(harqInfo.m_rnti),
                        bwpStr,
                        "",
                        "",
                        "",
                        "",
                        "",
                        status,
                        "",
                        "",
                        "",
                        "",
                        "",
                        "",
                        "",
                        "",
                        std::to_string(static_cast<uint32_t>(harqInfo.m_harqProcessId)));
    }

    void OnRxPacketTraceUe(uint32_t ueNodeId, const RxPacketTraceParams& params)
    {
        if (!m_radioEnabled || !m_radioFile.is_open())
        {
            return;
        }
        std::string sinrDbStr;
        if (params.m_sinr > 0.0)
        {
            std::ostringstream oss;
            oss << std::fixed << std::setprecision(4) << (10.0 * std::log10(params.m_sinr));
            sinrDbStr = oss.str();
        }
        std::ostringstream tblerOss;
        tblerOss << std::fixed << std::setprecision(6) << params.m_tbler;

        WriteRadioEvent(params.m_corrupt ? "PHY_ERROR" : "PHY_RX",
                        std::to_string(ueNodeId),
                        std::to_string(params.m_cellId),
                        std::to_string(params.m_rnti),
                        std::to_string(static_cast<uint32_t>(params.m_bwpId)),
                        "",
                        std::to_string(params.m_rbAssignedNum),
                        std::to_string(static_cast<uint32_t>(params.m_mcs)),
                        sinrDbStr,
                        "",
                        params.m_corrupt ? "CORRUPT" : "OK",
                        std::to_string(params.m_frameNum),
                        std::to_string(static_cast<uint32_t>(params.m_subframeNum)),
                        std::to_string(params.m_slotNum),
                        std::to_string(static_cast<uint32_t>(params.m_symStart)),
                        std::to_string(static_cast<uint32_t>(params.m_numSym)),
                        std::to_string(params.m_tbSize),
                        std::to_string(static_cast<uint32_t>(params.m_cqi)),
                        tblerOss.str(),
                        std::to_string(static_cast<uint32_t>(params.m_harqProcessId)));
    }

    void OnDlDataSinr(uint32_t ueNodeId,
                      uint16_t cellId,
                      uint16_t rnti,
                      double sinrLinear,
                      uint16_t bwpId)
    {
        if (!m_radioEnabled || !m_radioFile.is_open())
        {
            return;
        }
        std::string sinrDbStr;
        if (sinrLinear > 0.0)
        {
            std::ostringstream oss;
            oss << std::fixed << std::setprecision(4) << (10.0 * std::log10(sinrLinear));
            sinrDbStr = oss.str();
        }
        WriteRadioEvent("PHY_SINR",
                        std::to_string(ueNodeId),
                        std::to_string(cellId),
                        std::to_string(rnti),
                        std::to_string(bwpId),
                        "",
                        "",
                        "",
                        sinrDbStr,
                        "",
                        "DL_DATA_SINR",
                        "",
                        "",
                        "",
                        "",
                        "",
                        "",
                        "",
                        "",
                        "");
    }

    void OnSlotDataStats(const SfnSf& sfnSf,
                         uint32_t scheduledUe,
                         uint32_t usedReg,
                         uint32_t usedSym,
                         uint32_t availableRb,
                         uint32_t availableSym,
                         uint16_t bwpId,
                         uint16_t cellId)
    {
        if (!m_radioEnabled || !m_radioFile.is_open() || scheduledUe == 0)
        {
            return;
        }
        std::ostringstream statusOss;
        statusOss << "SCHED_UE=" << scheduledUe << ";USED_REG=" << usedReg
                  << ";USED_SYM=" << usedSym << ";AVAIL_RB=" << availableRb
                  << ";AVAIL_SYM=" << availableSym;
        WriteRadioEvent("SLOT_STATS",
                        std::to_string(m_gnbNodeId),
                        std::to_string(cellId),
                        "",
                        std::to_string(bwpId),
                        "",
                        "",
                        "",
                        "",
                        "",
                        statusOss.str(),
                        std::to_string(sfnSf.GetFrame()),
                        std::to_string(static_cast<uint32_t>(sfnSf.GetSubframe())),
                        std::to_string(static_cast<uint32_t>(sfnSf.GetSlot())),
                        "",
                        std::to_string(usedSym),
                        "",
                        "",
                        "",
                        "");
    }

    void WriteMetadata(const std::string& experimentId,
                       const std::string& schedulerType,
                       bool enableOfdma,
                       bool enableQoSLcScheduler,
                       Time simTime,
                       Time udpAppStartTime,
                       uint16_t numerology,
                       double centralFrequency,
                       double bandwidth,
                       double totalTxPower,
                       uint32_t seed,
                       uint64_t runNumber)
    {
        if (!m_packetEnabled && !m_schedulerEnabled && !m_radioEnabled)
        {
            return;
        }
        std::ofstream meta(m_metadataPath, std::ofstream::out | std::ofstream::trunc);
        if (!meta.is_open())
        {
            return;
        }
        meta << "{\n";
        meta << "  \"experiment_id\": \"" << EscapeJson(experimentId) << "\",\n";
        meta << "  \"scheduler_type\": \"" << EscapeJson(schedulerType) << "\",\n";
        meta << "  \"mac_duplex_mode\": \"" << (enableOfdma ? "Ofdma" : "Tdma") << "\",\n";
        meta << "  \"qos_lc_scheduler_enabled\": " << (enableQoSLcScheduler ? "true" : "false")
             << ",\n";
        meta << "  \"qos_configuration\": \""
             << (enableQoSLcScheduler ? "NrMacSchedulerLcQos" : "NrMacSchedulerLcRR") << "\",\n";
        meta << "  \"simulation_duration_s\": " << std::fixed << std::setprecision(6)
             << simTime.GetSeconds() << ",\n";
        meta << "  \"app_start_time_s\": " << udpAppStartTime.GetSeconds() << ",\n";
        meta << "  \"ns3_version\": \"3.49\",\n";
        meta << "  \"fiveg_lena_version\": \"5.3\",\n";
        meta << "  \"numerology\": " << numerology << ",\n";
        meta << "  \"central_frequency_hz\": " << std::setprecision(1) << centralFrequency << ",\n";
        meta << "  \"bandwidth_hz\": " << bandwidth << ",\n";
        meta << "  \"tx_power_dbm\": " << std::setprecision(2) << totalTxPower << ",\n";
        meta << "  \"rng_seed\": " << seed << ",\n";
        meta << "  \"rng_run\": " << runNumber << ",\n";
        meta << "  \"traffic_profiles\": [\n";
        for (size_t i = 0; i < m_flows.size(); ++i)
        {
            const auto& f = m_flows[i];
            meta << "    {\n";
            meta << "      \"flow_id\": " << f.flowId << ",\n";
            meta << "      \"slice\": \"" << EscapeJson(f.slice) << "\",\n";
            meta << "      \"five_qi\": " << f.fiveQi << ",\n";
            meta << "      \"source_node\": " << f.srcNodeId << ",\n";
            meta << "      \"destination_node\": " << f.dstNodeId << ",\n";
            meta << "      \"destination_port\": " << f.dstPort << ",\n";
            meta << "      \"packet_size_bytes\": " << f.packetSizeBytes << ",\n";
            meta << "      \"interval_ms\": " << std::setprecision(3) << f.intervalMs << "\n";
            meta << "    }" << (i + 1 < m_flows.size() ? "," : "") << "\n";
        }
        meta << "  ],\n";
        meta << "  \"rnti_bearer_mappings\": [\n";
        for (size_t i = 0; i < m_bearers.size(); ++i)
        {
            const auto& b = m_bearers[i];
            meta << "    {\"rnti\": " << b.rnti
                 << ", \"lcid\": " << static_cast<uint32_t>(b.lcid)
                 << ", \"ue_node_id\": " << b.ueNodeId
                 << ", \"flow_id\": " << b.flowId
                 << ", \"slice\": \"" << EscapeJson(b.slice) << "\""
                 << ", \"five_qi\": " << b.fiveQi << "}"
                 << (i + 1 < m_bearers.size() ? "," : "") << "\n";
        }
        meta << "  ],\n";
        meta << "  \"output_files\": {\n";
        meta << "    \"aggregate_metrics\": \"slice_metrics.csv\"";
        if (m_packetEnabled)
        {
            meta << ",\n    \"packet_events\": \"packet_events.csv\"";
        }
        if (m_schedulerEnabled)
        {
            meta << ",\n    \"scheduler_events\": \"scheduler_events.csv\"";
        }
        if (m_radioEnabled)
        {
            meta << ",\n    \"radio_events\": \"radio_events.csv\"";
        }
        meta << "\n  },\n";
        meta << "  \"packet_events_emitted\": " << (m_nextEventId - 1) << ",\n";
        meta << "  \"scheduler_events_emitted\": " << (m_nextSchedulerEventId - 1) << ",\n";
        meta << "  \"radio_events_emitted\": " << (m_nextRadioEventId - 1) << "\n";
        meta << "}\n";
        meta.flush();
        meta.close();
    }

  private:
    struct UeEntry
    {
        uint32_t nodeId{0};
        Ptr<NrUeNetDevice> ueDev;
    };

    BearerMetadata BuildBearerMeta(uint16_t rnti,
                                   uint32_t ueNodeId,
                                   Ptr<NrDataRadioBearerInfo> drb) const
    {
        BearerMetadata meta;
        meta.rnti = rnti;
        meta.lcid = drb->m_logicalChannelIdentity;
        meta.ueNodeId = ueNodeId;
        meta.fiveQi = static_cast<uint16_t>(drb->m_qosFlow.fiveQi);

        if (meta.fiveQi == 80)
        {
            meta.slice = "eMBB";
            meta.flowId = FlowIdForSlice("eMBB", ueNodeId);
        }
        else if (meta.fiveQi == 70)
        {
            meta.slice = "mMTC";
            meta.flowId = FlowIdForSlice("mMTC", ueNodeId);
        }
        else if (meta.fiveQi == 82)
        {
            meta.slice = "URLLC";
            meta.flowId = FlowIdForSlice("URLLC", ueNodeId);
        }
        else
        {
            meta.slice = "DefaultBearer";
            meta.flowId = 0;
        }
        return meta;
    }

    BearerMetadata ResolveBearerMeta(uint16_t rnti,
                                     uint32_t ueNodeId,
                                     Ptr<NrDataRadioBearerInfo> drb) const
    {
        auto it = m_bearerMap.find({rnti, drb->m_logicalChannelIdentity});
        if (it != m_bearerMap.end())
        {
            return it->second;
        }
        return BuildBearerMeta(rnti, ueNodeId, drb);
    }

    uint32_t FlowIdForSlice(const std::string& slice, uint32_t ueNodeId) const
    {
        for (const auto& f : m_flows)
        {
            if (f.slice == slice && f.dstNodeId == ueNodeId)
            {
                return f.flowId;
            }
        }
        return 0;
    }

    std::string PortForSlice(const std::string& slice) const
    {
        if (slice == "eMBB")
        {
            return "1234";
        }
        if (slice == "mMTC")
        {
            return "1235";
        }
        if (slice == "URLLC")
        {
            return "1236";
        }
        return "";
    }

    static std::string EscapeCsv(const std::string& val)
    {
        if (val.find_first_of(",\"\n\r") == std::string::npos)
        {
            return val;
        }
        std::string out = "\"";
        for (char c : val)
        {
            if (c == '"')
            {
                out += "\"\"";
            }
            else
            {
                out += c;
            }
        }
        out += "\"";
        return out;
    }

    static std::string EscapeJson(const std::string& val)
    {
        std::string out;
        for (char c : val)
        {
            if (c == '"' || c == '\\')
            {
                out += '\\';
                out += c;
            }
            else if (c == '\n')
            {
                out += "\\n";
            }
            else
            {
                out += c;
            }
        }
        return out;
    }

    void WritePacketEvent(const std::string& eventType,
                          const std::string& flowId,
                          const std::string& slice,
                          const std::string& packetId,
                          const std::string& sourceNode,
                          const std::string& destinationNode,
                          const std::string& sourcePort,
                          const std::string& destinationPort,
                          const std::string& packetSizeBytes,
                          const std::string& layer,
                          const std::string& rnti,
                          const std::string& lcid,
                          const std::string& bwp,
                          const std::string& status,
                          const std::string& seqNum,
                          const std::string& correlationConfidence)
    {
        if (!m_packetFile.is_open())
        {
            return;
        }
        m_packetFile << Simulator::Now().GetNanoSeconds() << ',' << m_nextEventId++ << ','
                     << EscapeCsv(eventType) << ',' << EscapeCsv(flowId) << ','
                     << EscapeCsv(slice) << ',' << EscapeCsv(packetId) << ','
                     << EscapeCsv(sourceNode) << ',' << EscapeCsv(destinationNode) << ','
                     << EscapeCsv(sourcePort) << ',' << EscapeCsv(destinationPort) << ','
                     << EscapeCsv(packetSizeBytes) << ',' << EscapeCsv(layer) << ','
                     << EscapeCsv(rnti) << ',' << EscapeCsv(lcid) << ',' << EscapeCsv(bwp) << ','
                     << EscapeCsv(status) << ',' << EscapeCsv(seqNum) << ','
                     << EscapeCsv(correlationConfidence) << '\n';
    }

    void WriteRadioEvent(const std::string& eventType,
                         const std::string& nodeId,
                         const std::string& cellId,
                         const std::string& rnti,
                         const std::string& bwp,
                         const std::string& packetId,
                         const std::string& allocatedRbs,
                         const std::string& mcs,
                         const std::string& sinrDb,
                         const std::string& txPowerDbm,
                         const std::string& status,
                         const std::string& frame,
                         const std::string& subframe,
                         const std::string& slot,
                         const std::string& symbolStart,
                         const std::string& symbolCount,
                         const std::string& tbSizeBytes,
                         const std::string& cqi,
                         const std::string& tbler,
                         const std::string& harqId)
    {
        if (!m_radioFile.is_open())
        {
            return;
        }
        m_radioFile << Simulator::Now().GetNanoSeconds() << ',' << m_nextRadioEventId++ << ','
                    << EscapeCsv(eventType) << ',' << EscapeCsv(nodeId) << ','
                    << EscapeCsv(cellId) << ',' << EscapeCsv(rnti) << ',' << EscapeCsv(bwp) << ','
                    << EscapeCsv(packetId) << ',' << EscapeCsv(allocatedRbs) << ','
                    << EscapeCsv(mcs) << ',' << EscapeCsv(sinrDb) << ',' << EscapeCsv(txPowerDbm)
                    << ',' << EscapeCsv(status) << ',' << EscapeCsv(frame) << ','
                    << EscapeCsv(subframe) << ',' << EscapeCsv(slot) << ','
                    << EscapeCsv(symbolStart) << ',' << EscapeCsv(symbolCount) << ','
                    << EscapeCsv(tbSizeBytes) << ',' << EscapeCsv(cqi) << ','
                    << EscapeCsv(tbler) << ',' << EscapeCsv(harqId) << '\n';
    }

    bool m_packetEnabled{false};
    bool m_schedulerEnabled{false};
    bool m_radioEnabled{false};
    std::string m_packetEventsPath;
    std::string m_schedulerEventsPath;
    std::string m_radioEventsPath;
    std::string m_metadataPath;
    std::ofstream m_packetFile;
    std::ofstream m_schedulerFile;
    std::ofstream m_radioFile;
    uint64_t m_nextEventId{1};
    uint64_t m_nextSchedulerEventId{1};
    uint64_t m_nextRadioEventId{1};
    uint32_t m_gnbNodeId{0};
    Ptr<NrGnbNetDevice> m_gnbDev;

    std::vector<FlowMetadata> m_flows;
    std::vector<UeEntry> m_ueEntries;
    std::vector<BearerMetadata> m_bearers;
    std::map<std::pair<uint32_t, uint16_t>, FlowMetadata> m_ipPortToFlow;
    std::map<uint32_t, uint32_t> m_dstIpToNode;
    std::map<uint32_t, uint16_t> m_ueNodeToRnti;
    std::map<uint32_t, uint32_t> m_ueNodeFlowCounts;
    std::map<uint32_t, FlowMetadata> m_ueNodeUniqueFlow;
    std::map<uint16_t, FlowMetadata> m_rntiToUniqueFlow;
    std::map<uint16_t, uint32_t> m_rntiToFlowCount;
    std::map<std::pair<uint16_t, uint8_t>, BearerMetadata> m_bearerMap;
};

} // namespace

int
main(int argc, char* argv[])
{
    /*
     * Variables that represent the parameters we will accept as input by the
     * command line. Each of them is initialized with a default value, and
     * possibly overridden below when command-line arguments are parsed.
     */
    // Scenario parameters (that we will use inside this script):
    uint16_t gNbNum = 1;
    uint16_t ueNumPergNb = 2;
    bool logging = false;

    // Simulation parameters. Please don't use double to indicate seconds; use
    // ns-3 Time values which use integers to avoid portability issues.
    Time simTime = MilliSeconds(1000);
    Time udpAppStartTime = MilliSeconds(400);

    // NR parameters. We will take the input from the command line, and then we
    // will pass them inside the NR module.
    uint16_t numerology = 0;
    double centralFrequency = 4e9;
    double bandwidth = 10e6;
    double totalTxPower = 43;

    bool enableOfdma = false;
    std::string schedulerType = "PF";
    bool enableQoSLcScheduler = false;

    uint8_t priorityTrafficScenario = 0; // default is saturation
    uint32_t embbRatePps = 1000;
    uint16_t mcsTable = 2;

    bool enablePdcpDiscarding = false;
    uint32_t discardTimerMs = 0;

    bool enableNrHelperTraces = false;
    bool enableQosTrafficTraces = true;
    bool enablePacketEvents = true;
    bool enableSchedulerEvents = true;
    bool enableRadioEvents = true;
    // Where we will store the output files.
    std::string simTag = "default";
    std::string experimentId = "";
    std::string outputDir = "./";

    /*
     * From here, we instruct the ns3::CommandLine class of all the input parameters
     * that we may accept as input, as well as their description, and the storage
     * variable.
     */
    CommandLine cmd;

    cmd.AddValue("gNbNum", "The number of gNbs in multiple-ue topology", gNbNum);
    cmd.AddValue("ueNumPergNb", "The number of UE per gNb in multiple-ue topology", ueNumPergNb);
    cmd.AddValue("logging", "Enable logging", logging);
    cmd.AddValue("priorityTrafficScenario",
                 "The traffic scenario for the case of priority. Can be 0: saturation"
                 "or 1: medium-load",
                 priorityTrafficScenario);
    cmd.AddValue("embbRatePps",
             "eMBB packet generation rate in packets per second",
             embbRatePps);
    cmd.AddValue("simTime", "Simulation time", simTime);
    cmd.AddValue("numerology", "The numerology to be used", numerology);
    cmd.AddValue("centralFrequency", "The system frequency to be used", centralFrequency);
    cmd.AddValue("bandwidth", "The system bandwidth to be used", bandwidth);
    cmd.AddValue("totalTxPower",
                 "total tx power that will be proportionally assigned to"
                 " bands, CCs and bandwidth parts depending on each BWP bandwidth ",
                 totalTxPower);
    cmd.AddValue("simTag",
                 "tag to be appended to output filenames to distinguish simulation campaigns",
                 simTag);
    cmd.AddValue("outputDir", "directory where to store simulation results", outputDir);
    cmd.AddValue("enableOfdma",
                 "If set to true it enables Ofdma scheduler. Default value is false (Tdma)",
                 enableOfdma);
    cmd.AddValue("schedulerType",
                 "PF: Proportional Fair (default), RR: Round-Robin, Qos",
                 schedulerType);
    cmd.AddValue("enableQoSLcScheduler",
                 "If set to true, it enables the QoS LC scheduler. Default is RR (false)",
                 enableQoSLcScheduler);
    cmd.AddValue("enableNrHelperTraces",
                 "If true, it enables the generation of the NrHelper traces, otherwise"
                 "NrHelper traces will not be generated. Default value is false",
                 enableNrHelperTraces);
    cmd.AddValue("enableQosTrafficTraces",
                 "If true, it enables the generation of the the Delay and Throughput"
                 "traces, otherwise these traces will not be generated. Default value is true",
                 enableQosTrafficTraces);
    cmd.AddValue("enablePdcpDiscarding",
                 "Whether to enable PDCP TX discarding",
                 enablePdcpDiscarding);
    cmd.AddValue("discardTimerMs",
                 "Discard timer value in milliseconds to use for all the flows",
                 discardTimerMs);
    cmd.AddValue("enablePacketEvents",
                 "If true, export structured packet_events.csv and experiment_metadata.json",
                 enablePacketEvents);
    cmd.AddValue("enableSchedulerEvents",
                 "If true, export structured scheduler_events.csv",
                 enableSchedulerEvents);
    cmd.AddValue("enableRadioEvents",
                 "If true, export structured radio_events.csv",
                 enableRadioEvents);
    cmd.AddValue("experimentId",
                 "Explicit experiment identifier stored in experiment_metadata.json",
                 experimentId);

    cmd.Parse(argc, argv);

    // enable logging or not
    if (logging)
    {
        auto logLevel1 =
            (LogLevel)(LOG_PREFIX_FUNC | LOG_PREFIX_TIME | LOG_PREFIX_NODE | LOG_LEVEL_INFO);
        LogComponentEnable("NrMacSchedulerNs3", logLevel1);
        LogComponentEnable("NrMacSchedulerTdma", logLevel1);
    }

    Config::SetDefault("ns3::NrRlcUm::MaxTxBufferSize", UintegerValue(999999999));
    Config::SetDefault("ns3::NrRlcUm::EnablePdcpDiscarding", BooleanValue(enablePdcpDiscarding));
    Config::SetDefault("ns3::NrRlcUm::DiscardTimerMs", UintegerValue(discardTimerMs));

    /*
     * Create the scenario. In our examples, we heavily use helpers that setup
     * the gnbs and ue following a pre-defined pattern. Please have a look at the
     * GridScenarioHelper documentation to see how the nodes will be distributed.
     */
    GridScenarioHelper gridScenario;
    gridScenario.SetRows(1);
    gridScenario.SetColumns(gNbNum);
    gridScenario.SetHorizontalBsDistance(5.0);
    gridScenario.SetVerticalBsDistance(5.0);
    gridScenario.SetBsHeight(1.5);
    gridScenario.SetUtHeight(1.5);
    // must be set before BS number
    gridScenario.SetSectorization(GridScenarioHelper::SINGLE);
    gridScenario.SetBsNumber(gNbNum);
    gridScenario.SetUtNumber(ueNumPergNb * gNbNum);
    gridScenario.SetScenarioHeight(3); // Create a 3x3 scenario where the UE will
    gridScenario.SetScenarioLength(3); // be distributed.
    gridScenario.CreateScenario();

    uint32_t udpPacketSize1;
    uint32_t udpPacketSize2;
    uint32_t lambda1 = embbRatePps;
uint32_t lambda2 = 1000;

    if (priorityTrafficScenario == 0) // saturation
    {
        udpPacketSize1 = 3000;
        udpPacketSize2 = 3000;
    }
    else if (priorityTrafficScenario == 1) // medium-load
    {
        udpPacketSize1 = 3000;
        udpPacketSize2 = 1252;
    }
    else
    {
        NS_ABORT_MSG("The priorityTrafficScenario chosen is not correct. "
                     "Please choose among 0: saturation and 1: medium-load");
    }

    /*
     * Create two different NodeContainer for the different traffic type.
     * In ueLowLat we will put the UEs that will receive low-latency traffic,
     * while in ueVoice we will put the UEs that will receive the voice traffic.
     */
    NodeContainer ue1flowContainer;
    NodeContainer ue2flowsContainer;

    for (uint32_t j = 0; j < gridScenario.GetUserTerminals().GetN(); ++j)
    {
        Ptr<Node> ue = gridScenario.GetUserTerminals().Get(j);

        j % 2 == 0 ? ue1flowContainer.Add(ue) : ue2flowsContainer.Add(ue);
    }

    if (priorityTrafficScenario == 1)
{
    lambda1 = embbRatePps / ue1flowContainer.GetN();
    lambda2 = 1000 / ue2flowsContainer.GetN();
}

    // setup the nr simulation
    Ptr<NrPointToPointEpcHelper> nrEpcHelper = CreateObject<NrPointToPointEpcHelper>();
    Ptr<IdealBeamformingHelper> idealBeamformingHelper = CreateObject<IdealBeamformingHelper>();
    Ptr<NrHelper> nrHelper = CreateObject<NrHelper>();

    // Put the pointers inside nrHelper
    nrHelper->SetBeamformingHelper(idealBeamformingHelper);
    nrHelper->SetEpcHelper(nrEpcHelper);
    nrEpcHelper->SetAttribute("S1uLinkDelay", TimeValue(MilliSeconds(0)));

    std::stringstream scheduler;
    std::string subType;

    subType = !enableOfdma ? "Tdma" : "Ofdma";
    scheduler << "ns3::NrMacScheduler" << subType << schedulerType;
    std::cout << "Scheduler: " << scheduler.str() << std::endl;
    nrHelper->SetSchedulerTypeId(TypeId::LookupByName(scheduler.str()));

    if (enableQoSLcScheduler)
    {
        nrHelper->SetSchedulerAttribute("SchedLcAlgorithmType",
                                        TypeIdValue(NrMacSchedulerLcQos::GetTypeId()));
    }

    // Error Model: gNB and UE with same spectrum error model.
    std::string errorModel = "ns3::NrEesmIrT" + std::to_string(mcsTable);
    nrHelper->SetDlErrorModel(errorModel);
    nrHelper->SetUlErrorModel(errorModel);

    // Both DL and UL AMC will have the same model behind.
    nrHelper->SetGnbDlAmcAttribute("AmcModel", EnumValue(NrAmc::ErrorModel));
    nrHelper->SetGnbUlAmcAttribute("AmcModel", EnumValue(NrAmc::ErrorModel));

    // Beamforming method
    idealBeamformingHelper->SetAttribute("BeamformingMethod",
                                         TypeIdValue(DirectPathBeamforming::GetTypeId()));

    // Antennas for all the UEs
    nrHelper->SetUeAntennaAttribute("NumRows", UintegerValue(1));
    nrHelper->SetUeAntennaAttribute("NumColumns", UintegerValue(1));
    nrHelper->SetUeAntennaAttribute("AntennaElement",
                                    PointerValue(CreateObject<IsotropicAntennaModel>()));

    // Antennas for all the gNbs
    nrHelper->SetGnbAntennaAttribute("NumRows", UintegerValue(1));
    nrHelper->SetGnbAntennaAttribute("NumColumns", UintegerValue(1));
    nrHelper->SetGnbAntennaAttribute("AntennaElement",
                                     PointerValue(CreateObject<IsotropicAntennaModel>()));

    /*
     * Setup the configuration of the spectrum. One operation band is deployed
     * with 1 component carrier (CC), automatically generated by the ccBwpManager
     */
    BandwidthPartInfoPtrVector allBwps;
    CcBwpCreator ccBwpCreator;
    OperationBandInfo band;
    const uint8_t numOfCcs = 1;

    /*
     * The configured spectrum division for TDD is:
     *
     * |----Band1----|
     * |-----CC1-----|
     * |-----BWP1----|
     */

    // Create the configuration for the CcBwpHelper. SimpleOperationBandConf creates
    // a single BWP per CC
    CcBwpCreator::SimpleOperationBandConf bandConf(centralFrequency, bandwidth, numOfCcs);

    bandConf.m_numBwp = 1;
    // By using the configuration created, it is time to make the operation band
    band = ccBwpCreator.CreateOperationBandContiguousCc(bandConf);
    // Create the channel helper for the spectrum configuration
    Ptr<NrChannelHelper> channelHelper = CreateObject<NrChannelHelper>();
    // Set the spectrum channel
    channelHelper->ConfigureFactories("UMi", "LOS", "ThreeGpp");
    // Set shadowing and update period
    channelHelper->SetPathlossAttribute("ShadowingEnabled", BooleanValue(false));
    // Set and create the channel for the band with only the propagation model
    channelHelper->AssignChannelsToBands({band}, NrChannelHelper::INIT_PROPAGATION);
    allBwps = CcBwpCreator::GetAllBwps({band});

    double x = pow(10, totalTxPower / 10);

    Packet::EnableChecking();
    Packet::EnablePrinting();

    uint32_t bwpIdUe1 = 0;
    uint32_t bwpIdUe2Flow1 = 0;
    uint32_t bwpIdUe2Flow2 = 0;

    // gNb routing between QoS flow and bandwidh part
    nrHelper->SetGnbBwpManagerAlgorithmAttribute("NGBR_LOW_LAT_EMBB", UintegerValue(bwpIdUe1));
    nrHelper->SetGnbBwpManagerAlgorithmAttribute("NGBR_MC_DATA", UintegerValue(bwpIdUe2Flow1));
    nrHelper->SetGnbBwpManagerAlgorithmAttribute("DGBR_DISCRETE_AUT_SMALL",
                                                 UintegerValue(bwpIdUe2Flow2));

    /*
     * We have configured the attributes we needed. Now, install and get the pointers
     * to the NetDevices, which contains all the NR stack:
     */
    NetDeviceContainer gnbNetDev =
        nrHelper->InstallGnbDevice(gridScenario.GetBaseStations(), allBwps);
    NetDeviceContainer ue1flowNetDev = nrHelper->InstallUeDevice(ue1flowContainer, allBwps);
    NetDeviceContainer ue2flowsNetDev = nrHelper->InstallUeDevice(ue2flowsContainer, allBwps);

    NetDeviceContainer ueNetDevs;
    ueNetDevs.Add(ue1flowNetDev);
    ueNetDevs.Add(ue2flowsNetDev);
    nrHelper->AssignStreams({.scenario = &gridScenario, .gnbDevs = gnbNetDev, .ueDevs = ueNetDevs});

    NrHelper::GetGnbPhy(gnbNetDev.Get(0), 0)->SetAttribute("Numerology", UintegerValue(numerology));
    NrHelper::GetGnbPhy(gnbNetDev.Get(0), 0)->SetAttribute("TxPower", DoubleValue(10 * log10(x)));

    // create the internet and install the IP stack on the UEs
    // get SGW/PGW and create a single RemoteHost
    auto [remoteHost, remoteHostIpv4Address] =
        nrEpcHelper->SetupRemoteHost("100Gb/s", 2500, Seconds(0.000));

    InternetStackHelper internet;

    internet.Install(gridScenario.GetUserTerminals());

    Ipv4InterfaceContainer ue1FlowIpIface;
    Ipv4InterfaceContainer ue2FlowsIpIface;
    ue1FlowIpIface = nrEpcHelper->AssignUeIpv4Address(NetDeviceContainer(ue1flowNetDev));
    ue2FlowsIpIface = nrEpcHelper->AssignUeIpv4Address(NetDeviceContainer(ue2flowsNetDev));

    // attach UEs to the closest gNB
    nrHelper->AttachToClosestGnb(ue1flowNetDev, gnbNetDev);
    nrHelper->AttachToClosestGnb(ue2flowsNetDev, gnbNetDev);

    /*
     * Traffic part. Install two kind of traffic: low-latency and voice, each
     * identified by a particular source port.
     */
    uint16_t dlPortUe1flow = 1234;
    uint16_t dlPortUe2flowsNgbr = 1235;
    uint16_t dlPortUe2flowsDcGbr = 1236;

    ApplicationContainer serverApps;

    // The sink will always listen to the specified ports
    UdpServerHelper dlPacketSinkUe1flow(dlPortUe1flow);
    UdpServerHelper dlPacketSinkUe2flowsNgbr(dlPortUe2flowsNgbr);
    UdpServerHelper dlPacketSinkUe2flowsDcGgbr(dlPortUe2flowsDcGbr);

    // The server, that is the application which is listening, is installed in the UE
    serverApps.Add(dlPacketSinkUe1flow.Install(ue1flowContainer));
    serverApps.Add(dlPacketSinkUe2flowsNgbr.Install(ue2flowsContainer));
    serverApps.Add(dlPacketSinkUe2flowsDcGgbr.Install(ue2flowsContainer));

    /*
     * Configure attributes for the different generators, using user-provided
     * parameters for generating a CBR traffic
     *
     * UE with 1 flow configuration and object creation:
     */
    /******************************************************************************/
    UdpClientHelper dlClientUe1flow;
    dlClientUe1flow.SetAttribute("MaxPackets", UintegerValue(0xFFFFFFFF));
    dlClientUe1flow.SetAttribute("PacketSize", UintegerValue(udpPacketSize1));
    dlClientUe1flow.SetAttribute("Interval", TimeValue(Seconds(1.0 / lambda1)));

    // The QoS flow that will carry UE with 1 flow Non GBR traffic
    NrQosFlow ue1flow(NrQosFlow::NGBR_LOW_LAT_EMBB);

    // The filter for the UE with 1 flow Non GBR traffic
    Ptr<NrQosRule> ue1flowRule = Create<NrQosRule>();
    NrQosRule::PacketFilter dlpfUe1flow;
    dlpfUe1flow.localPortStart = dlPortUe1flow;
    dlpfUe1flow.localPortEnd = dlPortUe1flow;
    ue1flowRule->Add(dlpfUe1flow);
    /******************************************************************************/

    /******************************************************************************/
    // UE with 2 Flows Non GBR configuration and object creation:
    UdpClientHelper dlClientUe2flowsNgbr;
    dlClientUe2flowsNgbr.SetAttribute("MaxPackets", UintegerValue(0xFFFFFFFF));
    dlClientUe2flowsNgbr.SetAttribute("PacketSize", UintegerValue(128));
    dlClientUe2flowsNgbr.SetAttribute("Interval", TimeValue(MilliSeconds(100)));

    // NrGbrQosInformation qosInfoInterServ2;
    // qosInfoInterServ2.gbrDl = 6e6; // Downlink GBR

    // The QoS flow that will carry UE with 2 Flows Non GBR traffic
    NrQosFlow ue2flowsNgbr(NrQosFlow::NGBR_MC_DATA); // qosInfoInterServ2);

    // The filter for the UE with 2 Flows Non GBR traffic
    Ptr<NrQosRule> ue2flowsNgbrRule = Create<NrQosRule>();
    NrQosRule::PacketFilter dlpfUe2flowsNgbr;
    dlpfUe2flowsNgbr.localPortStart = dlPortUe2flowsNgbr;
    dlpfUe2flowsNgbr.localPortEnd = dlPortUe2flowsNgbr;
    ue2flowsNgbrRule->Add(dlpfUe2flowsNgbr);
    /******************************************************************************/

    /******************************************************************************/
    UdpClientHelper dlClientUe2flowsDcGbr;
    dlClientUe2flowsDcGbr.SetAttribute("MaxPackets", UintegerValue(0xFFFFFFFF));
    dlClientUe2flowsDcGbr.SetAttribute("PacketSize", UintegerValue(255));
    dlClientUe2flowsDcGbr.SetAttribute("Interval", TimeValue(MilliSeconds(10)));

    NrGbrQosInformation qosUe2flowsDcGbr;
    qosUe2flowsDcGbr.gbrDl = 250e3; // Downlink GBR

    // The QoS flow that will carry Ue 2 Flows DC GBR traffic
    NrQosFlow ue2flowsDcGbr(NrQosFlow::DGBR_DISCRETE_AUT_SMALL, qosUe2flowsDcGbr);

    // The filter for the 2 Flows DC GBR traffic
    Ptr<NrQosRule> ue2FlowsDcGbrRule = Create<NrQosRule>();
    NrQosRule::PacketFilter dlpfUe2flowsDcGbr;
    dlpfUe2flowsDcGbr.localPortStart = dlPortUe2flowsDcGbr;
    dlpfUe2flowsDcGbr.localPortEnd = dlPortUe2flowsDcGbr;
    ue2FlowsDcGbrRule->Add(dlpfUe2flowsDcGbr);
    /******************************************************************************/

    //  Install the applications
    ApplicationContainer clientApps;
    Ptr<EventLogger> eventLogger = CreateObject<EventLogger>();
    if (!eventLogger->Open(outputDir,
                           enablePacketEvents,
                           enableSchedulerEvents,
                           enableRadioEvents))
    {
        NS_ABORT_MSG("Cannot open event CSV outputs in outputDir: " << outputDir);
    }
    eventLogger->SetGnbNode(gridScenario.GetBaseStations().Get(0)->GetId(),
                            DynamicCast<NrGnbNetDevice>(gnbNetDev.Get(0)));

    uint32_t nextFlowId = 1;

    auto connectClient = [&](Ptr<Application> app, const FlowMetadata& meta) {
        if (!app->TraceConnectWithoutContext(
                "TxWithAddresses",
                MakeBoundCallback(&EventLogger::AppTxWithAddressesCb, eventLogger, meta)))
        {
            app->TraceConnectWithoutContext(
                "Tx",
                MakeBoundCallback(&EventLogger::AppTxFallbackCb, eventLogger, meta));
        }
    };

    auto connectServer = [&](Ptr<Application> app, const FlowMetadata& meta) {
        if (!app->TraceConnectWithoutContext(
                "RxWithAddresses",
                MakeBoundCallback(&EventLogger::AppRxWithAddressesCb, eventLogger, meta)))
        {
            app->TraceConnectWithoutContext(
                "Rx",
                MakeBoundCallback(&EventLogger::AppRxFallbackCb, eventLogger, meta));
        }
    };

    for (uint32_t i = 0; i < ue1flowContainer.GetN(); ++i)
    {
        Ptr<NetDevice> ueDevice = ue1flowNetDev.Get(i);
        Ipv4Address ueIpv4 = ue1FlowIpIface.GetAddress(i);
        Address ueAddress = ueIpv4;

        // The client, who is transmitting, is installed in the remote host,
        // with destination address set to the address of the UE
        dlClientUe1flow.SetAttribute(
            "Remote",
            AddressValue(addressUtils::ConvertToSocketAddress(ueAddress, dlPortUe1flow)));
        ApplicationContainer appC = dlClientUe1flow.Install(remoteHost);
        clientApps.Add(appC);

        FlowMetadata meta{nextFlowId++,
                          "eMBB",
                          remoteHost->GetId(),
                          ue1flowContainer.Get(i)->GetId(),
                          ueIpv4,
                          dlPortUe1flow,
                          static_cast<uint16_t>(NrQosFlow::NGBR_LOW_LAT_EMBB),
                          udpPacketSize1,
                          1000.0 / lambda1};
        eventLogger->RegisterFlow(meta);
        eventLogger->RegisterUeNode(ue1flowContainer.Get(i)->GetId(),
                                    DynamicCast<NrUeNetDevice>(ueDevice));
        connectClient(appC.Get(0), meta);
        connectServer(serverApps.Get(i), meta);

        // Activate a dedicated QoS flow for the traffic type
        nrHelper->ActivateDedicatedQosFlow(ueDevice, ue1flow, ue1flowRule);
    }

    for (uint32_t i = 0; i < ue2flowsContainer.GetN(); ++i)
    {
        Ptr<NetDevice> ueDevice = ue2flowsNetDev.Get(i);
        Ipv4Address ueIpv4 = ue2FlowsIpIface.GetAddress(i);
        Address ueAddress = ueIpv4;

        // The client, who is transmitting, is installed in the remote host,
        // with destination address set to the address of the UE
        dlClientUe2flowsNgbr.SetAttribute(
            "Remote",
            AddressValue(addressUtils::ConvertToSocketAddress(ueAddress, dlPortUe2flowsNgbr)));
        ApplicationContainer appC = dlClientUe2flowsNgbr.Install(remoteHost);
        clientApps.Add(appC);

        FlowMetadata meta{nextFlowId++,
                          "mMTC",
                          remoteHost->GetId(),
                          ue2flowsContainer.Get(i)->GetId(),
                          ueIpv4,
                          dlPortUe2flowsNgbr,
                          static_cast<uint16_t>(NrQosFlow::NGBR_MC_DATA),
                          128,
                          100.0};
        eventLogger->RegisterFlow(meta);
        eventLogger->RegisterUeNode(ue2flowsContainer.Get(i)->GetId(),
                                    DynamicCast<NrUeNetDevice>(ueDevice));
        connectClient(appC.Get(0), meta);
        connectServer(serverApps.Get(ue1flowContainer.GetN() + i), meta);

        // Activate a dedicated QoS flow for the traffic type
        nrHelper->ActivateDedicatedQosFlow(ueDevice, ue2flowsNgbr, ue2flowsNgbrRule);
    }

    for (uint32_t i = 0; i < ue2flowsContainer.GetN(); ++i)
    {
        Ptr<NetDevice> ueDevice = ue2flowsNetDev.Get(i);
        Ipv4Address ueIpv4 = ue2FlowsIpIface.GetAddress(i);
        Address ueAddress = ueIpv4;

        // The client, who is transmitting, is installed in the remote host,
        // with destination address set to the address of the UE
        dlClientUe2flowsDcGbr.SetAttribute(
            "Remote",
            AddressValue(addressUtils::ConvertToSocketAddress(ueAddress, dlPortUe2flowsDcGbr)));
        ApplicationContainer appC = dlClientUe2flowsDcGbr.Install(remoteHost);
        clientApps.Add(appC);

        FlowMetadata meta{nextFlowId++,
                          "URLLC",
                          remoteHost->GetId(),
                          ue2flowsContainer.Get(i)->GetId(),
                          ueIpv4,
                          dlPortUe2flowsDcGbr,
                          static_cast<uint16_t>(NrQosFlow::DGBR_DISCRETE_AUT_SMALL),
                          255,
                          10.0};
        eventLogger->RegisterFlow(meta);
        connectClient(appC.Get(0), meta);
        connectServer(
            serverApps.Get(ue1flowContainer.GetN() + ue2flowsContainer.GetN() + i),
            meta);

        // Activate a dedicated QoS flow for the traffic type
        nrHelper->ActivateDedicatedQosFlow(ueDevice, ue2flowsDcGbr, ue2FlowsDcGbrRule);
    }

    if (enablePacketEvents)
    {
        if (Ptr<Ipv4L3Protocol> rhIp = remoteHost->GetObject<Ipv4L3Protocol>())
        {
            rhIp->TraceConnectWithoutContext(
                "Tx",
                MakeBoundCallback(&EventLogger::Ipv4TxCb, eventLogger, remoteHost->GetId()));
            rhIp->TraceConnectWithoutContext(
                "Drop",
                MakeBoundCallback(&EventLogger::Ipv4DropCb, eventLogger, remoteHost->GetId()));
        }
        for (uint32_t j = 0; j < gridScenario.GetUserTerminals().GetN(); ++j)
        {
            Ptr<Node> ue = gridScenario.GetUserTerminals().Get(j);
            if (Ptr<Ipv4L3Protocol> ueIp = ue->GetObject<Ipv4L3Protocol>())
            {
                ueIp->TraceConnectWithoutContext(
                    "Rx",
                    MakeBoundCallback(&EventLogger::Ipv4RxCb, eventLogger, ue->GetId()));
                ueIp->TraceConnectWithoutContext(
                    "Drop",
                    MakeBoundCallback(&EventLogger::Ipv4DropCb, eventLogger, ue->GetId()));
            }
        }

        Time bearerHookTime = udpAppStartTime > MilliSeconds(10) ? udpAppStartTime - MilliSeconds(10)
                                                                 : MilliSeconds(0);
        Simulator::Schedule(bearerHookTime, &EventLogger::ConnectBearerTraces, eventLogger);
    }
    else if (enableSchedulerEvents || enableRadioEvents)
    {
        Time bearerHookTime = udpAppStartTime > MilliSeconds(10) ? udpAppStartTime - MilliSeconds(10)
                                                                 : MilliSeconds(0);
        Simulator::Schedule(bearerHookTime, &EventLogger::ConnectBearerTraces, eventLogger);
    }

    if (enableSchedulerEvents || enableRadioEvents)
    {
        Ptr<NrGnbNetDevice> gnbDev = DynamicCast<NrGnbNetDevice>(gnbNetDev.Get(0));
        uint16_t cellId = gnbDev ? gnbDev->GetCellId() : 0;
        Ptr<NrGnbMac> gnbMac = NrHelper::GetGnbMac(gnbNetDev.Get(0), 0);
        Ptr<NrGnbPhy> gnbPhy = NrHelper::GetGnbPhy(gnbNetDev.Get(0), 0);

        if (enableSchedulerEvents && gnbMac)
        {
            gnbMac->TraceConnectWithoutContext(
                "DlScheduling",
                MakeBoundCallback(&EventLogger::DlSchedulingCb, eventLogger, cellId));
        }
        if (enableRadioEvents)
        {
            if (gnbMac)
            {
                gnbMac->TraceConnectWithoutContext(
                    "DlHarqFeedback",
                    MakeBoundCallback(&EventLogger::DlHarqFeedbackCb, eventLogger, cellId));
            }
            if (gnbPhy)
            {
                gnbPhy->TraceConnectWithoutContext(
                    "SlotDataStats",
                    MakeBoundCallback(&EventLogger::SlotDataStatsCb, eventLogger));
            }
            auto hookUeRadio = [&](NetDeviceContainer& devs, NodeContainer& nodes) {
                for (uint32_t k = 0; k < devs.GetN(); ++k)
                {
                    Ptr<NrUePhy> uePhy = NrHelper::GetUePhy(devs.Get(k), 0);
                    uint32_t ueNodeId = nodes.Get(k)->GetId();
                    if (uePhy)
                    {
                        uePhy->TraceConnectWithoutContext(
                            "DlDataSinr",
                            MakeBoundCallback(&EventLogger::DlDataSinrCb, eventLogger, ueNodeId));
                        if (Ptr<NrSpectrumPhy> specPhy = uePhy->GetSpectrumPhy())
                        {
                            specPhy->TraceConnectWithoutContext(
                                "RxPacketTraceUe",
                                MakeBoundCallback(&EventLogger::RxPacketTraceUeCb,
                                                  eventLogger,
                                                  ueNodeId));
                        }
                    }
                }
            };
            hookUeRadio(ue1flowNetDev, ue1flowContainer);
            hookUeRadio(ue2flowsNetDev, ue2flowsContainer);
        }
    }

    // start UDP server and client apps
    serverApps.Start(udpAppStartTime);
    clientApps.Start(udpAppStartTime);
    serverApps.Stop(simTime);
    clientApps.Stop(simTime);

    // enable the traces provided by the nr module
    if (enableNrHelperTraces)
    {
        nrHelper->EnableTraces();
    }

    FlowMonitorHelper flowmonHelper;
    NodeContainer endpointNodes;
    endpointNodes.Add(remoteHost);
    endpointNodes.Add(gridScenario.GetUserTerminals());

    Ptr<ns3::FlowMonitor> monitor = flowmonHelper.Install(endpointNodes);
    monitor->SetAttribute("DelayBinWidth", DoubleValue(0.001));
    monitor->SetAttribute("JitterBinWidth", DoubleValue(0.001));
    monitor->SetAttribute("PacketSizeBinWidth", DoubleValue(20));

    Simulator::Stop(simTime);
    Simulator::Run();

    double averageFlowThroughput = 0.0;
    double averageFlowDelay = 0.0;

    std::ofstream delayFile;
    std::ofstream throughputFile;

    std::ostringstream delayFileName;
    std::ostringstream throughputFileName;

    std::string lcSced;
    lcSced = enableQoSLcScheduler ? "LcQos" : "LcRR";

    if (simTag.empty())
    {
        delayFileName << "Delay"
                      << "_" << schedulerType.c_str() << "_" << lcSced.c_str() << ".txt";

        throughputFileName << "Throughput"
                           << "_" << schedulerType.c_str() << "_" << lcSced.c_str() << ".txt";
    }
    else
    {
        delayFileName << outputDir << "Delay" << simTag << std::string(".txt").c_str();
        throughputFileName << outputDir << "Throughput" << simTag << std::string(".txt").c_str();
    }

    if (enableQosTrafficTraces)
    {
        delayFile.open(delayFileName.str());
        delayFile.setf(std::ios_base::fixed);

        if (!delayFile.is_open())
        {
            NS_ABORT_MSG("Can't open file " << delayFileName.str());
        }
        delayFile << "source_address"
                  << "\t"
                  << "source_port"
                  << "\t"
                  << "dest_address"
                  << "\t"
                  << "dest_port"
                  << "\t"
                  << "delay"
                  << "\n";

        throughputFile.open(throughputFileName.str());
        throughputFile.setf(std::ios_base::fixed);

        if (!throughputFile.is_open())
        {
            NS_ABORT_MSG("Can't open file " << throughputFileName.str());
        }

        throughputFile << "source_port"
                       << "\t"
                       << "dest_port"
                       << "\t"
                       << "Throughput"
                       << "\t"
                       << "Delay"
                       << "\n";
    }

    /*
     * To check what was installed in the memory, i.e., BWPs of gNB Device, and its configuration.
     * Example is: Node 1 -> Device 0 -> BandwidthPartMap -> {0,1} BWPs -> NrGnbPhy -> Numerology,
    GtkConfigStore config;
    config.ConfigureAttributes ();
    */

    // Print per-flow statistics
    monitor->CheckForLostPackets();
    Ptr<Ipv4FlowClassifier> classifier =
        DynamicCast<Ipv4FlowClassifier>(flowmonHelper.GetClassifier());
    FlowMonitor::FlowStatsContainer stats = monitor->GetFlowStats();

    std::ofstream outFile;
    std::string filename = outputDir + "/" + simTag;
    outFile.open(filename.c_str(), std::ofstream::out | std::ofstream::trunc);
    if (!outFile.is_open())
    {
        std::cerr << "Can't open file " << filename << std::endl;
        return 1;
    }

    outFile.setf(std::ios_base::fixed);

    std::ofstream csvFile(outputDir + "/slice_metrics.csv");
    if (!csvFile.is_open())
    {
        std::cerr << "Cannot open slice_metrics.csv" << std::endl;
        return 1;
    }
    csvFile << "slice,source_port,destination_port,throughput_mbps,delay_ms,jitter_ms,tx_packets,rx_packets,packet_loss_percent\n";

    double flowDuration = (simTime - udpAppStartTime).GetSeconds();
    for (auto i = stats.begin(); i != stats.end(); ++i)
    {
        Ipv4FlowClassifier::FiveTuple t = classifier->FindFlow(i->first);

        std::string sliceName = "Other";
        if (t.destinationPort == 1234) sliceName = "eMBB";
        else if (t.destinationPort == 1235) sliceName = "mMTC";
        else if (t.destinationPort == 1236) sliceName = "URLLC";

        if (enableQosTrafficTraces)
        {
            for (uint32_t j = 0; j < i->second.delayHistogram.GetNBins(); j++)
            {
                Histogram h = i->second.delayHistogram;
                if (h.GetBinCount(j))
                {
                    for (uint32_t k = 0; k < h.GetBinCount(j); k++)
                    {
                        delayFile << t.sourceAddress << "\t" << t.sourcePort << "\t"
                                  << t.destinationAddress << "\t" << t.destinationPort << "\t"
                                  << h.GetBinStart(j) << "\n";
                    }
                }
            }
        }

        std::stringstream protoStream;
        protoStream << (uint16_t)t.protocol;
        if (t.protocol == 6)
        {
            protoStream.str("TCP");
        }
        if (t.protocol == 17)
        {
            protoStream.str("UDP");
        }
        outFile << "Flow " << i->first << " (" << t.sourceAddress << ":" << t.sourcePort << " -> "
                << t.destinationAddress << ":" << t.destinationPort << ") proto "
                << protoStream.str() << "\n";
        outFile << "  Tx Packets: " << i->second.txPackets << "\n";
        outFile << "  Tx Bytes:   " << i->second.txBytes << "\n";
        outFile << "  TxOffered:  " << i->second.txBytes * 8.0 / flowDuration / 1000.0 / 1000.0
                << " Mbps\n";
        outFile << "  Rx Bytes:   " << i->second.rxBytes << "\n";
        if (i->second.rxPackets > 0)
        {
            // Measure the duration of the flow from receiver's perspective
            averageFlowThroughput += i->second.rxBytes * 8.0 / flowDuration / 1000 / 1000;
            averageFlowDelay += 1000 * i->second.delaySum.GetSeconds() / i->second.rxPackets;

            double throughput = i->second.rxBytes * 8.0 / flowDuration / 1000 / 1000;
            double delay = 1000 * i->second.delaySum.GetSeconds() / i->second.rxPackets;

            outFile << "  Throughput: " << i->second.rxBytes * 8.0 / flowDuration / 1000 / 1000
                    << " Mbps\n";
            outFile << "  Mean delay:  "
                    << 1000 * i->second.delaySum.GetSeconds() / i->second.rxPackets << " ms\n";
            // outFile << "  Mean upt:  " << i->second.uptSum / i->second.rxPackets / 1000/1000 << "
            // Mbps \n";
            outFile << "  Mean jitter:  "
                    << 1000 * i->second.jitterSum.GetSeconds() / i->second.rxPackets << " ms\n";

            if (enableQosTrafficTraces)
            {
                throughputFile << t.sourcePort << "\t" << t.destinationPort << "\t" << throughput
                               << "\t" << delay << std::endl;
            }
        }
        else
        {
            outFile << "  Throughput:  0 Mbps\n";
            outFile << "  Mean delay:  0 ms\n";
            outFile << "  Mean jitter: 0 ms\n";

            if (enableQosTrafficTraces)
            {
                throughputFile << t.sourcePort << "\t" << t.destinationPort << "\t" << 0 << "\t"
                               << 0 << std::endl;
            }
        }
        double csvThroughput = i->second.rxBytes * 8.0 / flowDuration / 1e6;
        double csvDelay = i->second.rxPackets > 0 ?
            1000.0 * i->second.delaySum.GetSeconds() / i->second.rxPackets : 0.0;
        double csvJitter = i->second.rxPackets > 0 ?
            1000.0 * i->second.jitterSum.GetSeconds() / i->second.rxPackets : 0.0;
        double packetLoss = i->second.txPackets > 0 ?
            100.0 * (i->second.txPackets - i->second.rxPackets) / i->second.txPackets : 0.0;
        csvFile << sliceName << "," << t.sourcePort << "," << t.destinationPort << ","
                << csvThroughput << "," << csvDelay << "," << csvJitter << ","
                << i->second.txPackets << "," << i->second.rxPackets << ","
                << packetLoss << "\n";
        outFile << "  Rx Packets: " << i->second.rxPackets << "\n";
    }

    outFile << "\n\n  Mean flow throughput: " << averageFlowThroughput / stats.size() << "\n";
    outFile << "  Mean flow delay: " << averageFlowDelay / stats.size() << "\n";

    csvFile.close();
    outFile.close();

    std::string resolvedExpId = experimentId;
    if (resolvedExpId.empty())
    {
        if (!simTag.empty() && simTag != "default")
        {
            resolvedExpId = simTag;
        }
        else
        {
            resolvedExpId = enableQoSLcScheduler ? "experiment-1-qos" : "baseline-pf";
        }
    }
    eventLogger->WriteMetadata(resolvedExpId,
                               schedulerType,
                               enableOfdma,
                               enableQoSLcScheduler,
                               simTime,
                               udpAppStartTime,
                               numerology,
                               centralFrequency,
                               bandwidth,
                               totalTxPower,
                               RngSeedManager::GetSeed(),
                               RngSeedManager::GetRun());
    eventLogger->Close();

    std::ifstream f(filename.c_str());

    if (f.is_open())
    {
        std::cout << f.rdbuf();
    }

    Simulator::Destroy();
    return 0;
}
