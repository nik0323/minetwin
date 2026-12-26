import type { Metadata } from "next";
import { Archivo } from "next/font/google";
import Nav from "@/components/Nav";
import "./globals.css";

const archivo = Archivo({ subsets: ["latin"], axes: ["wdth"], variable: "--font" });

export const metadata: Metadata = {
  title: { default: "minetwin", template: "%s | minetwin" },
  description: "Un yacimiento de oro, del sondaje al negocio",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="es" className={archivo.variable}>
      <body>
        <Nav />
        {children}
        <footer className="foot">Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235. Los sondajes son sintéticos.</footer>
      </body>
    </html>
  );
}
