import { connection } from "next/server";
import { AUTHOR } from "@/lib/author";

/** Quién lo hizo, de dónde salen los datos y el aviso. El correo se configura en el servidor (`AUTHOR_EMAIL`), no en el código. */
export default async function Footer() {
  await connection();
  const email = process.env.AUTHOR_EMAIL;
  return (
    <footer className="foot">
      <p className="foot-by">Hecho por <b>{AUTHOR.name}</b> <a href={AUTHOR.github} target="_blank" rel="noreferrer">GitHub</a>{email && <a href={`mailto:${email}`}>{email}</a>}</p>
      <p>{AUTHOR.origin} Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235.</p>
    </footer>
  );
}
