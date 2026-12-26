import { companyName } from "@/lib/company-names";
import { FULL_LOGOS } from "@/lib/logos/full";
import { SYMBOLS } from "@/lib/logos/symbols";
import { cn } from "@/lib/utils";

/**
 * The symbol of a company on a small white tile, the same in both themes: many of them are black. All symbols are one
 * picture, so a list of fifty companies loads one file. A logo that is a short word stands there whole; for a long one
 * the tile has another symbol of the company (SOURCES.md). A company without a symbol has its first letter. Its name
 * always stands beside the tile, so a screen reader does not hear it twice.
 */
export function CompanyTile({ ticker, name, className }: { ticker: string; name?: string | null; className?: string }) {
  const at = SYMBOLS.indexOf(ticker);
  return (
    <span
      aria-hidden
      data-logo={ticker}
      className={cn("logo-tile", at === -1 && "logo-letter", className)}
      style={at === -1 ? undefined : { backgroundPositionX: `${(at / (SYMBOLS.length - 1)) * 100}%` }}
    >
      {at === -1 && <span>{companyName(ticker, name)[0]}</span>}
    </span>
  );
}

/** How much of its tile a whole logo may fill, in pixels. */
const ROOM = { area: 3000, width: 148, height: 34 };

/** The size of a logo with these proportions: all of them look equally large, whether they are a square or a long word. */
export function logoSize(ratio: number): { width: number; height: number } {
  const width = Math.min(Math.sqrt(ROOM.area * ratio), ROOM.width, ROOM.height * ratio);
  return { width: Math.round(width), height: Math.round(width / ratio) };
}

/** The whole logo, for the top of a company's page. */
export function FullLogo({ ticker, className }: { ticker: string; className?: string }) {
  const logo = FULL_LOGOS[ticker];
  if (logo === undefined) return null;
  const size = logoSize(logo.ratio);
  return (
    <span data-logo={ticker} className={cn("logo-plate", className)}>
      {/* eslint-disable-next-line @next/next/no-img-element -- a small file of our own, which needs no other sizes */}
      <img src={logo.src} alt="" {...size} style={{ "--width": size.width } as React.CSSProperties} />
    </span>
  );
}
