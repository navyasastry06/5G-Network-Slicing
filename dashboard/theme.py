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
    """Return restrained, border-driven CSS matching the analytics reference."""
    return f"""
    <style>
      :root {{
        --bg: {theme.bg};
        --card: {theme.card};
        --card-alt: {theme.card_alt};
        --text: {theme.text};
        --text-sec: {theme.text_secondary};
        --border: {theme.border};
        --accent: {theme.accent};
        --accent-soft: {theme.accent_soft};
      }}
      .stApp, [data-testid="stAppViewContainer"], .main {{
        background-color: {theme.bg};
        color: {theme.text};
      }}
      header[data-testid="stHeader"], [data-testid="stHeader"] {{
        background-color: {theme.bg} !important;
        color: {theme.text} !important;
        border-bottom: 1px solid {theme.border};
      }}
      [data-testid="stHeader"] * {{
        color: {theme.text_secondary} !important;
      }}
      [data-testid="stDecoration"] {{
        display: none;
      }}
      [data-testid="stSidebar"] {{
        background-color: {theme.card};
        border-right: 1px solid {theme.border};
      }}
      [data-testid="stSidebar"] * {{
        color: {theme.text};
      }}
      [data-baseweb="radio"] input:checked + div {{
        border-color: {theme.accent} !important;
      }}
      [data-baseweb="radio"] input:checked + div > div {{
        background-color: {theme.accent} !important;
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
        margin-bottom: 4px;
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
      [data-testid="stDataFrame"] {{
        border: 1px solid {theme.border};
        border-radius: 6px;
      }}
      [data-testid="stVerticalBlockBorderWrapper"] {{
        background: {theme.card};
        border-color: {theme.border} !important;
        border-radius: 8px !important;
      }}
      div[data-baseweb="select"] > div {{
        background-color: {theme.card};
        border-color: {theme.border};
      }}
    </style>
    """
