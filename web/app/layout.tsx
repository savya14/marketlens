import type { Metadata } from "next";

import "./globals.css";

export const metadata: Metadata = {
  title: "MarketLens",
  description: "SEC filings and financials of 50 US companies",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
