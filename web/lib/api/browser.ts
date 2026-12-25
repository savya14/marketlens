import { type Body, type PublicPath, readAnswer, type Request, requestPath } from "./client";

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
