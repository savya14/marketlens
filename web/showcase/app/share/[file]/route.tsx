import { readFile } from "node:fs/promises";
import path from "node:path";

import { ImageResponse } from "next/og";
import sharp from "sharp"; // It comes with Next.

import { MARK } from "@/components/mark";
import { getCompanies, getFinancials } from "@/lib/api/server";
import { companyName } from "@/lib/company-names";
import { newestValue } from "@/lib/compare";
import { formatRounded } from "@/lib/format";

/** The picture that a link to a company shows elsewhere: /share/NVDA.jpg. The site has its own, opengraph-image.jpg. */
export const dynamic = "force-static";
export const dynamicParams = false;

const ENDING = ".jpg";
const SIZE = { width: 1200, height: 630 };
const FILM = path.join(process.cwd(), "showcase", "film");
const INK = "#2a3fb8";

export async function generateStaticParams() {
  return (await getCompanies()).map(({ ticker }) => ({ file: ticker + ENDING }));
}

/** The film of the start page, cut to the size of the picture; once for all companies. */
let film: Promise<Buffer> | undefined;
const filmOnce = () =>
  (film ??= sharp(path.join(FILM, "desktop-light.avif"))
    .resize({ ...SIZE, fit: "cover", position: "top" })
    .modulate({ brightness: 0.82 })
    .png()
    .toBuffer());

export async function GET(_: Request, { params }: { params: Promise<{ file: string }> }) {
  const ticker = (await params).file.slice(0, -ENDING.length);
  const [display, text, companies, { metrics }] = await Promise.all([
    readFile(path.join(FILM, "cal-sans.ttf")),
    readFile(path.join(FILM, "figtree-500.ttf")),
    getCompanies(),
    getFinancials(ticker, "annual"),
  ]);
  const name = companyName(ticker, companies.find((company) => company.ticker === ticker)?.name);
  const revenue = newestValue(metrics, "revenue");
  const words = new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          padding: "50px 64px 54px",
          color: "#ffffff",
          fontFamily: "Figtree",
          fontSize: 32,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
          <svg width="42" height="42" viewBox="0 0 16 16">
            <path d={MARK.frame} fill="#ffffff" />
            <path d={MARK.bright} fill={INK} />
            <path d={MARK.dim} fill={INK} opacity="0.5" />
          </svg>
          <span style={{ fontFamily: "Cal Sans", fontSize: 36 }}>marketlens</span>
        </div>
        <div style={{ display: "flex", flexDirection: "column" }}>
          <span style={{ fontFamily: "Cal Sans", fontSize: name.length > 20 ? 84 : 112, lineHeight: 1 }}>{name}</span>
          {revenue && (
            <div style={{ display: "flex", alignItems: "center", gap: 30, marginTop: 40 }}>
              <span
                style={{ padding: "12px 30px 16px", borderRadius: 20, background: "#ffffff", color: INK, fontSize: 72 }}
              >
                {formatRounded(revenue.value, revenue.unit)}
              </span>
              <span style={{ fontSize: 36 }}>{`Revenue, fiscal ${revenue.fiscal_year}`}</span>
            </div>
          )}
        </div>
        <div style={{ display: "flex", justifyContent: "space-between" }}>
          <span>Every number with its filing</span>
          <span>{ticker}</span>
        </div>
      </div>
    ),
    {
      ...SIZE,
      fonts: [
        { name: "Cal Sans", data: display, style: "normal", weight: 400 },
        { name: "Figtree", data: text, style: "normal", weight: 500 },
      ],
    },
  );
  const picture = await sharp(await filmOnce())
    .composite([{ input: Buffer.from(await words.arrayBuffer()) }])
    .jpeg({ quality: 80, mozjpeg: true })
    .toBuffer();
  return new Response(new Uint8Array(picture), { headers: { "content-type": "image/jpeg" } });
}
