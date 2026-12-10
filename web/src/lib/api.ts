export interface DriftState {
  gone: boolean;
  since: string;
  drift_bits: number;
}

export interface Link {
  code: string;
  short_url: string;
  url: string;
  created_at: string;
  drift: DriftState | null;
}

export interface HourlyClicks {
  hour: string;
  clicks: number;
}

export interface LinkStats extends Link {
  privacy_epsilon: number;
  hourly_clicks: HourlyClicks[];
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

export const API_URL = (import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8787").replace(/\/$/, "");

async function call<T>(path: string, init: RequestInit = {}, fetcher: typeof fetch = fetch): Promise<T> {
  let response: Response;
  try {
    response = await fetcher(`${API_URL}${path}`, init);
  } catch {
    throw new ApiError(0, "Could not reach the driftlink API.");
  }
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new ApiError(response.status, errorMessage(body));
  }
  return body as T;
}

/** The API answers {"error": ..., "problems": [{field, message}]}; turn that into one sentence. */
export function errorMessage(body: unknown): string {
  if (typeof body !== "object" || body === null || !("error" in body)) {
    return "Something went wrong.";
  }
  const { error, problems } = body as { error: string; problems?: { message: string }[] };
  if (problems?.length) {
    return problems.map((problem) => problem.message).join("; ");
  }
  return error.charAt(0).toUpperCase() + error.slice(1) + ".";
}

export function createLink(url: string, fetcher: typeof fetch = fetch): Promise<Link> {
  return call<Link>(
    "/links",
    { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ url }) },
    fetcher,
  );
}

export function linkStats(code: string, fetcher: typeof fetch = fetch): Promise<LinkStats> {
  return call<LinkStats>(`/links/${encodeURIComponent(code)}/stats`, {}, fetcher);
}
