import { type ComponentProps, ViewTransition } from "react";

/**
 * The content of a page, which leaves and arrives when the page changes. It belongs into each page and not into a
 * layout, because a layout stays. A change on the page itself does not animate it.
 * `data-page` is where lib/travel.ts finds the page as a whole.
 * Where two layouts take turns, each is one too: React animates only the outermost of what comes or goes.
 */
export function Page({ as: Element = "div", ...props }: ComponentProps<"div"> & { as?: "div" | "main" }) {
  return (
    <ViewTransition enter="page comes" exit="page goes" default="none">
      <Element data-page="" {...props} />
    </ViewTransition>
  );
}
