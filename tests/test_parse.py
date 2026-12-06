from run_eval import parse


def test_parse_tolerates_comments_commas_and_thinking():
    reply = '<think>{"chemistry": "x"}</think>```json\n{"chemistry": "LFP", // pick\n "power_kw": 2,000, "energy_kwh": 1.5,}\n```'
    assert parse(reply) == {"chemistry": "LFP", "power_kw": 2000, "energy_kwh": 1.5}


def test_parse_keeps_urls_in_strings():
    assert parse('{"reason": "see https://nrel.gov/atb"}')["reason"] == "see https://nrel.gov/atb"
