import "server-only";
import { cookies, headers } from "next/headers";
import { cache, createElement, Fragment } from "react";
import en from "../messages/en.json";
import fr from "../messages/fr.json";
import ja from "../messages/ja.json";
import pt from "../messages/pt.json";
import zh from "../messages/zh.json";
import { COOKIE, isLang, type Lang, type Messages, preferred, type T, translator, useFragments } from "./i18n.ts";

useFragments((parts) => createElement(Fragment, null, ...parts));
const MESSAGES: Record<Lang, Messages> = { es: {}, en, pt, fr, zh, ja };

/** Lo que eligió la persona; si no ha elegido, lo que pide su navegador; si no lo tenemos, español. */
export const getLang = cache(async (): Promise<Lang> => {
  const chosen = (await cookies()).get(COOKIE)?.value;
  return isLang(chosen) ? chosen : preferred((await headers()).get("accept-language")) ?? "es";
});
export const getMessages = async (): Promise<Messages> => MESSAGES[await getLang()];
export const getT = cache(async (): Promise<T> => translator(await getLang(), await getMessages()));
