// El navegador solo habla con este servidor, que pasa a la API de datos lo que la página necesita.
import { Limiter } from "@/lib/limit";
import { apiUrl, FRESH, WAKING_MS } from "@/lib/server";

const ALLOWED: Record<string, RegExp> = {
  GET: /^(economics\/runs\/[0-9a-f-]{36}|scene\/[A-Za-z_]{1,40})$/,
  POST: /^(economics\/run|ml\/predict\/au)$/,
};
const MAX_BODY = 2000;
// [SUPUESTO: el simulador pide cerca de 10 casos por ajuste; 60 seguidos y 1 más por segundo no molestan a una persona.]
const cases = new Limiter(60, 1);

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
    // Fly escribe esta dirección y pisa la que mande el cliente. Sin Fly, todos comparten la cuenta.
    const seconds = cases.take(request.headers.get("fly-client-ip") ?? "local");
    if (seconds > 0) return Response.json({ detail: "demasiadas solicitudes: espera unos segundos" }, { status: 429, headers: { "retry-after": String(seconds) } });
    body = await request.text();
  }
  try {
    const answer = await fetch(`${apiUrl()}/${path}`, {
      method: request.method,
      body,
      headers: { ...FRESH, "content-type": "application/json" },
      cache: "no-store",
      signal: AbortSignal.timeout(WAKING_MS),
    });
    const headers = new Headers({
      "content-type": answer.headers.get("content-type") ?? "application/json",
      "cache-control": "no-store",
    });
    let content = answer.body;
    if (answer.ok && content && path.startsWith("scene/")) {
      // La dirección lleva la versión. Si los datos cambiaron, la capa nueva no calza con la página abierta.
      const version = new URL(request.url).searchParams.get("v");
      if (answer.headers.get("etag") !== `"${version}"`) return Response.json({ detail: "la capa cambió" }, { status: 409 });
      headers.set("cache-control", "private, max-age=31536000, immutable");
      // Comprimidas pesan la mitad. Next quita `content-encoding`, así que las abre la página (lib/layers.ts).
      content = content.pipeThrough(new CompressionStream("gzip"));
      headers.set("content-type", "application/gzip");
    }
    return new Response(content, { status: answer.status, headers });
  } catch {
    return Response.json({ detail: "la API de datos no responde" }, { status: 502 });
  }
}

export { forward as GET, forward as POST };
