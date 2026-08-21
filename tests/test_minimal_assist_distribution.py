"""Regression checks for the deliberately narrow HA Assist distribution."""

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_distribution_contains_only_the_assist_bridge_plugin() -> None:
    """Do not reintroduce local microphone/STT/TTS or duplicate HA tooling."""
    assert (PROJECT_ROOT / "plugins" / "ha_assist_bridge" / "__init__.py").is_file()
    assert not (PROJECT_ROOT / "plugins" / "voice_stack").exists()
    assert not (PROJECT_ROOT / "plugins" / "home_assistant").exists()


def test_home_assistant_component_does_not_offer_local_voice_engines() -> None:
    """HA owns the voice pipeline; this component only supplies conversation."""
    config_flow = (PROJECT_ROOT / "custom_components" / "hermes" / "config_flow.py").read_text()
    assert "tts_engine" not in config_flow
    assert "stt_engine" not in config_flow
    assert "wake_word" not in config_flow
