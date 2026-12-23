import { getCompanies } from "@/lib/api/server";

import { ShowcaseHeader } from "../../components/showcase-header";

/** The pages of the product: the bar, and the width of the app. The start page has its own beginning. */
export default async function PagesLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <>
      <ShowcaseHeader companies={await getCompanies()} />
      <main
        id="content"
        tabIndex={-1}
        className="mx-auto w-full max-w-app flex-1 px-4 pt-8 pb-20 outline-none sm:px-6 lg:px-8"
      >
        {children}
      </main>
    </>
  );
}
