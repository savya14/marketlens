import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

/**
 * The few icons the pages use, drawn for them: 16 by 16, thin lines with round ends. They are decoration: the control that shows one has its own name.
 */
export function Icon({ className, ...props }: ComponentProps<"svg">) {
  return (
    <svg
      aria-hidden
      // The size without the stylesheet: a page that is read without it must not be filled by an arrow.
      width="16"
      height="16"
      viewBox="0 0 16 16"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.3"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={cn("size-4 shrink-0", className)}
      {...props}
    />
  );
}

type Props = { className?: string };

export const SearchIcon = (props: Props) => (
  <Icon {...props}>
    <circle cx="7" cy="7" r="4.25" />
    <path d="m10.25 10.25 3.5 3.5" />
  </Icon>
);

export const CloseIcon = (props: Props) => (
  <Icon {...props}>
    <path d="m4 4 8 8M12 4l-8 8" />
  </Icon>
);

export const MenuIcon = (props: Props) => (
  <Icon {...props}>
    <path d="M2 5h12M2 11h12" />
  </Icon>
);

export const ChevronIcon = (props: Props) => (
  <Icon {...props}>
    <path d="m4.5 6.25 3.5 3.5 3.5-3.5" />
  </Icon>
);

export const ArrowIcon = (props: Props) => (
  <Icon {...props}>
    <path d="M2.5 8h10.25M8.75 4l4 4-4 4" />
  </Icon>
);

/** To another site: the filing on sec.gov, the code on GitHub. */
export const OutIcon = (props: Props) => (
  <Icon {...props}>
    <path d="M5 11 11.25 4.75M6 4.25h5.75V10" />
  </Icon>
);

/** A large part over two small ones. */
export const DashboardIcon = (props: Props) => (
  <Icon {...props}>
    <path d="M2.5 3.5a1 1 0 0 1 1-1h9a1 1 0 0 1 1 1v4h-11zM2.5 10v2.5a1 1 0 0 0 1 1h3V10zM9 10v3.5h3.5a1 1 0 0 0 1-1V10z" />
  </Icon>
);

export const HomeIcon = (props: Props) => (
  <Icon {...props}>
    <path d="M2.75 6.75 8 2.5l5.25 4.25v6a.75.75 0 0 1-.75.75h-9a.75.75 0 0 1-.75-.75zM6.25 13.5V9h3.5v4.5" />
  </Icon>
);

/** Two braces: a file with data. */
export const BracesIcon = (props: Props) => (
  <Icon {...props}>
    <path d="M6 2.75H5.25a1.5 1.5 0 0 0-1.5 1.5v2c0 1-.5 1.75-1.5 1.75 1 0 1.5.75 1.5 1.75v2a1.5 1.5 0 0 0 1.5 1.5H6M10 2.75h.75a1.5 1.5 0 0 1 1.5 1.5v2c0 1 .5 1.75 1.5 1.75-1 0-1.5.75-1.5 1.75v2a1.5 1.5 0 0 1-1.5 1.5H10" />
  </Icon>
);

export const InfoIcon = (props: Props) => (
  <Icon {...props}>
    <path d="M8 13.75a5.75 5.75 0 1 0 0-11.5 5.75 5.75 0 0 0 0 11.5ZM8 7.25V11M8 5v.25" />
  </Icon>
);

export const DownloadIcon = (props: Props) => (
  <Icon {...props}>
    <path d="M8 2v8M4.75 7 8 10.25 11.25 7M2.5 13.25h11" />
  </Icon>
);

export const CopyIcon = (props: Props) => (
  <Icon {...props}>
    <path d="M5.75 5.75h7.5v7.5h-7.5z" />
    <path d="M10.25 5.75v-3h-7.5v7.5h3" />
  </Icon>
);

export const CheckIcon = (props: Props) => (
  <Icon {...props}>
    <path d="m3 8.5 3.25 3.25L13 5" pathLength="1" />
  </Icon>
);

export const SunIcon = (props: Props) => (
  <Icon {...props}>
    <circle cx="8" cy="8" r="2.75" />
    <path d="M8 1v1.75M8 13.25V15M1 8h1.75M13.25 8H15M3.05 3.05l1.25 1.25M11.7 11.7l1.25 1.25M12.95 3.05 11.7 4.3M4.3 11.7l-1.25 1.25" />
  </Icon>
);

export const MoonIcon = (props: Props) => (
  <Icon {...props}>
    <path d="M13.25 9.6A5.75 5.75 0 1 1 6.4 2.75a4.6 4.6 0 0 0 6.85 6.85Z" />
  </Icon>
);

export const CompaniesIcon = (props: Props) => (
  <Icon {...props}>
    <path d="M2 4h12M2 8h12M2 12h12" />
    <path d="M2 8h12" strokeWidth="3" />
  </Icon>
);

export const FilingsIcon = (props: Props) => (
  <Icon {...props}>
    <path d="M3.25 1.75h9.5v12.5h-9.5z" />
    <path d="M5.75 5h4.5M5.75 8h4.5M5.75 11h2.5" />
  </Icon>
);

/** The figures of a company: rows of a table with one value marked. */
export const FiguresIcon = (props: Props) => (
  <Icon {...props}>
    <path d="M1.75 2.75h12.5v10.5H1.75zM1.75 6.25h12.5M6.25 6.25v7" />
    <path d="M8.5 9.75h3.5" />
  </Icon>
);

export const PauseIcon = (props: Props) => (
  <Icon {...props}>
    <path d="M5.5 3.25v9.5M10.5 3.25v9.5" strokeWidth="2" />
  </Icon>
);

export const PlayIcon = (props: Props) => (
  <Icon {...props}>
    <path d="M4.75 2.9v10.2L13 8z" strokeLinejoin="round" />
  </Icon>
);

export const LargerIcon = (props: Props) => (
  <Icon {...props}>
    <path d="M9.5 2.75h3.75V6.5M13 3 9.25 6.75M6.5 13.25H2.75V9.5M3 13l3.75-3.75" />
  </Icon>
);

/** A window with its pane. In the switch of the sidebar the pane is as wide or as narrow as the sidebar (globals.css). */
export const SidebarIcon = (props: Props) => (
  <Icon {...props}>
    <rect x="1.75" y="2.75" width="12.5" height="10.5" rx="3" />
    <rect className="icon-pane" x="3.75" y="4.75" width="3" height="6.5" rx="1" fill="currentColor" stroke="none" />
  </Icon>
);

export const CodeIcon = (props: Props) => (
  <Icon {...props}>
    <path d="m4.75 4.5-3.5 3.5 3.5 3.5M11.25 4.5l3.5 3.5-3.5 3.5M9.25 3 6.75 13" />
  </Icon>
);

export const CompareIcon = (props: Props) => (
  <Icon {...props}>
    <path d="M1.75 12.25 5.5 8.5l3 2 5.75-6.75" />
    <path d="M1.75 7.5 6 5.25l3.5 1.5 4.75-1" opacity=".5" />
  </Icon>
);
