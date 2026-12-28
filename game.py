"""Flag Isle — Pygame 2D top-down team capture game and headless simulation."""

import math

from algorithms import ALGORITHM_LABELS, ALGORITHM_SHORT
from bots import (
    FLAG_CAPTURE_TIME,
    HUMAN_TAG_COOLDOWN,
    MATCH_DURATION,
    WIN_SCORE,
    Flag,
    Unit,
    try_human_tag,
    update_bot_ai,
    update_bot_tags,
)
from map import (
    BLUE_BASE_ZONE,
    FLAG_POSITIONS,
    FOREST,
    GRASS,
    GRID_HEIGHT,
    GRID_WIDTH,
    RED_BASE_ZONE,
    BLUE_SPAWNS,
    RED_SPAWNS,
    ROCK,
    WATER,
    in_bounds,
    load_map,
)

# Blue bots always use A*. Red bots switch modes via keys 1, 2, 3, 4.
BLUE_BOT_ALGOS = ["a_star", "a_star"]
RED_MODES = {
    "1": ("A* Only", ["a_star", "a_star", "a_star"]),
    "2": ("Dijkstra Only", ["dijkstra", "dijkstra", "dijkstra"]),
    "3": ("Greedy Only", ["greedy", "greedy", "greedy"]),
    "4": ("Mixed", ["a_star", "dijkstra", "greedy"]),
}
DEFAULT_RED_MODE = "4"
RED_BOT_ALGOS = list(RED_MODES[DEFAULT_RED_MODE][1])

# Display layout constants
TILE_SIZE = 32
TOP_HUD_HEIGHT = 68
BOTTOM_HUD_HEIGHT = 34
MAP_PIXEL_W = GRID_WIDTH * TILE_SIZE
MAP_PIXEL_H = GRID_HEIGHT * TILE_SIZE
WINDOW_W = MAP_PIXEL_W
WINDOW_H = TOP_HUD_HEIGHT + MAP_PIXEL_H + BOTTOM_HUD_HEIGHT

# Color palette
COL_BG = (20, 30, 40)
COL_HUD = (22, 31, 44)
COL_HUD_BORDER = (52, 68, 88)
COL_WATER_DEEP = (34, 108, 152)
COL_WATER_MID = (44, 128, 174)
COL_WATER_FOAM = (130, 198, 224)
COL_SAND = (218, 200, 148)
COL_GRASS_A = (118, 184, 86)
COL_GRASS_B = (108, 174, 78)
COL_FOREST_BG = (72, 130, 62)
COL_FOREST_DARK = (42, 92, 42)
COL_FOREST_LIGHT = (64, 124, 58)
COL_ROCK_BASE = (102, 108, 118)
COL_ROCK_TOP = (146, 154, 166)
COL_ROCK_SHADOW = (70, 76, 86)

COL_BLUE = (52, 130, 246)
COL_BLUE_DARK = (26, 74, 168)
COL_BLUE_SOFT = (120, 182, 255)
COL_RED = (232, 74, 74)
COL_RED_DARK = (158, 34, 38)
COL_RED_SOFT = (255, 140, 140)
COL_NEUTRAL = (176, 184, 196)
COL_GOLD = (250, 206, 68)
COL_CYAN = (72, 232, 245)
COL_WHITE = (244, 247, 252)
COL_MUTED = (166, 180, 198)


