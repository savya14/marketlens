import { getCompanies } from "@/lib/api/server";

import { ShowcaseHeader } from "../../components/showcase-header";

/** The pages of the product, under the bar. The start page has its own beginning. */
export default async function PagesLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <>
      <ShowcaseHeader companies={await getCompanies()} />
      <main
        id="content"
        tabIndex={-1}
        className="flex-1 px-(--gutter) pt-7 pb-20 outline-none"
      >
        {/* The shared parts fit themselves to this width, as in the app. */}
        <div className="@container/main mx-auto max-w-app">{children}</div>
      </main>
    </>
  );
}
