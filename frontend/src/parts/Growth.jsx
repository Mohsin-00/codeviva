import { growth } from "../insights.js";
import { count, day, listed, percent } from "../words.js";

const LARGEST = 46; // pixels, for all of the code at once
const size = (share) => Math.max(3, Math.sqrt(share) * LARGEST);

/** When the code came in, and from whom. A block is as large as the code that was added on that day. */
export default function Growth({ history }) {
  const { commits, first, last, people } = history;
  if (!commits) return null;
  const lines = growth(history);
  const isWhole = lines && history.growth.from === first && history.growth.to === last;
  const total = count(commits, "commit");
  return (
    <>
      {lines && (
        <figure className="growth">
          <h3>When the code came in</h3>
          {lines.map(({ name, share, blocks }) => (
            <div key={name} className="growth-line">
              {lines.length > 1 && (
                <p>
                  <span>{name}</span>
                  <span>{percent(share)}</span>
                </p>
              )}
              <Blocks blocks={blocks} days={history.growth.days} />
            </div>
          ))}
          <figcaption>
            <span>{day(history.growth.from)}</span>
            {isWhole && <span>{total}</span>}
            <span>{day(history.growth.to)}</span>
          </figcaption>
        </figure>
      )}
      {!isWhole && (
        <p>
          {total} {first === last ? `on ${day(first)}` : `between ${day(first)} and ${day(last)}`}
          {!lines && people.length > 1 && `: ${listed(people.map(([name, share]) => `${name} ${percent(share)}`))}`}.
        </p>
      )}
    </>
  );
}

function Blocks({ blocks, days }) {
  const said = (block) => `${day(block.day)}${days > 1 ? ` and ${count(days - 1, "day")} after it` : ""}: ${percent(block.share)} of the code`;
  return (
    <div className="growth-blocks" role="img" aria-label={blocks.map(said).join(", ")} style={{ height: size(blocks[0].share) }}>
      {blocks.map((block) => {
        const side = size(block.share);
        const left = `${block.at * 100}%`;
        return <i key={block.day} title={said(block)} style={{ width: side, height: side, left, translate: `-${left}` }} />;
      })}
    </div>
  );
}
