# Kageken 影拳 – Schattenfaust

2D-Kampfspiel im Stil klassischer Arcade-Fighter, geschrieben in Python mit Pygame.
Man kämpft lokal zu zweit oder gegen einen KI-Gegner, der aus dem Kampfstil der
Spieler lernt – wie ein Schatten. Alle Charaktere, Namen und Grafiken sind eigene
Erfindungen.

## Installation

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install -r requirements-dev.txt   # optional: ruff, mypy
```

## Starten

```bash
python main.py
```

In PyCharm: Rechtsklick auf `main.py` → *Run 'main'*.

## Steuerung

| Aktion | Spieler 1 | Spieler 2 |
|---|---|---|
| Laufen | A / D | ← / → |
| Springen | W | ↑ |
| Ducken | S | ↓ |
| Leichter Schlag | F | J |
| Starker Schlag | G | K |
| Tritt | H | L |
| Spezialattacke | R | U |
| Blocken | vom Gegner weg halten | vom Gegner weg halten |

Das ist die Standardbelegung. Unter **Einstellungen → Steuerung anpassen**
kann jede Aktion beider Spieler frei belegt werden: Feld mit den Pfeiltasten
wählen, Enter drücken, neue Taste drücken. Ist die Taste schon vergeben,
tauschen die beiden Aktionen ihre Tasten. Esc, Enter, Backspace, F1 und F11
sind reserviert. Die Belegung wird in `data/options.json` gespeichert;
„Standard wiederherstellen“ setzt sie zurück.

Menü: Pfeiltasten + Enter, ESC = zurück · Im Kampf: ESC = Pause, F1 = Hitboxen

**Vollbild:** F11 oder Cmd/Alt + Enter (auch unter Einstellungen → „Vollbild“). Die Einstellung wird gespeichert; das Spiel startet standardmäßig im Vollbild.

## Spielmodi und Regeln

- **Story** – 30 Level gegen Gegnerwellen, mit Sternen und Bossen (siehe unten)
- **Spieler vs Spieler** an einer Tastatur
- **Spieler vs KI** mit Schwierigkeit Leicht / Mittel / Schwer. Im selben
  Bildschirm wird der KI-Gegner gewählt: **Automatisch** (trainiertes Modell,
  sonst Regel-KI) oder **Regel-KI**.
- **Turnier** – 16 Kämpfer im K.-o.-System (siehe unten)
- Ablauf: Modus → Charakterwahl → **Arena-Wahl** → Kampf
- In jeder Charakterwahl gibt es die Karte **„?“ (Zufall)**: Eine Roulette-
  Animation wählt einen zufälligen Kämpfer.
- Best of 3, 60 Sekunden pro Runde. Bei Zeitablauf gewinnt, wer prozentual mehr
  HP hat. Bei einem Unentschieden bekommen beide einen Punkt.
- Geblockte Angriffe verursachen nur 20 % Schaden.

## Combos und Spezialbewegungen

Trifft ein Angriff (auch geblockt), kann er durch den nächsten Tastendruck
abgebrochen und direkt fortgesetzt werden. Die Taste darf schon während des
Angriffs gedrückt werden; sie wird 12 Frames lang gemerkt.

| Combo | Tasten | Ablauf |
|---|---|---|
| Drei-Schlag | Leicht · Leicht · Leicht | Jab, Gerade, Aufwärtshaken – wirft zu Boden |
| Wirbelsturm | Leicht · Leicht · Tritt | Jab, Gerade, Drehtritt – wirft weit zu Boden |
| Doppeltritt | Tritt · Tritt | Tritt, Drehtritt – wirft zu Boden |
| Hammer | Leicht · Stark | Jab, dann sofort der schwere Schlag |
| Spezial-Abbruch | beliebiger Treffer · Spezial | Abbruch in den Spezialangriff (wenn bereit) |

Weitere Bewegungen: **Ducken + Tritt** ist ein tiefer Feger, der zu Boden
wirft; **Tritt im Sprung** ist ein Flugtritt.

- Der Combo-Zähler („3 TREFFER“) erscheint auf der Seite des Angreifers.
- Ab dem dritten Treffer einer Combo sinkt der Schaden um je 10 %, aber nie
  unter 50 %.
- Wer zu Boden geht, kann bis zum Ende des Aufstehens nicht getroffen werden.
- Alle Combos stehen auch im Pausemenü (ESC).

Die Folgeangriffe haben genug Reichweite und einen Schritt nach vorn. So
treffen sie trotz Rückstoß bei jeder Paarung, auch aus maximaler Jab-Distanz;
das prüft `tests/test_combos.py`. Die Regel-KI nutzt die Combos von selbst,
weil sie nach einem Treffer weiter angreift.

## Story-Modus

**Story** ist der erste Punkt im Hauptmenü. In der Levelauswahl sind 30 Level
zu sehen. Gesperrte Level sind ausgegraut und tragen ein Schloss; jedes
geschaffte Level schaltet das nächste frei. Vor jedem Level wird ein Kämpfer
gewählt (auch Zufall).

- Ein Level besteht aus **Wellen**. Die Gegner kommen von links und/oder rechts
  (Level 1: einer von links, einer von rechts). Später gibt es mehr Gegner,
  mehr Wellen und stärkere Gegner.
- Jeder Gegner hat einen Lebensbalken über dem Kopf, der eigene Balken ist oben.
- Höchstens ein bis zwei Gegner greifen gleichzeitig an, und sie wechseln sich
  ab: Nach einem Angriff warten die anderen kurz. Die übrigen Gegner halten
  Abstand.
- Vor jeder weiteren Welle gibt es 35 % Leben zurück, vor einer Boss-Welle 50 %.
- Alle Wellen geschafft = Level gewonnen. K.O. = verloren, mit „Nochmal
  versuchen“.
- **Sterne:** 1 Stern fürs Schaffen, 2 Sterne bei mehr als 50 % Restleben,
  3 Sterne zusätzlich unter dem Zeitlimit des Levels (wird im Kampf oben rechts
  angezeigt). Der Ergebnisbildschirm zeigt, welche Bedingung erfüllt ist.
  Gespeichert wird immer das beste Ergebnis; die Levelauswahl zeigt die Sterne
  je Level und die Summe (maximal 90).
- **Bosse:**
  - Mini-Bosse in Level 5, 10, 20 und 25: Gorou der Brecher, Kitsune,
    Raijin-Wächter und Yuki-Onna. Sie sind größer, haben mehr Leben und Schaden
    und eine eigene Spezialattacke.
  - Bosse in Level 15 und 30: Der Eiserne Shogun und Kagemaru, Herr der
    Schatten. Sie wechseln zwischen drei Angriffsmustern, haben einen großen
    Lebensbalken oben und werden unter 50 % Leben wütend (Phase 2: schneller,
    stärker, kürzere Abklingzeiten).
- Der Fortschritt wird in `data/story_progress.json` gespeichert und beim Start
  geladen. In der Levelauswahl setzt **R** ihn nach einer Sicherheitsabfrage
  zurück.

| Datei | Inhalt |
|---|---|
| `src/story/levels.py` | Level-Tabelle: Wellen (links+rechts), Gegner-Leben und -Schaden, KI-Stufe, gleichzeitige Angreifer, Boss-Level |
| `src/story/bosses.py` | Alle (Mini-)Bosse: Aussehen, Größe, Werte, Spezialattacken, Angriffsmuster, Phase 2 |
| `src/story/stars.py` | Sternkriterien und Zeitlimits an einer Stelle (`STAR_RULES`) |
| `src/story/progress.py` | Spielstand laden/speichern, Freischalten, Zurücksetzen |
| `src/story/story_scenes.py` | Levelauswahl, Charakterwahl, Ergebnisbildschirm |
| `src/game/wave_manager.py` | Ablauf der Wellen (Banner, nacheinander erscheinende Gegner) |
| `src/game/wave_fight.py` | Kampf eines Spielers gegen mehrere Gegner |

`python main.py --wellen` startet eine kurze Wellen-Demo ohne Story.

### Balancing

Die Level-Tabelle ist mit einem Simulationswerkzeug abgestimmt: Eine
regelbasierte KI auf „Schwer“ spielt jedes Level ohne Grafik durch.

```bash
python -m src.story.balance              # alle Level, je 3 Durchläufe
python -m src.story.balance 5 15 30 -n 5 # ausgewählte Level
```

Ausgegeben werden Siegquote, Restleben, Zeit und der Anteil mit 2 bzw. 3
Sternen. Zielkurve: bis Level 20 schafft die KI praktisch jedes Level, danach
sinkt die Quote auf etwa 30–50 % in den letzten Leveln.

## Turnier

Im **Turnier** wählt man einen Kämpfer. Dazu kommen 15 KI-Kämpfer mit zufälligen
Charakteren (doppelte sind erlaubt). Gespielt wird im K.-o.-System:
Achtelfinale → Viertelfinale → Halbfinale → Finale.

- Vor jedem Kampf erscheint der Turnierbaum; Ausgeschiedene sind ausgegraut
  und durchgestrichen.
- Kämpfe KI gegen KI werden ausgelost: Wer mehr Leben, Schaden und Tempo hat,
  gewinnt öfter.
- Die KI wird jede Runde stärker: Leicht → Mittel → Schwer → Schwer.
- Bei einer Niederlage zeigt ein Bildschirm die erreichte Runde. Wer das Finale
  gewinnt, bekommt einen Pokal.
- Logik in `src/modes/tournament.py`, Bildschirme in
  `src/modes/tournament_scenes.py`.

## Arenen

Nach der Charakterwahl wird eine von zehn Arenen gewählt (Links/Rechts,
Leertaste = Zufall). Die letzte Wahl wird gespeichert.

| Arena | Stimmung | Wetter |
|---|---|---|
| Tempelhof | Mondnacht mit Pagode und Torii | Kirschblüten |
| Bambushain | goldene Abendstunde | grüne Blätter |
| Schneegipfel | verschneiter Bergpass | Schnee |
| Vulkanschmiede | Vulkan mit Lavaströmen | aufsteigende Glut |
| Sonnenhafen | Sonnenuntergang am Meer | – |
| Neonstadt | Großstadt bei Nacht | Regen |
| Wüstenruine | Säulen im Sand | Sandstaub |
| Lotussee | See mit Mondspiegelung | Glühwürmchen |
| Herbstschrein | Ahornbäume und Schrein | Ahornblätter |
| Wolkenburg | Burg über den Wolken | weiße Blüten |

Eine neue Arena ist ein weiterer Eintrag in `ARENAS`
(`src/game/graphics/arenas.py`).

## Charaktere

| Name | Typ | HP | Schaden | Tempo | Sprung | Spezialattacke (Cooldown) |
|---|---|---|---|---|---|---|
| Kage | ausgewogen | 100 | 1.0 | 280 | 950 | Schattensprint – Sprint mit Schlag (5 s) |
| Raiko | Kraftpaket | 120 | 1.2 | 220 | 840 | Donnerhammer – riesige Trefferzone (5 s) |
| Yuki | schnell | 95 | 0.95 | 340 | 1020 | Frostsplitter – Projektil, hoch (2,5 s) |
| Tetsu | Panzer | 125 | 1.0 | 200 | 780 | Erdwelle – Bodenwelle, Ducken hilft nicht (4,5 s) |
| Hana | Akrobatin | 100 | 1.0 | 300 | 1100 | Mondsichel – aufsteigender Tritt (3,5 s) |
| Mamushi | Distanz | 90 | 1.05 | 260 | 930 | Vipernbiss – extrem weiter Stoß (3,5 s) |
| Ren | Feuerkämpfer | 105 | 1.1 | 270 | 960 | Flammenkugel – großer Feuerball (3 s) |
| Sora | Windläuferin | 90 | 0.95 | 330 | 1080 | Wirbeltritt – gleitender Drehtritt (3,5 s) |
| Kuro | Samurai | 105 | 1.15 | 240 | 880 | Iaido-Schnitt – Schwertzug mit großer Reichweite (4,5 s) |
| Mei | Schreinhüterin | 95 | 0.95 | 270 | 960 | Bannsiegel – langsames Siegel, lähmt lange (4 s) |

## Die Schatten-KI (CRISP-DM)

| Phase | Umsetzung |
|---|---|
| Business Understanding | Ein KI-Gegner, der den Stil der Spieler nachahmt |
| Data Understanding | `src/ai/data_logger.py` zeichnet Kämpfe auf (Option im Hauptmenü) |
| Data Preparation | `src/ai/data_quality.py` (prüfen und bereinigen), `src/ai/data_preparation.py` (Split, Balancing) |
| Modeling | `src/ai/train.py` – Random Forest oder Decision Tree (scikit-learn) |
| Evaluation | `src/ai/evaluate.py` – Accuracy, Balanced Accuracy, Confusion Matrix |
| Deployment | `src/ai/model_policy.py` – das Spiel lädt das Modell, mit Regel-KI als Fallback |

### Ablauf

1. Im Hauptmenü **„KI-Training aufzeichnen: AN“** setzen und Kämpfe spielen.
   Aufgezeichnet werden nur menschliche Spieler, gespeichert in `data/raw/session_*.csv`.
2. Die komplette Pipeline ausführen:

   ```bash
   python -m src.ai.pipeline
   ```

   Die Einzelschritte gehen auch separat:

   ```bash
   python -m src.ai.data_quality       # Bericht: reports/data_quality/
   python -m src.ai.data_preparation   # data/processed/train.csv, test.csv
   python -m src.ai.train              # models/kageken_model.joblib
   python -m src.ai.evaluate           # Bericht: reports/evaluation/
   ```

3. Im nächsten Kampf gegen die KI steht unter dem Lebensbalken des Gegners
   „Schatten-KI“. Mit **„KI-Gegner: Regel-KI“** im Bildschirm „Spieler vs KI“
   lässt sich jederzeit die regelbasierte KI erzwingen.

### Wie die KI funktioniert

- Die KI sieht dieselben Informationen wie ein Spieler: Abstand, HP, ob der
  Gegner angreift, Cooldowns, Projektile usw. (`src/ai/features.py`).
- Sie steuert ihren Kämpfer über **dieselbe Steuer-Schnittstelle** wie ein Mensch
  (`FighterInput`) und hat keine Sonderrechte.
- **Schwierigkeit** = Reaktionszeit + Entscheidungen pro Sekunde + Anteil
  zufälliger oder falscher Aktionen:

  | | Reaktionszeit | Fehlerquote |
  |---|---|---|
  | Leicht | ca. 0,37 s | 35 % |
  | Mittel | ca. 0,22 s | 15 % |
  | Schwer | ca. 0,10 s | 4 % |

- Das Modell sagt Wahrscheinlichkeiten für die Aktionen voraus. Die KI **würfelt**
  danach. So übernimmt sie die Mischung der Aktionen eines Spielers, nicht nur
  seine häufigste Gewohnheit.
- Gibt es kein passendes Modell (fehlt, defekt, andere Spielversion), spielt
  die **regelbasierte KI**.

### Demo-Daten (nur zum Ausprobieren)

```bash
python -m src.ai.generate_demo_data --matches 40 --inject-errors
python -m src.ai.pipeline --include-sim
```

Demo-Daten entstehen aus Kämpfen KI gegen KI. Sie sind mit `mode = sim` markiert
und heißen `demo_*.csv`. Standardmäßig werden sie vom Training ausgeschlossen.
Ein Modell aus Demo-Daten ist schwach, weil die Vorlage selbst viele
Zufallsaktionen enthält. Zum Zurücksetzen `models/kageken_model.joblib` löschen.

## Tests und Codequalität

```bash
python -m pytest            # Unit- und Integrationstests
ruff check .                # PEP 8, Import-Reihenfolge, typische Fehler
mypy src main.py            # Type Hints prüfen
```

Getestet werden u. a. Schaden und Blocken, Treffer und Hitboxen, Rundenlogik,
Spezialattacken, KI-Verhalten und Schwierigkeit, Aufzeichnung, alle
Datenqualitätsdimensionen, die ML-Pipeline sowie Menüs und Szenenwechsel.
Für die neuen Modi gibt es eigene Testdateien:

| Datei | Prüft |
|---|---|
| `tests/test_tournament.py` | Turnierbaum, Simulation, Runden, Sieg und Ausscheiden |
| `tests/test_waves.py` | Wellen-Ablauf, Angriffs-Reihenfolge, Heilung, Sieg/Niederlage |
| `tests/test_story.py` | Level-Daten, Freischalten, Sterne, Speichern/Laden, Story-Bildschirme |
| `tests/test_bosses.py` | Boss-Plan, Werte, Aussehen, Angriffsmuster, Phase 2 |
| `tests/test_balance.py` | Balancing-Werkzeug |

Die Tests schreiben nie in die echten Dateien `data/options.json` und
`data/story_progress.json` (siehe `tests/conftest.py`).

## Projektstruktur

```
Kageken/
├── main.py                  Startpunkt
├── requirements.txt         Laufzeit-Abhängigkeiten
├── requirements-dev.txt     ruff, mypy
├── pyproject.toml           Einstellungen für pytest, ruff und mypy
├── src/
│   ├── game/                Spielschleife, Kämpfer, Charaktere, UI, Menüs, Wellenkampf
│   ├── modes/               Turnier
│   ├── story/               Story-Modus: Level, Bosse, Sterne, Spielstand, Balancing
│   ├── controllers/         Tastatur- und KI-Controller, Aktionen
│   └── ai/                  Aufzeichnung, Datenqualität, Aufbereitung, Training, Evaluation
├── data/                    raw/ (Aufzeichnungen), processed/ (bereinigt, Train/Test)
├── models/                  trainiertes Modell
├── reports/                 Datenqualitäts- und Evaluationsberichte
└── tests/                   pytest
```

## Grafik

Die Figuren sind animierte Kämpfer mit realistischen Proportionen, die
vollständig im Code gezeichnet werden. Der Kopf ist etwa ein Siebtel der
Körpergröße. Arme und Beine folgen Muskelprofilen: Schulter, Bizeps, Unterarm,
Handgelenk, Oberschenkel, Wade und Knöchel. Dazu kommen geballte Fäuste mit
Knöcheln und Daumen, Schuhe mit Ferse und Sohle sowie Gesichter mit
mandelförmigen Augen, Nase, Lippen und Wangenknochen. Schattiert wird in drei
Tönen (Schatten, Grundfarbe, Glanz) mit dünner Kontur. Es werden keine
Bilddateien benötigt. Alles Grafische liegt in `src/game/graphics/`:

| Datei | Inhalt |
|---|---|
| `skeleton.py` | Skelett (Kopf, Rumpf, Arme, Beine) und Posen als Gelenkwinkel |
| `looks.py` | Aussehen je Charakter: Farben, Augenfarbe, Frisur/Kopf, Extras (Schal, Hakama, Katana …) |
| `painter.py` | Grundformen auf der Zeichenfläche: Gliedmaßen mit Breitenprofil, Kontur, Schattierung in drei Tönen |
| `anatomy.py` | Muskel- und Stoffprofile für Arme und Beine, Fäuste, Füße |
| `heads.py` | Köpfe: eiförmiger Schädel, Kiefer, Augen, Nase, Lippen und eine Frisur je Charakter |
| `fighter_renderer.py` | Posen je Zustand (Laufen, Springen, Schlag …), Animation, setzt die Figur zusammen |
| `effects.py` | Spezialeffekte (Blitz, Eis, Felswelle, Mondsichel, Schlange, Feuer, Wind, Schwerthieb, Siegel), Trefferfunken |
| `arenas.py` | Die zehn Arenen: Farben, Wahrzeichen (Vulkan, Stadt, Burg …), Boden, Wetter |
| `stage.py` | Animierte Arena: statisches Hintergrundbild plus Wetter-Partikel und Laternenflackern |

Dazu kommen zwei Module für die scharfe Darstellung:

| Datei | Inhalt |
|---|---|
| `src/game/display.py` | Fenster. Auf Retina-/HiDPI-Bildschirmen wird in voller Pixelauflösung angezeigt (z. B. 1920×1080 statt 960×540). Sonst öffnet sich das normale pygame-Fenster. |
| `src/game/gfx.py` | Zeichenfunktionen in Spielkoordinaten (960×540), die automatisch auf die echte Pixelauflösung umgerechnet werden |

Die Spiellogik rechnet weiterhin in 960×540. Nur die Darstellung nutzt mehr
Pixel. Wer das normale Fenster erzwingen möchte, setzt die Umgebungsvariable
`KAGEKEN_NO_HIDPI=1`.

Im Vollbild wird das 16:9-Bild so groß wie möglich und gestochen scharf
gezeichnet. Passt das Seitenverhältnis des Bildschirms nicht, z. B. 16:10 beim
MacBook, füllen schwarze Balken den Rest (Letterboxing).

### Oberfläche

Der UI-Baukasten liegt in `src/game/ui.py`: Panels, umrandete Schrift,
Tastenkappen, schräge Balken und Porträt-Medaillons. Die großen animierten
Figuren in Hauptmenü, Charakterwahl und Siegerbildschirm kommen aus
`src/game/graphics/showcase.py`.

### Animation

- Weiche Übergänge: Die Pose gleitet in die nächste über (Laufen, Ducken,
  Springen, Erholung nach Treffern). Angriffe und Treffer bleiben sofort lesbar.
- Federnde Kampfhaltung, Armschwung und Kopfnicken beim Laufen.
- Schnelle Sprünge werden zum Salto (vorwärts oder rückwärts).
- Stauchen bei der Landung, Strecken beim Absprung, Staubwolken.
- Wischspuren bei Schlägen und Tritten, Zittern bei Treffern.
- Eigene Animationen für Gerade, Aufwärtshaken, Drehtritt (mit kurz
  abgewandtem Rücken), Feger und Flugtritt.
- Trefferreaktionen: Kopftreffer werfen den Kopf zurück, Körper- und
  Beintreffer krümmen den Kämpfer nach vorn.
- Niederschlag: durch die Luft fallen, liegen, Staubwolke, wieder aufstehen.
- Siegerposen am Rundenende: Faust in die Luft, Verbeugung oder beide Fäuste
  im V.

Die Spiellogik (`Fighter.update()`, Hitboxen über `rect` und `hitbox()`) ist
von der Grafik vollständig getrennt. Die Grafik liest nur den Zustand des
Kämpfers. Für echte Sprites muss nur `Fighter.draw()` ersetzt werden.
Ein neuer Charakter braucht drei Einträge: die Werte und die Spezialattacke in
`characters.py` (plus `ROSTER`), das Aussehen in `LOOKS` (`looks.py`) und
gegebenenfalls eine neue Frisur als Methode in `heads.py`.
