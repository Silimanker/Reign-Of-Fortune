
from __future__ import annotations

import math
import random
from dataclasses import dataclass

from django.templatetags.static import static

COLS = 6
ROWS = 5
CELLS = COLS * ROWS
MAX_CASCADES = 8

PAY_TIER_8 = "8-9"
PAY_TIER_10 = "10-11"
PAY_TIER_12 = "12+"
PAY_TIERS = (PAY_TIER_8, PAY_TIER_10, PAY_TIER_12)

TIER_ROYAL = "royal"
TIER_LOW = "low"
TIER_HIGH = "high"
TIER_SPECIAL = "special"

TIER_LABELS = {
    TIER_ROYAL: "J-A Tiles",
    TIER_LOW: "Spiritual Herbs",
    TIER_HIGH: "Treasures & Artifacts",
    TIER_SPECIAL: "Bonus",
}

SCATTER_KEY = "dao_emblem"
TRIGGER_KEY = "heavenly_tribulation"
WILD_KEY = "flying_sword"

SCATTER_MIN = 4
BONUS_MULT_STEP = 1
BONUS_MULT_CAP = 5
BONUS_RETRIGGER = 5
BONUS_MAX_SPINS = 40

SCATTER_MASS = 0.032
SCATTER_MIX = {SCATTER_KEY: 21.0, TRIGGER_KEY: 11.0}

@dataclass(frozen=True)
class Symbol:
    key: str
    name: str
    tier: str
    color: str
    pays: tuple[float, float, float]
    icon: str = ""
    glyph: str = ""
    note: str = ""

    @property
    def url(self) -> str:
        return static(f"game/slot_machine_icons/{self.icon}") if self.icon else ""

    @property
    def scatter(self) -> bool:
        return self.tier == TIER_SPECIAL

    @property
    def pays_anything(self) -> bool:
        return not self.scatter

ROYALS: tuple[Symbol, ...] = (
    Symbol("royal_j", "J Tile", TIER_ROYAL, "#737b8c", (0.4, 1.0, 2.5),
           "j.png", "", "The lowest hand on the mountain."),
    Symbol("royal_q", "Q Tile", TIER_ROYAL, "#8a93a6", (0.5, 1.2, 3.0),
           "q.png", "", "A queen's favour, at a queen's price."),
    Symbol("royal_k", "K Tile", TIER_ROYAL, "#a2a9b7", (0.6, 1.5, 4.0),
           "k.png", "", "Kings pay, but they are seldom seen in force."),
    Symbol("royal_a", "A Tile", TIER_ROYAL, "#c8cfdb", (0.8, 2.0, 5.0),
           "a.png", "", "The strongest of the four J-A tiles."),
)

LADDER: tuple[Symbol, ...] = (
    Symbol("spirit_leaf", "Spirit Leaf", TIER_LOW, "#155e46", (2.5, 7.5, 20.0),
           "spirit_leaf.png", "", "A common herb. Cheap, constant, comforting."),
    Symbol("gathering_flower", "Gathering Flower", TIER_LOW, "#1a6b51", (4.0, 10.0, 30.0),
           "gathering_flower.png", "", "Lotus that drinks ambient Qi."),
    Symbol("jade_bamboo", "Jade Bamboo", TIER_LOW, "#1f785c", (5.0, 12.5, 40.0),
           "jade_bamboo.png", "", "Bamboo hardened by a century of mist."),
    Symbol("demon_core", "Demon Core", TIER_LOW, "#248567", (8.0, 15.0, 50.0),
           "demon_core.png", "", "Cracked open from a slain beast."),
    Symbol("talisman", "Talisman", TIER_HIGH, "#8a6414", (15.0, 30.0, 100.0),
           "talisman.png", "", "Yellow paper, black ink, one warning."),
    Symbol("immortal_pill", "Immortal Pill", TIER_HIGH, "#9c7219", (20.0, 50.0, 150.0),
           "immortal_pill.png", "", "Alchemy furnace output, nine refinements."),
    Symbol("flying_sword", "Flying Sword", TIER_HIGH, "#ae801e", (25.0, 100.0, 250.0),
           "flying_sword.png", "", "A blade that answers to intent alone. Wild during the bonus."),
    Symbol("phoenix_feather", "Phoenix Feather", TIER_HIGH, "#c08e23", (100.0, 250.0, 500.0),
           "phoenix_feather.png", "", "One feather. One ash-fall. One fortune."),
)

SCATTERS: tuple[Symbol, ...] = (
    Symbol("dao_emblem", "Yin-Yang Emblem", TIER_SPECIAL, "#5b3fa0", (0.0, 0.0, 0.0),
           "dao_emblem.png", "", "Bonus scatter. 4 or more opens the Heavenly Tribulation."),
    Symbol("heavenly_tribulation", "Heavenly Tribulation", TIER_SPECIAL, "#6d4eb8", (0.0, 0.0, 0.0),
           "heavenly_tribulation.png", "", "Lightning seal. Counted with the emblem."),
)

SYMBOLS: tuple[Symbol, ...] = ROYALS + LADDER + SCATTERS
SYMBOL_BY_KEY: dict[str, Symbol] = {s.key: s for s in SYMBOLS}
GRID_KEYS: tuple[str, ...] = tuple(s.key for s in SYMBOLS)

PAYS_SYMBOLS: tuple[Symbol, ...] = ROYALS + LADDER
BONUS_SYMBOLS: tuple[Symbol, ...] = SCATTERS

ROYAL_SHAPE = {"royal_j": 30.0, "royal_q": 28.0, "royal_k": 26.0, "royal_a": 24.0}
LADDER_SHAPE = {
    "spirit_leaf": 26.0, "gathering_flower": 19.0, "jade_bamboo": 15.0,
    "demon_core": 12.0, "talisman": 9.0, "immortal_pill": 7.0,
    "flying_sword": 5.0, "phoenix_feather": 3.0,
}

