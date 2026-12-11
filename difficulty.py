"""Skill settings only. Nothing here is bought or unlocked with money."""

# Medium is the original balance: spawn every 0.8s, speed 40-100, 3 lives.
_RULES = {
    "easy": {
        "label": "EASY",
        "spawn_rate": 1.25,
        "speed_min": 28,
        "speed_max": 72,
        "lives": 4,
        "max_rocks": 9,
    },
    "medium": {
        "label": "MED",
        "spawn_rate": 0.8,
        "speed_min": 40,
        "speed_max": 100,
        "lives": 3,
        "max_rocks": 12,
    },
    "hard": {
        "label": "HARD",
        "spawn_rate": 0.5,
        "speed_min": 70,
        "speed_max": 145,
        "lives": 2,
        "max_rocks": 16,
    },
}


def normalize_difficulty(name):
    if name in _RULES:
        return name
    return "medium"


def difficulty_rules(name):
    return _RULES[normalize_difficulty(name)]


def apply_to_field(field, name):
    """Copy the skill numbers onto the spawner. Medium matches the old constants."""
    rules = difficulty_rules(name)
    field.spawn_rate = rules["spawn_rate"]
    field.speed_min = rules["speed_min"]
    field.speed_max = rules["speed_max"]
    field.max_rocks = rules["max_rocks"]
