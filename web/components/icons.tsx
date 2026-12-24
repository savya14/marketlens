import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

/**
 * The icons of the pages, drawn for them on a grid of 20: a line with round corners, and one soft part in the colour of the film. The outermost unit of
 * the grid stays empty and is cut off, so that they fill their place. They are decoration: the control that shows one has its own name.
 */
export function Icon({ className, ...props }: ComponentProps<"svg">) {
  return (
    <svg
      aria-hidden
      // The size without the stylesheet: a page that is read without it must not be filled by an arrow.
      width="16"
      height="16"
      viewBox="1 1 18 18"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.4"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={cn("size-4 shrink-0", className)}
      {...props}
    />
  );
}

/** The parts of an icon: what is soft (`icon-soft` in globals.css) lies under the line, and a dot is as dark as the line. */
export type Drawing = { soft?: string; line: string; dot?: string };

export function Drawn({ soft, line, dot, ...props }: Drawing & Props) {
  return (
    <Icon {...props}>
      {soft && <path className="icon-soft" d={soft} />}
      <path d={line} />
      {dot && <path d={dot} fill="currentColor" stroke="none" />}
    </Icon>
  );
}

type Props = { className?: string };

export const SearchIcon = (props: Props) => (
  <Drawn
    soft="M3.25 9a5.75 5.75 0 1 0 11.5 0a5.75 5.75 0 1 0-11.5 0z"
    line="M3.25 9a5.75 5.75 0 1 0 11.5 0a5.75 5.75 0 1 0-11.5 0zM13.3 13.3 17 17"
    {...props}
  />
);

export const CloseIcon = (props: Props) => (
  <Drawn
    line="M5.75 5.75l8.5 8.5M14.25 5.75l-8.5 8.5"
    {...props}
  />
);

export const MenuIcon = (props: Props) => (
  <Drawn
    line="M3.25 6.5h13.5M3.25 13.5h13.5"
    {...props}
  />
);

export const ChevronIcon = (props: Props) => (
  <Drawn
    line="M5.5 8 10 12.5 14.5 8"
    {...props}
  />
);

export const ArrowIcon = (props: Props) => (
  <Drawn
    line="M4 10h12M11.25 5.25 16 10l-4.75 4.75"
    {...props}
  />
);

/** To another site: the filing on sec.gov, the code on GitHub. */
export const OutIcon = (props: Props) => (
  <Drawn
    line="M6 14 14 6M7.25 5.75h7v7"
    {...props}
  />
);

export const DashboardIcon = (props: Props) => (
  <Drawn
    soft="M4.75 3h2.25a1.75 1.75 0 0 1 1.75 1.75v4.5a1.75 1.75 0 0 1-1.75 1.75h-2.25a1.75 1.75 0 0 1-1.75-1.75v-4.5a1.75 1.75 0 0 1 1.75-1.75zM13 9h2.25a1.75 1.75 0 0 1 1.75 1.75v4.5a1.75 1.75 0 0 1-1.75 1.75h-2.25a1.75 1.75 0 0 1-1.75-1.75v-4.5a1.75 1.75 0 0 1 1.75-1.75z"
    line="M4.75 3h2.25a1.75 1.75 0 0 1 1.75 1.75v4.5a1.75 1.75 0 0 1-1.75 1.75h-2.25a1.75 1.75 0 0 1-1.75-1.75v-4.5a1.75 1.75 0 0 1 1.75-1.75zM4.5 13.5h2.75a1.5 1.5 0 0 1 1.5 1.5v0.5a1.5 1.5 0 0 1-1.5 1.5h-2.75a1.5 1.5 0 0 1-1.5-1.5v-0.5a1.5 1.5 0 0 1 1.5-1.5zM12.75 3h2.75a1.5 1.5 0 0 1 1.5 1.5v0.5a1.5 1.5 0 0 1-1.5 1.5h-2.75a1.5 1.5 0 0 1-1.5-1.5v-0.5a1.5 1.5 0 0 1 1.5-1.5zM13 9h2.25a1.75 1.75 0 0 1 1.75 1.75v4.5a1.75 1.75 0 0 1-1.75 1.75h-2.25a1.75 1.75 0 0 1-1.75-1.75v-4.5a1.75 1.75 0 0 1 1.75-1.75z"
    {...props}
  />
);

