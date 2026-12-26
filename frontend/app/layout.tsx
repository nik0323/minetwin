import type { Metadata } from "next";
import { Archivo } from "next/font/google";
import Footer from "@/components/Footer";
import Nav from "@/components/Nav";
import { LangProvider } from "@/lib/lang";
import { getLang, getMessages, getT } from "@/lib/server-lang";
import "./globals.css";

const archivo = Archivo({ subsets: ["latin"], axes: ["wdth"], variable: "--font" });

export const generateMetadata = async (): Promise<Metadata> => ({
  title: { default: "minetwin", template: "%s | minetwin" },
  description: (await getT())("Un yacimiento de oro, del sondaje al negocio"),
});

export default async function Layout({ children }: { children: React.ReactNode }) {
  const lang = await getLang();
  return (
    <html lang={lang} className={archivo.variable}>
      <body>
        <LangProvider lang={lang} messages={await getMessages()}>
          <Nav />
          {children}
        </LangProvider>
        <Footer />
      </body>
    </html>
  );
}
