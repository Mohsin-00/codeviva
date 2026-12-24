// Dividing a rectangle into tiles with given sizes, each one as close to a square as it can be.
// This is the "squarified" treemap by Bruls, Huizing and van Wijk.

/** `sizes` has to go from large to small. Gives a rectangle for each, in the same order. */
export function treemap(sizes, { x, y, w, h }) {
  const total = sizes.reduce((sum, size) => sum + size, 0);
  const tiles = [];
  if (!total || w <= 0 || h <= 0) return sizes.map(() => ({ x, y, w: 0, h: 0 }));
  const areas = sizes.map((size) => (size / total) * w * h);

  let start = 0;
  while (start < areas.length) {
    // A row goes along the shorter side, and gets longer for as long as that makes its tiles squarer.
    const side = Math.min(w, h);
    let end = start + 1;
    let sum = areas[start];
    while (end < areas.length && worst(areas[start], areas[end], sum + areas[end], side) <= worst(areas[start], areas[end - 1], sum, side)) {
      sum += areas[end];
      end += 1;
    }
    const depth = side > 0 ? sum / side : 0;
    let along = 0;
    for (let index = start; index < end; index += 1) {
      const length = depth > 0 ? areas[index] / depth : 0;
      tiles.push(w <= h ? { x: x + along, y, w: length, h: depth } : { x, y: y + along, w: depth, h: length });
      along += length;
    }
    if (w <= h) {
      y += depth;
      h -= depth;
    } else {
      x += depth;
      w -= depth;
    }
    start = end;
  }
  return tiles;
}

/** How far the least square tile of a row is from a square. 1 is a square. */
function worst(largest, smallest, sum, side) {
  const row = (sum * sum) / (side * side);
  return Math.max(largest / row, row / smallest);
}

export const inset = ({ x, y, w, h }, by, top = by) => ({
  x: x + by,
  y: y + top,
  w: Math.max(0, w - 2 * by),
  h: Math.max(0, h - by - top),
});
