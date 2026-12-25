import { useEffect, useState } from "react";

import { LEAVE } from "@/lib/motion";

/** What was in a list until a moment ago, so that it can fade while the rest moves on. */
export function useLeaving<T>(items: T[], nameOf: (item: T) => string, after: number = LEAVE.duration): T[] {
  const [before, setBefore] = useState(items);
  const [left, setLeft] = useState<T[]>([]);
  const names = items.map(nameOf);
  if (before.map(nameOf).join() !== names.join()) {
    // A change that React sees in the same render, so nothing is ever shown twice or not at all.
    setBefore(items);
    setLeft([...left, ...before].filter((item, at, all) => {
      const name = nameOf(item);
      return !names.includes(name) && all.findIndex((other) => nameOf(other) === name) === at;
    }));
  }
  useEffect(() => {
    if (left.length === 0) return;
    const timer = setTimeout(() => setLeft([]), after);
    return () => clearTimeout(timer);
  }, [left, after]);
  return left;
}
