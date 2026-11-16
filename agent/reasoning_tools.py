from __future__ import annotations

from collections.abc import Iterator
from typing import Any


LEFT_KEYCODE = 37
UP_KEYCODE = 38
RIGHT_KEYCODE = 39
DOWN_KEYCODE = 40
STOP_KEYCODE = 32
DIG_LEFT_KEYCODE = 90
DIG_RIGHT_KEYCODE = 88

BLOCKING_TILES = {"#", "@"}


def _to_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _get_runner(snapshot: dict[str, Any]) -> dict[str, Any]:
    runner = snapshot.get("runner") or {}
    return runner if isinstance(runner, dict) else {}


def _get_grid(snapshot: dict[str, Any], field: str) -> list[str]:
    rows = snapshot.get(field) or []
    if not isinstance(rows, list):
        return []
    return [row if isinstance(row, str) else str(row) for row in rows]


def _get_terrain_grid(snapshot: dict[str, Any]) -> list[str]:
    return _get_grid(snapshot, "terrainGrid")


def _get_active_grid(snapshot: dict[str, Any]) -> list[str]:
    return _get_grid(snapshot, "grid")


def _is_gold_complete(snapshot: dict[str, Any]) -> bool:
    gold = snapshot.get("gold") or {}
    if isinstance(gold, dict) and "complete" in gold:
        return bool(gold.get("complete"))
    return bool(snapshot.get("goldComplete"))


def _is_god_mode(snapshot: dict[str, Any]) -> bool:
    return bool(snapshot.get("godMode"))


def _active_ladder_tiles(snapshot: dict[str, Any]) -> set[str]:
    return {"H", "S"} if _is_gold_complete(snapshot) else {"H"}


