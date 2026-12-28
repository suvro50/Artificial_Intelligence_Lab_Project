"""From-scratch pathfinding algorithms: Dijkstra, A*, and Greedy Best-First.

Uses only Python's standard library (heapq and time) — no pathfinding libraries.
All algorithms operate on the 4-directional weighted grid defined in map.py.
"""

import heapq
import time

from map import get_neighbors, is_walkable, manhattan, tile_cost

ALGORITHM_LABELS = {
    "a_star": "A*",
    "dijkstra": "Dijkstra",
    "greedy": "Greedy",
}

ALGORITHM_SHORT = {
    "a_star": "A*",
    "dijkstra": "DJ",
    "greedy": "GR",
}


def reconstruct_path(came_from, start, goal):
    """Rebuild the tile path from start to goal (inclusive) using parent pointers."""
    path = [goal]
    current = goal
    while current != start:
        current = came_from[current]
        path.append(current)
    path.reverse()
    return path


def compute_path_cost(grid, path):
    """Return total traversal cost of a path (cost is paid upon entering each tile)."""
    if len(path) <= 1:
        return 0
    return sum(tile_cost(grid, step) for step in path[1:])


def _make_result(algorithm, path, nodes_expanded, start_time, grid):
    """Package a path and its search statistics into a dictionary."""
    elapsed_ms = (time.perf_counter() - start_time) * 1000.0
    found = len(path) > 0
    return {
        "algorithm": algorithm,
        "path": path,
        "found": found,
        "cost": compute_path_cost(grid, path) if found else None,
        "length": len(path) - 1 if found else None,
        "nodes_expanded": nodes_expanded,
        "time_ms": elapsed_ms,
    }


def dijkstra(grid, start, goal):
    """Find the lowest-cost path using Dijkstra's algorithm (priority = g)."""
    t0 = time.perf_counter()
    if not is_walkable(grid, start) or not is_walkable(grid, goal):
        return _make_result("dijkstra", [], 0, t0, grid)
    if start == goal:
        return _make_result("dijkstra", [start], 0, t0, grid)

    counter = 0
    # Heap items: (cost_so_far, tie_breaker, node)
    open_heap = [(0, counter, start)]
    came_from = {}
    best_g = {start: 0}
    closed = set()
    nodes_expanded = 0

    while open_heap:
        g, _, current = heapq.heappop(open_heap)
        if current in closed:
            continue
        closed.add(current)
        nodes_expanded += 1

        if current == goal:
            path = reconstruct_path(came_from, start, goal)
            return _make_result("dijkstra", path, nodes_expanded, t0, grid)

        for neighbor in get_neighbors(grid, current):
            if neighbor in closed:
                continue
            new_g = g + tile_cost(grid, neighbor)
            if new_g < best_g.get(neighbor, float("inf")):
                best_g[neighbor] = new_g
                came_from[neighbor] = current
                counter += 1
                heapq.heappush(open_heap, (new_g, counter, neighbor))

    return _make_result("dijkstra", [], nodes_expanded, t0, grid)


def a_star(grid, start, goal):
    """Find the lowest-cost path using A* search (priority = g + Manhattan h)."""
    t0 = time.perf_counter()
    if not is_walkable(grid, start) or not is_walkable(grid, goal):
        return _make_result("a_star", [], 0, t0, grid)
    if start == goal:
        return _make_result("a_star", [start], 0, t0, grid)

    counter = 0
    start_h = manhattan(start, goal)
    # Heap items: (f = g + h, h, tie_breaker, node)
    open_heap = [(start_h, start_h, counter, start)]
    came_from = {}
    best_g = {start: 0}
    closed = set()
    nodes_expanded = 0

    while open_heap:
        _, _, _, current = heapq.heappop(open_heap)
        if current in closed:
            continue
        closed.add(current)
        nodes_expanded += 1

        if current == goal:
            path = reconstruct_path(came_from, start, goal)
            return _make_result("a_star", path, nodes_expanded, t0, grid)

        current_g = best_g[current]
        for neighbor in get_neighbors(grid, current):
            if neighbor in closed:
                continue
            new_g = current_g + tile_cost(grid, neighbor)
            if new_g < best_g.get(neighbor, float("inf")):
                best_g[neighbor] = new_g
                came_from[neighbor] = current
                h = manhattan(neighbor, goal)
                counter += 1
                heapq.heappush(open_heap, (new_g + h, h, counter, neighbor))

    return _make_result("a_star", [], nodes_expanded, t0, grid)


def greedy_best_first(grid, start, goal):
    """Find a path using Greedy Best-First Search (priority = Manhattan h only).

    Ignores tile movement costs when expanding nodes, so it is fast on open terrain
    but may walk straight through expensive forest tiles instead of taking a grass detour.
    """
    t0 = time.perf_counter()
    if not is_walkable(grid, start) or not is_walkable(grid, goal):
        return _make_result("greedy", [], 0, t0, grid)
    if start == goal:
        return _make_result("greedy", [start], 0, t0, grid)

    counter = 0
    start_h = manhattan(start, goal)
    # Heap items: (h, tie_breaker, node)
    open_heap = [(start_h, counter, start)]
    came_from = {}
    visited = {start}
    nodes_expanded = 0

    while open_heap:
        _, _, current = heapq.heappop(open_heap)
        nodes_expanded += 1

        if current == goal:
            path = reconstruct_path(came_from, start, goal)
            return _make_result("greedy", path, nodes_expanded, t0, grid)

        for neighbor in get_neighbors(grid, current):
            if neighbor in visited:
                continue
            visited.add(neighbor)
            came_from[neighbor] = current
            h = manhattan(neighbor, goal)
            counter += 1
            heapq.heappush(open_heap, (h, counter, neighbor))

    return _make_result("greedy", [], nodes_expanded, t0, grid)


ALGORITHMS = {
    "a_star": a_star,
    "dijkstra": dijkstra,
    "greedy": greedy_best_first,
}


def find_path(algorithm_name, grid, start, goal):
    """Run the named pathfinding algorithm and return its result dictionary."""
    if algorithm_name not in ALGORITHMS:
        raise ValueError(f"Unknown algorithm: {algorithm_name!r}")
    return ALGORITHMS[algorithm_name](grid, start, goal)
