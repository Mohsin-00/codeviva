import { useMemo } from "react";
import { sketchPaths } from "../mosaic.js";

/**
 * The picture of a project: every block is a file, every tile in it a function. No two projects
 * look the same, unless they are.
 */
export default function Mosaic({ sketch, width = 320, height = 190, className = "" }) {
  const paths = useMemo(() => sketchPaths(sketch, width, height), [sketch, width, height]);
  return (
    <svg
      className={`mosaic ${className}`}
      viewBox={`0 0 ${width} ${height}`}
      preserveAspectRatio="none"
      aria-hidden="true"
    >
      {paths.map(({ part, shade, d }) => (
        <path key={part + shade} className={`tile ${part} shade-${shade}`} d={d} />
      ))}
    </svg>
  );
}

// A made-up project for a viva that is still being prepared. Its tiles light up one after another.
const PLAN = [
  [26, 14, 9], [22, 12, 6, 5], [17, 9, 4], [14, 8, 8], [11, 6], [9, 5, 3], [7, 4], [5, 3],
].map((sizes, file) => sizes.map((size, tile) => [size, (file + tile) % 5]));

export function MosaicInProgress({ width = 320, height = 190 }) {
  const paths = useMemo(() => PLAN.flatMap((tiles, file) => tiles.map((_, tile) => [file, tile])), []);
  const drawn = useMemo(() => sketchPaths(PLAN.map((tiles) => tiles.map(([size, order]) => [size, order * 3])), width, height), [width, height]);
  return (
    <svg className="mosaic in-progress" viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none" aria-hidden="true" data-tiles={paths.length}>
      {drawn.map(({ part, d }) => (
        <path key={part} className={`tile ${part}`} d={d} />
      ))}
    </svg>
  );
}
