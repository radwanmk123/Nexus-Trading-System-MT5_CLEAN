from shared.kill_switch import is_kill_switch_active, kill_switch_reason


def test_kill_switch_bool_shapes():
    assert is_kill_switch_active(True) is True
    assert is_kill_switch_active(False) is False
    assert is_kill_switch_active(None) is False


def test_kill_switch_dict_shapes():
    assert is_kill_switch_active({"reason": "anti_tilt"}) is True
    assert is_kill_switch_active({"active": True, "reason": "manual"}) is True
    assert is_kill_switch_active({"active": False, "reason": "reset"}) is False
    assert kill_switch_reason({"reason": "anti_tilt"}) == "anti_tilt"
    assert kill_switch_reason(True, default="active") == "active"
