// i18n (ADR 0024 D1, Spec 0011 §语言): zh-CN by default, en on request; no third-party library.
// The provider component lives in ./Provider so this module stays hook / function only.
import { createContext, useContext } from "react";

import { en } from "./en";
import { zhCN, type Dictionary, type MessageKey } from "./zh-CN";

export type Lang = "zh-CN" | "en";
export type Params = Record<string, string | number>;

const DICTIONARIES: Record<Lang, Dictionary> = { "zh-CN": zhCN, en };
export const LANG_STORAGE_KEY = "sscc-lang";

/** The first visit is always Chinese (the browser language is deliberately not read). */
export function storedLang(): Lang {
  try {
    return window.localStorage.getItem(LANG_STORAGE_KEY) === "en" ? "en" : "zh-CN";
  } catch {
    return "zh-CN";
  }
}

export function translate(lang: Lang, key: MessageKey, params?: Params): string {
  const text = DICTIONARIES[lang][key];
  if (!params) return text;
  return text.replace(/\{(\w+)\}/g, (match, name: string) => (name in params ? String(params[name]) : match));
}

let currentLang: Lang = storedLang();
/** Read by the API client for ``Accept-Language`` so server-written narrative follows the UI language. */
export function activeLang(): Lang {
  return currentLang;
}

export function setActiveLang(lang: Lang): void {
  currentLang = lang;
}

export interface I18nValue {
  lang: Lang;
  setLang: (lang: Lang) => void;
  t: (key: MessageKey, params?: Params) => string;
}

export const I18nContext = createContext<I18nValue | null>(null);

export function useI18n(): I18nValue {
  const value = useContext(I18nContext);
  if (!value) throw new Error("useI18n outside I18nProvider");
  return value;
}

export type { MessageKey };
