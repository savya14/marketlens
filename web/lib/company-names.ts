/**
 * How people call the companies of config/universe.yaml. The SEC's names are often in capitals and with a legal
 * form; these are for reading, and `also` holds products and former names that people look for. A name is only here
 * while it belongs to the company: Conoco, for one, is now a brand of Phillips 66.
 */
type Names = { name: string; also?: string[] };

export const COMPANY_NAMES: Readonly<Record<string, Names>> = {
  NVDA: { name: "NVIDIA", also: ["GeForce"] },
  AAPL: { name: "Apple", also: ["iPhone"] },
  MSFT: { name: "Microsoft", also: ["Windows", "Xbox", "LinkedIn", "GitHub", "Azure"] },
  AVGO: { name: "Broadcom", also: ["VMware"] },
  MU: { name: "Micron", also: ["Micron Technology"] },
  AMD: { name: "AMD", also: ["Advanced Micro Devices", "Ryzen"] },
  INTC: { name: "Intel" },
  PLTR: { name: "Palantir" },
  CSCO: { name: "Cisco", also: ["Webex", "Splunk"] },
  LRCX: { name: "Lam Research", also: ["Lam"] },
  "BRK-B": { name: "Berkshire Hathaway", also: ["BRK.B", "Geico"] },
  JPM: { name: "JPMorgan Chase", also: ["JP Morgan", "Chase"] },
  V: { name: "Visa" },
  MA: { name: "Mastercard" },
  BAC: { name: "Bank of America", also: ["BofA", "Merrill"] },
  MS: { name: "Morgan Stanley" },
  GS: { name: "Goldman Sachs", also: ["Goldman"] },
  LLY: { name: "Eli Lilly", also: ["Lilly"] },
  JNJ: { name: "Johnson & Johnson", also: ["J&J"] },
  ABBV: { name: "AbbVie" },
  MRK: { name: "Merck", also: ["MSD"] },
  UNH: { name: "UnitedHealth", also: ["UnitedHealthcare", "Optum"] },
  TMO: { name: "Thermo Fisher", also: ["Thermo Fisher Scientific"] },
  AMZN: { name: "Amazon", also: ["AWS", "Whole Foods", "Twitch"] },
  TSLA: { name: "Tesla" },
  HD: { name: "Home Depot" },
  MCD: { name: "McDonald's" },
  TJX: { name: "TJX", also: ["TJ Maxx", "Marshalls", "HomeGoods"] },
  CAT: { name: "Caterpillar" },
  GE: { name: "GE Aerospace", also: ["General Electric"] },
  RTX: { name: "RTX", also: ["Raytheon", "Pratt & Whitney", "Collins Aerospace"] },
  DE: { name: "Deere", also: ["John Deere"] },
  ETN: { name: "Eaton" },
  WMT: { name: "Walmart", also: ["Sam's Club"] },
  COST: { name: "Costco" },
  KO: { name: "Coca-Cola", also: ["Coke"] },
  PG: { name: "Procter & Gamble", also: ["P&G", "Gillette", "Pampers"] },
  PM: { name: "Philip Morris International", also: ["Philip Morris"] },
  GOOGL: { name: "Alphabet", also: ["Google", "YouTube", "Android", "GOOG"] },
  META: { name: "Meta", also: ["Facebook", "Instagram", "WhatsApp"] },
  NFLX: { name: "Netflix" },
  VZ: { name: "Verizon" },
  CVX: { name: "Chevron" },
  COP: { name: "ConocoPhillips" },
  MPC: { name: "Marathon Petroleum", also: ["Marathon"] },
  NEE: { name: "NextEra Energy", also: ["NextEra", "Florida Power & Light"] },
  SO: { name: "Southern Company", also: ["Georgia Power"] },
  LIN: { name: "Linde" },
  NEM: { name: "Newmont" },
  WELL: { name: "Welltower" },
};

/** The name to read: ours, or the SEC's for a company that is new here. */
export function companyName(ticker: string, secName?: string | null): string {
  return COMPANY_NAMES[ticker]?.name ?? secName ?? ticker;
}

/** For the title of a page, "NVIDIA (NVDA)". Some companies are called by their ticker: "AMD" is said once. */
export function nameAndTicker(ticker: string, secName?: string | null): string {
  const name = companyName(ticker, secName);
  return name === ticker ? name : `${name} (${ticker})`;
}
