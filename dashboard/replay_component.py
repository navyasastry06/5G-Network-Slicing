"""Client-side SVG + JavaScript simulation replay component (no per-frame Streamlit reruns)."""

from __future__ import annotations

import json
from typing import Any

from theme import OUTCOME_COLORS, SLICE_COLORS, ThemePalette


def render_replay_html(payload: dict[str, Any], theme: ThemePalette) -> str:
    """Build a self-contained HTML/SVG/JS interactive replay widget."""
    safe_json = json.dumps(payload, separators=(",", ":")).replace("</", "<\\/")
    theme_json = json.dumps(
        {
            "name": theme.name,
            "bg": theme.bg,
            "card": theme.card,
            "cardAlt": theme.card_alt,
            "text": theme.text,
            "textSec": theme.text_secondary,
            "border": theme.border,
            "accent": theme.accent,
            "accentSoft": theme.accent_soft,
            "slices": SLICE_COLORS,
            "outcomes": OUTCOME_COLORS,
        }
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }}
  body {{
    margin: 0;
    padding: 0;
    background: transparent;
    color: {theme.text};
    color-scheme: {theme.name};
  }}
  .replay-root {{
    background: {theme.card};
    border: 1px solid {theme.border};
    border-radius: 8px;
    padding: 16px;
  }}
  .controls-bar {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
    padding-bottom: 12px;
    border-bottom: 1px solid {theme.border};
    margin-bottom: 12px;
  }}
  .btn {{
    background: {theme.card_alt};
    color: {theme.text};
    border: 1px solid {theme.border};
    border-radius: 6px;
    padding: 6px 12px;
    font-size: 13px;
    font-weight: 500;
    cursor: pointer;
  }}
  .btn-primary {{
    background: {theme.accent};
    color: #FFFFFF;
    border-color: {theme.accent};
  }}
  .btn:disabled {{
    opacity: 0.45;
    cursor: not-allowed;
  }}
  .select-ctrl {{
    background: {theme.card_alt};
    color: {theme.text};
    border: 1px solid {theme.border};
    border-radius: 6px;
    padding: 5px 8px;
    font-size: 13px;
  }}
  .seek-wrap {{
    flex: 1 1 240px;
    display: flex;
    align-items: center;
    gap: 10px;
  }}
  .seek-slider {{
    width: 100%;
    accent-color: {theme.accent};
    cursor: pointer;
  }}
  .time-readout {{
    font-variant-numeric: tabular-nums;
    font-size: 13px;
    font-weight: 600;
    min-width: 110px;
    text-align: right;
  }}
  .filters-row {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 14px;
    margin-bottom: 12px;
    font-size: 12px;
    color: {theme.text_secondary};
  }}
  .filter-chip {{
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 3px 8px;
    border: 1px solid {theme.border};
    border-radius: 5px;
    background: {theme.card_alt};
    color: {theme.text};
    cursor: pointer;
    user-select: none;
  }}
  .dot {{
    width: 9px;
    height: 9px;
    border-radius: 50%;
    display: inline-block;
  }}
  .svg-wrap {{
    border: 1px solid {theme.border};
    border-radius: 8px;
    background: {theme.bg};
    padding: 8px;
    margin-bottom: 12px;
  }}
  .legend-row {{
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 10px;
    font-size: 12px;
    color: {theme.text_secondary};
    margin-top: 6px;
    padding: 0 4px;
  }}
  .panels-grid {{
    display: grid;
    grid-template-columns: 1.15fr 0.85fr;
    gap: 12px;
  }}
  @media (max-width: 960px) {{
    .panels-grid {{ grid-template-columns: 1fr; }}
  }}
  .sub-panel {{
    background: {theme.card_alt};
    border: 1px solid {theme.border};
    border-radius: 8px;
    padding: 12px;
  }}
  .sub-title {{
    font-size: 13px;
    font-weight: 600;
    margin: 0 0 8px 0;
    display: flex;
    justify-content: space-between;
    align-items: center;
  }}
  .log-list {{
    max-height: 270px;
    overflow-y: auto;
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    font-size: 11.5px;
    line-height: 1.5;
  }}
  .log-row {{
    display: grid;
    grid-template-columns: 78px 136px 56px 56px 1fr;
    gap: 6px;
    padding: 3px 6px;
    border-bottom: 1px solid {theme.border};
    cursor: pointer;
    align-items: center;
  }}
  .log-row:hover {{
    background: {theme.accent_soft};
  }}
  .log-row.selected {{
    background: {theme.accent_soft};
    border-left: 3px solid {theme.accent};
  }}
  .kv-grid {{
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 6px 12px;
    font-size: 12px;
    margin-bottom: 10px;
  }}
  .kv-label {{
    color: {theme.text_secondary};
    font-size: 11px;
  }}
  .kv-val {{
    font-weight: 600;
    font-variant-numeric: tabular-nums;
  }}
  .stage-strip {{
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-bottom: 10px;
  }}
  .stage-pill {{
    font-size: 11px;
    padding: 2px 7px;
    border-radius: 4px;
    border: 1px solid {theme.border};
    background: {theme.card};
  }}
  .stage-present {{ border-color: {OUTCOME_COLORS["ok"]}; color: {OUTCOME_COLORS["ok"]}; }}
  .stage-partial {{ border-color: {OUTCOME_COLORS["warn"]}; color: {OUTCOME_COLORS["warn"]}; }}
  .stage-missing {{ color: {theme.text_secondary}; opacity: 0.7; }}
  .empty-note {{
    padding: 16px;
    border: 1px dashed {theme.border};
    border-radius: 6px;
    color: {theme.text_secondary};
    font-size: 13px;
    margin-bottom: 10px;
  }}