class GameSimulation:
    """Pure game-logic simulation (runs without Pygame for headless benchmarks)."""

    def __init__(self, grid=None, blue_algos=None, red_algos=None, include_human=True, red_mode=None):
        self.grid = grid if grid is not None else load_map()
        self.blue_algos = list(blue_algos if blue_algos is not None else BLUE_BOT_ALGOS)
        if red_algos is not None:
            self.red_algos = list(red_algos)
            self.red_mode = red_mode or next(
                (k for k, (_, algos) in RED_MODES.items() if algos == self.red_algos),
                None,
            )
        else:
            mode_key = red_mode if red_mode in RED_MODES else DEFAULT_RED_MODE
            self.red_mode = mode_key
            self.red_algos = list(RED_MODES[mode_key][1])
        self.include_human = include_human

        self.flags = [
            Flag(index=i, pos=pos, label=name)
            for i, (pos, name) in enumerate(zip(FLAG_POSITIONS, ["N", "C", "S"]))
        ]
        self.units = self._build_units()
        self.scores = {"blue": 0.0, "red": 0.0}
        self.time_remaining = MATCH_DURATION
        self.elapsed_time = 0.0
        self.game_over = False
        self.winner = None
        self.win_reason = ""

    def red_mode_label(self):
        """Return a short human-readable label for the active Red bot mode."""
        if self.red_mode in RED_MODES:
            return f"[{self.red_mode}] {RED_MODES[self.red_mode][0]}"
        return ", ".join(ALGORITHM_LABELS[a] for a in self.red_algos)

    def set_red_mode(self, mode_key):
        """Switch Red bots' algorithm mode (1-4) and restart the round if it changed."""
        if mode_key not in RED_MODES:
            raise ValueError(f"Unknown red mode: {mode_key!r}")
        if mode_key == self.red_mode:
            return False

        self.red_mode = mode_key
        self.red_algos = list(RED_MODES[mode_key][1])
        red_bots = [u for u in self.units if u.team == "red" and not u.is_human]
        for bot, algo in zip(red_bots, self.red_algos):
            bot.algorithm = algo
        self.reset()
        return True

    def _build_units(self):
        units = []
        if self.include_human:
            units.append(
                Unit(
                    unit_id="blue_human",
                    team="blue",
                    spawn=BLUE_SPAWNS[0],
                    is_human=True,
                    algorithm=None,
                )
            )
            bot_spawns = BLUE_SPAWNS[1:]
        else:
            bot_spawns = BLUE_SPAWNS

        for idx, (spawn, algo) in enumerate(zip(bot_spawns, self.blue_algos), start=1):
            units.append(
                Unit(
                    unit_id=f"blue_bot_{idx}",
                    team="blue",
                    spawn=spawn,
                    is_human=False,
                    algorithm=algo,
                )
            )

        for idx, (spawn, algo) in enumerate(zip(RED_SPAWNS, self.red_algos), start=1):
            units.append(
                Unit(
                    unit_id=f"red_bot_{idx}",
                    team="red",
                    spawn=spawn,
                    is_human=False,
                    algorithm=algo,
                )
            )
        return units

    def get_human(self):
        """Return the human Unit, or None in bot-vs-bot simulations."""
        for unit in self.units:
            if unit.is_human:
                return unit
        return None

    def reset(self):
        """Reset all units, flags, scores, and timers for a new match."""
        for flag in self.flags:
            flag.reset()
        for unit in self.units:
            unit.reset()
        self.scores = {"blue": 0.0, "red": 0.0}
        self.time_remaining = MATCH_DURATION
        self.elapsed_time = 0.0
        self.game_over = False
        self.winner = None
        self.win_reason = ""

    def step(self, dt, human_move_dir=None, human_tag_pressed=False):
        """Advance simulation by dt seconds and return a list of visual events."""
        events = []
        if self.game_over:
            return events

        # 1. Human input
        human = self.get_human()
        if human is not None:
            if human_move_dir is not None and human.moving_to is None:
                nx = human.pos[0] + human_move_dir[0]
                ny = human.pos[1] + human_move_dir[1]
                human.start_move(self.grid, (nx, ny))
            if human_tag_pressed:
                attempted, hit_event = try_human_tag(human, self.units)
                if hit_event is not None:
                    events.append({"type": "tag", **hit_event})
                elif attempted:
                    events.append({"type": "miss", "pos": human.pos})

        # 2. Bot AI planning & step initiation
        for unit in self.units:
            if not unit.is_human:
                update_bot_ai(unit, self.grid, self.flags, self.units, dt)

        # 3. Advance unit movement and visual cooldown timers
        for unit in self.units:
            unit.update_movement(dt)

        # 4. Bot auto-tag check (0.6 s adjacency rule)
        for tag_event in update_bot_tags(self.units, dt):
            events.append({"type": "tag", **tag_event})

        # 5. Flag capture and scoring
        for flag in self.flags:
            if flag.capture_flash > 0.0:
                flag.capture_flash = max(0.0, flag.capture_flash - dt)

            blue_here = any(u.team == "blue" and u.pos == flag.pos for u in self.units)
            red_here = any(u.team == "red" and u.pos == flag.pos for u in self.units)
            flag.contested = blue_here and red_here

            if blue_here and not red_here:
                self._advance_capture(flag, "blue", dt, events)
            elif red_here and not blue_here:
                self._advance_capture(flag, "red", dt, events)
            elif flag.contested:
                # Contested: pause capture progress without resetting
                pass
            elif flag.capture_progress > 0.0:
                # Empty flag: gently decay partial progress (avoids infinite tag-trade stalemates)
                flag.capture_progress = max(0.0, flag.capture_progress - 0.2 * dt)
                if flag.capture_progress == 0.0:
                    flag.capturing_team = None
            else:
                flag.capturing_team = None
                flag.capture_progress = 0.0

            if flag.owner is not None:
                self.scores[flag.owner] += dt

        # 6. Match clock and win conditions
        self.elapsed_time += dt
        self.time_remaining = max(0.0, self.time_remaining - dt)
        self._check_win_condition(events)
        return events

    def _advance_capture(self, flag, team, dt, events):
        if flag.owner == team:
            flag.capturing_team = None
            flag.capture_progress = 0.0
            return

        if flag.capturing_team != team:
            flag.capturing_team = team
            flag.capture_progress = 0.0

        flag.capture_progress += dt
        if flag.capture_progress >= FLAG_CAPTURE_TIME:
            flag.owner = team
            flag.capturing_team = None
            flag.capture_progress = 0.0
            flag.capture_flash = 0.75
            for unit in self.units:
                if unit.team == team and unit.pos == flag.pos:
                    unit.stats["captures"] += 1
            events.append({"type": "capture", "team": team, "pos": flag.pos})

    def _check_win_condition(self, events):
        blue_f = self.scores["blue"]
        red_f = self.scores["red"]
        if blue_f >= WIN_SCORE or red_f >= WIN_SCORE:
            self.game_over = True
            self.win_reason = f"Reached {WIN_SCORE} points"
            if abs(blue_f - red_f) < 1e-9:
                self.winner = "draw"
            else:
                self.winner = "blue" if blue_f > red_f else "red"
            events.append({"type": "game_over", "winner": self.winner})
        elif self.time_remaining <= 0.0:
            self.game_over = True
            self.win_reason = "Time expired (2:00)"
            blue_i = int(blue_f)
            red_i = int(red_f)
            if blue_i == red_i:
                self.winner = "draw"
            else:
                self.winner = "blue" if blue_i > red_i else "red"
            events.append({"type": "game_over", "winner": self.winner})


