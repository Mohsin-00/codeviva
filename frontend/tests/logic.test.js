import assert from "node:assert/strict";
import { test } from "node:test";
import { readClass } from "../src/classlist.js";
import { byArea, classResults, growth, score, stack, suggestion } from "../src/insights.js";
import { jumps, layOut, neighbours, sketchPaths } from "../src/mosaic.js";
import * as listing from "../src/rows.js";
import { treemap } from "../src/treemap.js";

const near = (a, b, by = 0.01) => assert.ok(Math.abs(a - b) < by, `${a} is not ${b}`);

test("the tiles fill the whole rectangle, and none lies on another", () => {
  const sizes = [40, 30, 12, 9, 5, 3, 1];
  const box = { x: 10, y: 20, w: 300, h: 170 };
  const tiles = treemap(sizes, box);
  tiles.forEach((tile, index) => near(tile.w * tile.h, (sizes[index] / 100) * box.w * box.h));
  for (const [index, a] of tiles.entries()) {
    assert.ok(a.x >= box.x - 0.01 && a.x + a.w <= box.x + box.w + 0.01);
    assert.ok(a.y >= box.y - 0.01 && a.y + a.h <= box.y + box.h + 0.01);
    for (const b of tiles.slice(index + 1)) {
      const over = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x);
      const under = Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y);
      assert.ok(over < 0.01 || under < 0.01);
    }
  }
});

test("equal tiles come out close to squares", () => {
  for (const { w, h } of treemap(Array(12).fill(1), { x: 0, y: 0, w: 400, h: 300 })) {
    assert.ok(Math.max(w / h, h / w) < 1.6);
  }
});

test("nothing to show and no room are not a problem", () => {
  assert.deepEqual(treemap([], { x: 0, y: 0, w: 10, h: 10 }), []);
  assert.deepEqual(treemap([3], { x: 1, y: 2, w: 0, h: 10 }), [{ x: 1, y: 2, w: 0, h: 0 }]);
});

const atlas = {
  files: [{ path: "a/one.py" }, { path: "a/two.py" }, { path: "main.py" }],
  tiles: [
    { file: 0, name: "f", lines: 10 },
    { file: 0, name: "g", lines: 5 },
    { file: 1, name: "h", lines: 7 },
    { file: 2, name: "main", lines: 3 },
  ],
  links: [[3, 0, 2], [0, 1, 4], [0, 1, 6], [3, 2, 3]],
  requests: [[2, 0, 1]],
  routes: [["GET /", 0]],
};

test("every function has a place on the map, inside of its file", () => {
  const { files, tiles } = layOut(atlas, 800, 500);
  assert.equal(files.length, 3);
  atlas.tiles.forEach((tile, number) => {
    const file = files.find((entry) => entry.number === tile.file);
    const place = tiles[number];
    assert.ok(place.w > 0 && place.x >= file.x && place.y >= file.y);
    assert.ok(place.x + place.w <= file.x + file.w + 0.01 && place.y + place.h <= file.y + file.h + 0.01);
  });
});

test("the neighbours of a function", () => {
  assert.deepEqual(neighbours(atlas, 0), { calledBy: [3], calls: [1], askedBy: [2], asks: [], addresses: ["GET /"] });
  assert.equal(jumps(atlas, "a/one.py").get("6:g"), 1);
  assert.equal(jumps(atlas, "main.py").size, 2);
});

test("the small picture has one path for each colour", () => {
  const paths = sketchPaths([[[10, 6], [5, 6], [2, 1]], [[4, 9]]], 100, 60);
  assert.deepEqual(paths.map((path) => [path.part, path.shade]), [["page", 1], ["logic", 0], ["data", 0]]);
  assert.equal(paths[1].d.match(/M/g).length, 2);
});

test("a class is read from what was pasted", () => {
  const link = "https://github.com/ayesha/shop";
  const row = (student, roll) => ({ student, roll, link, problem: "" });
  const read = (text) => readClass(text)[0];
  assert.deepEqual(read(`Ayesha Khan\t70123456\t${link}`), row("Ayesha Khan", "70123456"));
  assert.deepEqual(read(`70123456\tayesha@uni.edu\tAyesha Khan\t${link}`), row("Ayesha Khan", "70123456"));
  assert.deepEqual(read(`BSSE-F23-017,"Khan, Ayesha",${link}`), row("Khan, Ayesha", "BSSE-F23-017"));
  assert.deepEqual(read(`Ayesha Khan; ${link}`), row("Ayesha Khan", ""));
  assert.deepEqual(read(`Ayesha Khan 70123 ${link}`), row("Ayesha Khan", "70123"));
  assert.deepEqual(read(`1. , Ayesha Khan, ${link}`), row("Ayesha Khan", ""));
  assert.deepEqual(read(link), row("ayesha", ""));
  assert.deepEqual(read(`عائشہ\t${link}`), row("عائشہ", ""));
});

