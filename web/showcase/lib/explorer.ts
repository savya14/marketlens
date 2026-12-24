import { itemName, itemNumber } from "@/lib/items";
import { paragraphsOf } from "@/lib/paragraphs";

import { dataOf, sectionHref, wholeSection } from "./demo";
import type { EntryData, EntrySection } from "./entry";

/** Enough to fill the window; the rest is one click away. */
const ENOUGH = 900;

/**
 * The beginning of a section: whole lines, without the title that the window shows itself. The last one is
 * cut at a word, and says so.
 */
export function beginningOf(lines: string[], number: string, enough = ENOUGH): string[] {
  const text = lines.map((line) => line.trim()).filter(Boolean);
  const from = text[0]?.toLowerCase().startsWith(number.toLowerCase()) ? 1 : 0;
  const taken: string[] = [];
  let room = enough;
  for (const line of text.slice(from)) {
    if (line.length > room) {
      const cut = line.slice(0, room).lastIndexOf(" ");
      if (cut > 40) taken.push(`${line.slice(0, cut).replace(/[\s,;:.]+$/, "")} …`);
      break;
    }
    taken.push(line);
    room -= line.length;
  }
  return taken;
}

/** The data file of a company: everything about it, and how the sections of its annual report begin. */
export async function fileOf(ticker: string) {
  const data = await dataOf(ticker);
  const annual = data.reports.find(({ form_type }) => form_type === "10-K");
  const beginnings = await Promise.all(
    (annual?.sections ?? []).map(async (section): Promise<EntrySection> => {
      const { item_code: code, char_count: characters } = section;
      const number = itemNumber(code);
      const lines = annual ? paragraphsOf(await wholeSection(annual.accession_no, code)) : [];
      return {
        code,
        number,
        name: itemName(code),
        href: annual ? sectionHref(annual, section) : "",
        characters,
        lines: beginningOf(lines, number),
      };
    }),
  );
  return { ...data, beginnings } satisfies EntryData;
}
