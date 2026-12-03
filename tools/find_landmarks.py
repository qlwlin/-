"""Locate landmark blobs on the town height grid (blocked cells form object footprints)."""
import json
import sys
from pathlib import Path


def load(map_name):
    data = json.loads((Path(__file__).resolve().parent.parent / "web" / "world" / (map_name + ".json")).read_text(encoding="utf-8"))
    level = data["levels"][0]
    columns, rows, step = level["columns"], level["rows"], level["step"]
    origin = level["origin"]
    heights = level["height"]
    return data, origin, step, columns, rows, heights


def walkable_at(map_name, x, y, radius=0.35):
    data, origin, step, columns, rows, heights = load(map_name)
    hits = []
    for dx in (-radius, 0, radius):
        for dy in (-radius, 0, radius):
            col = int(round((x + dx - origin[0]) / step))
            row = int(round((y + dy - origin[1]) / step))
            if not (0 <= col < columns and 0 <= row < rows):
                return None
            value = heights[row * columns + col]
            hits.append(None if value == -32768 else value / 100.0)
    if any(value is None for value in hits):
        return None
    return max(hits)


def blobs(map_name, center, reach, min_cells=2):
    data, origin, step, columns, rows, heights = load(map_name)
    cx, cy = center
    found = {}
    seen = [[False] * columns for _ in range(rows)]
    for row in range(rows):
        for col in range(columns):
            if seen[row][col]:
                continue
            value = heights[row * columns + col]
            if value != -32768:
                seen[row][col] = True
                continue
            # flood blocked cells
            stack = [(row, col)]
            cells = []
            while stack:
                r, c = stack.pop()
                if not (0 <= r < rows and 0 <= c < columns) or seen[r][c]:
                    continue
                v = heights[r * columns + c]
                if v != -32768:
                    seen[r][c] = True
                    continue
                seen[r][c] = True
                wx = origin[0] + c * step
                wy = origin[1] + r * step
                if abs(wx - cx) > reach or abs(wy - cy) > reach:
                    continue
                cells.append((wx, wy, v))
                stack.extend(((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)))
            if len(cells) >= min_cells:
                sx = sum(cell[0] for cell in cells) / len(cells)
                sy = sum(cell[1] for cell in cells) / len(cells)
                xs = [cell[0] for cell in cells]
                ys = [cell[1] for cell in cells]
                width = max(xs) - min(xs) + step
                height = max(ys) - min(ys) + step
                fill = len(cells) / (width * height) * step * step
                found[f"{sx:.2f},{sy:.2f}"] = (len(cells), width, height, fill)
    for key in sorted(found, key=lambda k: -found[k][0]):
        cells, width, height, fill = found[key]
        print(f"blob @{key}  cells={cells}  {width:.1f}m x {height:.1f}m  fill={fill:.0%}")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "square"
    if mode == "square":
        print("--- blocked blobs within 16m of the square center (0, 0) ---")
        blobs("town", (0, 0), 16, min_cells=3)
    elif mode == "check":
        for point in sys.argv[2:]:
            x, y = (float(part) for part in point.split(","))
            print(f"({x}, {y}) ->", walkable_at("town", x, y))