import { readFile } from "node:fs/promises";
import path from "node:path";

import { getCompanies } from "@/lib/api/server";
import { KEY_METRICS } from "@/lib/company";
import { inSectors } from "@/lib/search";

import { rowsOf } from "../../../lib/demo";
import { Font } from "../../../lib/pdf";
import { reportName, writeReport } from "../../../lib/report";

/** The reports to download: /report/marketlens-report.pdf, and one for each sector. */
export const dynamic = "force-static";
export const dynamicParams = false;

const FILM = path.join(process.cwd(), "showcase", "film");

/** All companies, and each sector. */
const subjects = async (): Promise<(string | undefined)[]> => [
  undefined,
  ...inSectors(await getCompanies()).flatMap(({ sector }) => sector ?? []),
];

export async function generateStaticParams() {
  return (await subjects()).map((sector) => ({ file: reportName(sector) }));
}

export async function GET(_: Request, { params }: { params: Promise<{ file: string }> }) {
  const { file } = await params;
  const [all, rows, display, text] = await Promise.all([
    subjects(),
    rowsOf(KEY_METRICS),
    readFile(path.join(FILM, "cal-sans.ttf")),
    readFile(path.join(FILM, "figtree-500.ttf")),
  ]);
  const sector = all.find((each) => reportName(each) === file);
  const report = writeReport(
    {
      sector,
      rows: sector === undefined ? rows : rows.filter((row) => row.sector === sector),
      metrics: KEY_METRICS,
      checked: process.env.SHOWCASE_REFRESHED,
    },
    { display: new Font("CalSans", display, 60), text: new Font("Figtree", text) },
  );
  return new Response(new Uint8Array(report), { headers: { "content-type": "application/pdf" } });
}
