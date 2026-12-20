import type { components, paths } from "./schema";

/** The public GET routes. Admin routes are not for the web app. */
export type PublicPath = Exclude<keyof paths & `/v1/${string}`, `/v1/admin/${string}`>;

type Parameters<P extends PublicPath> = paths[P]["get"]["parameters"];
type PathValues<P extends PublicPath> = Parameters<P>["path"];
type Query<P extends PublicPath> = Parameters<P>["query"];

/** What a route needs: the values in its path, if it has any, and its query. */
export type Request<P extends PublicPath> = (PathValues<P> extends object
  ? { path: PathValues<P> }
  : { path?: never }) &
  (undefined extends Query<P> ? { query?: Query<P> } : { query: Query<P> });

export type Body<P extends PublicPath> =
  paths[P]["get"]["responses"][200]["content"]["application/json"];

export type Schemas = components["schemas"];

/** An answer that is not a success. `requestId` finds the request in the API's log. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly detail: string,
    readonly requestId: string | null,
    /** Seconds to wait, on a 429. */
    readonly retryAfter: number | null = null,
  ) {
    super(`API ${status}: ${detail} (request ${requestId ?? "unknown"})`);
    this.name = "ApiError";
  }
}

/** The path and query of a request: `/v1/companies/{ticker}` becomes `/v1/companies/NVDA?...`. */
export function requestPath<P extends PublicPath>(route: P, request: Request<P>): string {
  const values: Record<string, unknown> = request.path ?? {};
  const path = route.replace(/\{(\w+)\}/g, (_, name: string) =>
    encodeURIComponent(String(values[name])),
  );
  const query = new URLSearchParams();
  for (const [name, value] of Object.entries(request.query ?? {})) {
    if (value !== undefined && value !== null) query.set(name, String(value));
  }
  return query.size > 0 ? `${path}?${query}` : path;
}

/** The body of a success, or an `ApiError` made from the problem JSON. */
export async function readAnswer<P extends PublicPath>(response: Response): Promise<Body<P>> {
  if (response.ok) return response.json();
  // A proxy or a crash may answer with something that is not our problem JSON.
  const problem: Partial<Schemas["Problem"]> | null = await response.json().catch(() => null);
  const wait = response.headers.get("Retry-After");
  throw new ApiError(
    response.status,
    problem?.detail ?? response.statusText,
    problem?.request_id ?? null,
    wait !== null && /^\d+$/.test(wait) ? Number(wait) : null,
  );
}
