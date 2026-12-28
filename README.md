<<<<<<< HEAD
# Flag Isle

A 2D top-down team capture game built in Python with Pygame for a university AI Lab project. All pathfinding algorithms (`A*`, `Dijkstra`, and `Greedy Best-First`) are implemented from scratch using only Python's standard library.

## Requirements

- Python 3.10+
- `pygame>=2.5.0`
- `matplotlib>=3.7.0` (used by `benchmark.py` to generate bar charts)

Install dependencies:

```powershell
pip install -r requirements.txt
```

## Run Steps

Start the game:

```powershell
python game.py
```

Run the headless pathfinding benchmark (100 random solvable `30x20` maps, fixed seed `42`, 10 timing repeats per algorithm, plus the fixed Flag Isle routes and 3v3 bot matchups):

```powershell
python benchmark.py
```

Benchmark outputs are saved to `benchmark_results/`:
- `results.csv` — per-map metrics (`300` rows)
- `summary.csv` — aggregated averages per algorithm
- `avg_cost.png`, `avg_nodes_expanded.png`, `avg_time_ms.png`, `benchmark_charts.png`

## Project Structure

- `map.py` — `30x20` island grid, terrain costs/walkability, bases, spawns, and 3 flag points
- `algorithms.py` — from-scratch `dijkstra`, `a_star`, and `greedy_best_first` (`heapq` + Manhattan heuristic)
- `bots.py` — player/bot state, movement timing, flag targeting, `0.6 s` bot auto-tag, `2.0 s` human tag cooldown, and ambush wait state
- `game.py` — headless `GameSimulation`, procedural sounds (no external audio files), start menu, pause screen, scaled Pygame renderer, visit heatmap overlay, and gameplay loop
- `benchmark.py` — headless benchmark script exporting CSV tables and bar charts
- `requirements.txt` — Python package dependencies

## Game Rules

- **Teams**: Blue (`1` human + `2` bots always using `A*`) vs. Red (`3` bots).
- **Map**: `30x20` island grid with 4-directional movement.
  - Grass: cost `1` (`0.22 s/tile`)
  - Forest: cost `3` (`0.66 s/tile`, `3x` slower)
  - Water and Rock: blocked
- **Flags & Scoring**: `3` flag points. Standing on a flag uncontested for `3 s` captures it (`contested` pauses progress; empty flags gently decay at `0.2 s/s` to avoid permanent tag-trade stalemates). Each held flag awards `1` point per second.
- **Win Condition**: First team to `100` points wins, or highest score after `2:00` (`120 s`). Equal integer scores at timeout result in a draw.
- **Tagging & Respawn**: Human presses `Space` to tag an adjacent enemy (`2 s` cooldown). Bots tag an enemy that stays adjacent for `0.6 s` (simultaneous hits trade fairly). Adjacency includes the same tile or 4-directional neighbors (`Manhattan <= 1`). Tagged players return immediately to their home base spawn tile.
- **Tile Visit Heatmap & Ambush**: Human tile entries are counted and kept across rounds. From Round `2` onward, one Red bot travels to the human's most visited walkable tile at least Manhattan distance `6` from the Blue base, waits there about `5 s` to ambush, and then returns to normal flag play (or cancels if tagged).

## Controls

| Key | Action |
| --- | --- |
| `WASD` / Arrow Keys | Move (4-directional) |
| `Space` | Tag adjacent enemy (`2 s` cooldown) |
| `1` | Red bots: all `A*` |
| `2` | Red bots: all `Dijkstra` |
| `3` | Red bots: all `Greedy Best-First` |
| `4` | Red bots: mixed (`A*`, `Dijkstra`, `Greedy`) |
| `Enter` (start menu) | Start match (or click `START`) |
| `Tab` | Pause / Resume |
| `H` | Toggle visit heatmap overlay |
| `P` | Toggle bot path overlay |
| `R` | Restart round (keeps visit counts) |
| `Esc` | Quit |
=======
# Artificial_Intelligence_Lab_Project
>>>>>>> 746e6cb51d6243144556bedcf6e351d43c4cfa8c
