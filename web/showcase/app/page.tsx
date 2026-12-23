import { getCompanies } from "@/lib/api/server";

import { Hero } from "../components/hero";
import { ShowcaseHeader } from "../components/showcase-header";
import { story } from "../lib/story";

export default async function StartPage() {
  const [companies, told] = await Promise.all([getCompanies(), story()]);
  return (
    <>
      <ShowcaseHeader onFilm />
      <main id="content" tabIndex={-1} className="flex-1 outline-none">
        <Hero companies={companies} story={told} />
      </main>
    </>
  );
}