def _get_gold_positions(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    gold = snapshot.get("gold") or {}
    visible_positions = gold.get("visiblePositions")
    positions = []
    if isinstance(visible_positions, list):
        for item in visible_positions:
            if not isinstance(item, dict):
                continue
            x = _to_int(item.get("x"))
            y = _to_int(item.get("y"))
            if x is not None and y is not None:
                positions.append({"x": x, "y": y, "tile": "$", "source": "visible"})

    carried_positions = gold.get("carriedByGuards")
    if isinstance(carried_positions, list):
        for item in carried_positions:
            if not isinstance(item, dict):
                continue
            x = _to_int(item.get("x"))
            y = _to_int(item.get("y"))
            if x is not None and y is not None:
                positions.append(
                    {
                        "x": x,
                        "y": y,
                        "tile": "$",
                        "source": "guard",
                        "guardId": item.get("id"),
                    }
                )
    return positions


def _nearest_off_row_gold(snapshot: dict[str, Any]) -> dict[str, Any] | None:
    runner = _get_runner(snapshot)
    runner_x = _to_int(runner.get("x"))
    runner_y = _to_int(runner.get("y"))
    if runner_x is None or runner_y is None:
        return None

    candidates = []
    for position in _get_gold_positions(snapshot):
        if position.get("source") == "guard":
            continue
        if position["y"] == runner_y:
            continue
        distance = abs(position["x"] - runner_x) + abs(position["y"] - runner_y)
        candidates.append(
            {
                "x": position["x"],
                "y": position["y"],
                "distance": distance,
                "direction": _direction_label(runner_x, position["x"]),
                "verticalDirection": "below" if position["y"] > runner_y else "above",
            }
        )
    if not candidates:
        return None
    candidates.sort(key=lambda item: (item["distance"], abs(item["x"] - runner_x), item["y"]))
    return candidates[0]


def _grid_width(rows: list[str]) -> int:
    return max((len(row) for row in rows), default=0)


def _direction_label(origin_x: int, target_x: int) -> str:
    if target_x < origin_x:
        return "left"
    if target_x > origin_x:
        return "right"
    return "same"


def _vertical_label(origin_y: int, target_y: int) -> str:
    if target_y < origin_y:
        return "above"
    if target_y > origin_y:
        return "below"
    return "same"


def _is_edge(x: int, width: int) -> bool:
    if width <= 0:
        return False
    return x <= 1 or x >= max(0, width - 2)


def _terrain_at(rows: list[str], x: int, y: int) -> str | None:
    if y < 0 or y >= len(rows):
        return None
    row = rows[y]
    if x < 0 or x >= len(row):
        return None
    return row[x]


def _display_tile(tile: str | None) -> str:
    if tile is None:
        return "out-of-bounds"
    return "." if tile == " " else tile


def _gold_position_set(snapshot: dict[str, Any]) -> set[tuple[int, int]]:
    return {(item["x"], item["y"]) for item in _get_gold_positions(snapshot)}


def _guards_with_coordinates(
    snapshot: dict[str, Any],
) -> Iterator[tuple[dict[str, Any], int, int]]:
    """Yield observed guards with valid coordinates, preserving their order."""
    for guard in snapshot.get("guards") or []:
        if not isinstance(guard, dict):
            continue
        x = _to_int(guard.get("x"))
        y = _to_int(guard.get("y"))
        if x is not None and y is not None:
            yield guard, x, y


def _guard_position_set(snapshot: dict[str, Any]) -> set[tuple[int, int]]:
    return {(x, y) for _guard, x, y in _guards_with_coordinates(snapshot)}


def _can_enter_tile(
    rows: list[str],
    x: int,
    y: int,
    guard_positions: set[tuple[int, int]],
    *,
    god_mode: bool = False,
) -> tuple[bool, str]:
    tile = _terrain_at(rows, x, y)
    if tile is None:
        return False, "out-of-bounds"
    if tile in BLOCKING_TILES:
        return False, f"blocked by `{tile}`"
    if (x, y) in guard_positions:
        if god_mode:
            return True, "occupied by guard, passable in god mode"
        return False, "occupied by guard"
    return True, "open"


def find_nearest_gold_candidates(snapshot: dict[str, Any], limit: int = 4) -> list[dict[str, Any]]:
    runner = _get_runner(snapshot)
    runner_x = _to_int(runner.get("x"))
    runner_y = _to_int(runner.get("y"))
    if runner_x is None or runner_y is None:
        return []

    candidates = []
    for position in _get_gold_positions(snapshot):
        distance = abs(position["x"] - runner_x) + abs(position["y"] - runner_y)
        candidates.append(
            {
                "x": position["x"],
                "y": position["y"],
                "distance": distance,
                "sameRow": position["y"] == runner_y,
                "direction": _direction_label(runner_x, position["x"]),
                "source": position.get("source", "visible"),
                "guardId": position.get("guardId"),
            }
        )

    candidates.sort(
        key=lambda item: (
            0 if item["sameRow"] else 1,
            0 if item.get("source") == "visible" else 1,
            item["distance"],
            abs(item["x"] - runner_x),
            item["y"],
        )
    )
    return candidates[: max(1, limit)]


def find_row_ladders(snapshot: dict[str, Any], limit: int = 6) -> list[dict[str, Any]]:
    runner = _get_runner(snapshot)
    runner_x = _to_int(runner.get("x"))
    runner_y = _to_int(runner.get("y"))
    if runner_x is None or runner_y is None:
        return []

    rows = _get_terrain_grid(snapshot)
    if runner_y < 0 or runner_y >= len(rows):
        return []

    ladders = []
    ladder_tiles = _active_ladder_tiles(snapshot)
    for x, char in enumerate(rows[runner_y]):
        below = _terrain_at(rows, x, runner_y + 1)
        is_row_ladder = char in ladder_tiles
        is_down_entry = (
            not is_row_ladder
            and below in ladder_tiles
            and char not in BLOCKING_TILES
        )
        if not is_row_ladder and not is_down_entry:
            continue
        ladders.append(
            {
                "x": x,
                "y": runner_y,
                "distance": abs(x - runner_x),
                "direction": _direction_label(runner_x, x),
                "visible": True,
                "tile": char if is_row_ladder else below,
                "entryDirection": "down" if is_down_entry else None,
                "ladderY": runner_y + 1 if is_down_entry else runner_y,
            }
        )

    ladders.sort(key=lambda item: (item["distance"], item["x"]))
    return ladders[: max(1, limit)]


def ladder_column_reaches_top(
    snapshot: dict[str, Any], ladder: dict[str, Any]
) -> bool:
    """Return whether an active ladder is continuously connected to row zero."""
    if not _is_gold_complete(snapshot):
        return False
    x = _to_int(ladder.get("x"))
    ladder_y = _to_int(ladder.get("ladderY", ladder.get("y")))
    rows = _get_terrain_grid(snapshot)
    if x is None or ladder_y is None or ladder_y < 0 or ladder_y >= len(rows):
        return False
    ladder_tiles = _active_ladder_tiles(snapshot)
    return all(_terrain_at(rows, x, y) in ladder_tiles for y in range(ladder_y + 1))


def get_ladder_affordance(
    snapshot: dict[str, Any], *, row_ladders: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    runner = _get_runner(snapshot)
    runner_x = _to_int(runner.get("x"))
    runner_y = _to_int(runner.get("y"))
    rows = _get_terrain_grid(snapshot)
    if runner_x is None or runner_y is None:
        return {
            "onLadder": False,
            "onExitLadder": False,
            "adjacentToLadder": False,
            "nearestRowLadder": None,
            "recommendedAction": None,
            "detail": "Runner coordinates are unavailable.",
        }

    row_ladders = row_ladders if row_ladders is not None else find_row_ladders(snapshot, limit=6)
    nearest = row_ladders[0] if row_ladders else None
    current_tile = _terrain_at(rows, runner_x, runner_y)
    gold_complete = _is_gold_complete(snapshot)
    ladder_tiles = _active_ladder_tiles(snapshot)
    on_ladder = current_tile in ladder_tiles
    on_exit_ladder = gold_complete and current_tile == "S"
    adjacent = bool(nearest and nearest["distance"] == 1)
    on_down_entry = bool(
        nearest
        and nearest.get("distance") == 0
        and nearest.get("entryDirection") == "down"
    )
    recommended_action = None
    if on_ladder:
        recommended_action = "up" if runner_y > 0 else "down"
    elif on_down_entry:
        recommended_action = "down"
    elif adjacent and nearest:
        recommended_action = nearest["direction"]

    def ladder_destination() -> str:
        return (
            f"entry above ({nearest['x']},{nearest['ladderY']})"
            if nearest.get("entryDirection") == "down"
            else f"({nearest['x']},{nearest['y']})"
        )

    if on_exit_ladder:
        detail = (
            f"Runner is standing on the revealed exit ladder `S` at ({runner_x},{runner_y}); "
            f"use {recommended_action} to climb the exit route."
        )
    elif on_ladder:
        detail = (
            f"Runner is standing on a visible ladder `{current_tile}` at ({runner_x},{runner_y}); "
            f"use {recommended_action} to change row instead of moving horizontally."
        )
    elif on_down_entry and nearest:
        detail = (
            f"Runner is standing above a visible ladder `{nearest['tile']}` at "
            f"({nearest['x']},{nearest['ladderY']}); use down to enter it."
        )
    elif adjacent and nearest:
        destination = ladder_destination()
        detail = (
            f"Runner is adjacent to a visible ladder `{nearest['tile']}` {destination}; "
            f"move {nearest['direction']} to line up, then "
            f"{'descend' if nearest.get('entryDirection') == 'down' else 'climb'}."
        )
    elif nearest:
        destination = ladder_destination()
        detail = (
            f"Nearest visible ladder `{nearest['tile']}` route is {destination}, "
            f"{nearest['distance']} tiles to the {nearest['direction']}."
        )
    else:
        detail = "No active ladder is on the runner row."

    return {
        "onLadder": on_ladder,
        "onDownEntry": on_down_entry,
        "onExitLadder": on_exit_ladder,
        "adjacentToLadder": adjacent,
        "nearestRowLadder": nearest,
        "recommendedAction": recommended_action,
        "detail": detail,
    }


def get_movement_affordance(snapshot: dict[str, Any]) -> dict[str, Any]:
    runner = _get_runner(snapshot)
    runner_x = _to_int(runner.get("x"))
    runner_y = _to_int(runner.get("y"))
    rows = _get_terrain_grid(snapshot)
    active_rows = _get_active_grid(snapshot) or rows
    guard_positions = _guard_position_set(snapshot)
    god_mode = _is_god_mode(snapshot)
    if runner_x is None or runner_y is None:
        return {
            "currentTile": None,
            "godMode": god_mode,
            "canMoveLeft": False,
            "canMoveRight": False,
            "canMoveUp": False,
            "canMoveDown": False,
            "verticalAffordance": "runner coordinates unavailable",
            "details": {},
        }

    current_tile = _terrain_at(rows, runner_x, runner_y)
    runner_y_offset = _to_int(runner.get("yOffset")) or 0
    above_tile = _terrain_at(rows, runner_x, runner_y - 1)
    below_tile = _terrain_at(rows, runner_x, runner_y + 1)
    left_ok, left_reason = _can_enter_tile(
        rows, runner_x - 1, runner_y, guard_positions, god_mode=god_mode
    )
    right_ok, right_reason = _can_enter_tile(
        rows, runner_x + 1, runner_y, guard_positions, god_mode=god_mode
    )
    up_ok, up_reason = _can_enter_tile(
        rows, runner_x, runner_y - 1, guard_positions, god_mode=god_mode
    )
    down_ok, down_reason = _can_enter_tile(
        rows, runner_x, runner_y + 1, guard_positions, god_mode=god_mode
    )

    ladder_tiles = _active_ladder_tiles(snapshot)
    can_finish_ladder_climb = bool(
        runner_y_offset > 0 and below_tile in ladder_tiles
    )
    can_move_up = current_tile in ladder_tiles and up_ok
    can_drop_from_rope = current_tile == "-" and below_tile not in {"#", "@", "H", "S", "0", None}
    can_descend_from_ladder = current_tile in ladder_tiles and below_tile not in {"#", "@", None}
    can_move_down = down_ok and (
        can_descend_from_ladder or below_tile in ladder_tiles or can_drop_from_rope
    )
    vertical_affordance = (
        "up/down currently valid on ladder"
        if current_tile in ladder_tiles and can_descend_from_ladder
        else "down drops from rope"
        if can_drop_from_rope
        else "down valid because ladder continues below"
        if below_tile in ladder_tiles
        else "no vertical climb is valid from current tile"
    )

    return {
        "currentTile": _display_tile(current_tile),
        "terrainHeight": len(rows),
        "godMode": god_mode,
        "canMoveLeft": left_ok,
        "canMoveRight": right_ok,
        "canMoveUp": can_move_up,
        "canMoveDown": can_move_down,
        "canFinishLadderClimb": can_finish_ladder_climb,
        "canFinishExitClimb": bool(
            _is_gold_complete(snapshot)
            and runner_y_offset > 0
            and current_tile == "S"
        ),
        "verticalAffordance": vertical_affordance,
        "details": {
            "left": {
                "target": {
                    "x": runner_x - 1,
                    "y": runner_y,
                    "tile": _display_tile(_terrain_at(rows, runner_x - 1, runner_y)),
                },
                "reason": left_reason,
                "wouldFallIntoOpenHole": _is_open_dug_hole(
                    rows, active_rows, runner_x - 1, runner_y + 1
                ),
                "openDugHoleDistance": _nearest_open_dug_hole_distance(
                    rows, active_rows, runner_x, runner_y, direction=-1
                ),
                "openHole": _nearest_open_hole_state(
                    snapshot, runner_x, runner_y, direction=-1
                ),
            },
            "right": {
                "target": {
                    "x": runner_x + 1,
                    "y": runner_y,
                    "tile": _display_tile(_terrain_at(rows, runner_x + 1, runner_y)),
                },
                "reason": right_reason,
                "wouldFallIntoOpenHole": _is_open_dug_hole(
                    rows, active_rows, runner_x + 1, runner_y + 1
                ),
                "openDugHoleDistance": _nearest_open_dug_hole_distance(
                    rows, active_rows, runner_x, runner_y, direction=1
                ),
                "openHole": _nearest_open_hole_state(
                    snapshot, runner_x, runner_y, direction=1
                ),
            },
            "up": {
                "target": {"x": runner_x, "y": runner_y - 1, "tile": _display_tile(above_tile)},
                "reason": (
                    "runner is on ladder and target is open"
                    if can_move_up
                    else up_reason
                    if current_tile in ladder_tiles
                    else "runner is not on a ladder"
                ),
            },
            "down": {
                "target": {"x": runner_x, "y": runner_y + 1, "tile": _display_tile(below_tile)},
                "reason": (
                    down_reason
                    if not down_ok
                    else "runner is on or above ladder"
                    if can_descend_from_ladder or below_tile in ladder_tiles
                    else "runner can drop from rope"
                    if can_drop_from_rope
                    else "no ladder below/current"
                ),
            },
        },
    }


def _is_open_dug_hole(
    terrain_rows: list[str], active_rows: list[str], x: int, y: int
) -> bool:
    return _terrain_at(terrain_rows, x, y) == "#" and _terrain_at(active_rows, x, y) == " "


def _nearest_open_dug_hole_distance(
    terrain_rows: list[str],
    active_rows: list[str],
    runner_x: int,
    runner_y: int,
    *,
    direction: int,
    limit: int = 4,
) -> int | None:
    for distance in range(1, limit + 1):
        if _is_open_dug_hole(
            terrain_rows, active_rows, runner_x + direction * distance, runner_y + 1
        ):
            return distance
    return None


def _nearest_open_hole_state(
    snapshot: dict[str, Any], runner_x: int, runner_y: int, *, direction: int
) -> dict[str, Any] | None:
    holes = []
    trapped_guard_cells = {
        (_to_int(guard.get("x")), _to_int(guard.get("y")))
        for guard in snapshot.get("guards") or []
        if isinstance(guard, dict) and guard.get("actionName") == "in_hole"
    }
    for hole in snapshot.get("openHoles") or []:
        if not isinstance(hole, dict):
            continue
        x = _to_int(hole.get("x"))
        y = _to_int(hole.get("y"))
        if x is None or y != runner_y + 1:
            continue
        distance = (x - runner_x) * direction
        if 1 <= distance <= 4:
            holes.append(
                {
                    "x": x,
                    "y": y,
                    "distance": distance,
                    "frameIndex": _to_int(hole.get("frameIndex")),
                    "frameTime": _to_int(hole.get("frameTime")) or 0,
                    "occupiedByTrappedGuard": (x, y) in trapped_guard_cells,
                }
            )
    holes.sort(key=lambda item: item["distance"])
    return holes[0] if holes else None


def get_dig_affordance(
    snapshot: dict[str, Any], *, risk: dict[str, Any] | None = None,
    allow_off_center_defensive: bool = False,
) -> dict[str, Any]:
    runner = _get_runner(snapshot)
    runner_x = _to_int(runner.get("x"))
    runner_y = _to_int(runner.get("y"))
    runner_y_offset = _to_int(runner.get("yOffset")) or 0
    runner_centered = (
        (_to_int(runner.get("xOffset")) or 0) == 0
        and runner_y_offset == 0
    )
    rows = _get_terrain_grid(snapshot)
    active_rows = _get_active_grid(snapshot) or rows
    gold_positions = _gold_position_set(snapshot)
    guard_positions = _guard_position_set(snapshot)
    risk = risk if risk is not None else assess_guard_risk(snapshot)
    pressure_guard = risk.get("primaryThreat") or {}
    nearest_guard = next(
        (
            guard
            for guard in risk.get("guards") or []
            if guard.get("relativeY") == "same"
        ),
        {},
    )
    pressure_distance = _to_int(pressure_guard.get("distance")) or 99
    same_row_distance = _to_int(nearest_guard.get("distance"))
    # A distant same-row guard must not hide a nearer descending trap threat.
    if (
        pressure_guard.get("relativeY") == "above"
        and pressure_guard.get("motion") in {"down", "fall"}
        and pressure_distance <= 3
        and (
            not nearest_guard
            or (same_row_distance is not None and pressure_distance < same_row_distance)
        )
    ):
        nearest_guard = pressure_guard

    if runner_x is None or runner_y is None:
        return {
            "canDigLeft": False,
            "canDigRight": False,
            "left": None,
            "right": None,
            "detail": "runner coordinates unavailable",
        }

    # moveRunner falls before processing keys unless supported. An accepted
    # dig centers xOffset itself; ordinary digging keeps its centered policy.
    current_tile = _terrain_at(rows, runner_x, runner_y)
    below_tile = _terrain_at(active_rows, runner_x, runner_y + 1)
    supported_off_center = (
        allow_off_center_defensive
        and not _is_god_mode(snapshot)
        and not runner_centered
        and runner_y_offset == 0
        and (
            current_tile in _active_ladder_tiles(snapshot) | {"-"}
            or below_tile in {"#", "@", "0"} | _active_ladder_tiles(snapshot)
            or runner_y == len(rows) - 1
        )
    )

    def side_info(direction: str, dx: int) -> dict[str, Any]:
        side_x = runner_x + dx
        side_y = runner_y
        target_x = runner_x + dx
        target_y = runner_y + 1
        side_tile = _terrain_at(active_rows, side_x, side_y)
        target_tile = _terrain_at(active_rows, target_x, target_y)
        side_clear = (
            side_tile == " "
            and (side_x, side_y) not in gold_positions
            and (side_x, side_y) not in guard_positions
        )
        target_diggable = target_tile == "#"
        bottom_boundary = target_y >= len(rows) - 1
        engine_diggable = (runner_centered or supported_off_center) and side_clear and target_diggable
        can_dig = runner_centered and side_clear and target_diggable and not bottom_boundary
        guard_could_fall = (
            engine_diggable
            and nearest_guard.get("relativeX") == direction
            and (_to_int(nearest_guard.get("distance")) or 99)
            <= (
                5
                if risk.get("runnerOnEdge")
                and nearest_guard.get("approachingOnSameRow")
                else 4
            )
        )
        reason = "valid dig target" if can_dig else "blocked"
        if not side_clear:
            reason = "side cell is not empty"
        elif supported_off_center and guard_could_fall:
            reason = "defensive dig can center the horizontal offset"
        elif not runner_centered:
            reason = "runner must be centered before digging"
        elif bottom_boundary:
            reason = "bottom terrain row would create an inescapable drop"
        elif not target_diggable:
            reason = "lower target is not `#`"
        return {
            "side": direction,
            "sideCell": {"x": side_x, "y": side_y, "tile": _display_tile(side_tile)},
            "targetCell": {"x": target_x, "y": target_y, "tile": _display_tile(target_tile)},
            "canDig": can_dig,
            "canDefensiveDig": engine_diggable,
            "bottomBoundary": bottom_boundary,
            "guardCouldFall": guard_could_fall,
            "reason": reason,
        }

    left = side_info("left", -1)
    right = side_info("right", 1)
    return {
        "canDigLeft": left["canDig"],
        "canDigRight": right["canDig"],
        "left": left,
        "right": right,
        "detail": (
            "dig target available"
            if left["canDig"] or right["canDig"]
            else "no legal dig target from current tile"
        ),
    }


def sidestep_leaves_support(snapshot: dict[str, Any], direction: str, ticks: int) -> bool:
    """Certify a step from support into known empty air; unknown cells aren't evidence."""
    runner = _get_runner(snapshot)
    x, y = _to_int(runner.get("x")), _to_int(runner.get("y"))
    offset = _to_int(runner.get("xOffset"))
    if x is None or y is None or offset is None or _to_int(runner.get("yOffset")) != 0:
        return False
    dx = -1 if direction == "left" else 1
    if dx * offset + 8 * ticks <= 20:  # Burst does not cross the tile boundary.
        return False
    active = _get_active_grid(snapshot)
    terrain = _get_terrain_grid(snapshot)
    ladders = _active_ladder_tiles(snapshot)
    supported = (_terrain_at(terrain, x, y) in ladders | {"-"}
                 or _terrain_at(active, x, y + 1) in ladders | {"#", "@", "0"})
    return supported and _terrain_at(active, x + dx, y) == _terrain_at(active, x + dx, y + 1) == " "


def retreat_opens_edge_trap(snapshot: dict[str, Any], projected_runner: dict[str, Any], side: str) -> bool:
    """Check the inward dig from a supported edge after the runner vacates its cell."""
    runner = _get_runner(snapshot)
    x, y = _to_int(runner.get("x")), _to_int(runner.get("y"))
    edge = projected_runner["x"]
    grid = _get_active_grid(snapshot)
    if x is None or y is None or _terrain_at(grid, edge, y) != " ":
        return False
    if (_terrain_at(grid, edge, y + 1) not in {"#", "@"}
            or _terrain_at(_get_terrain_grid(snapshot), x, y) != " "
            or _terrain_at(grid, x, y) not in {" ", "&"}):
        return False
    grid[y] = grid[y][:x] + " " + grid[y][x + 1:]
    dig = get_dig_affordance({**snapshot, "grid": grid, "runner": projected_runner})
    return bool(dig[side]["guardCouldFall"])


def defensive_dig_available(dig: dict[str, Any], side: str) -> bool:
    item = dig.get(side) or {}
    return bool(dig.get("canDigLeft" if side == "left" else "canDigRight")) or bool(
        item.get("canDefensiveDig") and item.get("guardCouldFall")
    )


def get_route_access_affordance(
    snapshot: dict[str, Any],
    *,
    dig: dict[str, Any] | None = None,
    nearest_gold: list[dict[str, Any]] | None = None,
    row_ladders: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    runner = _get_runner(snapshot)
    runner_x = _to_int(runner.get("x"))
    runner_y = _to_int(runner.get("y"))
    dig = dig if dig is not None else get_dig_affordance(snapshot)
    nearest_gold = (
        nearest_gold
        if nearest_gold is not None
        else find_nearest_gold_candidates(snapshot, limit=4)
    )
    same_row_gold = [
        item
        for item in nearest_gold
        if item["sameRow"] and item.get("source") != "guard"
    ]
    row_ladders = row_ladders if row_ladders is not None else find_row_ladders(snapshot, limit=4)
    row_ladders = [item for item in row_ladders if item["visible"] and item["tile"] == "H"]
    off_row_gold = _nearest_off_row_gold(snapshot)

    def unavailable(reason: str, **context: Any) -> dict[str, Any]:
        return {
            "available": False,
            "recommendedAction": None,
            "offRowGoldTarget": off_row_gold,
            "reason": reason,
            **context,
        }

    if runner_x is None or runner_y is None:
        return unavailable("runner coordinates unavailable")
    if _is_gold_complete(snapshot):
        return unavailable("all gold is collected; use exit routing")
    if same_row_gold:
        return unavailable("same-row gold is available; collect it before access digging")
    if row_ladders and not ladder_route_is_blocked_for_lower_gold(snapshot, off_row_gold):
        return unavailable("same-row ladder is available; use ladder route before access digging")
    if not off_row_gold or off_row_gold["verticalDirection"] != "below":
        return unavailable(
            "no lower off-row gold target needs access digging",
            followAvailable=False, followAction=None,
        )

    god_mode = _is_god_mode(snapshot)
    preferred_side = off_row_gold.get("direction")

    def option_key(item: dict[str, Any]) -> tuple[bool, int, bool]:
        return (
            bool(item["dropThreat"].get("unsafe")) and not god_mode,
            item.get("distanceToGoldX", 0),
            item["side"] != preferred_side,
        )

    opened_options, options = [], []
    for side in ("left", "right"):
        item = dig.get(side)
        if not isinstance(item, dict):
            continue
        target_cell = item.get("targetCell") or {}
        if not item.get("canDig"):
            side_cell = item.get("sideCell") or {}
            if target_cell.get("tile") == "." and side_cell.get("tile") == ".":
                opened_options.append({
                    "side": side, "targetCell": target_cell,
                    "dropThreat": assess_access_drop_threat(snapshot, target_cell),
                })
            continue
        target_x = _to_int(target_cell.get("x"))
        if target_x is None:
            continue
        action = f"dig_{side}"
        options.append(
            {
                "action": action,
                "side": side,
                "targetCell": target_cell,
                "distanceToGoldX": abs(target_x - off_row_gold["x"]),
                "reason": (
                    f"{action} opens a lower access hole at ({target_cell.get('x')},{target_cell.get('y')}) "
                    f"toward off-row gold at ({off_row_gold['x']},{off_row_gold['y']})"
                ),
            }
        )
    if opened_options:
        opened_options.sort(key=option_key)
        opened = opened_options[0]
        target_cell = opened["targetCell"]
        if option_key(opened)[0]:
            threat = opened["dropThreat"].get("nearestThreat") or {}
            return {
                "available": False,
                "recommendedAction": None,
                "followAvailable": False,
                "followAction": opened["side"],
                "followBlockedByGuard": True,
                "dropThreat": opened["dropThreat"],
                "offRowGoldTarget": off_row_gold,
                "openedAccessCell": target_cell,
                "reason": (
                    f"opened access route at ({target_cell.get('x')},{target_cell.get('y')}) "
                    f"is unsafe while guard {threat.get('id')} is converging below; "
                    "wait for guard clearance before entering"
                ),
            }
        return {
            "available": False,
            "recommendedAction": None,
            "followAvailable": True,
            "followAction": opened["side"],
            "offRowGoldTarget": off_row_gold,
            "openedAccessCell": target_cell,
            "reason": (
                f"route-access hole at ({target_cell.get('x')},{target_cell.get('y')}) "
                f"is already open and guard-clear; move {opened['side']} to enter"
            ),
        }

    if not options:
        return unavailable(
            "off-row gold is below, but no legal access dig is available",
            followAvailable=False, followAction=None,
        )

    # An existing opening returns above; assess new digs only when needed.
    for option in options:
        option["dropThreat"] = assess_access_drop_threat(
            snapshot, option["targetCell"], vertical_limit=8, intercept_limit=10
        )
    options.sort(key=option_key)
    if option_key(options[0])[0]:
        threat = options[0]["dropThreat"].get("nearestThreat") or {}
        target_cell = options[0]["targetCell"]
        return {
            "available": False,
            "recommendedAction": None,
            "digBlockedByGuard": True,
            "dropThreat": options[0]["dropThreat"],
            "plannedAccessCell": target_cell,
            "offRowGoldTarget": off_row_gold,
            "options": options,
            "reason": (
                f"both access digs are unsafe; guard {threat.get('id')} can intercept "
                f"the best hole at ({target_cell.get('x')},{target_cell.get('y')})"
            ),
        }
    return {
        "available": True,
        "recommendedAction": options[0]["action"],
        "followAvailable": False,
        "followAction": None,
        "offRowGoldTarget": off_row_gold,
        "options": options,
        "reason": options[0]["reason"],
    }


def assess_access_drop_threat(
    snapshot: dict[str, Any],
    target_cell: dict[str, Any],
    *,
    horizontal_limit: int = 2,
    vertical_limit: int = 6,
    intercept_limit: int = 8,
) -> dict[str, Any]:
    """Identify guards close enough to intercept a runner committed to an access drop."""
    target_x = _to_int(target_cell.get("x"))
    target_y = _to_int(target_cell.get("y"))
    if target_x is None or target_y is None:
        return {"unsafe": False, "nearestThreat": None, "threats": []}

    threats = []
    for guard, guard_x, guard_y in _guards_with_coordinates(snapshot):
        if guard_y <= target_y:
            continue
        horizontal_distance = abs(guard_x - target_x)
        vertical_distance = guard_y - target_y
        intercept_distance = horizontal_distance + vertical_distance
        if (
            horizontal_distance > horizontal_limit
            or vertical_distance > vertical_limit
            or intercept_distance > intercept_limit
        ):
            continue
        threats.append(
            {
                "id": guard.get("id"),
                "x": guard_x,
                "y": guard_y,
                "xOffset": _to_int(guard.get("xOffset")) or 0,
                "yOffset": _to_int(guard.get("yOffset")) or 0,
                "motion": str(guard.get("actionName") or "unknown"),
                "horizontalDistance": horizontal_distance,
                "verticalDistance": vertical_distance,
                "interceptDistance": intercept_distance,
            }
        )
    threats.sort(key=lambda item: (item["interceptDistance"], item["horizontalDistance"]))
    return {
        "unsafe": bool(threats),
        "nearestThreat": threats[0] if threats else None,
        "threats": threats[:3],
    }


def drop_escape_sides(snapshot: dict[str, Any], risk: dict[str, Any], *,
                      entering: bool = False) -> dict[str, dict[str, int]]:
    """Short brick drops only: two approaching flanks, clear shaft and known landing."""
    runner = _get_runner(snapshot)
    x, y = _to_int(runner.get("x")), _to_int(runner.get("y"))
    if (x is None or y is None or runner.get("yOffset") != 0
            or runner.get("actionName") == "fall" or _is_god_mode(snapshot)):
        return {}
    guards = risk.get("guards") or []
    closing = {g["relativeX"] for g in guards if g["distance"] <= 7 and (
        g["approachingOnSameRow"] or (g["relativeY"] == "below" and g["motion"] == "up")
    )}
    if not {"left", "right"} <= closing or any(
        g["relativeY"] == "same" and g["distance"] <= (1 if entering else 2) for g in guards
    ):
        return {}
    grid = _get_active_grid(snapshot)
    terrain = _get_terrain_grid(snapshot)
    if (_terrain_at(terrain, x, y) not in _active_ladder_tiles(snapshot) | {"-"}
            and _terrain_at(grid, x, y+1) not in _active_ladder_tiles(snapshot) | {"#", "@"}):
        return {}
    result = {}
    for side, dx in (("left", -1), ("right", 1)):
        col = x + dx
        if (_terrain_at(grid, col, y) != " " or (col, y) in _gold_position_set(snapshot)
                or _terrain_at(grid, col, y+1) != (" " if entering else "#")):
            continue
        # Look through at most four rows; reject actors, ropes, ladders,
        # unknown cells and unbounded falls.
        for floor in range(y+2, min(y+6, len(grid))):
            tile = _terrain_at(grid, col, floor)
            if tile == " ":
                continue
            if tile in {"#", "@"} and floor > y+2 and not any(
                (y < g["y"] <= floor-1 and abs(g["x"]-col) <= 1)
                or (g["y"] == y and abs(g["x"]-col) <= (2 if entering else 3))
                for g in guards
            ):
                result[side] = {"x": col, "y": y+1}
            break
    return result


def assess_emergency_hole_escape_threat(
    snapshot: dict[str, Any], target_cell: dict[str, Any]
) -> dict[str, Any]:
    """Reject a short escape drop whose landing lane is occupied or pinched by guards."""
    target_x = _to_int(target_cell.get("x"))
    target_y = _to_int(target_cell.get("y"))
    if target_x is None or target_y is None:
        return {"unsafe": True, "reason": "escape hole coordinates unavailable", "threats": []}

    threats = []
    for guard, guard_x, guard_y in _guards_with_coordinates(snapshot):
        if guard_y not in {target_y, target_y + 1} or abs(guard_x - target_x) > 1:
            continue
        threats.append(
            {
                "id": guard.get("id"),
                "x": guard_x,
                "y": guard_y,
                "xOffset": _to_int(guard.get("xOffset")) or 0,
                "motion": str(guard.get("actionName") or "unknown"),
                "exactColumn": guard_x == target_x,
                "holeRow": guard_y == target_y,
            }
        )
    exact = any(item["exactColumn"] for item in threats)
    pinched = len(threats) >= 2
    hole_row_guard = any(item["holeRow"] for item in threats)
    adjacent_guard = any(not item["exactColumn"] for item in threats)
    return {
        "unsafe": bool(threats),
        "reason": (
            "guard occupies or borders the open escape row"
            if hole_row_guard
            else "guard occupies the escape landing column"
            if exact
            else "guards cover both sides of the escape landing"
            if pinched
            else "adjacent landing-row guard can cross the escape lane"
            if adjacent_guard
            else None
        ),
        "threats": threats,
    }


def ladder_route_is_blocked_for_lower_gold(
    snapshot: dict[str, Any], off_row_gold: dict[str, Any] | None
) -> bool:
    if not off_row_gold or off_row_gold.get("verticalDirection") != "below":
        return False
    runner = _get_runner(snapshot)
    runner_x = _to_int(runner.get("x"))
    runner_y = _to_int(runner.get("y"))
    target_x = _to_int(off_row_gold.get("x"))
    if runner_x is None or runner_y is None or target_x is None or runner_x != target_x:
        return False
    rows = _get_terrain_grid(snapshot)
    current_tile = _terrain_at(rows, runner_x, runner_y)
    below_tile = _terrain_at(rows, runner_x, runner_y + 1)
    return current_tile in _active_ladder_tiles(snapshot) and below_tile in {"#", "@"}


def assess_guard_risk(snapshot: dict[str, Any]) -> dict[str, Any]:
    runner = _get_runner(snapshot)
    grid = _get_terrain_grid(snapshot)
    width = _grid_width(grid)

    runner_x = _to_int(runner.get("x"))
    runner_y = _to_int(runner.get("y"))
    if runner_x is None or runner_y is None:
        return {"risk": "unknown", "primaryThreat": None, "guards": []}

    assessed_guards = []
    for guard, guard_x, guard_y in _guards_with_coordinates(snapshot):
        distance = abs(guard_x - runner_x) + abs(guard_y - runner_y)
        motion = str(guard.get("actionName") or "unknown")
        guard_info = {
            "id": guard.get("id"),
            "x": guard_x,
            "y": guard_y,
            "xOffset": _to_int(guard.get("xOffset")) or 0,
            "yOffset": _to_int(guard.get("yOffset")) or 0,
            "distance": distance,
            "risk": _guard_effective_risk(distance, motion),
            "relativeX": _direction_label(runner_x, guard_x),
            "relativeY": _vertical_label(runner_y, guard_y),
            "motion": motion,
            "hasGold": _to_int(guard.get("hasGold")) or 0,
        }
        guard_info["approachingOnSameRow"] = (
            guard_info["relativeY"] == "same"
            and (
                (guard_info["relativeX"] == "left" and guard_info["motion"] == "right")
                or (guard_info["relativeX"] == "right" and guard_info["motion"] == "left")
            )
        )
        assessed_guards.append(guard_info)
    risk_order = {"critical": 4, "high": 3, "medium": 2, "low": 1}
    pressure_guard = min(
        assessed_guards,
        key=lambda item: (
            -risk_order.get(str(item.get("risk")), 0),
            0 if item.get("relativeY") == "same" else 1,
            item["distance"],
        ),
        default=None,
    )
    risk = pressure_guard.get("risk") if pressure_guard else "low"
    return {
        "risk": risk,
        "primaryThreat": pressure_guard,
        "guards": sorted(assessed_guards, key=lambda item: item["distance"]),
        "runnerOnEdge": _is_edge(runner_x, width),
    }


def _guard_risk_for_distance(distance: int | None) -> str:
    if distance is None:
        return "low"
    if distance <= 1:
        return "critical"
    if distance <= 3:
        return "high"
    if distance <= 5:
        return "medium"
    return "low"


def _guard_effective_risk(distance: int | None, motion: str) -> str:
    if motion == "in_hole":
        return "low"
    return _guard_risk_for_distance(distance)
