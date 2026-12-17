# Kageken 影拳 – Shadow Fist

**Kageken** is a 2D arcade fighting game written in Python with Pygame. Fight a
friend on one keyboard, battle through a 30-level story mode, win a 16-fighter
tournament – or face the **Shadow AI**, an opponent that learns your fighting
style from recorded matches using machine learning.

All characters, names and graphics are original. Every fighter, effect and
arena is drawn in code – no image files are needed.

> School project for the course FSKI2_KISE_2627.
> The AI was developed along the **CRISP-DM** process, with a dedicated
> **data quality** check of the training data.
> 🇩🇪 [Deutsche Version](README.de.md)

---

## Features

- **4 game modes:** Story, Player vs Player, Player vs AI, Tournament
- **10 playable fighters** with their own stats and special attacks, plus a
  random pick with a roulette animation
- **10 animated arenas** with weather effects (rain, snow, cherry blossoms …)
- **Combos, sweeps, flying kicks and knockdowns**
- **Story mode:** 30 levels of enemy waves, mini-bosses, two bosses with a
  second phase, 1–3 stars per level and a save game
- **Tournament:** 16 fighters, round of 16 → quarter-final → semi-final → final
- **Shadow AI:** a Random Forest / Decision Tree trained on your own matches,
  with a rule-based AI as fallback
- **Data quality report** and model evaluation with charts
- Rebindable controls, fullscreen and sharp HiDPI/Retina rendering
- Unit and integration tests (pytest), linting (ruff) and type checks (mypy)

## Installation

