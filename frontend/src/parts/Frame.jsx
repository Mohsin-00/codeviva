import { useState } from "react";
import { api, isDemo } from "../api.js";
import { useAbout } from "../hooks.js";
import { useTheme } from "../theme.js";
import { LogOut, Moon, Plus, Sun } from "./Icons.jsx";

/** The coloured top of every page: where you are, what you can do here, and the tabs. */
export default function Frame({ back, title, about, aside, actions, tabs = [], children, className = "" }) {
  return (
    <>
      <header className={`band ${className}`}>
        <TopBar />
        <div className="band-body">
          <div className="band-text">
            {back && (
              <a className="back" href={back.href}>
                <span aria-hidden="true">‹</span> {back.name}
              </a>
            )}
            <h1>{title}</h1>
            {about && <div className="band-about">{about}</div>}
            {actions && <div className="actions">{actions}</div>}
          </div>
          {aside && <div className="band-aside">{aside}</div>}
        </div>
        {tabs.length > 0 && (
          <nav className="tabs" aria-label="Views">
            {tabs.map((tab) => (
              <a key={tab.name} href={tab.href} aria-current={tab.isOpen ? "page" : undefined}>
                {tab.name}
                {tab.count > 0 && <span className="tab-count">{tab.count}</span>}
              </a>
            ))}
          </nav>
        )}
      </header>
      <main>{children}</main>
    </>
  );
}

function TopBar() {
  const [theme, toggle] = useTheme();
  const { teacher } = useAbout();
  return (
    <div className="top-bar">
      <a className="logo" href="#/" aria-label="CodeViva, start page">
        <Logo />
        CodeViva
      </a>
      <span className="top-end">
        <button type="button" className="icon-button" onClick={toggle} aria-label={theme === "dark" ? "Light colours" : "Dark colours"}>
          {theme === "dark" ? <Sun /> : <Moon />}
        </button>
        {teacher && <Teacher teacher={teacher} />}
        <a className="button accent" href="#/new">
          <Plus />
          New viva
        </a>
      </span>
    </div>
  );
}

function Teacher({ teacher }) {
  const [busy, setBusy] = useState(false);
  async function leave() {
    setBusy(true);
    await api.logOut().catch(() => {});
    location.hash = "";
    location.reload();
  }
  return (
    <span className="teacher">
      <span className="teacher-name">{teacher.name}</span>
      <button type="button" className="icon-button" onClick={leave} disabled={busy} aria-label="Log out">
        <LogOut />
      </button>
    </span>
  );
}

export function Logo() {
  return (
    <svg viewBox="0 0 26 26" width="26" height="26" aria-hidden="true">
      <path className="logo-a" d="M0 0h15.500v10H0z" />
      <path className="logo-b" d="M17.500 0H26v10h-8.500z" />
      <path className="logo-c" d="M0 12h9v14H0z" />
      <path className="logo-d" d="M11 12h15v14H11z" />
    </svg>
  );
}

export function Message({ children, retry }) {
  return (
    <div className="message" role="alert">
      <p>{children}</p>
      {retry && (
        <button type="button" onClick={retry}>
          Try again
        </button>
      )}
    </div>
  );
}

export const demoNote = isDemo ? "This is a recording, so it cannot read new repositories." : "";
