/**
 * Asked every ten seconds whether this server runs (docker-compose.yml). It has an answer of its own, because the page
 * for an address that does not exist asks the API for the companies: an API that hangs would make this server look
 * broken too, and a database that is just being filled would be remembered as an empty one.
 */
export const GET = () => new Response("ok\n");
