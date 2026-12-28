"""Player/bot state, flag targeting AI, movement timing, and tagging rules."""

from dataclasses import dataclass, field

from algorithms import find_path
from map import is_walkable, manhattan, tile_cost

# Core gameplay timing constants (shared with game.py and benchmark.py)
BASE_STEP_TIME = 0.22       # Seconds per movement cost unit (grass=0.22s, forest=0.66s)
BOT_TAG_TIME = 0.6          # Seconds an enemy must stay adjacent for a bot to tag them
HUMAN_TAG_COOLDOWN = 2.0    # Seconds between human Space-bar tag attempts
REPLAN_INTERVAL = 0.45      # Seconds between periodic bot path refreshes
FLAG_CAPTURE_TIME = 3.0     # Seconds of uncontested occupation to capture a flag
AMBUSH_WAIT_TIME = 5.0      # Seconds a red bot waits at the most-visited tile to ambush
WIN_SCORE = 100             # First team to reach this score wins
MATCH_DURATION = 120.0      # Match length in seconds (2 minutes)


@dataclass
class Flag:
    """One of the 3 capturable flag points on the island."""

    index: int
    pos: tuple
    label: str
    owner: str = None
    capturing_team: str = None
    capture_progress: float = 0.0
    contested: bool = False
    capture_flash: float = 0.0

    def reset(self):
        self.owner = None
        self.capturing_team = None
        self.capture_progress = 0.0
        self.contested = False
        self.capture_flash = 0.0


@dataclass
class Unit:
    """Represents either the human player or an AI bot."""

    unit_id: str
    team: str
    spawn: tuple
    is_human: bool = False
    algorithm: str = None

    pos: tuple = None
    moving_to: tuple = None
    move_elapsed: float = 0.0
    move_duration: float = 0.0
    facing: tuple = (1, 0)

    # Path starts at current tile pos while moving; next step is path[1].
    path: list = field(default_factory=list)
    target_flag_idx: int = None
    replan_timer: float = 0.0

    tag_cooldown: float = 0.0
    tag_timers: dict = field(default_factory=dict)  # enemy_id -> adjacent seconds
    tagged_flash: float = 0.0
    swing_flash: float = 0.0
    swing_hit: bool = False

    # Frequency-based ambush state (used by one red bot from round 2 onward)
    ambush_target: tuple = None
    ambush_state: str = None        # None, "travel", "wait", or "done"
    ambush_wait_timer: float = 0.0

    stats: dict = field(
        default_factory=lambda: {
            "tags": 0,
            "times_tagged": 0,
            "captures": 0,
            "replans": 0,
            "nodes_expanded": 0,
        }
    )

    def __post_init__(self):
        if self.pos is None:
            self.pos = self.spawn
        self.facing = (1, 0) if self.team == "blue" else (-1, 0)

    def reset(self):
        """Restore unit to spawn at the beginning of a match."""
        self.pos = self.spawn
        self.moving_to = None
        self.move_elapsed = 0.0
        self.move_duration = 0.0
        self.facing = (1, 0) if self.team == "blue" else (-1, 0)
        self.path = []
        self.target_flag_idx = None
        self.replan_timer = 0.0
        self.tag_cooldown = 0.0
        self.tag_timers.clear()
        self.tagged_flash = 0.0
        self.swing_flash = 0.0
        self.swing_hit = False
        self.ambush_target = None
        self.ambush_state = None
        self.ambush_wait_timer = 0.0
        for key in self.stats:
            self.stats[key] = 0

    def visual_pos(self):
        """Return smoothly interpolated (x, y) tile coordinates for rendering."""
        if self.moving_to is None or self.move_duration <= 0.0:
            return float(self.pos[0]), float(self.pos[1])
        t = min(1.0, self.move_elapsed / self.move_duration)
        vx = self.pos[0] + (self.moving_to[0] - self.pos[0]) * t
        vy = self.pos[1] + (self.moving_to[1] - self.pos[1]) * t
        return vx, vy

    def start_move(self, grid, next_tile):
        """Begin a 4-directional step onto an adjacent walkable tile."""
        if self.moving_to is not None:
            return False
        dx = next_tile[0] - self.pos[0]
        dy = next_tile[1] - self.pos[1]
        if abs(dx) + abs(dy) != 1:
            return False
        if not is_walkable(grid, next_tile):
            return False

        self.facing = (dx, dy)
        self.moving_to = next_tile
        self.move_elapsed = 0.0
        # Moving across forest (cost 3) takes 3x longer than grass (cost 1)
        self.move_duration = BASE_STEP_TIME * tile_cost(grid, next_tile)
        return True

    def update_movement(self, dt):
        """Advance step progress and arrive when move_duration elapses."""
        if self.tag_cooldown > 0.0:
            self.tag_cooldown = max(0.0, self.tag_cooldown - dt)
        if self.tagged_flash > 0.0:
            self.tagged_flash = max(0.0, self.tagged_flash - dt)
        if self.swing_flash > 0.0:
            self.swing_flash = max(0.0, self.swing_flash - dt)

        if self.moving_to is None:
            return False

        self.move_elapsed += dt
        if self.move_elapsed >= self.move_duration:
            self.pos = self.moving_to
            self.moving_to = None
            self.move_elapsed = 0.0
            self.move_duration = 0.0
            if self.path and self.path[0] != self.pos:
                self.path.pop(0)
            return True
        return False

    def send_to_base(self):
        """Teleport a tagged unit back to its home base spawn tile."""
        self.pos = self.spawn
        self.moving_to = None
        self.move_elapsed = 0.0
        self.move_duration = 0.0
        self.path = []
        self.target_flag_idx = None
        self.replan_timer = 0.0
        self.tag_timers.clear()
        self.tagged_flash = 0.65
        if self.ambush_state in ("travel", "wait"):
            # Finish the ambush attempt once tagged and sent back to base
            self.ambush_target = None
            self.ambush_state = "done"
            self.ambush_wait_timer = 0.0
        self.stats["times_tagged"] += 1

    def max_tag_progress(self):
        """Return the highest bot tag progress ratio in [0.0, 1.0]."""
        if not self.tag_timers:
            return 0.0
        return min(1.0, max(self.tag_timers.values()) / BOT_TAG_TIME)


