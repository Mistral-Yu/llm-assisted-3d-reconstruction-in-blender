"""Locate the distributed skill from repository tests."""

from pathlib import Path

SKILL_SCRIPTS = (
    Path(__file__).resolve().parents[1]
    / "skills"
    / "llm-assisted-3d-reconstruction"
    / "scripts"
)