def reel_weights(royal_mass: float) -> tuple[float, ...]:
    ladder_mass = 1.0 - SCATTER_MASS - royal_mass
    raw: dict[str, float] = {}

    r_sum = sum(ROYAL_SHAPE.values())
    for k, w in ROYAL_SHAPE.items():
        raw[k] = royal_mass * w / r_sum

    l_sum = sum(LADDER_SHAPE.values())
    for k, w in LADDER_SHAPE.items():
        raw[k] = ladder_mass * w / l_sum

    s_sum = sum(SCATTER_MIX.values())
    for k, w in SCATTER_MIX.items():
        raw[k] = SCATTER_MASS * w / s_sum

    return tuple(raw[k] for k in GRID_KEYS)

def draw_grid(weights: tuple[float, ...], count: int = CELLS) -> list[str]:
    return random.choices(GRID_KEYS, weights=weights, k=count)

def forced_grid(weights: tuple[float, ...], symbol: str, count: int) -> list[str]:
    count = max(0, min(CELLS, int(count)))

    excluded = {SCATTER_KEY, TRIGGER_KEY} if symbol in (SCATTER_KEY, TRIGGER_KEY) else {symbol}
    pool = [(key, weight) for key, weight in zip(GRID_KEYS, weights) if key not in excluded]
    if not pool:
        pool = list(zip(GRID_KEYS, weights))
    keys = [key for key, _ in pool]
    odds = [weight for _, weight in pool]
    grid = random.choices(keys, weights=odds, k=CELLS - count)
    grid.extend([symbol] * count)
    random.shuffle(grid)
    return grid

@dataclass(frozen=True)
class Mode:
    slug: str
    name: str
    sect: str
    risk: str
    rtp: float
    min_stake: int
    max_stake: int
    description: str
    royal_mass: float = 0.30
    pay_scale: float = 1.0
    top_scale: float = 1.0

    sim_rtp: float = 0.0
    sim_hit_rate: float = 0.0
    sim_profit_rate: float = 0.0
    sim_feature_rate: float = 0.0
    sim_avg_win: float = 0.0

    @property
    def edge(self) -> float:
        return round((1 - self.rtp) * 100, 1)

    @property
    def rtp_percent(self) -> float:
        return round(self.rtp * 100, 1)

    @property
    def default_stake(self) -> int:
        return max(self.min_stake, min(100, self.max_stake))

    @property
    def sim_percent(self) -> float:
        return round(self.sim_rtp * 100, 2)

    @property
    def sim_hit_percent(self) -> float:
        return round(self.sim_hit_rate * 100, 1)

    @property
    def sim_profit_percent(self) -> float:
        return round(self.sim_profit_rate * 100, 1)

    @property
    def feature_odds(self) -> str:
        if self.sim_feature_rate <= 0:
            return "-"
        return f"1 in {round(1 / self.sim_feature_rate)}"

    @property
    def weights(self) -> tuple[float, ...]:
        return reel_weights(self.royal_mass)

    @property
    def art(self) -> str:
        return static(f"game/img/mode-{self.slug}.jpg")

    @property
    def button(self) -> str:
        return static(f"game/buttons/{self.slug}.png")

    @property
    def music(self) -> str:
        return static(f"game/audio/{self.slug}.mp3")

MODES: tuple[Mode, ...] = (
    Mode("green-lotus", "Green Lotus Hall", "Outer Sect", "Gentle", 0.96, 10, 500,
         "Low stakes, the kindest return on the mountain. Where new disciples "
         "learn that fortune can be cultivated.",
         royal_mass=0.62700, pay_scale=1.0, top_scale=1.0,
         sim_rtp=0.9589, sim_hit_rate=0.358,
         sim_profit_rate=0.1439, sim_feature_rate=0.0149, sim_avg_win=2.67),
    Mode("immortal-arena", "Immortal Arena", "Inner Sect", "Bold", 0.92, 100, 10_000,
         "Wider wagers and a steeper climb. Wins are rarer, but every one of "
         "them strikes harder than the outer hall ever could.",
         royal_mass=0.471155, pay_scale=1.25, top_scale=1.0,
         sim_rtp=0.9142, sim_hit_rate=0.1477,
         sim_profit_rate=0.0842, sim_feature_rate=0.0148, sim_avg_win=6.19),
    Mode("heavens-gambit", "Heaven's Gambit", "Ascension", "Volatile", 0.89, 1_000, 100_000,
         "The highest ceiling on the mountain. The heavens rarely answer — "
         "but when they do, whole sects remember your name.",
         royal_mass=0.471257, pay_scale=1.15, top_scale=2.5,
         sim_rtp=0.8925, sim_hit_rate=0.1479,
         sim_profit_rate=0.0842, sim_feature_rate=0.0148, sim_avg_win=6.03),
)

MODE_BY_SLUG = {m.slug: m for m in MODES}

def get_mode(slug: str) -> Mode | None:
    return MODE_BY_SLUG.get(slug)

def display_symbols(mode: Mode) -> list[dict]:
    scale = mode.pay_scale
    return [
        {
            "key":   s.key,
            "name":  s.name,
            "tier":  s.tier,
            "icon":  s.url,
            "glyph": s.glyph,
            "color": s.color,
            "note":  s.note,
            "pays":  (
                round(s.pays[0] * scale, 2),
                round(s.pays[1] * scale, 2),
                round(s.pays[2] * scale * mode.top_scale, 2),
            ),
        }
        for s in SYMBOLS
    ]
