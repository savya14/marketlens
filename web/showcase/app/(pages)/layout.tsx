import { Page } from "@/components/page";

/** The pages of the product, under the bar. The start page and the dashboard have frames of their own. */
export default function PagesLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <Page as="main" id="content" tabIndex={-1} className="flex-1 px-(--gutter) pt-7 pb-20 outline-none">
      {/* The shared parts fit themselves to this width, as in the app. */}
      <div className="@container/main mx-auto max-w-app">{children}</div>
    </Page>
  );
}
