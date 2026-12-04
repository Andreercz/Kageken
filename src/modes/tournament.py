"""Tournament mode logic: a 16-fighter knockout bracket.

The human player and 15 AI fighters (random characters, duplicates allowed)
are placed in a bracket. Every round the player fights their opponent; all
AI-vs-AI matches of that round are simulated in the background, the winner
being drawn at random, weighted by the fighters' stats. The AI gets stronger
every round.

This module contains no drawing code; the screens live in
:mod:`src.modes.tournament_scenes`.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from src.game.characters import ROSTER, CharacterStats
from src.game.settings import Difficulty

SIZE = 16
ROUND_NAMES = ("Achtelfinale", "Viertelfinale", "Halbfinale", "Finale")
# AI difficulty per round: easy at first, hard in the semi-final and final.
ROUND_DIFFICULTY = (Difficulty.EASY, Difficulty.MEDIUM, Difficulty.HARD, Difficulty.HARD)
AI_NAMES = (
    "Akira", "Benji", "Chiyo", "Daichi", "Emi", "Fumio", "Goro", "Haruka",
    "Isamu", "Jun", "Kaito", "Mika", "Nobu", "Rina", "Shin", "Taro", "Umeko",
)


@dataclass(frozen=True)
class Participant:
    """One fighter in the bracket."""

    name: str
    stats: CharacterStats
    is_player: bool = False


@dataclass
class Match:
    """A pairing of two participants (indices into ``Tournament.participants``)."""

    a: int
    b: int
    winner: int | None = None

    @property
    def decided(self) -> bool:
        return self.winner is not None

    def loser(self) -> int | None:
        if self.winner is None:
            return None
        return self.b if self.winner == self.a else self.a


def strength(stats: CharacterStats) -> float:
    """Rough fighting strength of a character, used for simulated matches."""
    return (stats.max_hp / 100) * stats.damage_mult * (stats.walk_speed / 270) ** 0.3


def win_chance(a: CharacterStats, b: CharacterStats) -> float:
    """Probability that ``a`` beats ``b`` in a simulated match."""
    sa, sb = strength(a), strength(b)
    return sa / (sa + sb)


@dataclass
class Tournament:
    """State of one tournament run."""

    participants: list[Participant]
    rounds: list[list[Match]] = field(default_factory=list)
    rng: random.Random = field(default_factory=random.Random)

    # ------------------------------------------------------------ creation
    @classmethod
    def create(cls, player: CharacterStats, rng: random.Random | None = None,
               player_name: str = "Du") -> Tournament:
        """Bracket with the player and 15 AI fighters in random positions."""
        rng = rng or random.Random()
        names = rng.sample(AI_NAMES, SIZE - 1)
        people = [Participant(player_name, player, is_player=True)]
        people += [Participant(name, rng.choice(ROSTER)) for name in names]
        rng.shuffle(people)
        first_round = [Match(i, i + 1) for i in range(0, SIZE, 2)]
        return cls(people, [first_round], rng)

    # ------------------------------------------------------------- queries
    @property
    def player_index(self) -> int:
        return next(i for i, p in enumerate(self.participants) if p.is_player)

    @property
    def round_index(self) -> int:
        """Index of the current (latest) round: 0 = round of 16 ... 3 = final."""
        return len(self.rounds) - 1

    @property
    def round_name(self) -> str:
        return ROUND_NAMES[self.round_index]

    @property
    def difficulty(self) -> Difficulty:
        return ROUND_DIFFICULTY[self.round_index]

    def player_match(self) -> Match | None:
        """The player's match in the current round (None if eliminated)."""
        for match in self.rounds[-1]:
            if self.player_index in (match.a, match.b):
                return match
        return None

    def opponent(self) -> Participant | None:
        match = self.player_match()
        if match is None:
            return None
        other = match.b if match.a == self.player_index else match.a
        return self.participants[other]

    @property
    def player_eliminated(self) -> bool:
        match = self.player_match()
        return match is not None and match.decided and match.winner != self.player_index

    @property
    def finished(self) -> bool:
        """The final has been played or the player is out."""
        final_done = len(self.rounds) == len(ROUND_NAMES) and self.rounds[-1][0].decided
        return final_done or self.player_eliminated

    @property
    def champion(self) -> Participant | None:
        if len(self.rounds) == len(ROUND_NAMES) and self.rounds[-1][0].decided:
            winner = self.rounds[-1][0].winner
            assert winner is not None
            return self.participants[winner]
        return None

    @property
    def player_won(self) -> bool:
        champion = self.champion
        return champion is not None and champion.is_player

    def is_out(self, index: int) -> bool:
        """Has participant ``index`` lost a match already?"""
        return any(m.loser() == index for r in self.rounds for m in r)

    # ------------------------------------------------------------- progress
    def simulate(self, match: Match) -> None:
        """Decide an AI-vs-AI match by a weighted coin flip."""
        a, b = self.participants[match.a], self.participants[match.b]
        match.winner = match.a if self.rng.random() < win_chance(a.stats, b.stats) else match.b

    def record_player_result(self, won: bool) -> None:
        """Enter the player's result, simulate the rest and open the next round."""
        match = self.player_match()
        if match is None or match.decided:
            raise RuntimeError("the player has no open match")
        other = match.b if match.a == self.player_index else match.a
        match.winner = self.player_index if won else other
        for m in self.rounds[-1]:
            if not m.decided:
                self.simulate(m)
        if won and self.round_index + 1 < len(ROUND_NAMES):
            winners = [m.winner for m in self.rounds[-1]]
            self.rounds.append([Match(winners[i], winners[i + 1])  # type: ignore[arg-type]
                                for i in range(0, len(winners), 2)])

    def reached(self) -> str:
        """Text for the result screen: how far the player got."""
        if self.player_won:
            return "Turniersieger"
        return ROUND_NAMES[self.round_index]