export const HomeIcon = (props: Props) => (
  <Drawn
    soft="M7.75 17v-3.25a2.25 2.25 0 0 1 4.5 0V17z"
    line="M3.25 9.4a2 2 0 0 1 .7-1.52l4.75-4.05a2 2 0 0 1 2.6 0l4.75 4.05a2 2 0 0 1 .7 1.52V14.75A2.25 2.25 0 0 1 14.5 17h-9a2.25 2.25 0 0 1-2.25-2.25zM7.75 17v-3.25a2.25 2.25 0 0 1 4.5 0V17"
    {...props}
  />
);

/** Two braces: a file with data. */
export const BracesIcon = (props: Props) => (
  <Drawn
    line="M7.5 3.25H7A2.25 2.25 0 0 0 4.75 5.5v2.2C4.75 9 4 10 2.75 10 4 10 4.75 11 4.75 12.3v2.2A2.25 2.25 0 0 0 7 16.75h.5M12.5 3.25h.5a2.25 2.25 0 0 1 2.25 2.25v2.2c0 1.3.75 2.3 2 2.3-1.25 0-2 1-2 2.3v2.2A2.25 2.25 0 0 1 13 16.75h-.5"
    {...props}
  />
);

export const InfoIcon = (props: Props) => (
  <Drawn
    soft="M2.75 10a7.25 7.25 0 1 0 14.5 0a7.25 7.25 0 1 0-14.5 0z"
    line="M2.75 10a7.25 7.25 0 1 0 14.5 0a7.25 7.25 0 1 0-14.5 0zM10 9.5v4"
    dot="M9.05 6.6a0.95 0.95 0 1 0 1.9 0a0.95 0.95 0 1 0-1.9 0z"
    {...props}
  />
);

export const DownloadIcon = (props: Props) => (
  <Drawn
    soft="M3 12h14v2.5A2.5 2.5 0 0 1 14.5 17h-9A2.5 2.5 0 0 1 3 14.5z"
    line="M10 3v9M6.5 8.75 10 12.25l3.5-3.5M3 12.5v2A2.5 2.5 0 0 0 5.5 17h9a2.5 2.5 0 0 0 2.5-2.5v-2"
    {...props}
  />
);

export const CopyIcon = (props: Props) => (
  <Drawn
    soft="M9.5 7h5a2.5 2.5 0 0 1 2.5 2.5v5a2.5 2.5 0 0 1-2.5 2.5h-5a2.5 2.5 0 0 1-2.5-2.5v-5a2.5 2.5 0 0 1 2.5-2.5z"
    line="M9.5 7h5a2.5 2.5 0 0 1 2.5 2.5v5a2.5 2.5 0 0 1-2.5 2.5h-5a2.5 2.5 0 0 1-2.5-2.5v-5a2.5 2.5 0 0 1 2.5-2.5zM13 4.75A2.25 2.25 0 0 0 10.75 3H5.25A2.25 2.25 0 0 0 3 5.25v5.5A2.25 2.25 0 0 0 4.75 13"
    {...props}
  />
);

/** Its one path has the length 1, so that it can draw itself (`draws` in globals.css). */
export const CheckIcon = (props: Props) => (
  <Icon {...props}>
    <path d="m4 10.75 3.9 3.9L16 6.25" pathLength="1" />
  </Icon>
);

export const SunIcon = (props: Props) => (
  <Drawn
    soft="M6.6 10a3.4 3.4 0 1 0 6.8 0a3.4 3.4 0 1 0-6.8 0z"
    line="M6.6 10a3.4 3.4 0 1 0 6.8 0a3.4 3.4 0 1 0-6.8 0zM10 2.25v1.5M10 16.25v1.5M2.25 10h1.5M16.25 10h1.5M4.5 4.5l1.1 1.1M14.4 14.4l1.1 1.1M15.5 4.5l-1.1 1.1M5.6 14.4l-1.1 1.1"
    {...props}
  />
);

export const MoonIcon = (props: Props) => (
  <Drawn
    soft="M16.9 11.9A7.1 7.1 0 1 1 8.1 3.1a.35.35 0 0 1 .42.5 5.8 5.8 0 0 0 7.88 7.88.35.35 0 0 1 .5.42z"
    line="M16.9 11.9A7.1 7.1 0 1 1 8.1 3.1a.35.35 0 0 1 .42.5 5.8 5.8 0 0 0 7.88 7.88.35.35 0 0 1 .5.42z"
    {...props}
  />
);

