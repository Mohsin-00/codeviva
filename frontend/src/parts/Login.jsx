import { useState } from "react";
import { api } from "../api.js";
import { Logo } from "./Frame.jsx";

/** Only on a server that several teachers use. */
export default function Login({ onDone }) {
  const [isNew, setIsNew] = useState(false);
  const [who, setWho] = useState({ name: "", email: "", password: "", invitation: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const field = (name, label, props) => (
    <label className="field">
      {label}
      <input required value={who[name]} onChange={(event) => setWho({ ...who, [name]: event.target.value })} {...props} />
    </label>
  );

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await (isNew ? api.signUp(who) : api.logIn({ email: who.email, password: who.password }));
      onDone();
    } catch (problem) {
      setError(problem.message);
      setBusy(false);
    }
  }

  return (
    <main className="login">
      <form onSubmit={submit}>
        <p className="logo">
          <Logo />
          CodeViva
        </p>
        <h1>{isNew ? "Create your account" : "Log in"}</h1>
        {isNew && field("name", "Your name", { autoComplete: "name", maxLength: 120 })}
        {field("email", "Email", { type: "email", autoComplete: "email", maxLength: 120 })}
        {field("password", "Password", {
          type: "password",
          autoComplete: isNew ? "new-password" : "current-password",
          minLength: isNew ? 10 : undefined,
          maxLength: 200,
        })}
        {isNew && <p className="hint">At least 10 characters.</p>}
        {isNew && field("invitation", "Invitation", { autoComplete: "off" })}
        {isNew && <p className="hint">The person who runs this server has it.</p>}
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <button className="primary" disabled={busy}>
          {isNew ? "Create account" : "Log in"}
        </button>
        <button type="button" className="quiet" onClick={() => (setIsNew(!isNew), setError(""))}>
          {isNew ? "I have an account" : "I am new here"}
        </button>
      </form>
    </main>
  );
}
