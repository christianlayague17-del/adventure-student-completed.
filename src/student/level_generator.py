"""Assemble an initial level using the supplied terrain generator."""
import random
from collections import deque
from src.api import (
    LevelDefinition, LevelSpecification, TerrainGeneratorContract, Position,
    CharacterDefinition, ArtifactDefinition, EnemyDefinition, GenerationFailure,
)


class LevelGenerator:
    def __init__(self, terrain_generator: TerrainGeneratorContract) -> None:
        if terrain_generator is None or not callable(getattr(terrain_generator, "generate_terrain", None)):
            raise TypeError("A terrain generator with generate_terrain is required")
        self._terrain_generator = terrain_generator

    def generate_level(self, specification: LevelSpecification, seed: int) -> LevelDefinition:
        if type(specification) is not LevelSpecification or type(seed) is not int or seed < 0:
            raise GenerationFailure("LevelGenerator", "Invalid specification or seed")
        rng = random.Random(seed)
        for attempt in range(specification.max_attempts):
            terrain = self._terrain_generator.generate_terrain(specification.terrain_spec, seed + attempt)
            cells = [(r,c) for r,row in enumerate(terrain.terrain_rows) for c,ch in enumerate(row) if ch == "."]
            if len(cells) < 2:
                continue
            if not self._shape_ok(terrain, specification):
                continue
            endpoints = self._choose_endpoints(terrain, cells, specification, rng)
            if endpoints is None:
                continue
            start, exit_pos, distance = endpoints
            if not specification.min_route_moves <= distance <= specification.max_route_moves:
                continue
            excluded = set()
            if not specification.allow_entities_on_endpoints:
                excluded.update((start, exit_pos))
            if not specification.allow_entity_overlap:
                # Enemies can never occupy the start. Choose their cells first;
                # artifacts may use the start only when the specification allows it.
                enemy_pool = [x for x in cells if x != start and x not in excluded]
                if len(enemy_pool) < specification.enemy_count:
                    continue
                rng.shuffle(enemy_pool)
                enemy_cells = enemy_pool[:specification.enemy_count]
                used = set(enemy_cells)
                artifact_pool = [x for x in cells if x not in used and x not in excluded]
                if len(artifact_pool) < specification.artifact_count:
                    continue
                rng.shuffle(artifact_pool)
                artifact_cells = artifact_pool[:specification.artifact_count]
            else:
                artifact_pool = [x for x in cells if x not in excluded] or cells[:]
                artifact_cells = [rng.choice(artifact_pool) for _ in range(specification.artifact_count)]
                enemy_pool = [x for x in cells if x != start and (specification.allow_entities_on_endpoints or x != exit_pos)]
                if not enemy_pool and specification.enemy_count:
                    continue
                enemy_cells = [rng.choice(enemy_pool) for _ in range(specification.enemy_count)]
            artifacts = tuple(ArtifactDefinition(f"artifact-{i}", Position(*pos), rng.randint(specification.artifact_value_min, specification.artifact_value_max)) for i,pos in enumerate(artifact_cells))
            enemies = tuple(EnemyDefinition(f"enemy-{i}", Position(*pos), rng.randint(specification.enemy_penalty_min, specification.enemy_penalty_max)) for i,pos in enumerate(enemy_cells))
            return LevelDefinition(
                level_id=specification.level_id, profile_id=specification.profile_id, seed=seed,
                terrain=terrain, start=Position(*start), exit=Position(*exit_pos),
                character=CharacterDefinition(specification.agent_id), artifacts=artifacts, enemies=enemies,
            )
        raise GenerationFailure("LevelGenerator", "Could not create a valid level within max_attempts")

    def _choose_endpoints(self, terrain, cells, spec, rng):
        if spec.terrain_spec.topology.value in ("STRAIGHT_PATH", "BENT_PATH"):
            degrees = {cell: sum((cell[0]+dr,cell[1]+dc) in cells for dr,dc in ((-1,0),(1,0),(0,-1),(0,1))) for cell in cells}
            leaves = [cell for cell,d in degrees.items() if d == 1]
            if len(leaves) != 2:
                return None
            a,b = leaves
            return a,b,self._distance(cells,a,b)
        if spec.terrain_spec.topology.value == "BRANCHING_TREE":
            degrees = {cell: sum((cell[0]+dr,cell[1]+dc) in cells for dr,dc in ((-1,0),(1,0),(0,-1),(0,1))) for cell in cells}
            endpoints = [cell for cell, degree in degrees.items() if degree == 1]
        else:
            endpoints = cells
        pairs = []
        for a in endpoints:
            for b in endpoints:
                if a < b:
                    d = self._distance(cells,a,b)
                    if (spec.min_route_moves <= d <= spec.max_route_moves
                            and (not spec.require_alternate_path or self._has_alternate(cells, a, b))):
                        pairs.append((a,b,d))
        if not pairs:
            return None
        a,b,d = rng.choice(pairs)
        return a,b,d

    def _shape_ok(self, terrain, spec):
        cells = {(r, c) for r, row in enumerate(terrain.terrain_rows)
                 for c, value in enumerate(row) if value == "."}
        degrees = {cell: sum((cell[0]+dr, cell[1]+dc) in cells
                             for dr, dc in ((-1,0),(1,0),(0,-1),(0,1)))
                   for cell in cells}
        branches = sum(value >= 3 for value in degrees.values())
        dead_ends = sum(value == 1 for value in degrees.values())
        if branches < spec.min_branch_tiles or dead_ends > spec.max_dead_end_tiles:
            return False
        if spec.require_alternate_path:
            # At least one endpoint pair with two distinct routes is selected later.
            if not any(self._has_alternate(cells, a, b)
                       for a in cells for b in cells if a < b):
                return False
        return True

    def _has_alternate(self, cells, start, goal):
        # Find one path, then remove each of its edges in turn. If a route
        # remains after one removal, a second distinct route exists.
        queue = deque([start]); previous = {start: None}
        while queue and goal not in previous:
            cell = queue.popleft()
            for dr, dc in ((-1,0),(1,0),(0,-1),(0,1)):
                nxt = (cell[0]+dr, cell[1]+dc)
                if nxt in cells and nxt not in previous:
                    previous[nxt] = cell; queue.append(nxt)
        if goal not in previous:
            return False
        path = []
        node = goal
        while previous[node] is not None:
            parent = previous[node]
            path.append((parent, node))
            node = parent
        for blocked_a, blocked_b in path:
            queue = deque([start]); seen = {start}
            while queue:
                cell = queue.popleft()
                if cell == goal:
                    return True
                for dr, dc in ((-1,0),(1,0),(0,-1),(0,1)):
                    nxt = (cell[0]+dr, cell[1]+dc)
                    if (nxt in cells and nxt not in seen
                            and not (cell == blocked_a and nxt == blocked_b)
                            and not (cell == blocked_b and nxt == blocked_a)):
                        seen.add(nxt); queue.append(nxt)
        return False

    def _distance(self, cells, start, goal):
        queue = deque([(start,0)]); seen = {start}
        while queue:
            cell,d = queue.popleft()
            if cell == goal:
                return d
            for dr,dc in ((-1,0),(1,0),(0,-1),(0,1)):
                nxt=(cell[0]+dr,cell[1]+dc)
                if nxt in cells and nxt not in seen:
                    seen.add(nxt); queue.append((nxt,d+1))
        return 10**9
