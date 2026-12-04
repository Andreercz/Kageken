"""Smoke test for the balancing helper (AI player plays a story level)."""

from __future__ import annotations

from src.story.balance import main, simulate


def test_ai_player_clears_level_one() -> None:
    stats = simulate(1, runs=1)
    assert stats.level == 1 and stats.runs == 1
    assert stats.win_rate == 1.0                   # the first level must be easy
    assert 0 < stats.hp <= 1
    assert stats.time < stats.time_limit


def test_command_line_prints_a_table(capsys) -> None:  # noqa: ANN001
    main(["1", "-n", "1"])
    out = capsys.readouterr().out
    assert "Lvl" in out and out.strip().splitlines()[-1].split()[0] == "1"
