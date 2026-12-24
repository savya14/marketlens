import { CheckIcon, CodeIcon, FiguresIcon, FilingsIcon } from "@/components/icons";
import { FinancialsTable } from "@/components/financials-table";
import { ReceiptBody } from "@/components/receipt-body";
import { ALONE, TextLink } from "@/components/text-link";
import type { Schemas } from "@/lib/api/client";
import { companyName } from "@/lib/company-names";
import { formatCount } from "@/lib/format";
import { inFormOrder, itemName, itemNumber, whyNoText } from "@/lib/items";
import { linesOf } from "@/lib/lines";
import { receiptOf } from "@/lib/receipt";
import { cn } from "@/lib/utils";

import { jsonLines } from "../lib/json";
import type { Excerpt, Story } from "../lib/story";
import { Desk, type Paper } from "./desk";
import { Section, SectionHead } from "./section";
import { SquareLink } from "./square-link";

type Report = Schemas["FilingDetail"];
type Value = Schemas["MetricValue"];

/** The rows and the years of the table in the last paper. */
const ROWS = ["revenue", "net_income"];
const YEARS = 3;

/** One report four times: its words, one of its figures, what was checked, and the page it ends up on. */
export function Inside({
  story: { company, annual, metrics, revenue, excerpt },
  reports,
}: {
  story: Story;
  reports: ReadonlySet<string>;
}) {
  const states = annual?.item_statuses;
  if (!annual || !states || !revenue || !excerpt) return null;
  const name = companyName(company.ticker, company.name);
  const here = metrics.flatMap(({ values }) =>
    values.filter(({ source_accession }) => source_accession === annual.accession_no),
  );
  const items = inFormOrder(Object.keys(states));
  const found = items.filter((item) => states[item]?.status === "found");
  const papers: Paper[] = [
    {
      name: "text",
      icon: <FilingsIcon />,
      title: "The text",
      count: `${annual.sections.length} sections`,
      file: annual.sec_url.split("/").pop() ?? "",
      about: `Risk factors, word for word, as ${name} filed them.`,
      content: <Text excerpt={excerpt} />,
    },
    {
      name: "figure",
      icon: <CodeIcon />,
      title: "The figure",
      count: `${here.length} values`,
      file: `/v1/companies/${company.ticker}/financials`,
      about: "One value as our API returns it. The last lines say where it comes from.",
      content: <Figure value={revenue} />,
    },
    {
      name: "check",
      icon: <CheckIcon />,
      title: "The check",
      count: `${found.length} of ${items.length}`,
      file: `/v1/filings/${annual.accession_no}`,
      about: "What was looked for in this report, how it was found, and how sure that is.",
      content: (
        <>
          <Check report={annual} items={items} />
          <Concepts metrics={metrics} from={annual.accession_no} />
        </>
      ),
    },
    {
      name: "page",
      icon: <FiguresIcon />,
      title: "The page",
      count: `${metrics.length} metrics`,
      file: `/companies/${company.ticker}`,
      about: "The same value on the page of the company, with its receipt.",
      content: <Page metrics={metrics} value={revenue} company={name} reports={reports} />,
    },
  ];
  return (
    <Section id="inside">
      <SectionHead id="inside" lines={[`${name}’s report,`, "taken apart"]}>
        What MarketLens takes from one annual report, here the {annual.form_type} for fiscal {annual.fiscal_year}: its
        text, its figures, what was checked, and the page they end up on.
      </SectionHead>
      <SquareLink href={`/filings/${annual.accession_no}`} className="mt-7">
        Read this report
      </SquareLink>
      <Desk papers={papers} />
    </Section>
  );
}

function Text({ excerpt: { lines, href, characters } }: { excerpt: Excerpt }) {
  const kinds = linesOf(lines);
  return (
    <div className="space-y-3.5 text-lead/7">
      {lines.map((line, at) => (
        <p key={at} className={cn(kinds[at] === "title" && "font-semibold")}>
          {line}
        </p>
      ))}
      <p className="font-sans text-sm">
        <TextLink href={href} className={ALONE}>
          Read all {formatCount(characters)} characters
        </TextLink>
      </p>
    </div>
  );
}

const COLOURS = {
  key: "text-film",
  text: "text-ink",
  number: "text-note",
  word: "text-note",
  mark: "text-ink-3",
};

