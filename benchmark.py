"""Headless benchmark comparing A*, Dijkstra, and Greedy Best-First.

Generates 100 random solvable 30x20 maps using a fixed seed, runs the exact same
algorithm functions used by the game on identical (map, start, goal) inputs with
repeated timings, verifies A* and Dijkstra costs always match, and saves CSV files
plus bar charts to benchmark_results/.

Also prints the fixed Flag Isle route comparison and headless 3v3 bot matchups.

Run directly with:
    python benchmark.py
"""

import csv
import os
import random

import matplotlib

# Non-interactive backend so charts save cleanly without opening a window
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from algorithms import ALGORITHM_LABELS, compute_path_cost, find_path
from game import GameSimulation
from map import (
    BLUE_BASE,
    FLAG_POSITIONS,
    FOREST,
    GRASS,
    GRID_HEIGHT,
    GRID_WIDTH,
    RED_BASE,
    ROCK,
    WATER,
    is_walkable,
    load_map,
    manhattan,
)

ALGO_KEYS = ["a_star", "dijkstra", "greedy"]
ALGO_COLORS = {
    "a_star": "#2d8cf0",
    "dijkstra": "#f0b429",
    "greedy": "#e052a0",
}

RANDOM_SEED = 42
NUM_RANDOM_MAPS = 100
TIMING_REPEATS = 10
MIN_START_GOAL_DIST = 15
OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "benchmark_results")

FIXED_ROUTES = [
    ("Blue -> North Flag", BLUE_BASE, FLAG_POSITIONS[0]),
    ("Blue -> Center Flag", BLUE_BASE, FLAG_POSITIONS[1]),
    ("Blue -> South Flag", BLUE_BASE, FLAG_POSITIONS[2]),
    ("Red -> North Flag", RED_BASE, FLAG_POSITIONS[0]),
    ("Red -> Center Flag", RED_BASE, FLAG_POSITIONS[1]),
    ("Blue -> Red Base", BLUE_BASE, RED_BASE),
]


def _generate_candidate_map(rng):
    """Build one random 30x20 island grid with water border and weighted terrain."""
    grid = []
    for y in range(GRID_HEIGHT):
        row = []
        for x in range(GRID_WIDTH):
            if x == 0 or x == GRID_WIDTH - 1 or y == 0 or y == GRID_HEIGHT - 1:
                row.append(WATER)
                continue
            roll = rng.random()
            if roll < 0.50:
                row.append(GRASS)
            elif roll < 0.75:
                row.append(FOREST)
            elif roll < 0.92:
                row.append(ROCK)
            else:
                row.append(WATER)
        grid.append(row)

    # Pick start on the west side and goal on the east side, both forced to grass
    start = (rng.randint(1, 6), rng.randint(1, GRID_HEIGHT - 2))
    goal = (rng.randint(GRID_WIDTH - 7, GRID_WIDTH - 2), rng.randint(1, GRID_HEIGHT - 2))
    grid[start[1]][start[0]] = GRASS
    grid[goal[1]][goal[0]] = GRASS
    return grid, start, goal


def generate_solvable_maps(count=NUM_RANDOM_MAPS, seed=RANDOM_SEED):
    """Generate `count` reproducible, solvable random 30x20 maps with start/goal pairs."""
    rng = random.Random(seed)
    maps = []
    attempts = 0
    while len(maps) < count:
        attempts += 1
        grid, start, goal = _generate_candidate_map(rng)
        if manhattan(start, goal) < MIN_START_GOAL_DIST:
            continue
        # Only keep maps where start and goal are connected
        if find_path("dijkstra", grid, start, goal)["found"]:
            maps.append((grid, start, goal))
    return maps, attempts