</style>
</head>
<body>
<div class="replay-root">
  <div id="emptyBanner" class="empty-note" style="display:none;"></div>

  <div class="controls-bar">
    <button id="playBtn" class="btn btn-primary">Play</button>
    <button id="pauseBtn" class="btn">Pause</button>
    <button id="restartBtn" class="btn">Restart</button>
    <label style="font-size:12px;color:{theme.text_secondary};">Speed
      <select id="speedSelect" class="select-ctrl">
        <option value="0.5">0.5x</option>
        <option value="1" selected>1x</option>
        <option value="2">2x</option>
        <option value="4">4x</option>
      </select>
    </label>
    <div class="seek-wrap">
      <input id="seekSlider" type="range" class="seek-slider" min="0" max="1000" value="0" />
      <div id="timeReadout" class="time-readout">0.000 ms</div>
    </div>
  </div>

  <div class="filters-row">
    <span>Traffic groups:</span>
    <label class="filter-chip"><input type="checkbox" class="slice-toggle" value="eMBB" checked />
      <span class="dot" style="background:{SLICE_COLORS['eMBB']}"></span>eMBB (5QI 80)</label>
    <label class="filter-chip"><input type="checkbox" class="slice-toggle" value="URLLC" checked />
      <span class="dot" style="background:{SLICE_COLORS['URLLC']}"></span>URLLC-like (5QI 82)</label>
    <label class="filter-chip"><input type="checkbox" class="slice-toggle" value="mMTC" checked />
      <span class="dot" style="background:{SLICE_COLORS['mMTC']}"></span>mMTC-like (5QI 70)</label>
    <span>Event stream:</span>
    <select id="eventFilter" class="select-ctrl">
      <option value="ALL">All captured events</option>
      <option value="PACKET_GENERATED">PACKET_GENERATED</option>
      <option value="PACKET_TRANSMITTED">PACKET_TRANSMITTED</option>
      <option value="PACKET_ENQUEUED">PACKET_ENQUEUED (PDCP)</option>
      <option value="PACKET_DEQUEUED">PACKET_DEQUEUED (RLC)</option>
      <option value="PACKET_RECEIVED">PACKET_RECEIVED</option>
      <option value="PACKET_DROPPED">PACKET_DROPPED</option>
      <option value="SCHEDULER">Scheduler grants</option>
      <option value="RADIO">PHY / HARQ events</option>
    </select>
    <span id="activeCounters" style="margin-left:auto;font-variant-numeric:tabular-nums;"></span>
  </div>

  <div class="svg-wrap">
    <svg id="topologySvg" viewBox="0 0 980 330" width="100%" height="310" aria-label="5G RAN Replay Topology">
      <!-- Links -->
      <line x1="150" y1="165" x2="310" y2="165" stroke="{theme.border}" stroke-width="3" />
      <line x1="590" y1="115" x2="770" y2="68" stroke="{theme.border}" stroke-width="2.5" />
      <line x1="590" y1="165" x2="770" y2="165" stroke="{theme.border}" stroke-width="2.5" />
      <line x1="590" y1="215" x2="770" y2="262" stroke="{theme.border}" stroke-width="2.5" />

      <!-- Link labels -->
      <text x="230" y="152" text-anchor="middle" fill="{theme.text_secondary}" font-size="11">S1-U / IP Backhaul</text>
      <text x="680" y="76" text-anchor="middle" fill="{theme.text_secondary}" font-size="11">NR DL Radio</text>
      <text x="680" y="153" text-anchor="middle" fill="{theme.text_secondary}" font-size="11">NR DL Radio</text>
      <text x="680" y="255" text-anchor="middle" fill="{theme.text_secondary}" font-size="11">NR DL Radio</text>

      <!-- Remote Host -->
      <rect x="30" y="118" width="120" height="94" rx="8" fill="{theme.card}" stroke="{theme.border}" stroke-width="1.5" />
      <text x="90" y="152" text-anchor="middle" fill="{theme.text}" font-size="13" font-weight="600">Remote Host</text>
      <text x="90" y="170" text-anchor="middle" fill="{theme.text_secondary}" font-size="11">UDP Generators</text>
      <text id="rhCounter" x="90" y="192" text-anchor="middle" fill="{theme.accent}" font-size="11" font-weight="600">TX: 0</text>

      <!-- 5G gNB Enclosure -->
      <rect x="310" y="45" width="280" height="240" rx="10" fill="{theme.card}" stroke="{theme.accent}" stroke-width="1.5" />
      <text x="450" y="68" text-anchor="middle" fill="{theme.text}" font-size="13" font-weight="600">5G gNB (1 Cell, 1 BWP)</text>

      <!-- Logical Traffic Queues (PDCP/RLC) -->
      <rect x="328" y="84" width="132" height="178" rx="6" fill="{theme.card_alt}" stroke="{theme.border}" />
      <text x="394" y="102" text-anchor="middle" fill="{theme.text_secondary}" font-size="11" font-weight="600">PDCP / RLC Queues</text>

      <rect x="338" y="114" width="112" height="36" rx="4" fill="{theme.card}" stroke="{SLICE_COLORS['eMBB']}" stroke-width="1.2" />
      <text x="346" y="130" fill="{theme.text}" font-size="11" font-weight="600">eMBB Q</text>
      <text id="qEmbb" x="442" y="130" text-anchor="end" fill="{theme.text_secondary}" font-size="10">0</text>
      <text x="346" y="143" fill="{theme.text_secondary}" font-size="9.5">5QI 80 | 3000 B</text>

      <rect x="338" y="160" width="112" height="36" rx="4" fill="{theme.card}" stroke="{SLICE_COLORS['URLLC']}" stroke-width="1.2" />
      <text x="346" y="176" fill="{theme.text}" font-size="11" font-weight="600">URLLC Q</text>
      <text id="qUrllc" x="442" y="176" text-anchor="end" fill="{theme.text_secondary}" font-size="10">0</text>
      <text x="346" y="189" fill="{theme.text_secondary}" font-size="9.5">5QI 82 | 255 B</text>

      <rect x="338" y="206" width="112" height="36" rx="4" fill="{theme.card}" stroke="{SLICE_COLORS['mMTC']}" stroke-width="1.2" />
      <text x="346" y="222" fill="{theme.text}" font-size="11" font-weight="600">mMTC Q</text>
      <text id="qMmtc" x="442" y="222" text-anchor="end" fill="{theme.text_secondary}" font-size="10">0</text>
      <text x="346" y="235" fill="{theme.text_secondary}" font-size="9.5">5QI 70 | 128 B</text>

      <!-- MAC Scheduler Area -->
      <rect x="472" y="84" width="104" height="178" rx="6" fill="{theme.card_alt}" stroke="{theme.border}" />
      <text x="524" y="102" text-anchor="middle" fill="{theme.text_secondary}" font-size="11" font-weight="600">MAC Scheduler</text>
      <text id="schedStatusLine1" x="524" y="138" text-anchor="middle" fill="{theme.text}" font-size="11" font-weight="600">Awaiting</text>
      <text id="schedStatusLine2" x="524" y="156" text-anchor="middle" fill="{theme.text_secondary}" font-size="10">grants</text>
      <text id="schedStatusLine3" x="524" y="178" text-anchor="middle" fill="{theme.accent}" font-size="10"></text>
      <text x="524" y="246" text-anchor="middle" fill="{theme.text_secondary}" font-size="9.5">Slot / RNTI</text>

      <!-- Three Logical Service Group Endpoints -->
      <rect x="770" y="34" width="180" height="68" rx="8" fill="{theme.card}" stroke="{SLICE_COLORS['eMBB']}" stroke-width="1.5" />
      <text x="784" y="57" fill="{theme.text}" font-size="12.5" font-weight="600">eMBB UE (UE 0)</text>
      <text x="784" y="74" fill="{theme.text_secondary}" font-size="10.5">Port 1234 | 5QI 80</text>
      <text id="rxEmbb" x="938" y="57" text-anchor="end" fill="{SLICE_COLORS['eMBB']}" font-size="11" font-weight="600">RX: 0</text>

      <rect x="770" y="131" width="180" height="68" rx="8" fill="{theme.card}" stroke="{SLICE_COLORS['URLLC']}" stroke-width="1.5" />
      <text x="784" y="154" fill="{theme.text}" font-size="12.5" font-weight="600">URLLC-like (UE 1)</text>
      <text x="784" y="171" fill="{theme.text_secondary}" font-size="10.5">Port 1236 | 5QI 82</text>
      <text id="rxUrllc" x="938" y="154" text-anchor="end" fill="{SLICE_COLORS['URLLC']}" font-size="11" font-weight="600">RX: 0</text>

      <rect x="770" y="228" width="180" height="68" rx="8" fill="{theme.card}" stroke="{SLICE_COLORS['mMTC']}" stroke-width="1.5" />
      <text x="784" y="251" fill="{theme.text}" font-size="12.5" font-weight="600">mMTC-like (UE 1)</text>
      <text x="784" y="268" fill="{theme.text_secondary}" font-size="10.5">Port 1235 | 5QI 70</text>
      <text id="rxMmtc" x="938" y="251" text-anchor="end" fill="{SLICE_COLORS['mMTC']}" font-size="11" font-weight="600">RX: 0</text>

      <!-- Dynamic packet markers layer -->
      <g id="packetLayer"></g>
    </svg>
    <div class="legend-row">
      <span>RAN-level logical flow topology (UE 1 shares one RNTI across URLLC-like &amp; mMTC-like flows). Marker size reflects packet bytes. Click any packet to inspect.</span>
      <span id="boundaryNote"></span>
    </div>
  </div>

  <div class="panels-grid">
    <div class="sub-panel">
      <div class="sub-title">
        <span>Synchronized Event Log</span>
        <span id="logCountLabel" style="font-size:11px;font-weight:400;color:{theme.text_secondary};"></span>
      </div>
      <div id="eventLog" class="log-list"></div>
    </div>

    <div class="sub-panel">
      <div class="sub-title">
        <span id="inspectTitle">Packet Inspection</span>
        <span id="inspectHint" style="font-size:11px;font-weight:400;color:{theme.text_secondary};">Click a packet marker or log row</span>
      </div>
      <div id="inspectorBody" style="font-size:12px;color:{theme.text_secondary};">
        No packet or event selected.
      </div>
    </div>
  </div>
