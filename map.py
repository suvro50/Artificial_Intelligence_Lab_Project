"""Island map definition and grid helpers for Flag Isle (30x20)."""

GRID_WIDTH = 30
GRID_HEIGHT = 20

# Tile type IDs
GRASS = 0
FOREST = 1
WATER = 2
ROCK = 3

# Movement costs (None means blocked / impassable)
TILE_COSTS = {
    GRASS: 1,
    FOREST: 3,
    WATER: None,
    ROCK: None,
}

TILE_NAMES = {
    GRASS: "grass",
    FOREST: "forest",
    WATER: "water",
    ROCK: "rock",
}

CHAR_TO_TILE = {
    ".": GRASS,
    "F": FOREST,
    "~": WATER,
    "#": ROCK,
}

# 30 columns x 20 rows island layout.
# '.' = grass (cost 1), 'F' = forest (cost 3), '~' = water (blocked), '#' = rock (blocked)
# Forest strips sit directly between bases and flags with grass detours around them
# so cost-aware algorithms (A*, Dijkstra) clearly outperform Greedy Best-First.
RAW_MAP = [
    "~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~",  # 0
    "~~~~~....................~~~~~",  # 1
    "~~~...FFFF..........FFFF...~~~",  # 2
    "~~...FF..FF..F..F..FF..FF...~~",  # 3
    "~~...F...##........##...F...~~",  # 4
    "~~......###..FFFF..###......~~",  # 5
    "~~..#........FFFF........#..~~",  # 6
    "~~..#..FFFF..#..#..FFFF..#..~~",  # 7
    "~~.....FFFF..#..#..FFFF.....~~",  # 8
    "~~.....FFFF........FFFF.....~~",  # 9
    "~~.....FFFF..#..#..FFFF.....~~",  # 10
    "~~..#..FFFF..#..#..FFFF..#..~~",  # 11
    "~~..#........FFFF........#..~~",  # 12
    "~~......###..FFFF..###......~~",  # 13
    "~~...F...##........##...F...~~",  # 14
    "~~...FF..FF..F..F..FF..FF...~~",  # 15
    "~~~...FFFF..........FFFF...~~~",  # 16
    "~~~...FF..............FF...~~~",  # 17
    "~~~~~....................~~~~~",  # 18
    "~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~",  # 19
]

# Team base centers (used for base pad rendering)
BLUE_BASE = (3, 10)
RED_BASE = (26, 9)

# Spawn tiles per team (each unit returns to its own assigned spawn tile when tagged)
BLUE_SPAWNS = [(3, 10), (3, 8), (3, 12)]
RED_SPAWNS = [(26, 9), (26, 7), (26, 11)]

# Base zone rectangles (x_min, y_min, x_max, y_max) inclusive, for visual rendering
BLUE_BASE_ZONE = (2, 8, 3, 12)
RED_BASE_ZONE = (26, 7, 27, 11)

# 3 flag points placed down the center of the island.
# Exact Manhattan distances from Blue (3, 10) / Red (26, 9) are 18, 12, and 18.
FLAG_POSITIONS = [
    (14, 3),   # Top flag
    (14, 9),   # Center flag
    (15, 16),  # Bottom flag
]

# 4-directional movement offsets (Right, Left, Down, Up)
DIRECTIONS = [(1, 0), (-1, 0), (0, 1), (0, -1)]


def load_map():
    """Parse RAW_MAP into a 2D list grid[y][x] of tile IDs and validate invariants."""
    assert len(RAW_MAP) == GRID_HEIGHT, f"Expected {GRID_HEIGHT} rows, got {len(RAW_MAP)}"
    grid = []
    for y, row in enumerate(RAW_MAP):
        assert len(row) == GRID_WIDTH, f"Row {y} has width {len(row)}, expected {GRID_WIDTH}"
        grid.append([CHAR_TO_TILE[ch] for ch in row])

    # Ensure spawns, bases, and flags are all placed on walkable grass tiles
    for label, coords in [
        ("BLUE_SPAWNS", BLUE_SPAWNS),
        ("RED_SPAWNS", RED_SPAWNS),
        ("FLAG_POSITIONS", FLAG_POSITIONS),
    ]:
        for x, y in coords:
            assert in_bounds(x, y), f"{label} tile {(x, y)} is out of bounds"
            assert grid[y][x] == GRASS, f"{label} tile {(x, y)} must be grass"

    return grid


def in_bounds(x, y):
    """Return True if (x, y) lies within the 30x20 grid."""
    return 0 <= x < GRID_WIDTH and 0 <= y < GRID_HEIGHT


def get_tile(grid, pos):
    """Return the tile ID at pos = (x, y)."""
    x, y = pos
    return grid[y][x]


def is_walkable(grid, pos):
    """Return True if pos is inside the grid and not water or rock."""
    x, y = pos
    if not in_bounds(x, y):
        return False
    return TILE_COSTS[grid[y][x]] is not None


def tile_cost(grid, pos):
    """Return the movement cost to enter pos (1 for grass, 3 for forest)."""
    cost = TILE_COSTS[grid[pos[1]][pos[0]]]
    if cost is None:
        raise ValueError(f"Tile {pos} is blocked and has no traversal cost")
    return cost


def get_neighbors(grid, pos):
    """Return walkable 4-directional neighbor coordinates for pos."""
    x, y = pos
    neighbors = []
    for dx, dy in DIRECTIONS:
        nx, ny = x + dx, y + dy
        if is_walkable(grid, (nx, ny)):
            neighbors.append((nx, ny))
    return neighbors


def manhattan(a, b):
    """Manhattan distance between two grid tiles (admissible 4-dir heuristic)."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])
