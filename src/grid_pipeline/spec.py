"""GRID -> SQL column mappings and specification of the requested GraphQL fields."""

ROLE_ALIASES = {
    "top": "top",
    "toplaner": "top",
    "top_lane": "top",
    "jungle": "jungle",
    "jng": "jungle",
    "jungler": "jungle",
    "mid": "mid",
    "middle": "mid",
    "midlaner": "mid",
    "adc": "bot",
    "bot": "bot",
    "bottom": "bot",
    "botlaner": "bot",
    "sup": "support",
    "supp": "support",
    "support": "support",
    "utility": "support",
}

STAT_MAP = [
    ("kills", "kills"),
    ("deaths", "deaths"),
    ("assists", "killAssistsGiven"),
    ("net_worth", "netWorth"),
    ("total_money_earned", "totalMoneyEarned"),
    ("first_kill", "firstKill"),
    ("structures_destroyed", "structuresDestroyed"),
    ("damage_dealt", "damageDealt"),
    ("damage_taken", "damageTaken"),
    ("experience_points", "experiencePoints"),
    ("vision_score", "visionScore"),
    ("forward_percentage", "forwardPercentage"),
]


TEAM_JSON_MAP = [
    ("objectives_json", "objectives"),
    ("baron_power_plays_json", "baronPowerPlays"),
]

PLAYER_JSON_MAP = [
    ("multikills_json", "multikills"),
    ("unit_kills_json", "unitKills"),
    ("inventory_json", "inventory"),
    ("objectives_json", "objectives"),
]

PLAYER_SPEC = {
    "id": True,
    "name": True,
    "character": {"id": True, "name": True},
    "roles": True,
    **{g: True for _, g in STAT_MAP},
    **{g: True for _, g in PLAYER_JSON_MAP},
}

TEAM_SPEC = {
    "id": True,
    "name": True,
    "side": True,
    "won": True,
    **{g: True for _, g in STAT_MAP},
    **{g: True for _, g in TEAM_JSON_MAP},
    "players": PLAYER_SPEC,
}

GAME_SPEC = {
    "id": True,
    "sequenceNumber": True,
    "startedAt": True,
    "finished": True,
    "forfeited": True,
    "valid": True,
    "duration": True,
    "titleVersion": {"name": True},
    "draftActions": {
        "sequenceNumber": True,
        "type": True,
        "drafter": {"id": True, "type": True},
        "draftable": {"id": True, "type": True, "name": True},
    },
    "externalLinks": {"dataProvider": {"name": True}, "externalEntity": {"id": True}},
    "teams": TEAM_SPEC,
}

STATE_SPEC = {
    "id": True,
    "format": True,
    "finished": True,
    "startedAt": True,
    "games": GAME_SPEC,
}


def prune_spec(spec: dict, paths: list[list[str]]) -> dict:
    """Copy of `spec` without the fields designated by `paths` (nested key paths)."""
    out = {
        k: (prune_spec(v, [p[1:] for p in paths if len(p) > 1 and p[0] == k]) if isinstance(v, dict) else v)
        for k, v in spec.items()
        if [k] not in paths
    }
    return out


# Per-player counters derived from the stored JSON (no extra API field needed): column -> matching rule.
# Unit kills are matched on the exact `unitName`, objectives on the `id` prefix.
UNIT_KILL_COUNTERS = {
    "wards_destroyed": "ward",
    "minion_kills": "minion",
    "neutral_minion_kills": "neutralMinion",
}
OBJECTIVE_COUNTERS = {
    "towers_destroyed": "destroyTower",
    "turret_plates": "destroyTurretPlate",
    "scuttle_crabs": "slayRiftScuttler",
    "void_grubs": "slayVoidGrub",
    "dragons": "slayDragon",
    "barons": "slayBaron",
    "heralds": "slayRiftHerald",
}
DERIVED_PLAYER_COLS = [*UNIT_KILL_COUNTERS, *OBJECTIVE_COUNTERS]
