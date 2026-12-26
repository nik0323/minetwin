import { connection } from "next/server";
import { AUTHOR } from "@/lib/author";
import { getT } from "@/lib/server-lang";

/** Quién lo hizo, de dónde salen los datos y el aviso. El correo se configura en el servidor (`AUTHOR_EMAIL`), no en el código. */
export default async function Footer() {
  const t = await getT();
  await connection();
  const email = process.env.AUTHOR_EMAIL;
  return (
    <footer className="foot">
      <p className="foot-by">{t.rich("Hecho por {0} {1}{2}", <b>{AUTHOR.name}</b>, <a href={AUTHOR.github} target="_blank" rel="noreferrer">GitHub</a>, email && <a href={`mailto:${email}`}>{email}</a>)}</p>
      <p>{t("Datos del curso universitario Modelamiento y Evaluación de Recursos. Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235.")}</p>
    </footer>
  );
}
