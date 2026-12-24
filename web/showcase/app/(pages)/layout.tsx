import { Frame } from "../../components/frame";

/** One frame for all of them, so that the sidebar stays while the pages change. */
export default function PagesLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <Frame>{children}</Frame>;
}
