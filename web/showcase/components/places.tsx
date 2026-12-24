import { CodeIcon, CompaniesIcon, DashboardIcon, FilingsIcon, InfoIcon, DownloadIcon } from "@/components/icons";
import type { Places } from "@/components/nav-links";

/** Where one can go on this site. */
export const PLACES: Places = {
  main: [
    { href: "/dashboard", label: "Dashboard", icon: <DashboardIcon />, within: ["/compare"] },
    { href: "/companies", label: "Companies", icon: <CompaniesIcon />, counts: true },
  ],
  more: [
    { href: "/#gaps", label: "Known mistakes", icon: <FilingsIcon /> },
    { href: "/how-it-is-built", label: "How it is built", icon: <CodeIcon /> },
    { href: "/about", label: "About", icon: <InfoIcon /> },
    { href: "/#install", label: "Install", icon: <DownloadIcon /> },
  ],
  list: "/dashboard",
};