def _tile_center_px(pos):
    return (
        pos[0] * TILE_SIZE + TILE_SIZE // 2,
        TOP_HUD_HEIGHT + pos[1] * TILE_SIZE + TILE_SIZE // 2,
    )


def _visual_center_px(vx, vy):
    return (
        int(round((vx + 0.5) * TILE_SIZE)),
        TOP_HUD_HEIGHT + int(round((vy + 0.5) * TILE_SIZE)),
    )


def _build_terrain_surface(pygame, grid):
    """Pre-render static island tiles onto one Surface for fast rendering."""
    surface = pygame.Surface((MAP_PIXEL_W, MAP_PIXEL_H))

    for y in range(GRID_HEIGHT):
        for x in range(GRID_WIDTH):
            tile = grid[y][x]
            rx = x * TILE_SIZE
            ry = y * TILE_SIZE
            rect = pygame.Rect(rx, ry, TILE_SIZE, TILE_SIZE)

            if tile == WATER:
                tone = COL_WATER_DEEP if (x + y) % 2 == 0 else COL_WATER_MID
                pygame.draw.rect(surface, tone, rect)
            elif tile == GRASS:
                tone = COL_GRASS_A if (x + y) % 2 == 0 else COL_GRASS_B
                pygame.draw.rect(surface, tone, rect)
            elif tile == FOREST:
                pygame.draw.rect(surface, COL_FOREST_BG, rect)
                # Stylized layered pine/canopy circles so cost-3 forest stands out clearly
                pygame.draw.circle(surface, COL_FOREST_DARK, (rx + 10, ry + 13), 8)
                pygame.draw.circle(surface, COL_FOREST_DARK, (rx + 22, ry + 16), 8)
                pygame.draw.circle(surface, COL_FOREST_DARK, (rx + 14, ry + 24), 7)
                pygame.draw.circle(surface, COL_FOREST_LIGHT, (rx + 9, ry + 11), 5)
                pygame.draw.circle(surface, COL_FOREST_LIGHT, (rx + 21, ry + 14), 5)
                pygame.draw.circle(surface, COL_FOREST_LIGHT, (rx + 13, ry + 22), 4)
            elif tile == ROCK:
                tone = COL_GRASS_A if (x + y) % 2 == 0 else COL_GRASS_B
                pygame.draw.rect(surface, tone, rect)
                outer = pygame.Rect(rx + 2, ry + 3, TILE_SIZE - 4, TILE_SIZE - 5)
                top = pygame.Rect(rx + 5, ry + 4, TILE_SIZE - 10, TILE_SIZE - 13)
                pygame.draw.rect(surface, COL_ROCK_SHADOW, outer, border_radius=6)
                pygame.draw.rect(
                    surface,
                    COL_ROCK_BASE,
                    pygame.Rect(rx + 2, ry + 2, TILE_SIZE - 4, TILE_SIZE - 7),
                    border_radius=6,
                )
                pygame.draw.rect(surface, COL_ROCK_TOP, top, border_radius=4)

            # Soft sandy shoreline edge where land meets water
            if tile != WATER:
                for dx, dy in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
                    nx, ny = x + dx, y + dy
                    if not in_bounds(nx, ny) or grid[ny][nx] == WATER:
                        if dx == 1:
                            pygame.draw.rect(surface, COL_SAND, (rx + TILE_SIZE - 4, ry, 4, TILE_SIZE))
                        elif dx == -1:
                            pygame.draw.rect(surface, COL_SAND, (rx, ry, 4, TILE_SIZE))
                        elif dy == 1:
                            pygame.draw.rect(surface, COL_SAND, (rx, ry + TILE_SIZE - 4, TILE_SIZE, 4))
                        elif dy == -1:
                            pygame.draw.rect(surface, COL_SAND, (rx, ry, TILE_SIZE, 4))

    return surface


