import type { ReactNode } from "react";

import { Icon } from "@/components/icons";

import type { StepName } from "../lib/pipeline";

/** One small drawing for each step, in the manner of components/icons.tsx. */
const DRAWINGS: Record<StepName, ReactNode> = {
  list: <path d="M2 3.5h12M2 7.5h12M2 11.5h5.5M11.5 9.5v4M9.5 11.5h4" />,
  document: (
    <>
      <path d="M3.25 1.75h9.5v12.5h-9.5z" />
      <path d="M8 4.5v6M5.5 8.25 8 10.75l2.5-2.5" />
    </>
  ),
  sections: <path d="M5.75 2.25h-3v11.5h3M8 4h6M8 8h6M8 12h3.5" />,
  figures: <path d="M5.75 2 4.25 14M11.75 2l-1.5 12M2.25 5.5h12M1.75 10.5h12" />,
  tag: (
    <>
      <path d="M2.25 2.25h5.5l6 6-5.5 5.5-6-6z" />
      <path d="M5 5h1v1H5z" fill="currentColor" stroke="none" />
    </>
  ),
  quarter: (
    <>
      <path d="M2.5 2.5h4.25v4.25H2.5zM9.25 2.5h4.25v4.25H9.25zM2.5 9.25h4.25v4.25H2.5z" />
      <path d="M8.5 8.5h5.75v5.75H8.5z" fill="currentColor" stroke="none" />
    </>
  ),
  restated: <path d="M2.75 8a5.25 5.25 0 1 0 1.7-3.87L2.5 6M2.5 2.25V6h3.75M8 5v3.25l2.25 1.25" />,
  split: <path d="M1.75 6h4v4h-4zM7.25 8h2.5M11 2.25h3.25V5.5H11zM11 10.5h3.25v3.25H11zM9.75 3.9v8.2" />,
  counted: (
    <>
      <path d="M2.25 3.5h11.5v10.25H2.25zM2.25 6.75h11.5M5.25 1.5v3.25M10.75 1.5v3.25" />
      <path d="M9 9h2.5v2.5H9z" fill="currentColor" stroke="none" />
    </>
  ),
  receipt: <path d="M3.25 1.75h9.5v12.5L10.4 12.6 8 14.25 5.6 12.6l-2.35 1.65zM5.75 5h4.5M5.75 8h4.5" />,
};

export function StepIcon({ of }: { of: StepName }) {
  return <Icon>{DRAWINGS[of]}</Icon>;
}
