// Small things that this browser remembers: the theme, the class that was open last. If it is not
// allowed to, as in a private window, they are only kept until the page is closed.

const meanwhile = new Map();
const key = (name) => `codeviva-${name}`;

export function recall(name) {
  try {
    return localStorage.getItem(key(name)) ?? meanwhile.get(name) ?? null;
  } catch {
    return meanwhile.get(name) ?? null;
  }
}

export function remember(name, value) {
  meanwhile.set(name, value);
  try {
    localStorage.setItem(key(name), value);
  } catch {
    // It is still in `meanwhile`.
  }
}