def _validate_path(grid, start, goal, result):
    """Confirm a returned path is valid, 4-directional, and matches its reported cost."""
    path = result["path"]
    assert result["found"] and len(path) >= 1
    assert path[0] == start and path[-1] == goal
    assert result["cost"] == compute_path_cost(grid, path)
    assert result["length"] == len(path) - 1
    for a, b in zip(path, path[1:]):
        assert is_walkable(grid, b), f"Blocked tile {b} in path"
        assert manhattan(a, b) == 1, f"Non-4-directional step {a} -> {b}"


def run_random_map_benchmark():
    """Benchmark A*, Dijkstra, and Greedy on 100 random solvable maps (same inputs)."""
    maps, attempts = generate_solvable_maps(NUM_RANDOM_MAPS, RANDOM_SEED)
    print(
        f"=== 100 Random Solvable Maps Benchmark "
        f"({GRID_WIDTH}x{GRID_HEIGHT}, seed={RANDOM_SEED}, repeats={TIMING_REPEATS}) ==="
    )
    print(f"Generated {len(maps)} solvable maps from {attempts} candidates.\n")

    rows = []
    totals = {
        key: {"cost": 0.0, "steps": 0.0, "expanded": 0.0, "time_ms": 0.0, "optimal": 0}
        for key in ALGO_KEYS
    }
    cost_matches = 0
    cost_mismatches = 0

    for map_id, (grid, start, goal) in enumerate(maps, start=1):
        per_algo = {}
        for key in ALGO_KEYS:
            # Repeat timing several times on the exact same (grid, start, goal)
            total_ms = 0.0
            result = None
            for _ in range(TIMING_REPEATS):
                result = find_path(key, grid, start, goal)
                total_ms += result["time_ms"]
            _validate_path(grid, start, goal, result)
            result["avg_time_ms"] = total_ms / TIMING_REPEATS
            per_algo[key] = result

        # Verify A* and Dijkstra always find identical optimal path cost
        if per_algo["a_star"]["cost"] == per_algo["dijkstra"]["cost"]:
            cost_matches += 1
        else:
            cost_mismatches += 1
            raise AssertionError(
                f"Map {map_id}: A* cost {per_algo['a_star']['cost']} "
                f"!= Dijkstra cost {per_algo['dijkstra']['cost']}"
            )

        optimal_cost = per_algo["dijkstra"]["cost"]
        for key in ALGO_KEYS:
            r = per_algo[key]
            cost_diff = r["cost"] - optimal_cost
            is_opt = cost_diff == 0
            rows.append(
                {
                    "map_id": map_id,
                    "start_x": start[0],
                    "start_y": start[1],
                    "goal_x": goal[0],
                    "goal_y": goal[1],
                    "algorithm": ALGORITHM_LABELS[key],
                    "found": r["found"],
                    "cost": r["cost"],
                    "steps": r["length"],
                    "nodes_expanded": r["nodes_expanded"],
                    "avg_time_ms": round(r["avg_time_ms"], 6),
                    "optimal_cost": optimal_cost,
                    "is_optimal": is_opt,
                    "cost_diff": cost_diff,
                }
            )
            totals[key]["cost"] += r["cost"]
            totals[key]["steps"] += r["length"]
            totals[key]["expanded"] += r["nodes_expanded"]
            totals[key]["time_ms"] += r["avg_time_ms"]
            totals[key]["optimal"] += 1 if is_opt else 0

    n = len(maps)
    summary_rows = []
    header = (
        f"{'Algorithm':<12} {'Optimal':>12} {'Avg Cost':>10} "
        f"{'Avg Steps':>10} {'Avg Expanded':>13} {'Avg Time(ms)':>13}"
    )
    print(header)
    print("-" * len(header))
    for key in ALGO_KEYS:
        t = totals[key]
        opt_pct = (t["optimal"] / n) * 100.0
        avg_cost = t["cost"] / n
        avg_steps = t["steps"] / n
        avg_expanded = t["expanded"] / n
        avg_time = t["time_ms"] / n
        summary_rows.append(
            {
                "algorithm": ALGORITHM_LABELS[key],
                "maps": n,
                "optimal_count": t["optimal"],
                "optimal_pct": round(opt_pct, 2),
                "avg_cost": round(avg_cost, 4),
                "avg_steps": round(avg_steps, 4),
                "avg_nodes_expanded": round(avg_expanded, 4),
                "avg_time_ms": round(avg_time, 6),
            }
        )
        print(
            f"{ALGORITHM_LABELS[key]:<12} {f'{t['optimal']}/{n} ({opt_pct:.0f}%)':>12} "
            f"{avg_cost:>10.2f} {avg_steps:>10.2f} "
            f"{avg_expanded:>13.2f} {avg_time:>13.4f}"
        )

    print(
        f"\nVerification: A* == Dijkstra cost on {cost_matches}/{n} maps "
        f"({cost_mismatches} mismatches)."
    )
    save_csvs(rows, summary_rows)
    save_bar_charts(summary_rows)
    return summary_rows


