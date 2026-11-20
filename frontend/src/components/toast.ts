// Toast channel shared by every page; the provider and its stack live in ./Overlays.
import { createContext, useContext } from "react";

export const ToastContext = createContext<(title: string, sub?: string) => void>(() => undefined);

export function useToast(): (title: string, sub?: string) => void {
  return useContext(ToastContext);
}
