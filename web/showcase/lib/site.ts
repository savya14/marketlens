import type { Metadata } from "next";

import { REPOSITORY } from "@/lib/links";

/** The host of the site, and the folder that it lies in there. Next adds the folder to links, and only to those. */
export const HOST = "https://savya14.github.io";
export const FOLDER = "/marketlens";

/** The data files of the companies (app/data/), as the browser asks for them. */
export const FILES = `${FOLDER}/data`;

/** The exact address of a page: "/companies/NVDA" has a slash at its end on GitHub Pages. */
export const addressOf = (path: string): string => `${HOST}${FOLDER}${path === "/" ? "" : path}/`;

/** What a page says about itself to a search engine and to a site that shows a link to it. */
export function described({
  path,
  title,
  description,
  image,
}: {
  path: string;
  title: string;
  description: string;
  /** The path of a picture of its own; without it the page has the one of the site. */
  image?: { path: string; alt: string };
}): Metadata {
  const url = addressOf(path);
  return {
    title,
    description,
    alternates: { canonical: url },
    openGraph: {
      title,
      description,
      url,
      siteName: "MarketLens",
      type: "website",
      locale: "en_US",
      images: image
        ? [{ url: `${HOST}${FOLDER}${image.path}`, width: 1200, height: 630, alt: image.alt }]
        : [{ url: `${HOST}${FOLDER}/opengraph-image.jpg`, width: 1200, height: 630, alt: "MarketLens" }],
    },
  };
}

/** A new issue on GitHub that already says which page and which company it is about. */
export function reportUrl(path: string, company?: string): string {
  const lines = [
    `Page: ${addressOf(path)}`,
    ...(company === undefined ? [] : [`Company: ${company}`]),
    "",
    "What is wrong, and what should it be?",
    "",
  ];
  const query = new URLSearchParams({
    title: company === undefined ? "Mistake on the site" : `Mistake in the data of ${company}`,
    body: lines.join("\n"),
  });
  return `${REPOSITORY}/issues/new?${query}`;
}
