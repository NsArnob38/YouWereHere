import { useLayoutEffect, useState } from "react";

export function useFormFocus() {
  const [request, setRequest] = useState<{ origin: HTMLElement; destination: () => HTMLElement | null } | null>(null);
  useLayoutEffect(() => {
    if (!request) return;
    const active = document.activeElement;
    if (active === document.body || request.origin.contains(active)) request.destination()?.focus();
    setRequest(null);
  }, [request]);
  return setRequest;
}
