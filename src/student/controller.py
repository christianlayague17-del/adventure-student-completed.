"""Choose legal actions from the current immutable world snapshot."""
from heapq import heappush, heappop
from src.api import Position, WorldAction, WorldActionType


class AgentController:
    def __init__(self) -> None:
        self._directions = (
            (-1, 0, WorldActionType.MOVE_NORTH),
            (1, 0, WorldActionType.MOVE_SOUTH),
            (0, -1, WorldActionType.MOVE_WEST),
            (0, 1, WorldActionType.MOVE_EAST),
        )

    def _route(self, state, target, enemies):
        start = (state.agent_position.row, state.agent_position.column)
        goal = (target.row, target.column)
        queue = [(0, start)]
        costs = {start: 0}
        previous = {}
        while queue:
            cost, current = heappop(queue)
            if cost != costs[current]:
                continue
            if current == goal:
                break
            for dr, dc, action in self._directions:
                nxt = (current[0] + dr, current[1] + dc)
                pos = Position(*nxt)
                if not state.is_traversable(pos):
                    continue
                enemy = enemies.get(nxt)
                step_cost = 1 + (2 + enemy[1] if enemy else 0)
                new_cost = cost + step_cost
                if new_cost < costs.get(nxt, float("inf")):
                    costs[nxt] = new_cost
                    previous[nxt] = (current, action)
                    heappush(queue, (new_cost, nxt))
        if goal not in costs or goal == start:
            return None
        current = goal
        while previous[current][0] != start:
            current = previous[current][0]
        return current, previous[current][1]

    def choose_action(self, state, agent_id: str) -> WorldAction:
        allowed = state.allowed_actions
        current = (state.agent_position.row, state.agent_position.column)
        exit_pos = state.exit_position

        if current == (exit_pos.row, exit_pos.column):
            return WorldAction(WorldActionType.EXIT)

        collected = set(state.collected_artifact_ids)
        defeated = set(state.defeated_enemy_ids)
        for artifact in state.level.artifacts:
            if artifact.artifact_id not in collected and (artifact.position.row, artifact.position.column) == current:
                return WorldAction(WorldActionType.COLLECT, target_id=artifact.artifact_id)

        enemies = {}
        for enemy in state.level.enemies:
            if enemy.enemy_id not in defeated:
                enemies[(enemy.position.row, enemy.position.column)] = (enemy.enemy_id, enemy.encounter_penalty)

        observations = {o.enemy_id: o for o in state.enemy_observations}
        for enemy_id, observation in observations.items():
            if observation.position is None:
                enemies = {pos: data for pos, data in enemies.items() if data[0] != enemy_id}

        targets = [a for a in state.level.artifacts if a.artifact_id not in collected]
        targets.sort(key=lambda a: (abs(a.position.row-current[0]) + abs(a.position.column-current[1]), a.artifact_id))
        target = targets[0].position if targets else exit_pos
        route = self._route(state, target, enemies)
        if route is None and targets:
            route = self._route(state, exit_pos, enemies)
        if route is None:
            return WorldAction.wait()

        next_cell, move_action = route
        enemy = enemies.get(next_cell)
        if enemy is not None and WorldActionType.ENGAGE in allowed:
            return WorldAction(WorldActionType.ENGAGE, target_id=enemy[0])
        if move_action in allowed:
            return WorldAction(move_action)
        return WorldAction.wait()
