// El navegador solo habla con este servidor, que pasa a la API de datos lo que la página necesita.
import { apiUrl } from "@/lib/server";

const ALLOWED: Record<string, RegExp> = {
  GET: /^economics\/runs\/[0-9a-f-]{36}$/,
  POST: /^economics\/run$/,
};
const MAX_BODY = 2000;

async function forward(request: Request, context: RouteContext<"/api/[...path]">): Promise<Response> {
  const path = (await context.params).path.join("/");
  if (!ALLOWED[request.method]?.test(path)) return Response.json({ detail: "no existe" }, { status: 404 });
  // Solo la propia página pide casos: un formulario o un script de otro sitio no pasa.
  const site = request.headers.get("sec-fetch-site");
  if (site !== null && site !== "same-origin") return Response.json({ detail: "origen no permitido" }, { status: 403 });
  let body: string | undefined;
  if (request.method === "POST") {
    if (!request.headers.get("content-type")?.startsWith("application/json")) return Response.json({ detail: "se espera JSON" }, { status: 415 });
    const size = Number(request.headers.get("content-length") ?? NaN);
    if (!(size <= MAX_BODY)) return Response.json({ detail: "solicitud muy larga o sin tamaño" }, { status: 413 });
    body = await request.text();
  }
  try {
    const answer = await fetch(`${apiUrl()}/${path}`, {
      method: request.method,
      body,
      headers: { "content-type": "application/json" },
      cache: "no-store",
      signal: AbortSignal.timeout(15_000),
    });
    return new Response(await answer.text(), {
      status: answer.status,
      headers: { "content-type": "application/json", "cache-control": "no-store" },
    });
  } catch {
    return Response.json({ detail: "la API de datos no responde" }, { status: 502 });
  }
}

export { forward as GET, forward as POST };
