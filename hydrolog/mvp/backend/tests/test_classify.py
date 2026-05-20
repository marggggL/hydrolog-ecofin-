"""Unit tests for the rule-based classifier."""
import pytest

from classify import classify_reading


def test_clean_water_scores_high():
    result = classify_reading(ph=7.2, tds=180, turbidity=0.4)
    assert result["risk_level"] == "clean"
    assert result["quality_index"] >= 80
    assert result["parameters"]["ph"]["status"] == "safe"
    assert result["particle_load"] == "low"


def test_contaminated_water_scores_low():
    result = classify_reading(ph=4.5, tds=1400, turbidity=22)
    assert result["risk_level"] == "contaminated"
    assert result["quality_index"] < 50
    assert result["particle_load"] == "high"
    assert "полигон" in result["suggested_source"]


def test_moderate_water_when_one_parameter_off():
    # pH and turbidity fine, TDS in the warning band -> overall "moderate".
    result = classify_reading(ph=7.0, tds=720, turbidity=0.5)
    assert result["risk_level"] == "moderate"
    assert result["parameters"]["tds"]["status"] == "warning"


def test_invalid_ph_raises():
    with pytest.raises(ValueError):
        classify_reading(ph=15, tds=100, turbidity=1)