test("a heading is left out, and a row without a link is pointed out", () => {
  const rows = readClass("Name,Roll no,Repository\nAyesha,12345,github.com/a/b\n\nBilal,12346,\n");
  assert.equal(rows.length, 2);
  assert.equal(rows[0].link, "github.com/a/b");
  assert.match(rows[1].problem, /no link/);
});

const asked = (area, mark, topic = area) => ({ area, mark, topic });

test("only questions with a mark count", () => {
  assert.deepEqual(score([asked("Web", 2), asked("Web", 1), asked("Web", null)]), {
    marked: 2, points: 3, most: 4, share: 0.75,
  });
  assert.equal(score([asked("Web", null)]).share, null);
  assert.deepEqual(byArea([asked("Web", 2), asked("Logic", 0), asked("Web", 0)]).map((e) => [e.area, e.points]), [["Web", 2], ["Logic", 0]]);
});

test("what a class knows least about comes first", () => {
  const viva = (student, ...questions) => ({ student, questions });
  const result = classResults([
    viva("A", asked("Web", 2, "Keys"), asked("Database", 0, "Joins")),
    viva("B", asked("Web", 1, "Keys"), asked("Database", 1, "Joins")),
    viva("C", asked("Web", null)),
  ]);
  assert.deepEqual(result.students.map((entry) => entry.viva.student), ["A", "B"]);
  assert.deepEqual(result.areas.map((entry) => entry.area), ["Database", "Web"]);
  assert.deepEqual(result.topics.map((entry) => [entry.topic, entry.share, entry.failed]), [["Joins", 0.25, 1], ["Keys", 0.75, 0]]);
});

test("ticks suggest a mark, and a mistake costs the best one", () => {
  assert.equal(suggestion([2, 2, 2], 3), 2);
  assert.equal(suggestion([2, 2, 2], 3, 1), 1);
  assert.equal(suggestion([2, 0, 0], 3), 1);
  assert.equal(suggestion([1, 0, 0, 0], 4), 0);
  assert.equal(suggestion([], 3), null);
  assert.equal(suggestion([0, 0], 2), null);
});

test("dots at the same place are stacked", () => {
  assert.deepEqual(stack([0.5, 0.5, 0.52, 0.9], 100, 10).map((dot) => dot.level), [0, 1, 2, 0]);
});

test("a block for each day with new code, from the first to the last", () => {
  const people = [["Hina", 0.6], ["Sara", 0.36], ["Bot", 0.04]];
  const blocks = [["2026-10-01", "Hina", 0.2], ["2026-10-06", "Sara", 0.36], ["2026-10-11", "Hina", 0.4]];
  const [hina, sara, ...others] = growth({ people, growth: { from: "2026-10-01", to: "2026-10-11", days: 1, blocks } });
  assert.deepEqual(hina.blocks.map(({ at }) => at), [1, 0]); // the largest first, so that it hides nothing
  assert.deepEqual(sara.blocks, [{ day: "2026-10-06", share: 0.36, at: 0.5 }]);
  assert.equal(others.length, 0);
});

test("no picture of the growth if there is nothing to see", () => {
  const people = [["Hina", 1]];
  assert.equal(growth({ people }), null); // from an older version
  assert.equal(growth({ people, growth: {} }), null);
  assert.equal(growth({ people, growth: { from: "2026-10-01", to: "2026-10-01", days: 1, blocks: [["2026-10-01", "Hina", 1]] } }), null);
});

const file = Array.from({ length: 40 }, (_, index) => ({ n: index + 1, t: [[`line ${index + 1}`, ""]] }));
const numbers = (rows) => rows.map(({ n }) => n);

test("pieces of a file have a gap between them", () => {
  assert.deepEqual(numbers(listing.cut(file, [[3, 4], [9, 9]])), [3, 4, 0, 9]);
});

test("on a phone only the lines around the question", () => {
  assert.deepEqual(numbers(listing.near(file, [10, 30])), [7, 8, 9, 10, 11, 12, 13, 0, 27, 28, 29, 30, 31, 32, 33]);
  assert.deepEqual(numbers(listing.near(file, [40])), numbers(file.slice(30)));
  assert.deepEqual(numbers(listing.near(file, [])), numbers(file.slice(0, 10)));
});

test("a line that only had a comment is left out, an empty one is not", () => {
  const rows = [
    { n: 1, t: [["# so that", "c"]] },
    { n: 2, t: [["x = 1", ""], ["  # one", "c"]] },
    { n: 3, t: [] },
  ];
  assert.deepEqual(listing.withoutComments(rows), [
    { n: 2, t: [["x = 1", ""]] },
    { n: 3, t: [] },
  ]);
});
