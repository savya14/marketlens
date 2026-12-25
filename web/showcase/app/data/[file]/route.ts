import { getCompanies } from "@/lib/api/server";

import { fileOf } from "../../../lib/explorer";

/** One small file for each company, /data/NVDA.json: the browser loads it when it needs that company. */
export const dynamic = "force-static";
export const dynamicParams = false;

const ENDING = ".json";

export async function generateStaticParams() {
  return (await getCompanies()).map(({ ticker }) => ({ file: ticker + ENDING }));
}

export async function GET(_: Request, { params }: { params: Promise<{ file: string }> }) {
  const { file } = await params;
  return Response.json(await fileOf(file.slice(0, -ENDING.length)));
}
