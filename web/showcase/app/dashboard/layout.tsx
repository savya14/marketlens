import { NavLinks } from "@/components/nav-links";
import { Page } from "@/components/page";
import { SidebarSwitch } from "@/components/sidebar";
import { getCompanies } from "@/lib/api/server";

import { PLACES } from "../../components/places";

/** The frame of the app: a sidebar with the places and the sectors. On a small screen the menu of the bar has them. */
export default async function DashboardLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const companies = (await getCompanies()).map(({ ticker, name, sector }) => ({ ticker, name, sector }));
  return (
    <Page className="flex-1 lg:flex">
      <aside
        aria-label="Sidebar"
        className="sticky top-(--bar) flex h-[calc(100dvh-var(--bar))] w-64 shrink-0 flex-col border-r border-line bg-band max-lg:hidden low:static narrow:w-14 print:hidden"
      >
        <NavLinks
          places={PLACES}
          companies={companies}
          className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-2 pt-4 pb-4 narrow:pt-2"
        />
        <div className="border-t border-line p-2 noscript:hidden">
          <SidebarSwitch />
        </div>
      </aside>
      <main id="content" tabIndex={-1} className="min-w-0 flex-1 px-4 pt-7 pb-20 outline-none sm:px-6 lg:px-8">
        <div className="@container/main mx-auto max-w-app">{children}</div>
      </main>
    </Page>
  );
}
