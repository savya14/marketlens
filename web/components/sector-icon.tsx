import { Icon } from "@/components/icons";

/** A drawing for each sector of the universe (config/universe.yaml), in the style of the other icons. */
const DRAWINGS: Record<string, string> = {
  "Communication Services":
    "M8 7a1 1 0 1 0 0 2 1 1 0 0 0 0-2ZM5.4 5.4a3.7 3.7 0 0 0 0 5.2M10.6 5.4a3.7 3.7 0 0 1 0 5.2M3.2 3.2a6.8 6.8 0 0 0 0 9.6M12.8 3.2a6.8 6.8 0 0 1 0 9.6",
  "Consumer Discretionary": "M3 5.25h10l.75 8.5H2.25zM5.5 7.5V4.75a2.5 2.5 0 0 1 5 0V7.5",
  "Consumer Staples": "M1.75 6.75h12.5l-1.5 7h-9.5zM4.75 6.75l2-4.5M11.25 6.75l-2-4.5",
  Energy: "M8 1.75c2.5 3 4.5 5.1 4.5 7.75a4.5 4.5 0 0 1-9 0C3.5 6.85 5.5 4.75 8 1.75Z",
  Financials: "M1.75 6 8 2.25 14.25 6zM3.75 6v5.5M6.6 6v5.5M9.4 6v5.5M12.25 6v5.5M1.75 13.5h12.5",
  "Health Care": "M5.75 2.25h4.5v3.5h3.5v4.5h-3.5v3.5h-4.5v-3.5h-3.5v-4.5h3.5z",
  Industrials: "M1.75 13.75V6.5l4 2.75V6.5l4 2.75v-7h4.5v11.5z",
  "Information Technology":
    "M4.25 4.25h7.5v7.5h-7.5zM6.25 1.75v2.5M9.75 1.75v2.5M6.25 11.75v2.5M9.75 11.75v2.5M1.75 6.25h2.5M1.75 9.75h2.5M11.75 6.25h2.5M11.75 9.75h2.5",
  Materials: "M8 1.9 14.25 5 8 8.1 1.75 5zM1.75 8 8 11.1 14.25 8M1.75 11 8 14.1 14.25 11",
  "Real Estate": "M3.25 14.25V1.75h9.5v12.5M1.5 14.25h13M6 5h1.25M8.75 5H10M6 8h1.25M8.75 8H10M6.75 14v-3h2.5v3",
  Utilities: "M9 1.75 3.5 9.25h4L7 14.25l5.5-7.5h-4z",
};
const OTHER = "M2.75 2.75h10.5v10.5H2.75z";

export function SectorIcon({ sector, className }: { sector: string | null; className?: string }) {
  return (
    <Icon className={className} strokeWidth="1.25">
      <path d={DRAWINGS[sector ?? ""] ?? OTHER} />
    </Icon>
  );
}
