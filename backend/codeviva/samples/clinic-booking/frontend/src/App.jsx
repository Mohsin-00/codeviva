import { useState } from "react";
import Login from "./pages/Login";
import Slots from "./pages/Slots";

export default function App() {
  const [loggedIn, setLoggedIn] = useState(Boolean(localStorage.getItem("token")));
  if (!loggedIn) return <Login onLogin={() => setLoggedIn(true)} />;
  return <Slots doctorId={1} />;
}
