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
  const body = request.method === "POST" ? await request.text() : undefined;
  if (body && body.length > MAX_BODY) return Response.json({ detail: "solicitud muy larga" }, { status: 413 });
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