</div>

<script>
(function() {{
  const DATA = {safe_json};
  const THEME = {theme_json};
  const STORAGE_KEY = "5g_replay_state_" + (DATA.experiment_key || "default");

  const playBtn = document.getElementById("playBtn");
  const pauseBtn = document.getElementById("pauseBtn");
  const restartBtn = document.getElementById("restartBtn");
  const speedSelect = document.getElementById("speedSelect");
  const seekSlider = document.getElementById("seekSlider");
  const timeReadout = document.getElementById("timeReadout");
  const eventFilter = document.getElementById("eventFilter");
  const packetLayer = document.getElementById("packetLayer");
  const eventLog = document.getElementById("eventLog");
  const inspectTitle = document.getElementById("inspectTitle");
  const inspectorBody = document.getElementById("inspectorBody");
  const activeCounters = document.getElementById("activeCounters");
  const logCountLabel = document.getElementById("logCountLabel");
  const emptyBanner = document.getElementById("emptyBanner");
  const boundaryNote = document.getElementById("boundaryNote");

  const tMin = DATA.t_min_ns || 0;
  const tMax = DATA.t_max_ns || 0;
  const hasPackets = Array.isArray(DATA.packets) && DATA.packets.length > 0;
  const packetByKey = new Map();
  if (hasPackets) {{
    for (const p of DATA.packets) {{
      packetByKey.set(p.key, p);
    }}
  }}

  // Base replay rate: 10 ms simulation time per 1 second wall clock at 1x speed.
  const BASE_SIM_NS_PER_WALL_MS = 10000;

  let state = {{
    tNs: tMin,
    playing: false,
    speed: 1,
    selectedKey: null,
    selectedEventIdx: null,
    slices: new Set(["eMBB", "URLLC", "mMTC"]),
    eventType: "ALL",
  }};

  try {{
    const saved = sessionStorage.getItem(STORAGE_KEY);
    if (saved) {{
      const parsed = JSON.parse(saved);
      if (typeof parsed.tNs === "number" && tMax > tMin) {{
        state.tNs = Math.max(tMin, Math.min(tMax, parsed.tNs));
      }}
      if (typeof parsed.speed === "number") state.speed = parsed.speed;
      if (typeof parsed.playing === "boolean") state.playing = parsed.playing;
      if (parsed.selectedKey) state.selectedKey = parsed.selectedKey;
      if (typeof parsed.selectedEventIdx === "number") state.selectedEventIdx = parsed.selectedEventIdx;
      if (Array.isArray(parsed.slices)) state.slices = new Set(parsed.slices);
      if (parsed.eventType) state.eventType = parsed.eventType;
    }}
  }} catch (e) {{}}

  function saveState() {{
    try {{
      sessionStorage.setItem(STORAGE_KEY, JSON.stringify({{
        tNs: state.tNs,
        playing: state.playing,
        speed: state.speed,
        selectedKey: state.selectedKey,
        selectedEventIdx: state.selectedEventIdx,
        slices: Array.from(state.slices),
        eventType: state.eventType,
      }}));
    }} catch (e) {{}}
  }}

  speedSelect.value = String(state.speed);
  eventFilter.value = state.eventType;
  document.querySelectorAll(".slice-toggle").forEach(cb => {{
    cb.checked = state.slices.has(cb.value);
    cb.addEventListener("change", () => {{
      if (cb.checked) state.slices.add(cb.value);
      else state.slices.delete(cb.value);
      saveState();
      renderFrame();
    }});
  }});

  if (!hasPackets) {{
    emptyBanner.style.display = "block";
    emptyBanner.textContent = "packet_events.csv is not present for this experiment yet. Showing the RAN topology layout without fabricated packet telemetry.";
    playBtn.disabled = true;
    pauseBtn.disabled = true;
    restartBtn.disabled = true;
    seekSlider.disabled = true;
    boundaryNote.textContent = "No event trace loaded";
    return;
  }}

  boundaryNote.textContent = `Window: ${{(tMin / 1e6).toFixed(3)}} ms to ${{(tMax / 1e6).toFixed(3)}} ms (${{DATA.packets.length}} packets)`;

  function fmtMs(ns) {{
    return (ns / 1e6).toFixed(3) + " ms";
  }}

  function packetCoords(pkt, tNs) {{
    const sliceY = pkt.slice === "eMBB" ? 68 : (pkt.slice === "URLLC" ? 165 : 262);
    const qY = pkt.slice === "eMBB" ? 132 : (pkt.slice === "URLLC" ? 178 : 224);
    const startNs = pkt.gen_ns ?? pkt.start_ns;
    const ipTxNs = pkt.ip_tx_ns ?? (startNs + (pkt.end_ns - startNs) * 0.15);
    const endNs = pkt.end_ns > startNs ? pkt.end_ns : startNs + 1000000;
    const gnbMidNs = ipTxNs + (endNs - ipTxNs) * 0.42;

    if (tNs <= ipTxNs) {{
      const u = ipTxNs > startNs ? Math.max(0, Math.min(1, (tNs - startNs) / (ipTxNs - startNs))) : 1;
      return {{ x: 150 + u * 178, y: 165 + u * (qY - 165), inGnb: false }};
    }}
    if (tNs <= gnbMidNs) {{
      const u = gnbMidNs > ipTxNs ? Math.max(0, Math.min(1, (tNs - ipTxNs) / (gnbMidNs - ipTxNs))) : 1;
      return {{ x: 328 + u * 262, y: qY, inGnb: true }};
    }}
    const u = endNs > gnbMidNs ? Math.max(0, Math.min(1, (tNs - gnbMidNs) / (endNs - gnbMidNs))) : 1;
    return {{ x: 590 + u * 180, y: qY + u * (sliceY - qY), inGnb: false }};
  }}

  function markerRadius(sizeBytes) {{
    if (!sizeBytes) return 5.5;
    if (sizeBytes >= 2000) return 8.5;
    if (sizeBytes >= 250) return 6.0;
    return 4.8;
  }}

  function esc(val) {{
    return String(val ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }}

  function renderInspector(pkt) {{
    inspectTitle.textContent = "Packet Inspection";
    if (!pkt) {{
      inspectorBody.innerHTML = '<span style="color:' + THEME.textSec + '">No packet or event selected.</span>';
      return;
    }}
    const stageEntries = Object.entries(pkt.stages || {{}}).map(([name, val]) => {{
      const cls = val === "PRESENT" || val === "RECEIVED"
        ? "stage-present"
        : (val === "NOT_CORRELATED_PER_PACKET" ? "stage-partial" : "stage-missing");
      return `<span class="stage-pill ${{cls}}">${{esc(name)}}: ${{esc(val)}}</span>`;
    }}).join("");

    const evHtml = (pkt.events || []).map(ev => {{
      return `<div>${{ev.t_ms.toFixed(3)}} ms &nbsp; <strong>${{esc(ev.type)}}</strong> &nbsp; [${{esc(ev.layer)}}] &nbsp; ${{esc(ev.status || "")}}</div>`;
    }}).join("");

    const srcNode = pkt.src != null ? `Node ${{pkt.src}}` : "—";
    const dstNode = pkt.dst != null ? `Node ${{pkt.dst}}` : "—";
    const endLabel = pkt.outcome === "DROPPED"
      ? (pkt.drop_ns != null ? `Drop: ${{fmtMs(pkt.drop_ns)}}` : "Drop: —")
      : (pkt.rx_ns != null ? `RX: ${{fmtMs(pkt.rx_ns)}}` : "RX: Not captured");

    inspectorBody.innerHTML = `
      <div class="kv-grid">
        <div><div class="kv-label">Slice / Flow</div><div class="kv-val">${{esc(pkt.slice || "-")}} (Flow ${{esc(pkt.flow_id ?? "-")}})</div></div>
        <div><div class="kv-label">Packet ID / Seq</div><div class="kv-val">${{esc(pkt.packet_id ?? "Not captured")}} / seq ${{esc(pkt.seq_num ?? "-")}}</div></div>
        <div><div class="kv-label">Source &rarr; Destination</div><div class="kv-val">${{esc(srcNode)}} &rarr; ${{esc(dstNode)}}</div></div>
        <div><div class="kv-label">Size / Ports</div><div class="kv-val">${{esc(pkt.size ?? "-")}} B (${{esc(pkt.src_port ?? "?")}} &rarr; ${{esc(pkt.dst_port ?? "?")}})</div></div>
        <div><div class="kv-label">Outcome / RNTI</div><div class="kv-val">${{esc(pkt.outcome)}} (RNTI ${{esc(pkt.rnti ?? "-")}})</div></div>
        <div><div class="kv-label">Measured E2E Delay</div><div class="kv-val">${{pkt.delay_ms != null ? pkt.delay_ms.toFixed(3) + " ms" : "Not captured"}}</div></div>
        <div><div class="kv-label">Timestamps</div><div class="kv-val">${{pkt.gen_ns != null ? "Gen: " + fmtMs(pkt.gen_ns) : "Gen: —"}} | ${{esc(endLabel)}}</div></div>
        <div><div class="kv-label">Queue / TX Time</div><div class="kv-val">${{pkt.queue_ms != null ? pkt.queue_ms.toFixed(3) + " ms" : "Not correlated"}} / ${{pkt.tx_ms != null ? pkt.tx_ms.toFixed(3) + " ms" : "-"}}</div></div>
        <div style="grid-column:span 2"><div class="kv-label">Correlation Confidence</div><div class="kv-val">${{esc(pkt.confidence || "-")}}</div></div>
      </div>
      <div class="stage-strip">${{stageEntries}}</div>
      <div style="font-size:11.5px;font-family:ui-monospace,monospace;max-height:110px;overflow-y:auto;border-top:1px solid ${{THEME.border}};padding-top:6px;">
        ${{evHtml}}
      </div>
    `;
  }}

  function renderEventInspector(ev) {{
    inspectTitle.textContent = "Event Inspection";
    if (!ev) {{
      inspectorBody.innerHTML = '<span style="color:' + THEME.textSec + '">No event selected.</span>';
      return;
    }}
    const isTb = ev.stream === "scheduler" || ev.type === "PHY_RX" || ev.type === "PHY_ERROR";
    const sizeLabel = isTb ? "Transport-Block Bytes" : "Packet / PDU Size";
    const sliceVal = ev.slice
      ? `${{ev.slice}}${{ev.flow_id ? " (Flow " + ev.flow_id + ")" : ""}}`
      : "Not identifiable (shared/cell-level)";
    const rntiVal = ev.rnti !== "" && ev.rnti != null ? ev.rnti : "Not recorded";
    const lcidVal = ev.lcid !== "" && ev.lcid != null ? ev.lcid : "Not recorded";
    const sizeVal = ev.size !== "" && ev.size != null ? `${{ev.size}} B` : "Not recorded";
    const statusVal = ev.status !== "" && ev.status != null ? ev.status : "Not recorded";
    const slColor = THEME.slices[ev.slice] || THEME.text;

    inspectorBody.innerHTML = `
      <div class="kv-grid">
        <div><div class="kv-label">Timestamp</div><div class="kv-val">${{ev.t_ms.toFixed(3)}} ms <span style="font-weight:400;color:${{THEME.textSec}};">(${{esc(ev.t_ns)}} ns)</span></div></div>
        <div><div class="kv-label">Event Type / Layer</div><div class="kv-val">${{esc(ev.type)}} [${{esc(ev.layer || "-")}}]</div></div>
        <div><div class="kv-label">Slice / Flow</div><div class="kv-val" style="color:${{slColor}}">${{esc(sliceVal)}}</div></div>
        <div><div class="kv-label">Stream</div><div class="kv-val">${{esc(ev.stream || "-")}}</div></div>
        <div><div class="kv-label">RNTI / LCID</div><div class="kv-val">${{esc(rntiVal)}} / ${{esc(lcidVal)}}</div></div>
        <div><div class="kv-label">${{esc(sizeLabel)}}</div><div class="kv-val">${{esc(sizeVal)}}</div></div>
        <div style="grid-column:span 2"><div class="kv-label">Status / Outcome</div><div class="kv-val" style="font-family:ui-monospace,monospace;font-size:11.5px;word-break:break-word;">${{esc(statusVal)}}</div></div>
      </div>
      <div class="stage-strip">
        <span class="stage-pill stage-partial">UNCORRELATED_EVENT</span>
        <span class="stage-pill">${{esc(ev.layer || "LAYER")}}</span>
      </div>
      <div style="font-size:11.5px;color:${{THEME.textSec}};border-top:1px solid ${{THEME.border}};padding-top:6px;line-height:1.45;">
        Per-packet correlation is not exposed for this trace event in 5G-LENA. Showing the actual recorded event fields without inventing a packet lifecycle.
      </div>
    `;
  }}

  function upperBoundEvents(arr, targetNs) {{
    let lo = 0, hi = arr.length;
    while (lo < hi) {{
      const mid = (lo + hi) >> 1;
      if (arr[mid].t_ns <= targetNs) lo = mid + 1;
      else hi = mid;
    }}
    return lo;
  }}

  function renderFrame() {{
    const tNs = state.tNs;
    timeReadout.textContent = fmtMs(tNs);
    const pct = tMax > tMin ? Math.round(((tNs - tMin) / (tMax - tMin)) * 1000) : 0;
    seekSlider.value = String(pct);

    let rhTx = 0;
    const rxCounts = {{ eMBB: 0, URLLC: 0, mMTC: 0 }};
    const qCounts = {{ eMBB: 0, URLLC: 0, mMTC: 0 }};
    let inFlight = 0;

    packetLayer.innerHTML = "";
    const frag = document.createDocumentFragment();

    for (const pkt of DATA.packets) {{
      if (!state.slices.has(pkt.slice)) continue;
      if (pkt.start_ns > tNs) break;

      rhTx++;
      if (pkt.end_ns <= tNs) {{
        if (pkt.outcome === "RECEIVED" && rxCounts[pkt.slice] !== undefined) {{
          rxCounts[pkt.slice]++;
        }}
        continue;
      }}

      inFlight++;
      const pos = packetCoords(pkt, tNs);
      if (pos.inGnb && qCounts[pkt.slice] !== undefined) {{
        qCounts[pkt.slice]++;
      }}

      const c = document.createElementNS("http://www.w3.org/2000/svg", "circle");
      c.setAttribute("cx", pos.x.toFixed(1));
      c.setAttribute("cy", pos.y.toFixed(1));
      c.setAttribute("r", String(markerRadius(pkt.size)));
      const color = pkt.outcome === "DROPPED" ? THEME.outcomes.error : (THEME.slices[pkt.slice] || THEME.accent);
      c.setAttribute("fill", color);
      const isIncomplete = (pkt.missing_stages || []).includes("QUEUED");
      c.setAttribute("fill-opacity", isIncomplete ? "0.72" : "0.95");
      if (state.selectedKey === pkt.key) {{
        c.setAttribute("stroke", THEME.text);
        c.setAttribute("stroke-width", "2.4");
      }} else if (isIncomplete) {{
        c.setAttribute("stroke", color);
        c.setAttribute("stroke-dasharray", "2,1.5");
        c.setAttribute("stroke-width", "1.4");
      }}
      c.style.cursor = "pointer";
      c.addEventListener("click", () => {{
        state.selectedKey = pkt.key;
        state.selectedEventIdx = null;
        state.playing = false;
        saveState();
        renderInspector(pkt);
        renderFrame();
      }});
      const title = document.createElementNS("http://www.w3.org/2000/svg", "title");
      title.textContent = `${{pkt.slice}} | seq ${{pkt.seq_num ?? "-"}} | ${{pkt.size}} B`;
      c.appendChild(title);
      frag.appendChild(c);
    }}
    packetLayer.appendChild(frag);

    document.getElementById("rhCounter").textContent = "TX: " + rhTx;
    document.getElementById("rxEmbb").textContent = "RX: " + rxCounts.eMBB;
    document.getElementById("rxUrllc").textContent = "RX: " + rxCounts.URLLC;
    document.getElementById("rxMmtc").textContent = "RX: " + rxCounts.mMTC;
    document.getElementById("qEmbb").textContent = String(qCounts.eMBB);
    document.getElementById("qUrllc").textContent = String(qCounts.URLLC);
    document.getElementById("qMmtc").textContent = String(qCounts.mMTC);
    activeCounters.textContent = `In transit: ${{inFlight}} | TX: ${{rhTx}}`;

    // Update MAC scheduler box from captured scheduler grants
    const sched = DATA.scheduler || [];
    if (!sched.length) {{
      document.getElementById("schedStatusLine1").textContent = "Not captured";
      document.getElementById("schedStatusLine2").textContent = "No sched CSV";
      document.getElementById("schedStatusLine3").textContent = "";
    }} else {{
      const sIdx = upperBoundEvents(sched, tNs);
      if (sIdx > 0) {{
        const g = sched[sIdx - 1];
        document.getElementById("schedStatusLine1").textContent = `RNTI ${{g.rnti ?? "-"}} (${{g.slice || "Multi-flow"}})`;
        document.getElementById("schedStatusLine2").textContent = `Slot ${{g.frame}}.${{g.subframe}}.${{g.slot}} | MCS ${{g.mcs ?? "-"}}`;
        document.getElementById("schedStatusLine3").textContent = g.rbs != null ? `${{g.rbs}} RBs | ${{g.tb_bytes}} B` : `${{g.tb_bytes}} B TB`;
      }} else {{
        document.getElementById("schedStatusLine1").textContent = "Idle";
        document.getElementById("schedStatusLine2").textContent = "0 grants yet";
        document.getElementById("schedStatusLine3").textContent = "";
      }}
    }}

    // Synchronized event log: latest 45 matching events up to tNs
    const tl = DATA.timeline || [];
    const upto = upperBoundEvents(tl, tNs);
    const logSig = `${{upto}}|${{state.selectedKey || ""}}|${{state.selectedEventIdx ?? ""}}|${{state.eventType}}|${{Array.from(state.slices).join(",")}}`;
    if (window.__lastLogSig !== logSig) {{
      window.__lastLogSig = logSig;
      const matched = [];
      for (let i = upto - 1; i >= 0 && matched.length < 45; i--) {{
        const ev = tl[i];
        if (ev.slice && !state.slices.has(ev.slice)) continue;
        if (state.eventType === "SCHEDULER" && ev.stream !== "scheduler") continue;
        else if (state.eventType === "RADIO" && ev.stream !== "radio") continue;
        else if (!["ALL", "SCHEDULER", "RADIO"].includes(state.eventType) && ev.type !== state.eventType) continue;
        matched.push({{ idx: i, ev }});
      }}
      logCountLabel.textContent = `${{upto}} / ${{tl.length}} events`;
      eventLog.innerHTML = matched.map(({{ idx, ev }}) => {{
        const isSel = (ev.packet_key && ev.packet_key === state.selectedKey) || (state.selectedEventIdx === idx);
        const selCls = isSel ? "selected" : "";
        const slColor = THEME.slices[ev.slice] || THEME.textSec;
        return `<div class="log-row ${{selCls}}" data-pkey="${{esc(ev.packet_key || "")}}" data-tidx="${{idx}}">
          <span>${{ev.t_ms.toFixed(3)}}</span>
          <strong>${{esc(ev.type)}}</strong>
          <span style="color:${{slColor}}">${{esc(ev.slice || "-")}}</span>
          <span>${{esc(ev.layer)}}</span>
          <span style="color:${{THEME.textSec}};overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${{esc(ev.status || "")}}</span>
        </div>`;
      }}).join("");

      eventLog.querySelectorAll(".log-row").forEach(row => {{
        row.addEventListener("click", () => {{
          const pkey = row.getAttribute("data-pkey");
          const tidx = parseInt(row.getAttribute("data-tidx"), 10);
          state.playing = false;
          if (pkey && packetByKey.has(pkey)) {{
            state.selectedKey = pkey;
            state.selectedEventIdx = null;
            renderInspector(packetByKey.get(pkey));
          }} else if (!Number.isNaN(tidx) && tl[tidx]) {{
            state.selectedKey = null;
            state.selectedEventIdx = tidx;
            renderEventInspector(tl[tidx]);
          }}
          saveState();
          renderFrame();
        }});
      }});
    }}
  }}

  let lastWall = null;
  function tick(wallNow) {{
    if (state.playing) {{
      if (lastWall !== null) {{
        const dtWall = Math.min(80, wallNow - lastWall);
        state.tNs += dtWall * BASE_SIM_NS_PER_WALL_MS * state.speed;
        if (state.tNs >= tMax) {{
          state.tNs = tMax;
          state.playing = false;
        }}
        saveState();
      }}
      lastWall = wallNow;
      renderFrame();
    }} else {{
      lastWall = null;
    }}
    requestAnimationFrame(tick);
  }}

  playBtn.addEventListener("click", () => {{
    if (state.tNs >= tMax) state.tNs = tMin;
    state.playing = true;
    saveState();
  }});
  pauseBtn.addEventListener("click", () => {{
    state.playing = false;
    saveState();
    renderFrame();
  }});
  restartBtn.addEventListener("click", () => {{
    state.tNs = tMin;
    state.playing = true;
    saveState();
    renderFrame();
  }});
  speedSelect.addEventListener("change", () => {{
    state.speed = parseFloat(speedSelect.value) || 1;
    saveState();
  }});
  eventFilter.addEventListener("change", () => {{
    state.eventType = eventFilter.value;
    saveState();
    renderFrame();
  }});
  seekSlider.addEventListener("input", () => {{
    const pct = parseInt(seekSlider.value, 10) / 1000;
    state.tNs = Math.round(tMin + pct * (tMax - tMin));
    state.playing = false;
    saveState();
    renderFrame();
  }});

  if (state.selectedKey && packetByKey.has(state.selectedKey)) {{
    renderInspector(packetByKey.get(state.selectedKey));
  }} else if (state.selectedEventIdx != null && Array.isArray(DATA.timeline) && DATA.timeline[state.selectedEventIdx]) {{
    renderEventInspector(DATA.timeline[state.selectedEventIdx]);
  }}
  renderFrame();
  requestAnimationFrame(tick);
}})();
</script>
</body>
</html>
"""
