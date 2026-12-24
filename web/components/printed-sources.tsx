import type { Schemas } from "@/lib/api/client";
import { sourcesOf } from "@/lib/receipt";

/** Only on paper, where no number can be opened: the filings behind the values above, with their addresses. */
export function PrintedSources({ metrics }: { metrics: Schemas["MetricSeries"][] }) {
  const sources = sourcesOf(metrics.flatMap(({ values }) => values));
  if (sources.length === 0) return null;
  return (
    <section className="mt-6 hidden text-caption print:block">
      <h2 className="font-semibold">Where these numbers come from</h2>
      <ul className="mt-1 space-y-1">
        {sources.map(({ accession, url, periods }) => (
          <li key={accession} className="wrap-anywhere">
            {periods.join(", ")}: {accession}, {url}
          </li>
        ))}
      </ul>
    </section>
  );
}
