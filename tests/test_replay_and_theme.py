"""Tests for centralized light/dark theme tokens and replay component rendering."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "dashboard") not in sys.path:
    sys.path.insert(0, str(ROOT / "dashboard"))

from event_processor import build_replay_payload, load_experiment_dataset  # noqa: E402
from replay_component import render_replay_html  # noqa: E402
from theme import DARK_THEME, LIGHT_THEME, SLICE_COLORS, get_theme  # noqa: E402


class ReplayAndThemeTests(unittest.TestCase):
    def test_theme_tokens_match_spec(self) -> None:
        self.assertEqual(LIGHT_THEME.bg, "#F4F5F7")
        self.assertEqual(LIGHT_THEME.card, "#FFFFFF")
        self.assertEqual(LIGHT_THEME.text, "#17191D")
        self.assertEqual(LIGHT_THEME.text_secondary, "#747B84")
        self.assertEqual(LIGHT_THEME.border, "#E3E6EA")
        self.assertEqual(LIGHT_THEME.accent, "#527C9C")

        self.assertEqual(DARK_THEME.bg, "#17191D")
        self.assertEqual(DARK_THEME.card, "#24282F")
        self.assertEqual(DARK_THEME.text, "#F1F3F5")
        self.assertEqual(DARK_THEME.text_secondary, "#A8ADB5")
        self.assertEqual(DARK_THEME.border, "#383D45")
        self.assertEqual(DARK_THEME.accent, "#789DBB")

        self.assertEqual(get_theme("light"), LIGHT_THEME)
        self.assertEqual(get_theme("dark"), DARK_THEME)
        self.assertEqual(set(SLICE_COLORS.keys()), {"eMBB", "URLLC", "mMTC", "Other"})

    def test_replay_html_renders_both_themes_and_empty_state(self) -> None:
        ds = load_experiment_dataset(ROOT / "results/experiment-1", "qos", "QoS")
        payload = build_replay_payload(ds)
        html_light = render_replay_html(payload, LIGHT_THEME)
        html_dark = render_replay_html(payload, DARK_THEME)
        self.assertIn("topologySvg", html_light)
        self.assertIn("requestAnimationFrame", html_light)
        self.assertIn(LIGHT_THEME.card, html_light)
        self.assertIn(DARK_THEME.card, html_dark)
        self.assertIn("5g_replay_state_", html_light)
        self.assertIn('"experiment_key":"qos"', html_light)


if __name__ == "__main__":
    unittest.main()
