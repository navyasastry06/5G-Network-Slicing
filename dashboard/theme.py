"""Centralized light/dark theme tokens and Plotly/CSS helpers."""

from __future__ import annotations

from dataclasses import dataclass

SLICE_COLORS = {
    "eMBB": "#3A7CA5",   # Restrained blue
    "URLLC": "#C87A3C",  # Muted orange
    "mMTC": "#4B8B6B",   # Muted green
    "Other": "#747B84",
}

OUTCOME_COLORS = {
    "ok": "#4B8B6B",
    "warn": "#C87A3C",
    "error": "#B85450",
}


@dataclass(frozen=True)
class ThemePalette:
    name: str
    bg: str
    card: str
    card_alt: str
    text: str
    text_secondary: str
    border: str
    accent: str
    accent_soft: str
    plotly_template: str


LIGHT_THEME = ThemePalette(
    name="light",
    bg="#F4F5F7",
    card="#FFFFFF",
    card_alt="#F8F9FB",
    text="#17191D",
    text_secondary="#747B84",
    border="#E3E6EA",
    accent="#527C9C",
    accent_soft="#EBF1F6",
    plotly_template="plotly_white",
)

DARK_THEME = ThemePalette(
    name="dark",
    bg="#17191D",
    card="#24282F",
    card_alt="#1E2228",
    text="#F1F3F5",
    text_secondary="#A8ADB5",
    border="#383D45",
    accent="#789DBB",
    accent_soft="#2A3440",
    plotly_template="plotly_dark",
)


def get_theme(mode: str) -> ThemePalette:
    return DARK_THEME if str(mode).lower() == "dark" else LIGHT_THEME


