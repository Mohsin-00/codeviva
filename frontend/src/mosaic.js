// From the map of a program to rectangles: once small, as the picture of a project, and once
// large, to walk around in. Both have a block for every file, and a tile for every function.

import { inset, treemap } from "./treemap.js";

export const PARTS = ["page", "route", "logic", "data", "rest"];

export const PART_NAMES = {
  page: "Pages",
  route: "Server addresses",
  logic: "Functions",
  data: "Database",
  rest: "Set-up and tests",
};

/** A tile is darker the more ways lead through its function. */
export const shadeOf = (ways) => (ways <= 2 ? 0 : ways <= 6 ? 1 : 2);

/** The small picture: one path for each colour, so that a wall of them stays light. */
export function sketchPaths(sketch, width, height) {
  const files = sketch
    .map((tiles) => ({ tiles, size: tiles.reduce((sum, [size]) => sum + size, 0) }))
    .sort((a, b) => b.size - a.size);
  const paths = {};
  const blocks = treemap(files.map((file) => file.size), { x: 0, y: 0, w: width, h: height });
  blocks.forEach((block, index) => {
    const { tiles } = files[index];
    const places = treemap(tiles.map(([size]) => size), inset(block, 1.2));
    places.forEach((place, number) => {
      const { x, y, w, h } = inset(place, 0.5);
      if (w < 0.4 || h < 0.4) return;
      (paths[tiles[number][1]] ??= []).push(`M${short(x)} ${short(y)}h${short(w)}v${short(h)}h-${short(w)}z`);
    });
  });
  return Object.entries(paths).map(([shade, pieces]) => ({
    part: PARTS[Math.floor(shade / 3)],
    shade: shade % 3,
    d: pieces.join(""),
  }));
}

const short = (number) => Math.round(number * 10) / 10;

const LABEL = 18; // height of the line with the name of a file

/** The large map: folders, in them the files, and in those the functions. */
export function layOut(atlas, width, height) {
  const tilesOf = atlas.files.map(() => []);
  atlas.tiles.forEach((tile, number) => tilesOf[tile.file].push(number));

  const folders = new Map();
  atlas.files.forEach((file, number) => {
    const size = sizeOf(tilesOf[number], atlas);
    if (!size) return;
    const folder = file.path.split("/").slice(0, -1).join("/");
    if (!folders.has(folder)) folders.set(folder, { folder, size: 0, files: [] });
    const entry = folders.get(folder);
    entry.size += size;
    entry.files.push({ number, size });
  });

  const files = [];
  const tiles = new Array(atlas.tiles.length);
  const groups = [...folders.values()].sort((a, b) => b.size - a.size);
  const gap = width < 600 ? 2 : 3;
  treemap(groups.map((group) => group.size), { x: 0, y: 0, w: width, h: height }).forEach((area, index) => {
    const inFolder = groups[index].files.sort((a, b) => b.size - a.size);
    treemap(inFolder.map((file) => file.size), inset(area, gap)).forEach((place, which) => {
      const { number } = inFolder[which];
      const block = inset(place, 1.5);
      const hasLabel = block.w > 58 && block.h > 44;
      files.push({ number, ...block, hasLabel });
      const room = hasLabel ? { ...block, y: block.y + LABEL, h: block.h - LABEL } : block;
      const inFile = tilesOf[number].sort((a, b) => atlas.tiles[b].lines - atlas.tiles[a].lines);
      treemap(inFile.map((tile) => atlas.tiles[tile].lines), room).forEach((spot, order) => {
        tiles[inFile[order]] = inset(spot, 0.75);
      });
    });
  });
  return { files, tiles };
}

const sizeOf = (numbers, atlas) => numbers.reduce((sum, number) => sum + atlas.tiles[number].lines, 0);

/** Who calls a function, what it calls, and what it asks the server, each only once. */
export function neighbours(atlas, number) {
  const once = (links, mine, other) => [
    ...new Set(links.filter((link) => link[mine] === number).map((link) => link[other])),
  ];
  return {
    calledBy: once(atlas.links, 1, 0),
    calls: once(atlas.links, 0, 1),
    askedBy: once(atlas.requests, 1, 0),
    asks: once(atlas.requests, 0, 1),
    addresses: atlas.routes.filter((route) => route[1] === number).map((route) => route[0]),
  };
}

/** For a listing: which names on which lines lead to another function of the project. */
export function jumps(atlas, path) {
  const file = atlas.files.findIndex((entry) => entry.path === path);
  const found = new Map();
  for (const [from, to, line] of atlas.links) {
    if (atlas.tiles[from].file === file) found.set(`${line}:${atlas.tiles[to].name}`, to);
  }
  return found;
}
