import type { components, paths } from "./schema";

/** How long a fetched answer is reused, in seconds: the API's own `Cache-Control` on public reads. */
const REVALIDATE_SECONDS = 300;
const TIMEOUT_MS = 10_000;

/** The public GET routes without a path parameter. Admin routes are not for the web app. */
type PublicPath = Exclude<
  keyof paths & `/v1/${string}`,
  `/v1/admin/${string}` | `${string}{${string}`
>;
type Query<P extends PublicPath> = NonNullable<paths[P]["get"]["parameters"]["query"]>;
type Body<P extends PublicPath> = paths[P]["get"]["responses"][200]["content"]["application/json"];

type Problem = components["schemas"]["Problem"];

/** An answer that is not a success. `requestId` finds the request in the API's log. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    detail: string,
    readonly requestId: string | null,
  ) {
    super(`API ${status}: ${detail} (request ${requestId ?? "unknown"})`);
    this.name = "ApiError";
  }
}

/** The API's address as this server sees it. Read when called, so one image runs anywhere. */
function apiBaseUrl(): string {
  return process.env.API_BASE_URL ?? "http://localhost:8000";
}

async function toApiError(response: Response): Promise<ApiError> {
  // A proxy or a crash may answer with something that is not our problem JSON.
  const problem: Partial<Problem> | null = await response.json().catch(() => null);
  return new ApiError(
    response.status,
    problem?.detail ?? response.statusText,
    problem?.request_id ?? null,
  );
}

/** GET a public route from a server component: the typed body, or an `ApiError`. */
export async function apiGet<P extends PublicPath>(path: P, query: Query<P>): Promise<Body<P>> {
  const url = new URL(path, apiBaseUrl());
  for (const [name, value] of Object.entries(query)) {
    if (value !== undefined && value !== null) url.searchParams.set(name, String(value));
  }
  const response = await fetch(url, {
    headers: { Accept: "application/json" },
    next: { revalidate: REVALIDATE_SECONDS },
    signal: AbortSignal.timeout(TIMEOUT_MS),
  });
  if (!response.ok) throw await toApiError(response);
  return response.json();
}
