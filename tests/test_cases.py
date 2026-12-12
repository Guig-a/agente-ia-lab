from pathlib import Path

from squads.spec.baseline import load_case

CASES = Path("eval/cases/spec")


def test_three_fictional_briefings_match_the_case_schema() -> None:
    profiles = sorted(load_case(str(path)).perfil for path in CASES.glob("*.json"))

    assert profiles == ["completo", "contraditorio", "vago"]