function Figure({ value }: { value: Value }) {
  return (
    <pre className="font-mono text-micro/5.5 whitespace-pre-wrap">
      <code>
        {jsonLines(value).map((line, at) => (
          <span key={at} className="relative block pl-12 -indent-4 wrap-anywhere">
            <span aria-hidden className="absolute left-0 w-5 text-right indent-0 text-ink-3">
              {at + 1}
            </span>
            {line.map(({ kind, text }, index) => (
              <span key={index} className={COLOURS[kind]}>
                {text}
              </span>
            ))}
          </span>
        ))}
      </code>
    </pre>
  );
}

const METHODS = {
  heading: "By its heading",
  section_title: "By its title",
  llm_assisted: "With a language model",
};

function Check({ report, items }: { report: Report; items: string[] }) {
  return (
    <ul>
      {items.map((item) => {
        const state = report.item_statuses?.[item];
        const section = report.sections.find(({ item_code }) => item_code === item);
        if (!state) return null;
        return (
          <li key={item} className="paper-check">
            <span
              className={cn(
                "grid size-6 place-items-center rounded-full",
                section ? "bg-film-soft text-film" : "bg-well text-ink-2",
              )}
            >
              {section ? <CheckIcon className="size-3.5" /> : <span className="h-px w-2.5 bg-current" />}
            </span>
            <div className="min-w-0">
              <p className="text-sm font-medium">
                {itemNumber(item)} <span className="font-normal text-ink-2">{itemName(item)}</span>
              </p>
              <p className="text-caption text-ink-2">
                {section
                  ? `${METHODS[section.parse_method]}, ${formatCount(section.char_count)} characters`
                  : whyNoText(item, state)}
              </p>
            </div>
            {section && <Sure share={section.parse_confidence} />}
          </li>
        );
      })}
    </ul>
  );
}

/** Which of its figures are on the page of the company, and under which name the company filed them. */
function Concepts({ metrics, from }: { metrics: Schemas["MetricSeries"][]; from: string }) {
  const taken = metrics.flatMap(({ metric, label, values }) => {
    const value = values.find(({ source_accession }) => source_accession === from);
    return value ? { metric, label, value } : [];
  });
  return (
    <>
      <h4 className="mt-3 border-t border-line pt-4 text-caption text-ink-2">
        Its figures, and the name in the filing that each was taken from
      </h4>
      <dl className="mt-2 grid grid-cols-[auto_minmax(0,1fr)] gap-x-6 text-caption max-sm:grid-cols-2 max-sm:gap-x-4">
        {taken.map(({ metric, label, value }) => (
          <div key={metric} className="col-span-full grid grid-cols-subgrid items-baseline py-1">
            <dt>{label}</dt>
            <dd className="text-right wrap-anywhere text-ink-2">{value.source_concept}</dd>
          </div>
        ))}
      </dl>
    </>
  );
}

/** How sure the parser is, in tenths. */
function Sure({ share }: { share: number }) {
  return (
    <p className="ml-auto flex items-center gap-2.5 text-caption tabular-nums">
      <span className="sr-only">Confidence</span>
      <span aria-hidden className="flex gap-0.5">
        {Array.from({ length: 10 }, (_, at) => (
          <span
            key={at}
            className={cn("h-3 w-1 rounded-[1px]", at < Math.round(share * 10) ? "bg-film" : "bg-line")}
          />
        ))}
      </span>
      {share.toFixed(1)}
    </p>
  );
}

function Page({
  metrics,
  value,
  company,
  reports,
}: {
  metrics: Schemas["MetricSeries"][];
  value: Value;
  company: string;
  reports: ReadonlySet<string>;
}) {
  const rows = metrics
    .filter(({ metric }) => ROWS.includes(metric))
    .map((metric) => ({
      ...metric,
      values: metric.values.filter(({ fiscal_year }) => fiscal_year > value.fiscal_year - YEARS),
    }));
  const label = rows.find(({ values }) => values.includes(value))?.label ?? "";
  const here = reports.has(value.source_accession) ? `/filings/${value.source_accession}` : undefined;
  return (
    <div className="paper-page">
      <FinancialsTable metrics={rows} reports={reports} company={company} />
      <div
        role="group"
        aria-label="The receipt of this value"
        // Under the value and not under the name of its row, where there is room for that.
        className="mt-5 ml-[clamp(0px,100%-23rem,8rem)] max-w-92 rounded-window bg-card p-3.5 shadow-float"
      >
        <ReceiptBody receipt={receiptOf({ label, value, company, here })} />
      </div>
    </div>
  );
}