def save_csvs(rows, summary_rows):
    """Write per-map results and aggregated summary tables to CSV files."""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    detail_path = os.path.join(OUTPUT_DIR, "results.csv")
    with open(detail_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    summary_path = os.path.join(OUTPUT_DIR, "summary.csv")
    with open(summary_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(summary_rows[0].keys()))
        writer.writeheader()
        writer.writerows(summary_rows)

    print(f"Saved CSV: {detail_path}")
    print(f"Saved CSV: {summary_path}")


def _draw_single_bar_chart(ax, labels, values, colors, title, ylabel, fmt):
    bars = ax.bar(labels, values, color=colors, edgecolor="#222a36", linewidth=0.8, width=0.58)
    ax.set_title(title, fontsize=11, fontweight="bold", pad=10)
    ax.set_ylabel(ylabel, fontsize=10)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ymax = max(values) if values else 1.0
    ax.set_ylim(0, ymax * 1.18)
    for bar, val in zip(bars, values):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + ymax * 0.025,
            fmt.format(val),
            ha="center",
            va="bottom",
            fontsize=9,
            fontweight="bold",
        )


def save_bar_charts(summary_rows):
    """Save individual and combined bar charts for cost, nodes expanded, and time."""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    labels = [r["algorithm"] for r in summary_rows]
    colors = [ALGO_COLORS[k] for k in ALGO_KEYS]

    metrics = [
        ("avg_cost", "Average Path Cost", "Total Cost", "{:.2f}", "avg_cost.png"),
        ("avg_nodes_expanded", "Average Nodes Expanded", "Nodes Expanded", "{:.2f}", "avg_nodes_expanded.png"),
        ("avg_time_ms", "Average Execution Time", "Time (ms)", "{:.4f}", "avg_time_ms.png"),
    ]

    subtitle = f"{NUM_RANDOM_MAPS} Random Solvable {GRID_WIDTH}x{GRID_HEIGHT} Maps (seed={RANDOM_SEED}, {TIMING_REPEATS} repeats)"

    for field, title, ylabel, fmt, filename in metrics:
        values = [r[field] for r in summary_rows]
        fig, ax = plt.subplots(figsize=(6.2, 4.4))
        _draw_single_bar_chart(ax, labels, values, colors, f"{title}\n({subtitle})", ylabel, fmt)
        fig.tight_layout()
        out_path = os.path.join(OUTPUT_DIR, filename)
        fig.savefig(out_path, dpi=150)
        plt.close(fig)
        print(f"Saved chart: {out_path}")

    # Combined 3-panel chart for easy lab report inclusion
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.4))
    for ax, (field, title, ylabel, fmt, _) in zip(axes, metrics):
        values = [r[field] for r in summary_rows]
        _draw_single_bar_chart(ax, labels, values, colors, title, ylabel, fmt)
    fig.suptitle(f"Flag Isle Pathfinding Comparison — {subtitle}", fontsize=13, fontweight="bold")
    fig.tight_layout(rect=[0, 0, 1, 0.93])
    combined_path = os.path.join(OUTPUT_DIR, "benchmark_charts.png")
    fig.savefig(combined_path, dpi=150)
    plt.close(fig)
    print(f"Saved chart: {combined_path}")