def choose_target_flag(bot, flags, units):
    """Select the best flag index for a bot using simple tactical scoring.

    Balances ownership priority, Manhattan distance, defense of threatened flags,
    and spreading bots across different flags instead of clumping on one point.
    """
    best_idx = 0
    best_score = float("inf")

    for flag in flags:
        dist = manhattan(bot.pos, flag.pos)
        enemy_on_flag = any(u.team != bot.team and u.pos == flag.pos for u in units)

        if flag.owner == bot.team:
            # Defend urgently if an enemy is stepping on our flag; otherwise deprioritize
            owner_bias = -14 if enemy_on_flag else 6
        elif flag.owner is None:
            owner_bias = -12
        else:
            owner_bias = -10

        # Encourage teammate bots to spread out across the 3 flags
        teammates_assigned = sum(
            1
            for u in units
            if u.unit_id != bot.unit_id
            and not u.is_human
            and u.team == bot.team
            and u.target_flag_idx == flag.index
        )
        spread_penalty = teammates_assigned * 12

        # Slight stickiness prevents oscillating between tied flags
        stickiness = -2 if bot.target_flag_idx == flag.index else 0

        score = dist + owner_bias + spread_penalty + stickiness
        if score < best_score:
            best_score = score
            best_idx = flag.index

    return best_idx