def _draw_base_zones(pygame, screen, fonts):
    for zone, fill, border, label in [
        (BLUE_BASE_ZONE, (52, 130, 246, 55), COL_BLUE, "BLUE"),
        (RED_BASE_ZONE, (232, 74, 74, 55), COL_RED, "RED"),
    ]:
        x1, y1, x2, y2 = zone
        px = x1 * TILE_SIZE
        py = TOP_HUD_HEIGHT + y1 * TILE_SIZE
        pw = (x2 - x1 + 1) * TILE_SIZE
        ph = (y2 - y1 + 1) * TILE_SIZE

        overlay = pygame.Surface((pw, ph), pygame.SRCALPHA)
        pygame.draw.rect(overlay, fill, (0, 0, pw, ph), border_radius=8)
        screen.blit(overlay, (px, py))
        pygame.draw.rect(screen, border, (px, py, pw, ph), width=2, border_radius=8)

        lbl = fonts["tiny"].render(label, True, COL_WHITE)
        screen.blit(lbl, lbl.get_rect(center=(px + pw // 2, py + 9)))


def _draw_water_ripples(pygame, screen, grid, anim_time):
    for y in range(GRID_HEIGHT):
        for x in range(GRID_WIDTH):
            if grid[y][x] != WATER:
                continue
            phase = math.sin(anim_time * 1.8 + x * 0.9 + y * 1.3)
            if phase > 0.55:
                rx = x * TILE_SIZE + 8 + int(phase * 4)
                ry = TOP_HUD_HEIGHT + y * TILE_SIZE + 14
                pygame.draw.line(screen, COL_WATER_FOAM, (rx, ry), (rx + 10, ry), 2)


def _draw_paths(pygame, screen, sim):
    """Draw semi-transparent path lines for all bots (helpful for AI Lab demos)."""
    overlay = pygame.Surface((MAP_PIXEL_W, MAP_PIXEL_H), pygame.SRCALPHA)

    algo_style = {
        "a_star": (0, 255, 224, 150),
        "dijkstra": (255, 214, 90, 145),
        "greedy": (255, 118, 220, 145),
    }

    for idx, unit in enumerate(sim.units):
        if unit.is_human or len(unit.path) < 2:
            continue
        base_col = algo_style.get(unit.algorithm, (255, 255, 255, 130))
        # Slight offset per bot so overlapping paths remain individually readable
        offset = (idx % 3 - 1) * 3
        points = []
        vx, vy = unit.visual_pos()
        points.append((int((vx + 0.5) * TILE_SIZE) + offset, int((vy + 0.5) * TILE_SIZE) + offset))
        for tx, ty in unit.path[1:]:
            points.append((tx * TILE_SIZE + TILE_SIZE // 2 + offset, ty * TILE_SIZE + TILE_SIZE // 2 + offset))

        if len(points) >= 2:
            pygame.draw.lines(overlay, base_col, False, points, 3)
            pygame.draw.circle(overlay, base_col, points[-1], 4)

    screen.blit(overlay, (0, TOP_HUD_HEIGHT))


def _draw_flags(pygame, screen, sim, fonts, anim_time):
    for flag in sim.flags:
        cx, cy = _tile_center_px(flag.pos)
        owner_col = (
            COL_BLUE if flag.owner == "blue"
            else COL_RED if flag.owner == "red"
            else COL_NEUTRAL
        )

        # Ground pad circle
        pygame.draw.circle(screen, (255, 255, 255), (cx, cy), 15, 2)
        pad = pygame.Surface((36, 36), pygame.SRCALPHA)
        pad_rgb = (*owner_col, 70)
        pygame.draw.circle(pad, pad_rgb, (18, 18), 14)
        screen.blit(pad, (cx - 18, cy - 18))

        # Capture burst flash
        if flag.capture_flash > 0.0:
            radius = int(16 + (0.75 - flag.capture_flash) * 38)
            pygame.draw.circle(screen, owner_col, (cx, cy), radius, 3)

        # Capture progress arc (0..3s)
        if flag.capturing_team is not None and flag.capture_progress > 0.0:
            ratio = min(1.0, flag.capture_progress / FLAG_CAPTURE_TIME)
            arc_col = COL_BLUE if flag.capturing_team == "blue" else COL_RED
            rect = pygame.Rect(cx - 18, cy - 18, 36, 36)
            start_angle = math.pi / 2
            end_angle = start_angle - ratio * 2 * math.pi
            pygame.draw.arc(screen, arc_col, rect, end_angle, start_angle, 4)

        # Pulsing amber outline when contested
        if flag.contested and int(anim_time * 6) % 2 == 0:
            pygame.draw.circle(screen, COL_GOLD, (cx, cy), 20, 3)

        # Flagpole & pennant
        pygame.draw.line(screen, COL_WHITE, (cx - 4, cy + 9), (cx - 4, cy - 10), 2)
        pennant = [(cx - 3, cy - 10), (cx + 10, cy - 5), (cx - 3, cy)]
        pygame.draw.polygon(screen, owner_col, pennant)
        pygame.draw.polygon(screen, COL_WHITE, pennant, 1)

        lbl = fonts["tiny"].render(flag.label, True, COL_WHITE)
        screen.blit(lbl, lbl.get_rect(center=(cx + 4, cy + 7)))


def _draw_player_sprite(pygame, screen, unit, cx, cy, fonts):
    """Draw a stylized 3/4 top-down player character (shadow, boots, jersey, arms, head, cap)."""
    fill = COL_BLUE if unit.team == "blue" else COL_RED
    dark = COL_BLUE_DARK if unit.team == "blue" else COL_RED_DARK
    accent = COL_GOLD if unit.is_human else COL_WHITE
    skin = (244, 204, 170)
    skin_outline = (96, 66, 48)
    boot_col = (38, 42, 52)
    dx, dy = unit.facing

    # Stride oscillates while stepping; slower forest steps naturally animate slower
    if unit.moving_to is not None and unit.move_duration > 0.0:
        phase = (unit.move_elapsed / unit.move_duration) * math.pi * 2.0
        stride = math.sin(phase)
        bob = -abs(math.cos(phase)) * 1.5
    else:
        stride = 0.0
        bob = 0.0

    by = int(round(cy + bob))

    # Subtle ground highlight oval for the human player
    if unit.is_human:
        glow = pygame.Surface((30, 16), pygame.SRCALPHA)
        pygame.draw.ellipse(glow, (72, 232, 245, 95), (0, 0, 30, 16))
        pygame.draw.ellipse(glow, (72, 232, 245, 210), (1, 1, 28, 14), 2)
        screen.blit(glow, (cx - 15, cy + 3))

    # Ground contact shadow
    shadow = pygame.Surface((22, 10), pygame.SRCALPHA)
    pygame.draw.ellipse(shadow, (12, 18, 16, 120), (0, 0, 22, 10))
    screen.blit(shadow, (cx - 11, cy + 6))

    # Animated boots / feet
    if dx != 0:
        # Spread front/back stride clearly when running left/right
        sep = int(stride * 4) if abs(stride) > 0.15 else 3
        left_foot = (cx - sep, cy + 8)
        right_foot = (cx + sep, cy + 8)
    else:
        left_foot = (cx - 4, cy + 8 + int(stride * 2))
        right_foot = (cx + 4, cy + 8 - int(stride * 2))
    pygame.draw.ellipse(screen, boot_col, (left_foot[0] - 3, left_foot[1] - 2, 6, 5))
    pygame.draw.ellipse(screen, boot_col, (right_foot[0] - 3, right_foot[1] - 2, 6, 5))

    # Torso / team jersey
    torso_rect = pygame.Rect(cx - 7, by - 2, 14, 10)
    pygame.draw.rect(screen, dark, torso_rect.inflate(2, 2), border_radius=4)
    pygame.draw.rect(screen, fill, torso_rect, border_radius=4)
    # Jersey chest stripe (hidden on back view when facing straight up)
    if dy >= 0:
        pygame.draw.line(screen, accent, (cx - 5, by + 3), (cx + 5, by + 3), 2)
    else:
        # Simple back shoulder bar
        pygame.draw.line(screen, COL_WHITE, (cx - 3, by + 2), (cx + 3, by + 2), 1)

    # Arms + skin-tone hands swinging opposite the feet
    arm_shift = int(-stride * 2)
    left_arm_y = by + 2 + (arm_shift if dy != 0 else 0)
    right_arm_y = by + 2 - (arm_shift if dy != 0 else 0)
    left_arm_x = cx - 8 + (int(-stride * 2) if dx != 0 else 0)
    right_arm_x = cx + 8 + (int(stride * 2) if dx != 0 else 0)
    pygame.draw.circle(screen, dark, (left_arm_x, left_arm_y), 3)
    pygame.draw.circle(screen, dark, (right_arm_x, right_arm_y), 3)
    pygame.draw.circle(screen, skin, (left_arm_x, left_arm_y + 2), 2)
    pygame.draw.circle(screen, skin, (right_arm_x, right_arm_y + 2), 2)

    # Head
    head_y = by - 7
    pygame.draw.circle(screen, skin_outline, (cx, head_y), 7)
    pygame.draw.circle(screen, skin, (cx, head_y), 6)

    # Back of head hair/cap when facing up; eyes when facing front or sideways
    eye_col = (28, 28, 34)
    if dy < 0:
        hair_col = (56, 42, 34)
        pygame.draw.circle(screen, hair_col, (cx, head_y - 1), 6)
        pygame.draw.rect(screen, hair_col, (cx - 5, head_y - 1, 10, 5), border_radius=2)
    elif dy > 0:
        pygame.draw.circle(screen, eye_col, (cx - 2, head_y + 2), 1)
        pygame.draw.circle(screen, eye_col, (cx + 2, head_y + 2), 1)
    elif dx > 0:
        pygame.draw.circle(screen, eye_col, (cx + 3, head_y + 2), 1)
    elif dx < 0:
        pygame.draw.circle(screen, eye_col, (cx - 3, head_y + 2), 1)

    # Team cap / helmet dome (slightly higher so face & eyes stay visible)
    cap_rect = pygame.Rect(cx - 7, head_y - 8, 14, 9)
    pygame.draw.ellipse(screen, dark, cap_rect)
    pygame.draw.ellipse(screen, fill, cap_rect.inflate(-2, -2))

    # Cap visor pointing in movement direction
    if dx > 0:
        pygame.draw.rect(screen, dark, (cx + 2, head_y - 3, 6, 2), border_radius=1)
    elif dx < 0:
        pygame.draw.rect(screen, dark, (cx - 8, head_y - 3, 6, 2), border_radius=1)
    elif dy > 0:
        pygame.draw.rect(screen, dark, (cx - 5, head_y - 2, 10, 2), border_radius=1)
    else:
        # Back strap of cap when facing up
        pygame.draw.rect(screen, dark, (cx - 5, head_y - 2, 10, 3), border_radius=1)

    # Human player gets a bright gold cap band so you stand out immediately
    if unit.is_human:
        pygame.draw.line(screen, COL_GOLD, (cx - 4, head_y - 4), (cx + 4, head_y - 4), 2)

    # Compact floating label pill above the head (keeps face & body unobstructed)
    badge_text = "YOU" if unit.is_human else ALGORITHM_SHORT[unit.algorithm]
    badge_col = COL_CYAN if unit.is_human else COL_WHITE
    badge = fonts["micro"].render(badge_text, True, badge_col)
    pill = badge.get_rect(center=(cx, head_y - 13)).inflate(6, 2)
    pill_surf = pygame.Surface(pill.size, pygame.SRCALPHA)
    pygame.draw.rect(pill_surf, (16, 22, 32, 200), pill_surf.get_rect(), border_radius=4)
    pygame.draw.rect(pill_surf, badge_col if unit.is_human else fill, pill_surf.get_rect(), 1, border_radius=4)
    screen.blit(pill_surf, pill.topleft)
    screen.blit(badge, badge.get_rect(center=pill.center))


def _draw_units(pygame, screen, sim, fonts):
    # Sort north-to-south (and human on top when tied) for natural 2.5D overlap
    ordered = sorted(sim.units, key=lambda u: (u.visual_pos()[1], 1 if u.is_human else 0))

    for unit in ordered:
        vx, vy = unit.visual_pos()
        cx, cy = _visual_center_px(vx, vy)

        # Return-to-base flash ring
        if unit.tagged_flash > 0.0:
            pulse = 15 + int((0.65 - unit.tagged_flash) * 26)
            pygame.draw.circle(screen, COL_WHITE, (cx, cy), pulse, 2)

        # Human Space-bar tag ripple
        if unit.is_human and unit.swing_flash > 0.0:
            col = COL_GOLD if unit.swing_hit else COL_CYAN
            radius = int(TILE_SIZE * (1.25 - unit.swing_flash * 1.1))
            pygame.draw.circle(screen, col, (cx, cy), max(12, radius), 3)

        # Bot auto-tag progress ring (0.6 s adjacency timer)
        if not unit.is_human:
            tag_ratio = unit.max_tag_progress()
            if tag_ratio > 0.0:
                rect = pygame.Rect(cx - 17, cy - 17, 34, 34)
                start_angle = math.pi / 2
                end_angle = start_angle - tag_ratio * 2 * math.pi
                pygame.draw.arc(screen, COL_GOLD, rect, end_angle, start_angle, 3)

        _draw_player_sprite(pygame, screen, unit, cx, cy, fonts)


def _draw_popups(pygame, screen, popups, fonts):
    for p in popups:
        txt = fonts["small"].render(p["text"], True, p["color"])
        screen.blit(txt, txt.get_rect(center=(int(p["x"]), int(p["y"]))))


def _draw_hud(pygame, screen, sim, fonts, show_paths):
    # Top HUD bar
    pygame.draw.rect(screen, COL_HUD, (0, 0, WINDOW_W, TOP_HUD_HEIGHT))
    pygame.draw.line(screen, COL_HUD_BORDER, (0, TOP_HUD_HEIGHT - 1), (WINDOW_W, TOP_HUD_HEIGHT - 1), 2)

    blue_score = min(WIN_SCORE, int(sim.scores["blue"]))
    red_score = min(WIN_SCORE, int(sim.scores["red"]))
    blue_flags = sum(1 for f in sim.flags if f.owner == "blue")
    red_flags = sum(1 for f in sim.flags if f.owner == "red")

    # Blue score block
    screen.blit(fonts["bold"].render(f"BLUE  {blue_score}", True, COL_BLUE_SOFT), (18, 8))
    screen.blit(fonts["tiny"].render(f"Flags: {blue_flags}", True, COL_MUTED), (18, 34))
    pygame.draw.rect(screen, (38, 52, 70), (145, 16, 180, 14), border_radius=5)
    if blue_score > 0:
        w = int(180 * (blue_score / WIN_SCORE))
        pygame.draw.rect(screen, COL_BLUE, (145, 16, w, 14), border_radius=5)
    pygame.draw.rect(screen, COL_HUD_BORDER, (145, 16, 180, 14), 1, border_radius=5)

    # Human Space tag cooldown and terrain speed indicator
    human = sim.get_human()
    if human is not None:
        if human.tag_cooldown <= 0.0:
            cd_text = "SPACE TAG: READY"
            cd_col = COL_CYAN
        else:
            cd_text = f"SPACE TAG: {human.tag_cooldown:.1f}s"
            cd_col = COL_MUTED
        screen.blit(fonts["tiny"].render(cd_text, True, cd_col), (145, 38))

        active_tile = human.moving_to if human.moving_to is not None else human.pos
        in_forest = sim.grid[active_tile[1]][active_tile[0]] == FOREST
        if in_forest:
            spd_text = "FOREST (SLOW 3x)"
            spd_col = COL_GOLD
        else:
            spd_text = "GRASS (1x)"
            spd_col = (146, 224, 120)
        screen.blit(fonts["tiny"].render(spd_text, True, spd_col), (288, 38))

    # Center timer & 3 flag ownership dots
    mins = int(sim.time_remaining) // 60
    secs = int(sim.time_remaining) % 60
    timer_col = COL_GOLD if sim.time_remaining <= 15.0 else COL_WHITE
    timer_surf = fonts["big"].render(f"{mins:02d}:{secs:02d}", True, timer_col)
    screen.blit(timer_surf, timer_surf.get_rect(center=(WINDOW_W // 2, 24)))

    for i, flag in enumerate(sim.flags):
        fx = WINDOW_W // 2 - 28 + i * 28
        fcol = COL_BLUE if flag.owner == "blue" else COL_RED if flag.owner == "red" else COL_NEUTRAL
        pygame.draw.circle(screen, fcol, (fx, 50), 7)
        pygame.draw.circle(screen, COL_WHITE, (fx, 50), 7, 1)

    # Red score block
    red_txt = fonts["bold"].render(f"{red_score}  RED", True, COL_RED_SOFT)
    screen.blit(red_txt, red_txt.get_rect(topright=(WINDOW_W - 18, 8)))
    rf_txt = fonts["tiny"].render(f"Flags: {red_flags}", True, COL_MUTED)
    screen.blit(rf_txt, rf_txt.get_rect(topright=(WINDOW_W - 18, 34)))
    pygame.draw.rect(screen, (38, 52, 70), (WINDOW_W - 325, 16, 180, 14), border_radius=5)
    if red_score > 0:
        w = int(180 * (red_score / WIN_SCORE))
        pygame.draw.rect(screen, COL_RED, (WINDOW_W - 145 - w, 16, w, 14), border_radius=5)
    pygame.draw.rect(screen, COL_HUD_BORDER, (WINDOW_W - 325, 16, 180, 14), 1, border_radius=5)

    mode_txt = fonts["tiny"].render(
        f"Red {sim.red_mode_label()}  |  Paths: {'ON' if show_paths else 'OFF'}",
        True,
        COL_GOLD,
    )
    screen.blit(mode_txt, mode_txt.get_rect(topright=(WINDOW_W - 145, 38)))

    # Bottom control/legend bar
    by = TOP_HUD_HEIGHT + MAP_PIXEL_H
    pygame.draw.rect(screen, COL_HUD, (0, by, WINDOW_W, BOTTOM_HUD_HEIGHT))
    pygame.draw.line(screen, COL_HUD_BORDER, (0, by), (WINDOW_W, by), 2)

    controls = "WASD/Arrows:Move | Space:Tag(2s) | 1:A* 2:DJ 3:GR 4:Mix | P:Paths | R:Reset | Esc:Quit"
    screen.blit(fonts["tiny"].render(controls, True, COL_MUTED), (12, by + 10))

    blue_names = ", ".join(ALGORITHM_SHORT[a] for a in sim.blue_algos)
    legend = f"Blue:YOU,{blue_names} | Red:{sim.red_mode_label()}"
    leg_surf = fonts["tiny"].render(legend, True, COL_WHITE)
    screen.blit(leg_surf, leg_surf.get_rect(midright=(WINDOW_W - 12, by + BOTTOM_HUD_HEIGHT // 2)))


def _draw_game_over(pygame, screen, sim, fonts):
    overlay = pygame.Surface((WINDOW_W, WINDOW_H), pygame.SRCALPHA)
    overlay.fill((12, 18, 28, 175))
    screen.blit(overlay, (0, 0))

    card = pygame.Rect(WINDOW_W // 2 - 210, WINDOW_H // 2 - 115, 420, 230)
    pygame.draw.rect(screen, (28, 38, 54), card, border_radius=14)
    pygame.draw.rect(screen, COL_WHITE, card, 2, border_radius=14)

    if sim.winner == "blue":
        title, tcol = "BLUE TEAM WINS!", COL_BLUE_SOFT
    elif sim.winner == "red":
        title, tcol = "RED TEAM WINS!", COL_RED_SOFT
    else:
        title, tcol = "MATCH DRAW!", COL_GOLD

    t_surf = fonts["title"].render(title, True, tcol)
    screen.blit(t_surf, t_surf.get_rect(center=(card.centerx, card.y + 48)))

    blue_s = int(sim.scores["blue"])
    red_s = int(sim.scores["red"])
    score_surf = fonts["big"].render(f"{blue_s}  -  {red_s}", True, COL_WHITE)
    screen.blit(score_surf, score_surf.get_rect(center=(card.centerx, card.y + 100)))

    meta = f"{sim.win_reason}  |  Duration: {sim.elapsed_time:.1f}s"
    meta_surf = fonts["small"].render(meta, True, COL_MUTED)
    screen.blit(meta_surf, meta_surf.get_rect(center=(card.centerx, card.y + 142)))

    hint = "Press [R] to Play Again  or  [Esc] to Quit"
    hint_surf = fonts["small"].render(hint, True, COL_CYAN)
    screen.blit(hint_surf, hint_surf.get_rect(center=(card.centerx, card.y + 186)))


def _compute_window_size(screen_w, screen_h):
    """Scale the logical 960x742 window down proportionally to fit the display."""
    if screen_w <= 0 or screen_h <= 0:
        return WINDOW_W, WINDOW_H
    # Leave margins for the OS title bar, window borders, and taskbar
    avail_w = max(400, screen_w - 40)
    avail_h = max(310, screen_h - 100)
    scale = min(1.0, avail_w / WINDOW_W, avail_h / WINDOW_H)
    return int(round(WINDOW_W * scale)), int(round(WINDOW_H * scale))


def _present_canvas(pygame, screen, canvas):
    """Draw the logical canvas onto the window surface while preserving aspect ratio."""
    sw, sh = screen.get_size()
    if (sw, sh) == (WINDOW_W, WINDOW_H):
        screen.blit(canvas, (0, 0))
        return
    scale = min(sw / WINDOW_W, sh / WINDOW_H)
    dw = max(1, int(round(WINDOW_W * scale)))
    dh = max(1, int(round(WINDOW_H * scale)))
    scaled = pygame.transform.smoothscale(canvas, (dw, dh))
    screen.fill(COL_BG)
    screen.blit(scaled, ((sw - dw) // 2, (sh - dh) // 2))


def main():
    import pygame

    pygame.init()
    info = pygame.display.Info()
    win_w, win_h = _compute_window_size(info.current_w, info.current_h)
    screen = pygame.display.set_mode((win_w, win_h), pygame.RESIZABLE)
    canvas = pygame.Surface((WINDOW_W, WINDOW_H))
    pygame.display.set_caption("Flag Isle — AI Lab Capture Game")
    clock = pygame.time.Clock()

    fonts = {
        "micro": pygame.font.SysFont("consolas,dejavusansmono,arial", 10, bold=True),
        "tiny": pygame.font.SysFont("consolas,dejavusansmono,arial", 13),
        "small": pygame.font.SysFont("consolas,dejavusansmono,arial", 15, bold=True),
        "bold": pygame.font.SysFont("consolas,dejavusansmono,arial", 20, bold=True),
        "big": pygame.font.SysFont("consolas,dejavusansmono,arial", 26, bold=True),
        "title": pygame.font.SysFont("consolas,dejavusansmono,arial", 30, bold=True),
    }

    sim = GameSimulation()
    terrain_surface = _build_terrain_surface(pygame, sim.grid)

    key_to_dir = {
        pygame.K_w: (0, -1),
        pygame.K_UP: (0, -1),
        pygame.K_s: (0, 1),
        pygame.K_DOWN: (0, 1),
        pygame.K_a: (-1, 0),
        pygame.K_LEFT: (-1, 0),
        pygame.K_d: (1, 0),
        pygame.K_RIGHT: (1, 0),
    }
    key_to_mode = {
        pygame.K_1: "1",
        pygame.K_KP1: "1",
        pygame.K_2: "2",
        pygame.K_KP2: "2",
        pygame.K_3: "3",
        pygame.K_KP3: "3",
        pygame.K_4: "4",
        pygame.K_KP4: "4",
    }
    held_dirs = []  # Stack tracks most recently pressed 4-dir movement key
    show_paths = True
    popups = []
    anim_time = 0.0
    running = True

    while running:
        dt = min(0.05, clock.tick(60) / 1000.0)
        anim_time += dt
        tag_pressed = False

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif event.key == pygame.K_p:
                    show_paths = not show_paths
                elif event.key == pygame.K_r:
                    sim.reset()
                    popups.clear()
                elif event.key in key_to_mode:
                    mode_key = key_to_mode[event.key]
                    if sim.set_red_mode(mode_key):
                        popups.clear()
                        popups.append({
                            "text": f"RED MODE: {RED_MODES[mode_key][0].upper()}",
                            "x": WINDOW_W // 2,
                            "y": TOP_HUD_HEIGHT + 34,
                            "color": COL_GOLD,
                            "life": 1.3,
                        })
                elif event.key == pygame.K_SPACE:
                    tag_pressed = True
                elif event.key in key_to_dir:
                    direction = key_to_dir[event.key]
                    if direction not in held_dirs:
                        held_dirs.append(direction)
            elif event.type == pygame.KEYUP:
                if event.key in key_to_dir:
                    direction = key_to_dir[event.key]
                    if direction in held_dirs:
                        held_dirs.remove(direction)

        move_dir = held_dirs[-1] if held_dirs else None
        sim_events = sim.step(dt, human_move_dir=move_dir, human_tag_pressed=tag_pressed)

        for ev in sim_events:
            if ev["type"] == "tag":
                px, py = _tile_center_px(ev["pos"])
                popups.append({"text": "TAG!", "x": px, "y": py - 14, "color": COL_GOLD, "life": 0.75})
            elif ev["type"] == "miss":
                px, py = _tile_center_px(ev["pos"])
                popups.append({"text": "MISS", "x": px, "y": py - 14, "color": COL_CYAN, "life": 0.45})
            elif ev["type"] == "capture":
                px, py = _tile_center_px(ev["pos"])
                col = COL_BLUE_SOFT if ev["team"] == "blue" else COL_RED_SOFT
                popups.append({"text": "CAPTURED!", "x": px, "y": py - 18, "color": col, "life": 0.9})

        # Update floating popups
        alive_popups = []
        for p in popups:
            p["life"] -= dt
            p["y"] -= 26 * dt
            if p["life"] > 0.0:
                alive_popups.append(p)
        popups = alive_popups

        # Draw frame onto logical canvas, then scale smoothly to fit the window
        canvas.fill(COL_BG)
        canvas.blit(terrain_surface, (0, TOP_HUD_HEIGHT))
        _draw_water_ripples(pygame, canvas, sim.grid, anim_time)
        _draw_base_zones(pygame, canvas, fonts)
        if show_paths:
            _draw_paths(pygame, canvas, sim)
        _draw_flags(pygame, canvas, sim, fonts, anim_time)
        _draw_units(pygame, canvas, sim, fonts)
        _draw_popups(pygame, canvas, popups, fonts)
        _draw_hud(pygame, canvas, sim, fonts, show_paths)

        if sim.game_over:
            _draw_game_over(pygame, canvas, sim, fonts)

        _present_canvas(pygame, screen, canvas)
        pygame.display.flip()

    pygame.quit()


if __name__ == "__main__":
    main()