export const CompaniesIcon = (props: Props) => (
  <Drawn
    soft="M4.6 3.25h1.7999999999999998a1.6 1.6 0 0 1 1.6 1.6v1.7999999999999998a1.6 1.6 0 0 1-1.6 1.6h-1.7999999999999998a1.6 1.6 0 0 1-1.6-1.6v-1.7999999999999998a1.6 1.6 0 0 1 1.6-1.6zM4.6 11.75h1.7999999999999998a1.6 1.6 0 0 1 1.6 1.6v1.7999999999999998a1.6 1.6 0 0 1-1.6 1.6h-1.7999999999999998a1.6 1.6 0 0 1-1.6-1.6v-1.7999999999999998a1.6 1.6 0 0 1 1.6-1.6z"
    line="M4.6 3.25h1.7999999999999998a1.6 1.6 0 0 1 1.6 1.6v1.7999999999999998a1.6 1.6 0 0 1-1.6 1.6h-1.7999999999999998a1.6 1.6 0 0 1-1.6-1.6v-1.7999999999999998a1.6 1.6 0 0 1 1.6-1.6zM4.6 11.75h1.7999999999999998a1.6 1.6 0 0 1 1.6 1.6v1.7999999999999998a1.6 1.6 0 0 1-1.6 1.6h-1.7999999999999998a1.6 1.6 0 0 1-1.6-1.6v-1.7999999999999998a1.6 1.6 0 0 1 1.6-1.6zM11.25 5.75H17M11.25 14.25H17"
    {...props}
  />
);

export const FilingsIcon = (props: Props) => (
  <Drawn
    soft="M6.25 2.75h4.95a2 2 0 0 1 1.41.59l2.8 2.8A2 2 0 0 1 16 7.55V15a2.25 2.25 0 0 1-2.25 2.25h-7.5A2.25 2.25 0 0 1 4 15V5a2.25 2.25 0 0 1 2.25-2.25z"
    line="M6.25 2.75h4.95a2 2 0 0 1 1.41.59l2.8 2.8A2 2 0 0 1 16 7.55V15a2.25 2.25 0 0 1-2.25 2.25h-7.5A2.25 2.25 0 0 1 4 15V5a2.25 2.25 0 0 1 2.25-2.25zM7.25 9.5h5.5M7.25 12.75h3.5"
    {...props}
  />
);

/** The figures of a company, as a table. */
export const FiguresIcon = (props: Props) => (
  <Drawn
    soft="M5.75 3.5h8.5a3 3 0 0 1 3 3V8H2.75V6.5a3 3 0 0 1 3-3z"
    line="M5.75 3.5h8.5a3 3 0 0 1 3 3v7a3 3 0 0 1-3 3h-8.5a3 3 0 0 1-3-3v-7a3 3 0 0 1 3-3zM2.75 8h14.5M8 8v8.5"
    {...props}
  />
);

export const MetricsIcon = (props: Props) => (
  <Drawn
    soft="M9.5 3h1a1.4 1.4 0 0 1 1.4 1.4v11.2a1.4 1.4 0 0 1-1.4 1.4h-1a1.4 1.4 0 0 1-1.4-1.4v-11.2a1.4 1.4 0 0 1 1.4-1.4z"
    line="M4.4 10h0.5a1.4 1.4 0 0 1 1.4 1.4v4.2a1.4 1.4 0 0 1-1.4 1.4h-0.5a1.4 1.4 0 0 1-1.4-1.4v-4.2a1.4 1.4 0 0 1 1.4-1.4zM9.75 3h0.5a1.4 1.4 0 0 1 1.4 1.4v11.2a1.4 1.4 0 0 1-1.4 1.4h-0.5a1.4 1.4 0 0 1-1.4-1.4v-11.2a1.4 1.4 0 0 1 1.4-1.4zM15.1 6.75h0.5a1.4 1.4 0 0 1 1.4 1.4v7.45a1.4 1.4 0 0 1-1.4 1.4h-0.5a1.4 1.4 0 0 1-1.4-1.4v-7.45a1.4 1.4 0 0 1 1.4-1.4z"
    {...props}
  />
);