def build_global_css(theme: ThemePalette) -> str:
    """Return restrained, border-driven CSS consistent across Light and Dark modes."""
    is_dark = theme.name == "dark"
    json_key = "#82B1D9" if is_dark else "#2B5B84"
    json_str = "#7EC699" if is_dark else "#2E6F4E"
    json_num = "#E0A46B" if is_dark else "#A65C24"
    json_bool = "#C59AE8" if is_dark else "#6B3FA0"
    json_null = theme.text_secondary
    alert_bg = theme.card_alt
    scroll_thumb = "#4A505A" if is_dark else "#CBD1D8"
    return f"""
    <style>
      :root {{
        color-scheme: {theme.name};
        --bg: {theme.bg};
        --card: {theme.card};
        --card-alt: {theme.card_alt};
        --text: {theme.text};
        --text-sec: {theme.text_secondary};
        --border: {theme.border};
        --accent: {theme.accent};
        --accent-soft: {theme.accent_soft};
      }}
      html, body, .stApp, [data-testid="stAppViewContainer"], .main {{
        background-color: {theme.bg} !important;
        color: {theme.text} !important;
        color-scheme: {theme.name};
      }}
      header[data-testid="stHeader"], [data-testid="stHeader"] {{
        background-color: {theme.bg} !important;
        color: {theme.text} !important;
        border-bottom: 1px solid {theme.border};
      }}
      [data-testid="stHeader"] *,
      [data-testid="stToolbar"] button {{
        color: {theme.text_secondary} !important;
      }}
      [data-testid="stToolbar"] button:hover {{
        color: {theme.text} !important;
        background-color: {theme.accent_soft} !important;
      }}
      [data-testid="stToolbar"] svg {{
        color: {theme.text_secondary} !important;
      }}
      [data-testid="stToolbar"] svg path:not([fill="none"]),
      [data-testid="stToolbar"] svg circle:not([fill="none"]) {{
        fill: currentColor !important;
      }}
      [data-testid="stDecoration"] {{
        display: none;
      }}
      [data-testid="stSidebar"] {{
        background-color: {theme.card} !important;
        border-right: 1px solid {theme.border};
      }}
      [data-testid="stSidebar"] * {{
        color: {theme.text};
      }}
      /* Sidebar radio circles (Streamlit 1.68+ React Aria + BaseWeb fallback) */
      [data-testid="stRadioOption"] > div > div:first-child {{
        background-color: {theme.card_alt} !important;
        border: 1.5px solid {theme.text_secondary} !important;
        box-sizing: border-box !important;
      }}
      [data-testid="stRadioOption"] > div > div:first-child > div {{
        background-color: transparent !important;
      }}
      [data-testid="stRadioOption"]:hover > div > div:first-child {{
        border-color: {theme.accent} !important;
      }}
      [data-selected="true"] [data-testid="stRadioOption"] > div > div:first-child,
      [data-testid="stRadioOption"][data-selected="true"] > div > div:first-child {{
        background-color: {theme.accent} !important;
        border-color: {theme.accent} !important;
      }}
      [data-selected="true"] [data-testid="stRadioOption"] > div > div:first-child > div,
      [data-testid="stRadioOption"][data-selected="true"] > div > div:first-child > div {{
        background-color: #FFFFFF !important;
      }}
      [data-testid="stRadio"] [data-baseweb="radio"] > div:first-child {{
        background-color: {theme.card_alt} !important;
        border-color: {theme.text_secondary} !important;
      }}
      [data-testid="stRadio"] [data-baseweb="radio"] input:checked + div {{
        background-color: {theme.card_alt} !important;
        border-color: {theme.accent} !important;
      }}
      [data-testid="stRadio"] [data-baseweb="radio"] input:checked + div > div {{
        background-color: {theme.accent} !important;
      }}
      [data-testid="stRadio"] [data-baseweb="radio"] input:not(:checked) + div > div {{
        background-color: transparent !important;
      }}
      /* Scrollbars */
      ::-webkit-scrollbar {{
        width: 8px;
        height: 8px;
      }}
      ::-webkit-scrollbar-track {{
        background: {theme.bg};
      }}
      ::-webkit-scrollbar-thumb {{
        background: {scroll_thumb};
        border-radius: 4px;
      }}
      .block-container {{
        padding-top: 3.75rem;
        padding-bottom: 2rem;
        max-width: 1400px;
      }}
      h1, h2, h3, h4, p, span, label, div {{
        color: {theme.text};
      }}
      .caption-muted {{
        color: {theme.text_secondary};
        font-size: 0.85rem;
      }}
      .topbar-wrap {{
        background: {theme.card};
        border: 1px solid {theme.border};
        border-radius: 8px;
        padding: 14px 18px;
        margin-bottom: 16px;
      }}
      .topbar-title {{
        font-size: 1.15rem;
        font-weight: 600;
        color: {theme.text};
        margin: 0;
      }}
      .topbar-sub {{
        font-size: 0.8rem;
        color: {theme.text_secondary};
        margin-top: 2px;
      }}
      .kpi-card {{
        background: {theme.card};
        border: 1px solid {theme.border};
        border-radius: 8px;
        padding: 16px 18px;
      }}
      .kpi-label {{
        color: {theme.text_secondary};
        font-size: 0.78rem;
        font-weight: 500;
        text-transform: uppercase;
        letter-spacing: 0.03em;
      }}
      .kpi-value {{
        color: {theme.text};
        font-size: 1.55rem;
        font-weight: 600;
        margin: 4px 0 2px 0;
        font-variant-numeric: tabular-nums;
      }}
      .kpi-help {{
        color: {theme.text_secondary};
        font-size: 0.75rem;
      }}
      .section-card {{
        background: {theme.card};
        border: 1px solid {theme.border};
        border-radius: 8px;
        padding: 16px 18px;
        margin-bottom: 14px;
      }}
      .section-title {{
        font-size: 0.95rem;
        font-weight: 600;
        color: {theme.text};
        margin-bottom: 8px;
      }}
      .notice-banner {{
        background: {theme.card_alt};
        border: 1px solid {theme.border};
        border-left: 3px solid {theme.accent};
        border-radius: 6px;
        padding: 10px 14px;
        font-size: 0.84rem;
        color: {theme.text};
        margin-bottom: 12px;
      }}
      .badge {{
        display: inline-block;
        padding: 2px 8px;
        border-radius: 4px;
        font-size: 0.72rem;
        font-weight: 600;
        border: 1px solid {theme.border};
        background: {theme.card_alt};
        color: {theme.text_secondary};
      }}
      .badge-ok {{
        color: {OUTCOME_COLORS["ok"]};
        border-color: {OUTCOME_COLORS["ok"]};
      }}
      .badge-warn {{
        color: {OUTCOME_COLORS["warn"]};
        border-color: {OUTCOME_COLORS["warn"]};
      }}
      /* Containers & expanders */
      [data-testid="stVerticalBlockBorderWrapper"] {{
        background: {theme.card};
        border-color: {theme.border} !important;
        border-radius: 8px !important;
      }}
      [data-testid="stExpander"] {{
        background-color: {theme.card} !important;
        border: 1px solid {theme.border} !important;
        border-radius: 8px !important;
      }}
      [data-testid="stExpander"] details,
      [data-testid="stExpander"] summary {{
        background-color: {theme.card} !important;
        color: {theme.text} !important;
        border-radius: 8px !important;
      }}
      [data-testid="stExpander"] summary:hover {{
        background-color: {theme.card_alt} !important;
      }}
      [data-testid="stExpander"] svg {{
        fill: {theme.text_secondary} !important;
        color: {theme.text_secondary} !important;
      }}
      /* Selectbox & dropdown popovers (Streamlit 1.68+ React Aria + BaseWeb fallback) */
      [data-testid="stSelectbox"] div[role="group"],
      [data-testid="stSelectbox"] > div > div,
      [data-testid="stSelectbox"] > div > div > div,
      div[data-baseweb="select"] > div {{
        background-color: {theme.card} !important;
        border-color: {theme.border} !important;
        color: {theme.text} !important;
        border-radius: 6px !important;
      }}
      [data-testid="stSelectbox"] div[role="group"]:hover,
      [data-testid="stSelectbox"] > div > div:hover,
      div[data-baseweb="select"] > div:hover {{
        border-color: {theme.accent} !important;
      }}
      [data-testid="stSelectbox"] input,
      [data-testid="stSelectbox"] button,
      [data-testid="stSelectbox"] span,
      div[data-baseweb="select"] *,
      div[data-baseweb="select"] input {{
        background-color: transparent !important;
        color: {theme.text} !important;
        -webkit-text-fill-color: {theme.text} !important;
        caret-color: {theme.text} !important;
      }}
      [data-testid="stSelectbox"] svg,
      div[data-baseweb="select"] svg {{
        color: {theme.text_secondary} !important;
      }}
      [data-testid="stSelectbox"] svg path:not([fill="none"]),
      div[data-baseweb="select"] svg path:not([fill="none"]) {{
        fill: currentColor !important;
      }}
      /* Open dropdown portal (div, not ul in Streamlit 1.68+) */
      [data-testid="stSelectboxVirtualDropdown"],
      [data-testid="stSelectboxVirtualDropdown"] > div,
      [data-testid="stSelectboxVirtualDropdown"] [role="listbox"],
      div[role="listbox"],
      ul[role="listbox"],
      ul[role="menu"],
      div[data-baseweb="popover"],
      div[data-baseweb="popover"] > div,
      div[data-baseweb="popover"] > div > div,
      div[data-baseweb="menu"] {{
        background-color: {theme.card} !important;
        border-color: {theme.border} !important;
        color: {theme.text} !important;
      }}
      [data-testid="stSelectboxVirtualDropdown"],
      div[data-baseweb="popover"] > div {{
        border: 1px solid {theme.border} !important;
        border-radius: 6px !important;
        box-shadow: 0 8px 24px rgba(0, 0, 0, {"0.45" if is_dark else "0.10"}) !important;
      }}
      [data-testid="stSelectboxVirtualDropdown"] [role="option"],
      [role="listbox"] [role="option"],
      li[role="option"],
      li[role="menuitem"],
      div[data-baseweb="menu"] li {{
        background-color: {theme.card} !important;
        color: {theme.text} !important;
      }}
      [data-testid="stSelectboxVirtualDropdown"] [role="option"] *,
      [role="listbox"] [role="option"] *,
      li[role="option"] *,
      li[role="menuitem"] * {{
        color: {theme.text} !important;
      }}
      [data-testid="stSelectboxVirtualDropdown"] [role="option"]:hover,
      [data-testid="stSelectboxVirtualDropdown"] [role="option"][data-hovered],
      [data-testid="stSelectboxVirtualDropdown"] [role="option"][data-focused],
      [data-testid="stSelectboxVirtualDropdown"] [role="option"][data-item-hl],
      [data-testid="stSelectboxVirtualDropdown"] [role="option"][aria-selected="true"],
      [role="listbox"] [role="option"]:hover,
      [role="listbox"] [role="option"][data-hovered],
      [role="listbox"] [role="option"][data-focused],
      [role="listbox"] [role="option"][aria-selected="true"],
      li[role="option"]:hover,
      li[role="option"][aria-selected="true"],
      li[role="option"][aria-highlighted="true"],
      li[role="menuitem"]:hover {{
        background-color: {theme.accent_soft} !important;
        color: {theme.text} !important;
      }}
      /* Number input (Streamlit 1.68+ + BaseWeb fallback) */
      [data-testid="stNumberInputContainer"],
      [data-testid="stNumberInput"] div[data-baseweb="input"],
      [data-testid="stNumberInput"] div[data-baseweb="base-input"] {{
        background-color: {theme.card_alt} !important;
        border-color: {theme.border} !important;
        color: {theme.text} !important;
        border-radius: 6px !important;
      }}
      [data-testid="stNumberInputField"],
      [data-testid="stNumberInput"] input {{
        background-color: transparent !important;
        color: {theme.text} !important;
        -webkit-text-fill-color: {theme.text} !important;
      }}
      [data-testid="stNumberInputStepUp"],
      [data-testid="stNumberInputStepDown"],
      [data-testid="stNumberInput"] button {{
        background-color: {theme.card_alt} !important;
        border-color: {theme.border} !important;
        color: {theme.text} !important;
      }}
      [data-testid="stNumberInputStepUp"]:hover,
      [data-testid="stNumberInputStepDown"]:hover,
      [data-testid="stNumberInput"] button:hover {{
        background-color: {theme.accent_soft} !important;
      }}
      [data-testid="stNumberInput"] button svg path:not([fill="none"]) {{
        fill: {theme.text_secondary} !important;
      }}
      /* Buttons & download buttons */
      [data-testid="stButton"] button,
      [data-testid="stDownloadButton"] button {{
        background-color: {theme.card_alt} !important;
        border: 1px solid {theme.border} !important;
        color: {theme.text} !important;
        border-radius: 6px !important;
      }}
      [data-testid="stButton"] button:hover:not(:disabled),
      [data-testid="stDownloadButton"] button:hover:not(:disabled) {{
        background-color: {theme.accent_soft} !important;
        border-color: {theme.accent} !important;
        color: {theme.text} !important;
      }}
      [data-testid="stButton"] button:disabled,
      [data-testid="stDownloadButton"] button:disabled {{
        opacity: 0.45 !important;
        color: {theme.text_secondary} !important;
      }}
      /* Alerts (st.info / st.warning / st.success / st.error) */
      [data-testid="stAlert"] {{
        background-color: {alert_bg} !important;
        border: 1px solid {theme.border} !important;
        border-radius: 6px !important;
      }}
      [data-testid="stAlert"] * {{
        color: {theme.text} !important;
      }}
      /* Tooltips & element toolbars */
      [data-testid="stTooltipContent"],
      div[role="tooltip"],
      [data-baseweb="tooltip"] {{
        background-color: {theme.card} !important;
        border: 1px solid {theme.border} !important;
        color: {theme.text} !important;
      }}
      [data-testid="stTooltipContent"] *,
      div[role="tooltip"] * {{
        color: {theme.text} !important;
      }}
      [data-testid="stElementToolbar"] {{
        background-color: {theme.card} !important;
        border: 1px solid {theme.border} !important;
      }}
      [data-testid="stElementToolbar"] button,
      [data-testid="stElementToolbar"] svg {{
        color: {theme.text_secondary} !important;
        fill: {theme.text_secondary} !important;
      }}
      [data-testid="stElementToolbar"] button:hover {{
        background-color: {theme.accent_soft} !important;
      }}
      /* Streamlit main menu popover */
      div[data-testid="stMainMenuPopover"],
      div[data-testid="stMainMenuPopover"] > div,
      div[data-testid="stMainMenuList"] {{
        background-color: {theme.card} !important;
        border-color: {theme.border} !important;
        color: {theme.text} !important;
      }}
      div[data-testid="stMainMenuPopover"] li:hover {{
        background-color: {theme.accent_soft} !important;
      }}
      /* Fallback st.json styling */
      [data-testid="stJson"] {{
        background-color: {theme.card_alt} !important;
        border: 1px solid {theme.border} !important;
        border-radius: 6px !important;
        padding: 10px 12px !important;
      }}
      [data-testid="stJson"] * {{
        color: {theme.text} !important;
      }}
      /* Theme-native HTML tables */
      .data-table-wrap {{
        width: 100%;
        overflow-x: auto;
        overflow-y: auto;
        border: 1px solid {theme.border};
        border-radius: 6px;
        background: {theme.card};
      }}
      .data-table {{
        width: 100%;
        border-collapse: collapse;
        font-size: 0.83rem;
        font-variant-numeric: tabular-nums;
        background: {theme.card};
        color: {theme.text};
      }}
      .data-table thead th {{
        position: sticky;
        top: 0;
        z-index: 1;
        background: {theme.card_alt};
        color: {theme.text_secondary};
        font-weight: 600;
        font-size: 0.76rem;
        text-align: left;
        padding: 9px 12px;
        border-bottom: 1px solid {theme.border};
        white-space: nowrap;
      }}
      .data-table thead th.num,
      .data-table tbody td.num {{
        text-align: right;
      }}
      .data-table tbody td {{
        padding: 8px 12px;
        border-bottom: 1px solid {theme.border};
        color: {theme.text};
        white-space: nowrap;
      }}
      .data-table tbody tr:last-child td {{
        border-bottom: none;
      }}
      .data-table tbody tr:hover td {{
        background: {theme.accent_soft};
      }}
      .data-table-empty {{
        padding: 12px;
        font-size: 0.84rem;
        color: {theme.text_secondary};
        background: {theme.card_alt};
        border: 1px solid {theme.border};
        border-radius: 6px;
      }}
      /* Theme-native JSON viewer */
      .json-viewer {{
        margin: 0;
        padding: 12px 14px;
        max-height: 440px;
        overflow: auto;
        background: {theme.card_alt};
        border: 1px solid {theme.border};
        border-radius: 6px;
        font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
        font-size: 0.79rem;
        line-height: 1.5;
        color: {theme.text};
        white-space: pre;
      }}
      .json-key {{ color: {json_key}; }}
      .json-str {{ color: {json_str}; }}
      .json-num {{ color: {json_num}; }}
      .json-bool {{ color: {json_bool}; }}
      .json-null {{ color: {json_null}; font-style: italic; }}
      .json-punct {{ color: {theme.text_secondary}; }}
      /* Plotly modebar transparency */
      .js-plotly-plot .plotly .modebar {{
        background: transparent !important;
      }}
      .js-plotly-plot .plotly .modebar-btn path {{
        fill: {theme.text_secondary} !important;
      }}
      .js-plotly-plot .plotly .modebar-btn:hover path {{
        fill: {theme.text} !important;
      }}
    </style>
    """
