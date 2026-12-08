"""Deterministic connected terrain generation for the public topologies."""
import random
from src.api import Terrain, TerrainGenerationSpec, TerrainTopology, GenerationFailure


class TerrainGenerator:
    def __init__(self) -> None:
        pass

    def generate_terrain(self, specification: TerrainGenerationSpec, seed: int) -> Terrain:
        if type(specification) is not TerrainGenerationSpec or type(seed) is not int or seed < 0:
            raise GenerationFailure("TerrainGenerator", "Invalid specification or seed")
        rng = random.Random(seed)
        rows, cols = specification.rows, specification.columns
        low, high = specification.min_open_tiles, specification.max_open_tiles
        topology = specification.topology
        for _ in range(specification.max_attempts):
            if topology is TerrainTopology.STRAIGHT_PATH:
                limit = cols if rows == 1 else rows if cols == 1 else max(rows, cols)
                if rows != 1 and cols != 1:
                    raise GenerationFailure("TerrainGenerator", "Straight paths need one dimension of size one")
                upper = min(high, limit)
                if upper < max(2, low):
                    raise GenerationFailure("TerrainGenerator", "Open-tile bounds cannot form a straight path")
                count = rng.randint(max(2, low), upper)
                cells = ([(0, c) for c in range(count)] if rows == 1 else [(r, 0) for r in range(count)])
            elif topology is TerrainTopology.BENT_PATH:
                if rows < 2 or cols < 2:
                    raise GenerationFailure("TerrainGenerator", "Bent paths need at least two rows and columns")
                if high < max(3, low):
                    raise GenerationFailure("TerrainGenerator", "Open-tile bounds cannot form a bent path")
                count = rng.randint(max(3, low), high)
                cells = self._walk(rows, cols, count, rng, bent=True)
                if cells is None:
                    continue
            elif topology is TerrainTopology.BRANCHING_TREE:
                if high < max(4, low):
                    raise GenerationFailure("TerrainGenerator", "Open-tile bounds cannot form a branching tree")
                count = rng.randint(max(4, low), high)
                cells = self._tree(rows, cols, count, rng)
                if cells is None or not any(sum(n in cells for n in self._neighbors(cell, rows, cols)) >= 3 for cell in cells):
                    continue
            else:
                count = rng.randint(low, high)
                if count == 0:
                    return Terrain(tuple("#" * cols for _ in range(rows)))
                cells = self._tree(rows, cols, count, rng, allow_cycles=True)
                if cells is None:
                    continue
            grid = [["#" for _ in range(cols)] for _ in range(rows)]
            for r, c in cells:
                grid[r][c] = "."
            terrain = Terrain(tuple("".join(line) for line in grid))
            if self._valid(terrain, specification):
                return terrain
        raise GenerationFailure("TerrainGenerator", "Could not create terrain within max_attempts")

    def _neighbors(self, cell, rows, cols):
        r, c = cell
        return [(r+dr, c+dc) for dr, dc in ((-1,0),(1,0),(0,-1),(0,1)) if 0 <= r+dr < rows and 0 <= c+dc < cols]

    def _degree(self, cell, cells):
        return sum(n in cells for n in self._neighbors(cell, max(r for r,c in cells)+1, max(c for r,c in cells)+1))

    def _tree(self, rows, cols, count, rng, allow_cycles=False):
        if count > rows * cols:
            return None
        cells = { (rng.randrange(rows), rng.randrange(cols)) }
        while len(cells) < count:
            options = []
            for cell in cells:
                for nxt in self._neighbors(cell, rows, cols):
                    if nxt in cells:
                        continue
                    touching = sum(n in cells for n in self._neighbors(nxt, rows, cols))
                    if allow_cycles or touching == 1:
                        options.append(nxt)
            if not options:
                return None
            cells.add(rng.choice(options))
        return cells

    def _walk(self, rows, cols, count, rng, bent=False):
        for _ in range(30):
            cells = [(rng.randrange(rows), rng.randrange(cols))]
            while len(cells) < count:
                options = [n for n in self._neighbors(cells[-1], rows, cols) if n not in cells and all(abs(n[0]-x[0])+abs(n[1]-x[1]) != 1 for x in cells[:-1])]
                if not options:
                    break
                cells.append(rng.choice(options))
            if len(cells) == count and len({r for r,c in cells}) > 1 and len({c for r,c in cells}) > 1:
                return set(cells)
        return None

    def _valid(self, terrain, spec):
        count = sum(row.count(".") for row in terrain.terrain_rows)
        if not spec.min_open_tiles <= count <= spec.max_open_tiles:
            return False
        cells = {(r,c) for r,row in enumerate(terrain.terrain_rows) for c,ch in enumerate(row) if ch == "."}
        if not cells:
            return spec.topology is TerrainTopology.GENERAL
        seen = {next(iter(cells))}; stack = list(seen)
        while stack:
            cell = stack.pop()
            for n in self._neighbors(cell, terrain.rows, terrain.columns):
                if n in cells and n not in seen:
                    seen.add(n); stack.append(n)
        if seen != cells:
            return False
        degrees = [sum(n in cells for n in self._neighbors(cell, terrain.rows, terrain.columns)) for cell in cells]
        if spec.topology is TerrainTopology.STRAIGHT_PATH:
            return count >= 2 and sum(d == 1 for d in degrees) == 2 and all(d in (1,2) for d in degrees)
        if spec.topology is TerrainTopology.BENT_PATH:
            return count >= 3 and sum(d == 1 for d in degrees) == 2 and all(d in (1,2) for d in degrees) and len({r for r,c in cells}) > 1 and len({c for r,c in cells}) > 1
        if spec.topology is TerrainTopology.BRANCHING_TREE:
            return sum(degrees) // 2 == count - 1 and any(d >= 3 for d in degrees)
        return True
