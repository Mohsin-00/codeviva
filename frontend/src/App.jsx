import { useCallback, useEffect, useState } from "react";
import { api } from "./api.js";
import { About } from "./hooks.js";
import { useRoute } from "./route.js";
import ClassPage from "./parts/ClassPage.jsx";
import { Message } from "./parts/Frame.jsx";
import Live from "./parts/Live.jsx";
import Login from "./parts/Login.jsx";
import NewViva from "./parts/NewViva.jsx";
import VivaPage from "./parts/VivaPage.jsx";

export default function App() {
  const route = useRoute();
  const [about, setAbout] = useState(null);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    setError("");
    api.about().then(setAbout, (problem) => setError(problem.message));
  }, []);
  useEffect(() => {
    load();
    addEventListener("logged-out", load);
    return () => removeEventListener("logged-out", load);
  }, [load]);

  // A new page begins at the top. Turning to another tab of the same page does not.
  useEffect(() => {
    scrollTo(0, 0);
  }, [route.page, route.viva, route.place, route.course]);

  if (error) return <Message retry={load}>{error}</Message>;
  if (!about) return null;
  if (about.accounts && !about.teacher) return <Login onDone={load} />;
  return (
    <About value={about}>
      <Page route={route} />
    </About>
  );
}

function Page({ route }) {
  switch (route.page) {
    case "live":
      return <Live key={route.viva} id={route.viva} place={route.place} />;
    case "viva":
      return <VivaPage key={route.viva} id={route.viva} tab={route.tab} />;
    case "new":
    case "new-class":
      return <NewViva isClass={route.page === "new-class"} />;
    default:
      return <ClassPage course={route.course} tab={route.tab} />;
  }
}
