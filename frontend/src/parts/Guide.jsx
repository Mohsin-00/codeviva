import Rich from "./Rich.jsx";

/** What the teacher needs to judge the answer. Not for the student's eyes. */
export default function Guide({ question }) {
  return (
    <aside className="guide" aria-label="Answer guide">
      {question.good_answer.length > 0 && (
        <>
          <h3>A good answer</h3>
          <ul className="points">
            {question.good_answer.map((point, index) => (
              <li key={index}>
                <Rich>{point}</Rich>
              </li>
            ))}
          </ul>
        </>
      )}
      <GuideRest question={question} />
    </aside>
  );
}

export function GuideRest({ question }) {
  return (
    <>
      {question.follow_up && (
        <>
          <h3>If it stays vague, ask</h3>
          <p>
            <Rich>{question.follow_up}</Rich>
          </p>
        </>
      )}
      {question.weak_answer && (
        <>
          <h3>A weak answer</h3>
          <p>
            <Rich>{question.weak_answer}</Rich>
          </p>
        </>
      )}
    </>
  );
}
