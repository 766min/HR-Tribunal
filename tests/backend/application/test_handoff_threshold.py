from src.backend.application.experiments import handoff_experiment


def test_no_threshold_auto_drafts_when_every_calibration_case_is_wrong():
    result = handoff_experiment([(1, False, True, True)], [(1, False, True, False)])
    assert result["held_out"] == {"coverage": 0.0, "error_rate": None}
