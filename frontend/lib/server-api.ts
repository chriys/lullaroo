import { cookies } from "next/headers";

import { api, setServerHeaders } from "./api";

/**
 * The API client for server components: forwards the visitor's session
 * cookie so server-rendered pages see what that user may see.
 */
const SESSION_COOKIE = "lullaroo_session";

setServerHeaders(async (): Promise<Record<string, string>> => {
  const store = await cookies();
  const session = store.get(SESSION_COOKIE)?.value;
  return session ? { Cookie: `${SESSION_COOKIE}=${session}` } : {};
});

export { api };
