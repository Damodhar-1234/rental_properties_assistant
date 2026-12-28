/** Client for the Rental Assistant API. Mirrors src/rental_assistant/schemas.py. */

const API_URL = process.env.EXPO_PUBLIC_API_URL ?? '';

export type SearchRequest = {
  location: string;
  budget_min: number;
  budget_max: number;
  currency: string;
  preferences: string[];
};

export type Listing = {
  title: string;
  address: string | null;
  monthly_rent: number | null;
  bedrooms: number | null;
  bathrooms: number | null;
  area_sqft: number | null;
  amenities: string[];
  pet_policy: string | null;
  source_url: string | null;
  pros: string[];
  cons: string[];
  score: number;
  recommended: boolean;
  recommendation_reason: string | null;
};

export type Search = {
  id: string;
  status: 'queued' | 'running' | 'succeeded' | 'failed';
  query: SearchRequest;
  result: { summary: string; listings: Listing[] } | null;
  error: string | null;
};

export type Reply = { search: Search; retryAfter: number };

export class ApiError extends Error {
  constructor(
    message: string,
    /** True when the same request may work shortly: offline, busy or rate limited. */
    readonly temporary: boolean,
    readonly retryAfter = 5,
  ) {
    super(message);
  }
}

/** Development token for now. Firebase's getIdToken() replaces this function's body. */
async function getToken(): Promise<string> {
  return process.env.EXPO_PUBLIC_DEV_TOKEN ?? '';
}

const MESSAGES: Record<string, string> = {
  unauthorized: 'Your session has expired. Please sign in again.',
  rate_limited: 'Too many searches at once. Please wait a minute.',
  daily_search_limit: "You've used all of today's new searches. Please try again tomorrow.",
  search_not_found: 'That search has expired. Please start a new one.',
  busy: "We're very busy right now. Please try again shortly.",
};

async function request(path: string, init?: RequestInit): Promise<Reply> {
  const abort = new AbortController();
  const timer = setTimeout(() => abort.abort(), 15_000);
  try {
    const response = await fetch(`${API_URL}${path}`, {
      ...init,
      signal: abort.signal,
      headers: {
        Authorization: `Bearer ${await getToken()}`,
        'Content-Type': 'application/json',
      },
    });
    const retryAfter = Number(response.headers.get('Retry-After')) || 5;
    const body = await response.json();
    if (!response.ok) {
      const error = body?.error ?? {};
      const field = error.fields?.[0];
      throw new ApiError(
        field
          ? `Please check ${field.field || 'your budget'}: ${field.message}`
          : (MESSAGES[error.code] ?? 'Something went wrong. Please try again.'),
        response.status === 429 || response.status >= 500,
        retryAfter,
      );
    }
    return { search: body as Search, retryAfter };
  } catch (error) {
    if (error instanceof ApiError) throw error;
    throw new ApiError("Can't reach the server. Check your connection.", true);
  } finally {
    clearTimeout(timer);
  }
}

export const createSearch = (query: SearchRequest) =>
  request('/v1/searches', { method: 'POST', body: JSON.stringify(query) });

export const getSearch = (id: string) => request(`/v1/searches/${id}`);
