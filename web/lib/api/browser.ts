import { ApiError, type Body, type PublicPath, readAnswer, type Request, requestPath } from "./client";

/**
 * GET a public route from the browser, on the page's own origin: Caddy sends /v1 to the API, and
 * `next dev` does the same (next.config.ts). Each visitor has their own rate limit here.
 */
export async function browserGet<P extends PublicPath>(
  route: P,
  request: Request<P>,
  signal?: AbortSignal,
): Promise<Body<P>> {
  const response = await fetch(requestPath(route, request), {
    headers: { Accept: "application/json" },
    signal,
  });
  return readAnswer<P>(response);
}

/** What went wrong, for the visitor, with what to do next. */
export function explain(error: unknown): string {
  if (error instanceof ApiError && error.status === 429) {
    const wait = error.retryAfter === null ? "a moment" : `${error.retryAfter} s`;
    return `Too many requests from your address. Try again in ${wait}.`;
  }
  return "The data service did not answer as expected. Try again.";
}
