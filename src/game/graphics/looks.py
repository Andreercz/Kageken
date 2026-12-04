"""Visual appearance of every character (colours, head style, extras).

A :class:`Look` only describes *how* a character is drawn; the renderer in
:mod:`src.game.graphics.fighter_renderer` interprets it.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.game.characters import CharacterStats

Color = tuple[int, int, int]


@dataclass(frozen=True)
class Look:
    """Appearance of one character.

    Attributes:
        outfit: Main clothing colour (torso, upper arms).
        pants: Trousers (thighs, shins).
        skin: Skin tone.
        glove: Forearm wraps / gloves.
        shoe: Feet.
        accent: Belt, sash and highlights.
        hair: Hair, helmet or hood colour.
        outline: Cartoon outline colour.
        bare_arms: Upper arms are drawn in skin colour.
        bulk: Limb thickness multiplier.
        arm_factor: Arm length multiplier.
        eye: Iris colour of the anime eyes.
        head_style: Hairstyle/headgear, see :mod:`src.game.graphics.heads`:
            ``ninja`` | ``monk`` | ``long_hair`` | ``helmet`` | ``ponytail`` |
            ``hood`` | ``spiky`` | ``goggles`` | ``topknot`` | ``miko``.
        extras: Additional parts: ``scarf``, ``beads``, ``sash``,
            ``pauldrons``, ``ribbons``, ``cape``, ``scales``, ``armor``,
            ``vest``, ``hakama``, ``katana``, ``sleeves``, ``wraps``.
        special_fx: Visual style of the special attack: ``afterimage``,
            ``lightning``, ``ice``, ``quake``, ``crescent``, ``serpent``,
            ``fire``, ``wind``, ``slash``, ``talisman``.
        fx_color: Main colour of the special effect.
    """

    outfit: Color
    pants: Color
    skin: Color
    glove: Color
    shoe: Color
    accent: Color
    hair: Color
    outline: Color = (24, 16, 30)
    eye: Color = (90, 60, 40)
    bare_arms: bool = False
    bulk: float = 1.0
    arm_factor: float = 1.0
    head_style: str = "ninja"
    extras: tuple[str, ...] = ()
    special_fx: str = "afterimage"
    fx_color: Color = (200, 40, 60)


LOOKS: dict[str, Look] = {
    "Kage": Look(
        eye=(200, 40, 60),
        outfit=(38, 42, 72), pants=(30, 33, 58), skin=(224, 186, 150),
        glove=(70, 74, 96), shoe=(22, 22, 32), accent=(205, 35, 55),
        hair=(30, 33, 58), head_style="ninja", extras=("scarf",),
        special_fx="afterimage", fx_color=(120, 70, 200),
    ),
    "Raiko": Look(
        eye=(230, 170, 40),
        outfit=(150, 52, 32), pants=(96, 38, 28), skin=(176, 118, 82),
        glove=(235, 225, 200), shoe=(60, 40, 30), accent=(245, 200, 60),
        hair=(60, 36, 24), bare_arms=True, bulk=1.15, head_style="monk",
        extras=("beads", "sash"), special_fx="lightning", fx_color=(255, 230, 90),
    ),
    "Yuki": Look(
        eye=(60, 140, 230),
        outfit=(225, 236, 248), pants=(120, 170, 225), skin=(246, 226, 214),
        glove=(200, 225, 245), shoe=(90, 120, 170), accent=(70, 150, 230),
        hair=(240, 244, 252), bulk=0.9, head_style="long_hair",
        extras=("sash",), special_fx="ice", fx_color=(150, 215, 255),
    ),
    "Tetsu": Look(
        eye=(240, 140, 40),
        outfit=(112, 118, 128), pants=(70, 74, 82), skin=(190, 150, 120),
        glove=(90, 94, 104), shoe=(50, 52, 58), accent=(230, 130, 40),
        hair=(140, 146, 156), bulk=1.2, head_style="helmet",
        extras=("pauldrons", "armor"), special_fx="quake", fx_color=(200, 140, 70),
    ),
    "Hana": Look(
        eye=(200, 70, 160),
        outfit=(190, 60, 130), pants=(70, 30, 70), skin=(236, 196, 170),
        glove=(250, 215, 235), shoe=(110, 40, 90), accent=(255, 210, 230),
        hair=(60, 30, 60), bulk=0.9, head_style="ponytail",
        extras=("ribbons",), special_fx="crescent", fx_color=(255, 225, 245),
    ),
    "Mamushi": Look(
        eye=(190, 240, 60),
        outfit=(40, 100, 56), pants=(28, 62, 38), skin=(150, 170, 120),
        glove=(30, 70, 40), shoe=(24, 40, 28), accent=(180, 235, 60),
        hair=(36, 92, 50), arm_factor=1.15, head_style="hood",
        extras=("cape", "scales"), special_fx="serpent", fx_color=(150, 230, 70),
    ),
    "Ren": Look(
        eye=(250, 180, 40),
        outfit=(196, 64, 34), pants=(40, 36, 44), skin=(232, 188, 152),
        glove=(240, 232, 214), shoe=(34, 30, 36), accent=(250, 150, 40),
        hair=(222, 58, 36), head_style="spiky", extras=("vest", "wraps"),
        special_fx="fire", fx_color=(255, 140, 40),
    ),
    "Sora": Look(
        eye=(40, 170, 160),
        outfit=(70, 190, 180), pants=(232, 240, 240), skin=(244, 214, 190),
        glove=(70, 190, 180), shoe=(60, 80, 100), accent=(120, 220, 250),
        hair=(84, 200, 196), bulk=0.88, head_style="goggles", extras=("scarf",),
        special_fx="wind", fx_color=(170, 245, 235),
    ),
    "Kuro": Look(
        eye=(150, 156, 176),
        outfit=(34, 38, 60), pants=(52, 52, 70), skin=(228, 192, 160),
        glove=(34, 38, 60), shoe=(220, 216, 206), accent=(200, 50, 60),
        hair=(22, 20, 30), head_style="topknot", extras=("hakama", "katana"),
        special_fx="slash", fx_color=(220, 230, 255),
    ),
    "Mei": Look(
        eye=(170, 40, 60),
        outfit=(246, 244, 248), pants=(206, 36, 48), skin=(248, 222, 204),
        glove=(246, 244, 248), shoe=(240, 236, 230), accent=(214, 40, 52),
        hair=(30, 22, 36), bulk=0.9, head_style="miko", extras=("hakama", "sleeves"),
        special_fx="talisman", fx_color=(255, 90, 90),
    ),
}


def look_for(stats: CharacterStats) -> Look:
    """Return the look of a character (generic fallback from its colours)."""
    look = LOOKS.get(stats.name)
    if look is not None:
        return look
    return Look(
        outfit=stats.body_color, pants=stats.body_color, skin=(220, 180, 150),
        glove=stats.body_color, shoe=(30, 30, 30), accent=stats.accent_color,
        hair=stats.body_color, fx_color=stats.accent_color,
    )


def shade(color: Color, factor: float) -> Color:
    """Darken (< 1) or lighten (> 1) a colour."""
    if factor <= 1.0:
        return tuple(max(0, int(c * factor)) for c in color)  # type: ignore[return-value]
    return tuple(min(255, int(c + (255 - c) * (factor - 1.0))) for c in color)  # type: ignore[return-value]