Requires **Python 3.11** or newer.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install -r requirements-dev.txt   # optional: ruff, mypy
```

## Running the game

```bash
python main.py
```

In PyCharm: right-click `main.py` → *Run 'main'*.
`python main.py --wellen` starts a short wave-fight demo.

## Controls

| Action | Player 1 | Player 2 |
|---|---|---|
| Walk | A / D | ← / → |
| Jump | W | ↑ |
| Crouch | S | ↓ |
| Light punch | F | J |
| Heavy punch | G | K |
| Kick | H | L |
| Special attack | R | U |
| Block | hold away from the opponent | hold away from the opponent |

- Menus: arrow keys + Enter, Esc = back
- In a fight: Esc = pause, F1 = show hitboxes
- Fullscreen: F11 or Cmd/Alt + Enter
- All keys can be rebound under **Einstellungen → Steuerung anpassen**
  (Settings → Controls), saved in `data/options.json`.

> The in-game menus are in German; this README gives the English meaning next
> to each menu label.

## Game modes

### Player vs Player / Player vs AI
Best of 3 rounds, 60 seconds each. When time runs out, the fighter with the
higher HP percentage wins. Blocked attacks deal only 20 % damage.
Against the AI you choose the difficulty (Easy / Medium / Hard) and the
opponent type: **Automatic** (trained model, otherwise rule-based AI) or
**Rule-based AI**.

Flow: mode → character select → arena select → fight.

### Story
- 30 levels made of **waves** of enemies coming from the left and right.
  Later levels have more waves and stronger enemies.
- Health is partly restored between waves (35 %, 50 % before a boss wave).
- **Mini-bosses** in levels 5, 10, 20 and 25, **bosses** in levels 15 and 30.
  Bosses switch between three attack patterns and become enraged below 50 %
  HP (phase 2).
- **Stars:** 1 star for clearing the level, 2 stars with more than 50 % HP
  left, 3 stars when also beating the time limit (90 stars in total).
- Progress is saved in `data/story_progress.json`; press **R** in the level
  select to reset it.

The level table was balanced with a headless simulation tool:

```bash
python -m src.story.balance              # all levels, 3 runs each
python -m src.story.balance 5 15 30 -n 5 # selected levels
```

### Tournament
Pick a fighter; 15 AI fighters with random characters join the bracket. KO
system from the round of 16 to the final. The bracket is shown before every
fight, the AI gets stronger each round, and the winner receives a trophy.

## Combos

A hit (even a blocked one) can be cancelled into the next attack.

| Combo | Input | Result |
|---|---|---|
| Triple strike | Light · Light · Light | jab, straight, uppercut – knockdown |
| Whirlwind | Light · Light · Kick | jab, straight, spin kick – far knockdown |
| Double kick | Kick · Kick | kick, spin kick – knockdown |
| Hammer | Light · Heavy | jab into heavy punch |
| Special cancel | any hit · Special | cancel into the special attack |

**Crouch + Kick** is a sweep, **Kick in the air** is a flying kick. From the
third hit of a combo the damage drops by 10 % per hit (minimum 50 %).

## Characters

| Name | Style | HP | Damage | Speed | Jump | Special attack (cooldown) |
|---|---|---|---|---|---|---|
| Kage | balanced | 100 | 1.0 | 280 | 950 | Shadow Dash – dash with a strike (5 s) |
| Raiko | powerhouse | 120 | 1.2 | 220 | 840 | Thunder Hammer – huge hit zone (5 s) |
| Yuki | fast | 95 | 0.95 | 340 | 1020 | Frost Shard – high projectile (2.5 s) |
| Tetsu | tank | 125 | 1.0 | 200 | 780 | Earth Wave – ground wave, can't be ducked (4.5 s) |
| Hana | acrobat | 100 | 1.0 | 300 | 1100 | Crescent Moon – rising kick (3.5 s) |
| Mamushi | long range | 90 | 1.05 | 260 | 930 | Viper Bite – very long thrust (3.5 s) |
| Ren | fire fighter | 105 | 1.1 | 270 | 960 | Fireball – large fireball (3 s) |
| Sora | wind runner | 90 | 0.95 | 330 | 1080 | Whirl Kick – gliding spin kick (3.5 s) |
| Kuro | samurai | 105 | 1.15 | 240 | 880 | Iaido Slash – long-reach sword draw (4.5 s) |
| Mei | shrine keeper | 95 | 0.95 | 270 | 960 | Binding Seal – slow seal that stuns (4 s) |

## The Shadow AI (CRISP-DM)

The AI opponent learns to play like the human players. Its development follows
the six phases of **CRISP-DM**:

| Phase | Implementation |
|---|---|
| Business Understanding | Goal: an AI opponent that imitates the players' style and can be set to different strengths |
| Data Understanding | `src/ai/data_logger.py` records the game state and the player's action during fights |
| Data Preparation | `src/ai/data_quality.py` (check and clean), `src/ai/data_preparation.py` (balancing, train/test split) |
| Modeling | `src/ai/train.py` – Random Forest or Decision Tree (scikit-learn) |
| Evaluation | `src/ai/evaluate.py` – accuracy, balanced accuracy, confusion matrix |
| Deployment | `src/ai/model_policy.py` – the game loads the model, with the rule-based AI as fallback |

### Training your own Shadow AI

1. Under **Einstellungen** (settings) set **"KI-Training aufzeichnen: AN"**
   (record AI training: on) and play some fights.
   Only human players are recorded (`data/raw/session_*.csv`).
2. Run the whole pipeline:

   ```bash
   python -m src.ai.pipeline
   ```

   or the single steps:

   ```bash
   python -m src.ai.data_quality       # report: reports/data_quality/
   python -m src.ai.data_preparation   # data/processed/train.csv, test.csv
   python -m src.ai.train              # models/kageken_model.joblib
   python -m src.ai.evaluate           # report: reports/evaluation/
   ```

3. In the next fight against the AI, "Schatten-KI" (Shadow AI) appears under
   the opponent's health bar.

### How the AI works
- It sees the same information as a player: distance, HP, whether the
  opponent is attacking, cooldowns, projectiles (`src/ai/features.py`).
- It controls its fighter through the **same input interface** as a human
  (`FighterInput`) – no special privileges.
- The model predicts a probability for each action and the AI samples from
  it, so it copies the player's *mix* of actions, not just one habit.
- **Difficulty** = reaction time + decisions per second + share of random or
  wrong actions:

  | | Reaction time | Error rate |
  |---|---|---|
  | Easy | ~0.37 s | 35 % |
  | Medium | ~0.22 s | 15 % |
  | Hard | ~0.10 s | 4 % |

- If no suitable model exists (missing, broken or from another game version),
  the rule-based AI takes over.

### Data quality
`src/ai/data_quality.py` checks the recorded data before training and writes a
report with charts (before and after cleaning):

| Criterion | Check |
|---|---|
| Completeness | missing values |
| Accuracy / Validity | plausible value ranges (e.g. HP 0..max, distance ≥ 0) |
| Consistency | uniform columns, formats and data types |
| Uniqueness | duplicate rows |
| Timeliness | only data from the current game version |
| Relevance | feature importance of the model |
| Class balance | distribution of the recorded actions |

The cleaning step logs how many rows were removed or corrected.

### Demo data (for trying it out)

```bash
python -m src.ai.generate_demo_data --matches 40 --inject-errors
python -m src.ai.pipeline --include-sim
```

Demo data comes from AI-vs-AI fights, is marked `mode = sim` and is excluded
from training by default. `--inject-errors` adds faulty rows so the data
quality checks have something to find.

## Tests and code quality

```bash
python -m pytest            # unit and integration tests
ruff check .                # PEP 8, import order, common bugs
mypy src main.py            # type hints
```

Tests cover damage and blocking, hitboxes, round logic, special attacks and
combos, AI behaviour and difficulty, recording, every data quality dimension,
the ML pipeline, the tournament, waves, story progress, bosses and the
balancing tool. Tests never write to the real save files.

## Project structure

```
Kageken/
├── main.py                  entry point
├── requirements.txt         runtime dependencies
├── requirements-dev.txt     ruff, mypy
├── pyproject.toml           pytest, ruff and mypy settings
├── src/
│   ├── game/                game loop, fighters, characters, UI, menus, wave fights
│   │   └── graphics/        skeleton, poses, faces, effects, arenas
│   ├── modes/               tournament
│   ├── story/               levels, bosses, stars, save game, balancing
│   ├── controllers/         keyboard and AI controllers, actions
│   └── ai/                  recording, data quality, preparation, training, evaluation
├── data/                    raw/ (recordings), processed/ (cleaned, train/test)
├── models/                  trained model
├── reports/                 data quality and evaluation reports
└── tests/                   pytest
```

The project is built in independent modules: game logic, graphics, input
controllers, game modes and the AI pipeline only talk to each other through
small interfaces. For example, the graphics only read a fighter's state, so
`Fighter.draw()` could be replaced by sprites without touching the game logic,
and a new character only needs entries in `characters.py` and `looks.py`.

## Tech stack

Python 3.11 · Pygame · scikit-learn · pandas · NumPy · matplotlib · joblib ·
pytest · ruff · mypy