export const PauseIcon = (props: Props) => (
  <Drawn
    soft="M5.9 3.5h1.2000000000000002a1.4 1.4 0 0 1 1.4 1.4v10.2a1.4 1.4 0 0 1-1.4 1.4h-1.2000000000000002a1.4 1.4 0 0 1-1.4-1.4v-10.2a1.4 1.4 0 0 1 1.4-1.4zM12.9 3.5h1.2000000000000002a1.4 1.4 0 0 1 1.4 1.4v10.2a1.4 1.4 0 0 1-1.4 1.4h-1.2000000000000002a1.4 1.4 0 0 1-1.4-1.4v-10.2a1.4 1.4 0 0 1 1.4-1.4z"
    line="M5.9 3.5h1.2000000000000002a1.4 1.4 0 0 1 1.4 1.4v10.2a1.4 1.4 0 0 1-1.4 1.4h-1.2000000000000002a1.4 1.4 0 0 1-1.4-1.4v-10.2a1.4 1.4 0 0 1 1.4-1.4zM12.9 3.5h1.2000000000000002a1.4 1.4 0 0 1 1.4 1.4v10.2a1.4 1.4 0 0 1-1.4 1.4h-1.2000000000000002a1.4 1.4 0 0 1-1.4-1.4v-10.2a1.4 1.4 0 0 1 1.4-1.4z"
    {...props}
  />
);

export const PlayIcon = (props: Props) => (
  <Drawn
    soft="M6.25 4.9a1.25 1.25 0 0 1 1.9-1.07l8.1 5.1a1.25 1.25 0 0 1 0 2.14l-8.1 5.1a1.25 1.25 0 0 1-1.9-1.07z"
    line="M6.25 4.9a1.25 1.25 0 0 1 1.9-1.07l8.1 5.1a1.25 1.25 0 0 1 0 2.14l-8.1 5.1a1.25 1.25 0 0 1-1.9-1.07z"
    {...props}
  />
);

export const LargerIcon = (props: Props) => (
  <Drawn
    line="M11.75 3.25h5v5M16.5 3.5l-5 5M8.25 16.75h-5v-5M3.5 16.5l5-5"
    {...props}
  />
);

/** A window with its sidebar. The arrow shows where a click moves it, and turns round when the sidebar is narrow or shut (globals.css). */
export const SidebarIcon = (props: Props) => (
  <Icon {...props}>
    <path className="icon-soft" d="M6.25 3.5H8v13H6.25A3.25 3.25 0 0 1 3 13.25v-6.5A3.25 3.25 0 0 1 6.25 3.5z" />
    <path d="M6 3.5h8a3.25 3.25 0 0 1 3.25 3.25v6.5a3.25 3.25 0 0 1-3.25 3.25h-8a3.25 3.25 0 0 1-3.25-3.25v-6.5a3.25 3.25 0 0 1 3.25-3.25zM8 3.5v13" />
    <path className="icon-way" d="M13.75 8l-2 2 2 2" />
  </Icon>
);

export const CodeIcon = (props: Props) => (
  <Drawn
    soft="M6.5 2.75h7a3.75 3.75 0 0 1 3.75 3.75v7a3.75 3.75 0 0 1-3.75 3.75h-7a3.75 3.75 0 0 1-3.75-3.75v-7a3.75 3.75 0 0 1 3.75-3.75z"
    line="M6.5 2.75h7a3.75 3.75 0 0 1 3.75 3.75v7a3.75 3.75 0 0 1-3.75 3.75h-7a3.75 3.75 0 0 1-3.75-3.75v-7a3.75 3.75 0 0 1 3.75-3.75zM8 7.5 5.75 10 8 12.5M12 7.5 14.25 10 12 12.5"
    {...props}
  />
);

export const CompareIcon = (props: Props) => (
  <Drawn
    soft="M3 13.25 7 9.5l3.25 2.25 4.4-5.1 1.1.2V17H3z"
    line="M3 13.25 7 9.5l3.25 2.25 4.4-5.1M14.25 5.25a1.5 1.5 0 1 0 3 0a1.5 1.5 0 1 0-3 0zM3 17h14"
    {...props}
  />
);

/** A dash: the value is left out. */
export const LeftOutIcon = (props: Props) => (
  <Drawn
    line="M4.5 10h11"
    {...props}
  />
);
