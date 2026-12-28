"""Headless benchmark comparing A*, Dijkstra, and Greedy Best-First on Flag Isle.

Run directly with:
    python benchmark.py
"""

from algorithms import ALGORITHM_LABELS, find_path
from game import GameSimulation
from map import BLUE_BASE, FLAG_POSITIONS, RED_BASE, load_map

BENCHMARK_ROUTES = [
    ("Blue -> North Flag", BLUE_BASE, FLAG_POSITIONS[0]),
    ("Blue -> Center Flag", BLUE_BASE, FLAG_POSITIONS[1]),
    ("Blue -> South Flag", BLUE_BASE, FLAG_POSITIONS[2]),
    ("Red -> North Flag", RED_BASE, FLAG_POSITIONS[0]),
    ("Red -> Center Flag", RED_BASE, FLAG_POSITIONS[1]),
    ("Blue -> Red Base", BLUE_BASE, RED_BASE),
]

ALGO_KEYS = ["a_star", "dijkstra", "greedy"]
TIMING_RUNS = 50


def run_pathfinding_benchmark(grid):
    """Compare path cost, steps, nodes expanded, and runtime across test routes."""
    print("=== Flag Isle Pathfinding Benchmark (30x20 grid, 4-dir, averaged over "
          f"{TIMING_RUNS} runs) ===\n")
    header = (
        f"{'Route':<21} {'Algo':<9} {'Cost':>5} {'Steps':>6} "
        f"{'Expanded':>9} {'Time(ms)':>10} {'Optimal?':>9}"
    )
    print(header)
    print("-" * len(header))

    totals = {
        key: {"cost": 0, "steps": 0, "expanded": 0, "time_ms": 0.0, "optimal": 0}
        for key in ALGO_KEYS
    }

    for label, start, goal in BENCHMARK_ROUTES:
        results = {}
        for key in ALGO_KEYS:
            total_time = 0.0
            last = None
            for _ in range(TIMING_RUNS):
                last = find_path(key, grid, start, goal)
                total_time += last["time_ms"]
            last["avg_time_ms"] = total_time / TIMING_RUNS
            results[key] = last

        optimal_cost = results["dijkstra"]["cost"]
        for key in ALGO_KEYS:
            r = results[key]
            is_opt = r["found"] and r["cost"] == optimal_cost
            opt_text = "Yes" if is_opt else f"No (+{r['cost'] - optimal_cost})"
            print(
                f"{label:<21} {ALGORITHM_LABELS[key]:<9} {r['cost']:>5} "
                f"{r['length']:>6} {r['nodes_expanded']:>9} "
                f"{r['avg_time_ms']:>10.4f} {opt_text:>9}"
            )
            totals[key]["cost"] += r["cost"]
            totals[key]["steps"] += r["length"]
            totals[key]["expanded"] += r["nodes_expanded"]
            totals[key]["time_ms"] += r["avg_time_ms"]
            totals[key]["optimal"] += 1 if is_opt else 0
        print()

    n = len(BENCHMARK_ROUTES)
    print("=== Summary Averages ===")
    s_header = (
        f"{'Algorithm':<12} {'Optimal %':>10} {'Avg Cost':>9} "
        f"{'Avg Steps':>10} {'Avg Expanded':>13} {'Avg Time(ms)':>13}"
    )
    print(s_header)
    print("-" * len(s_header))
    for key in ALGO_KEYS:
        t = totals[key]
        opt_pct = (t["optimal"] / n) * 100.0
        print(
            f"{ALGORITHM_LABELS[key]:<12} {opt_pct:>9.1f}% {t['cost'] / n:>9.2f} "
            f"{t['steps'] / n:>10.2f} {t['expanded'] / n:>13.2f} {t['time_ms'] / n:>13.4f}"
        )


def run_match_simulations(grid):
    """Run headless 3v3 bot matches to compare team performance under real rules."""
    matchups = [
        ("a_star", "greedy"),
        ("a_star", "dijkstra"),
        ("dijkstra", "greedy"),
    ]
    print("\n=== Headless 3v3 Bot Matchups (dt = 0.05s) ===")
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
        winner_str = sim.winner.upper()
        print(
            f"{matchup_label:<22} {winner_str:<9} {score_str:>9} "
            f"{sim.elapsed_time:>8.1f} {f'{blue_caps}/{red_caps}':>9} "
            f"{f'{blue_tags}/{red_tags}':>9} {f'{blue_nodes}/{red_nodes}':>13}"
        )


def main():
    grid = load_map()
    run_pathfinding_benchmark(grid)
    run_match_simulations(grid)


if __name__ == "__main__":
    main()
