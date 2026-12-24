/** Text in which `names from the code` stand between backticks. */
export default function Rich({ children }) {
  return children.split("`").map((piece, index) => (index % 2 ? <code key={index}>{piece}</code> : piece));
}
