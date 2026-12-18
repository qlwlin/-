const BLOCKED = -32768;
const DIRECTIONS = [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [1, -1], [-1, 1], [-1, -1]];

class Queue {
  entries = [];

  put(index, weight) {
    const entries = this.entries;
    const entry = { index, weight };
    let i = entries.length;
    while (i > 0) {
      const parent = (i - 1) >> 1;
      if (entries[parent].weight <= weight) break;
      entries[i] = entries[parent];
      i = parent;
    }
    entries[i] = entry;
  }

  take() {
    const entries = this.entries;
    const first = entries[0];
    const last = entries.pop();
    if (!entries.length) return first;
    let i = 0;
    while (i * 2 + 1 < entries.length) {
      let child = i * 2 + 1;
      if (child + 1 < entries.length && entries[child + 1].weight < entries[child].weight) child++;
      if (entries[child].weight >= last.weight) break;
      entries[i] = entries[child];
      i = child;
    }
    entries[i] = last;
    return first;
  }
}

export class Navigation {
  constructor(data, maxStep = 1.8) {
    this.maxStep = maxStep;
    [this.x, this.y] = data.origin;
    this.step = data.step;
    this.columns = data.columns;
    this.rows = data.rows;
    this.height = Int16Array.from(data.height);
  }

  index(x, y) {
    if (x < 0 || y < 0 || x >= this.columns || y >= this.rows) return -1;
    return y * this.columns + x;
  }

  coordinates(index) {
    return [index % this.columns, Math.floor(index / this.columns)];
  }

  point(index) {
    const [x, y] = this.coordinates(index);
    return [this.x + x * this.step, this.y + y * this.step];
  }

  open(index) {
    return index >= 0 && this.height[index] !== BLOCKED;
  }

  closes(x, y) {
    return this.index(Math.round((x - this.x) / this.step), Math.round((y - this.y) / this.step));
  }

  elevation(x, y) {
    const index = this.closes(x, y);
    if (!this.open(index)) return null;
    const gx = (x - this.x) / this.step;
    const gy = (y - this.y) / this.step;
    const ix = Math.floor(gx), iy = Math.floor(gy);
    const corners = [this.index(ix, iy), this.index(ix + 1, iy),
                     this.index(ix, iy + 1), this.index(ix + 1, iy + 1)];
    if (corners.some(i => !this.open(i))) return this.height[index] / 100;
    const [a, b, c, d] = corners.map(i => this.height[i] / 100);
    // 同一格四个角若高差超过可踏高度，说明这里是断坎或采样尖刺。
    // 继续把高度插值到平地那一侧，平地会被抬到踏不上去的高度。
    if (Math.max(a, b, c, d) - Math.min(a, b, c, d) > 0.75) return this.height[index] / 100;
    const u = gx - ix, v = gy - iy;
    return (a + (b - a) * u) * (1 - v) + (c + (d - c) * u) * v;
  }

  nearest(x, y, radius = 3.5) {
    const gx = Math.round((x - this.x) / this.step), gy = Math.round((y - this.y) / this.step);
    const range = Math.ceil(radius / this.step);
    let best = -1, bestDistance = radius + .02;
    for (let a = gx - range; a <= gx + range; a++) {
      for (let b = gy - range; b <= gy + range; b++) {
        const i = this.index(a, b);
        if (!this.open(i)) continue;
        const d = Math.hypot(this.x + a * this.step - x, this.y + b * this.step - y);
        if (d < bestDistance) { best = i; bestDistance = d; }
      }
    }
    return best;
  }

  canStep(from, to) {
    return this.open(to) && Math.abs(this.height[from] - this.height[to]) <= this.maxStep * 100;
  }

  route(origin, destination) {
    const start = this.nearest(...origin), goal = this.nearest(...destination);
    if (start < 0 || goal < 0) return null;
    if (start === goal) return [this.point(goal)];
    const size = this.height.length;
    const visited = new Uint8Array(size);
    const scores = new Float64Array(size).fill(Infinity);
    const previous = new Int32Array(size).fill(-1);
    const open = new Queue();
    const [tx, ty] = this.coordinates(goal);
    const distance = (x, y) => Math.hypot(tx - x, ty - y);
    scores[start] = 0;
    open.put(start, 0);
    while (open.entries.length) {
      const { index } = open.take();
      if (index === goal) {
        const trail = [];
        for (let i = goal; i !== start; i = previous[i]) trail.push(this.point(i));
        return trail.reverse();
      }
      if (visited[index]) continue;
      visited[index] = 1;
      const [x, y] = this.coordinates(index);
      for (const [dx, dy] of DIRECTIONS) {
        const next = this.index(x + dx, y + dy);
        if (!this.canStep(index, next) || visited[next]) continue;
        if (dx && dy && (!this.canStep(index, this.index(x + dx, y)) ||
                         !this.canStep(index, this.index(x, y + dy)))) continue;
        const cost = scores[index] + (dx && dy ? Math.SQRT2 : 1) +
                     Math.abs(this.height[next] - this.height[index]) / 210;
        if (cost >= scores[next]) continue;
        scores[next] = cost;
        previous[next] = index;
        open.put(next, cost + distance(x + dx, y + dy));
      }
    }
    return null;
  }
}
