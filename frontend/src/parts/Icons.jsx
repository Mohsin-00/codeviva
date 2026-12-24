// A few line drawings in the size of the text.

function Icon({ children }) {
  return (
    <svg className="icon" viewBox="0 0 20 20" width="20" height="20" aria-hidden="true">
      {children}
    </svg>
  );
}

export const Plus = () => <Icon><path d="M10 4v12M4 10h12" /></Icon>;
export const Sun = () => (
  <Icon>
    <circle cx="10" cy="10" r="3.4" />
    <path d="M10 2v2M10 16v2M2 10h2M16 10h2M4.300 4.300l1.500 1.500M14.200 14.200l1.500 1.500M15.700 4.300l-1.500 1.500M5.800 14.200l-1.500 1.500" />
  </Icon>
);
export const Moon = () => <Icon><path d="M16.500 11.800A7 7 0 0 1 8.200 3.500a7 7 0 1 0 8.300 8.300z" /></Icon>;
export const LogOut = () => <Icon><path d="M8 3.500H4.500v13H8M12.500 6.500 16 10l-3.500 3.500M8 10h8" /></Icon>;
export const Search = () => <Icon><circle cx="8.700" cy="8.700" r="5" /><path d="m12.500 12.500 4 4" /></Icon>;
export const Close = () => <Icon><path d="m5 5 10 10M15 5 5 15" /></Icon>;
export const Twins = () => <Icon><path d="M3 3h9.500v9.500H3zM7.500 12.500V17H17V7.500h-4.500" /></Icon>;
export const Bolt = () => <Icon><path d="M11 2.500 4.500 11.500h5l-1 6 7-9.500h-5z" /></Icon>;
export const Eye = () => (
  <Icon>
    <path d="M2 10s2.900-5 8-5 8 5 8 5-2.900 5-8 5-8-5-8-5z" />
    <circle cx="10" cy="10" r="2.300" />
  </Icon>
);
export const EyeOff = () => <Icon><path d="M3.500 3.500l13 13M8 5.300A8.700 8.700 0 0 1 10 5c5.100 0 8 5 8 5a14 14 0 0 1-2.500 3M12.300 12.500A3.300 3.300 0 0 1 7.500 7.700M5 6.700A14 14 0 0 0 2 10s2.900 5 8 5a8.300 8.300 0 0 0 2.700-.400" /></Icon>;
export const Mic = () => <Icon><path d="M10 2.500a2.500 2.500 0 0 0-2.500 2.500v4.500a2.500 2.500 0 0 0 5 0V5A2.500 2.500 0 0 0 10 2.500zM4.500 9a5.500 5.500 0 0 0 11 0M10 14.500v3" /></Icon>;
export const Stop = () => <Icon><path d="M5.500 5.500h9v9h-9z" /></Icon>;
export const Clock = () => <Icon><circle cx="10" cy="10" r="7" /><path d="M10 6v4l2.700 2" /></Icon>;
export const Print = () => <Icon><path d="M6 7V3h8v4M6 14H3.500V7h13v7H14M6 11.500h8V17H6z" /></Icon>;
export const Copy = () => <Icon><path d="M7 7h9.500v9.500H7zM13 7V3.500H3.500V13H7" /></Icon>;
export const Table = () => <Icon><path d="M3 4h14v12H3zM3 8h14M3 12h14M8 8v8" /></Icon>;
export const Wall = () => <Icon><path d="M3 3h6v6H3zM11 3h6v6h-6zM3 11h6v6H3zM11 11h6v6h-6z" /></Icon>;
export const Check = () => <Icon><path d="m4 10.500 4 4 8-9" /></Icon>;
export const Bin = () => <Icon><path d="M4 5.500h12M8 5.500V3.500h4v2M5.500 5.500l.7 11h7.600l.7-11" /></Icon>;
