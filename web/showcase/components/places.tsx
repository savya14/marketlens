import {
  CodeIcon,
  CompaniesIcon,
  CompareIcon,
  DashboardIcon,
  DownloadIcon,
  FiguresIcon,
  HomeIcon,
  InfoIcon,
} from "@/components/icons";
import type { Places } from "@/components/nav-links";
import { ALL_METRICS } from "@/lib/metrics";

/** Where one can go on this site. */
export const PLACES: Places = {
  home: { href: "/", label: "Home", icon: <HomeIcon /> },
  groups: [
    {
      name: "Start here",
      places: [
        { href: "/dashboard", label: "Dashboard", icon: <DashboardIcon /> },
        { href: "/compare", label: "Compare", icon: <CompareIcon /> },
        { href: "/companies", label: "Companies", icon: <CompaniesIcon />, counts: true },
        { href: "/metrics", label: "Metrics", icon: <FiguresIcon />, count: ALL_METRICS.length },
      ],
    },
    {
      name: "Behind it",
      places: [
        { href: "/how-it-is-built", label: "How it is built", icon: <CodeIcon /> },
        { href: "/about", label: "About", icon: <InfoIcon /> },
        { href: "/#install", label: "Install", icon: <DownloadIcon /> },
      ],
    },
  ],
  list: "/dashboard",
  sectorPages: true,
};