def run_fixed_map_report(grid):
    """Print pathfinding comparison on the fixed Flag Isle arena."""
    print(f"\n=== Fixed Flag Isle Arena ({GRID_WIDTH}x{GRID_HEIGHT}, averaged over 50 runs) ===")
    header = (
        f"{'Route':<21} {'Algo':<9} {'Cost':>5} {'Steps':>6} "
        f"{'Expanded':>9} {'Time(ms)':>10} {'Optimal?':>9}"
    )
    print(header)
    print("-" * len(header))

    for label, start, goal in FIXED_ROUTES:
        results = {}
        for key in ALGO_KEYS:
            total_ms = 0.0
            r = None
            for _ in range(50):
                r = find_path(key, grid, start, goal)
                total_ms += r["time_ms"]
            r["avg_time_ms"] = total_ms / 50
            results[key] = r
        opt_cost = results["dijkstra"]["cost"]
        for key in ALGO_KEYS:
            r = results[key]
            opt_text = "Yes" if r["cost"] == opt_cost else f"No (+{r['cost'] - opt_cost})"
            print(
                f"{label:<21} {ALGORITHM_LABELS[key]:<9} {r['cost']:>5} "
                f"{r['length']:>6} {r['nodes_expanded']:>9} "
                f"{r['avg_time_ms']:>10.4f} {opt_text:>9}"
            )
        print()


def run_match_simulations(grid):
    """Run headless 3v3 bot matches to compare team performance under real rules."""
    matchups = [
        ("a_star", "greedy"),
        ("a_star", "dijkstra"),
        ("dijkstra", "greedy"),
    ]
    print("=== Headless 3v3 Bot Matchups (dt = 0.05s) ===")
    m_header = (
        f"{'Matchup':<22} {'Winner':<9} {'Score':>9} "
        f"{'Time(s)':>8} {'Caps B/R':>9} {'Tags B/R':>9} {'Nodes B/R':>13}"
    )
    print(m_header)
    print("-" * len(m_header))

    dt = 0.05
    for blue_algo, red_algo in matchups:
        sim = GameSimulation(
            grid=grid,
            blue_algos=[blue_algo] * 3,
            red_algos=[red_algo] * 3,
            include_human=False,
        )
        while not sim.game_over:
            sim.step(dt)

        blue_caps = sum(u.stats["captures"] for u in sim.units if u.team == "blue")
        red_caps = sum(u.stats["captures"] for u in sim.units if u.team == "red")
        blue_tags = sum(u.stats["tags"] for u in sim.units if u.team == "blue")
        red_tags = sum(u.stats["tags"] for u in sim.units if u.team == "red")
        blue_nodes = sum(u.stats["nodes_expanded"] for u in sim.units if u.team == "blue")
        red_nodes = sum(u.stats["nodes_expanded"] for u in sim.units if u.team == "red")

        matchup_label = f"{ALGORITHM_LABELS[blue_algo]} vs {ALGORITHM_LABELS[red_algo]}"
        score_str = f"{int(sim.scores['blue'])}-{int(sim.scores['red'])}"
        print(
            f"{matchup_label:<22} {sim.winner.upper():<9} {score_str:>9} "
            f"{sim.elapsed_time:>8.1f} {f'{blue_caps}/{red_caps}':>9} "
            f"{f'{blue_tags}/{red_tags}':>9} {f'{blue_nodes}/{red_nodes}':>13}"
        )


def main():
    run_random_map_benchmark()
    grid = load_map()
    run_fixed_map_report(grid)
    run_match_simulations(grid)


if __name__ == "__main__":
    main()