def update_bot_ai(bot, grid, flags, units, dt):
    """Choose a flag target (or ambush tile), plan a path, and step forward."""
    if bot.is_human:
        return

    bot.replan_timer -= dt

    # Handle frequency-based ambush before falling back to normal flag play
    if bot.ambush_state in ("travel", "wait"):
        if bot.moving_to is not None:
            return

        if bot.ambush_state == "travel":
            goal = bot.ambush_target
            if goal is None or not is_walkable(grid, goal):
                bot.ambush_target = None
                bot.ambush_state = "done"
            elif bot.pos == goal:
                bot.ambush_state = "wait"
                bot.ambush_wait_timer = AMBUSH_WAIT_TIME
                bot.path = [bot.pos]
                return
            else:
                next_step_invalid = (
                    len(bot.path) < 2
                    or bot.path[0] != bot.pos
                    or bot.path[-1] != goal
                    or not is_walkable(grid, bot.path[1])
                )
                if next_step_invalid or bot.replan_timer <= 0.0:
                    result = find_path(bot.algorithm, grid, bot.pos, goal)
                    bot.path = result["path"]
                    bot.replan_timer = REPLAN_INTERVAL
                    bot.stats["replans"] += 1
                    bot.stats["nodes_expanded"] += result["nodes_expanded"]
                if len(bot.path) >= 2:
                    bot.start_move(grid, bot.path[1])
                return

        if bot.ambush_state == "wait":
            bot.ambush_wait_timer = max(0.0, bot.ambush_wait_timer - dt)
            if bot.ambush_wait_timer > 0.0:
                bot.path = [bot.pos]
                return
            # Done waiting (~5 s); return to normal flag capture play
            bot.ambush_target = None
            bot.ambush_state = "done"
            bot.target_flag_idx = None
            bot.replan_timer = 0.0

    if bot.moving_to is not None:
        return

    target_idx = choose_target_flag(bot, flags, units)
    goal = flags[target_idx].pos

    # Already holding the target flag tile — wait here and defend/capture
    if bot.pos == goal:
        bot.target_flag_idx = target_idx
        bot.path = [bot.pos]
        bot.replan_timer = REPLAN_INTERVAL
        return

    next_step_invalid = (
        len(bot.path) < 2
        or bot.path[0] != bot.pos
        or not is_walkable(grid, bot.path[1])
    )
    needs_replan = (
        target_idx != bot.target_flag_idx
        or next_step_invalid
        or bot.replan_timer <= 0.0
    )

    if needs_replan:
        result = find_path(bot.algorithm, grid, bot.pos, goal)
        bot.target_flag_idx = target_idx
        bot.path = result["path"]
        bot.replan_timer = REPLAN_INTERVAL
        bot.stats["replans"] += 1
        bot.stats["nodes_expanded"] += result["nodes_expanded"]

    if len(bot.path) >= 2:
        bot.start_move(grid, bot.path[1])


def try_human_tag(human, units):
    """Attempt a Space-bar tag on an adjacent enemy (4-dir Manhattan distance 1).

    Returns (attempt_made, event_or_None).
    """
    if not human.is_human or human.tag_cooldown > 0.0:
        return False, None

    human.tag_cooldown = HUMAN_TAG_COOLDOWN
    human.swing_flash = 0.28

    adjacent_enemies = [
        u for u in units if u.team != human.team and manhattan(human.pos, u.pos) <= 1
    ]
    if not adjacent_enemies:
        human.swing_hit = False
        return True, None

    # Prefer tagging the first adjacent enemy (order is deterministic)
    target = adjacent_enemies[0]
    old_pos = target.pos
    target.send_to_base()
    for u in units:
        u.tag_timers.pop(target.unit_id, None)
    human.stats["tags"] += 1
    human.swing_hit = True
    return True, {"tagger": human, "target": target, "pos": old_pos}


def update_bot_tags(units, dt):
    """Track consecutive adjacency (same or 4-dir neighbor) and tag after 0.6 s.

    Evaluates all bots before sending anyone back to base so simultaneous hits trade fairly.
    """
    triggered = []

    for bot in units:
        if bot.is_human:
            continue
        for enemy in units:
            if enemy.team == bot.team:
                continue
            if manhattan(bot.pos, enemy.pos) <= 1:
                bot.tag_timers[enemy.unit_id] = bot.tag_timers.get(enemy.unit_id, 0.0) + dt
                if bot.tag_timers[enemy.unit_id] >= BOT_TAG_TIME:
                    triggered.append((bot, enemy))
            else:
                bot.tag_timers[enemy.unit_id] = 0.0

    if not triggered:
        return []

    events = []
    tagged_ids = set()
    for tagger, target in triggered:
        old_pos = target.pos
        tagger.stats["tags"] += 1
        tagger.tag_timers[target.unit_id] = 0.0
        events.append({"tagger": tagger, "target": target, "pos": old_pos})
        tagged_ids.add(target.unit_id)

    for unit in units:
        if unit.unit_id in tagged_ids:
            unit.send_to_base()
        for tid in tagged_ids:
            unit.tag_timers.pop(tid, None)

    return events
