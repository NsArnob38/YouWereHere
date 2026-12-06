import type { Page } from "@playwright/test";

// Browser-resolved colors, composited through solid/alpha ancestors. Gradients,
// artwork and native shadow controls need separate visual/native acceptance.
export async function contrastAudit(page: Page) {
  return page.evaluate(() => {
    const canvas = document.createElement("canvas"); canvas.width = canvas.height = 1;
    const context = canvas.getContext("2d", { willReadFrequently: true })!;
    const rgba = (color: string) => {
      context.clearRect(0, 0, 1, 1); context.fillStyle = color; context.fillRect(0, 0, 1, 1);
      return Array.from(context.getImageData(0, 0, 1, 1).data).map((n, i) => i === 3 ? n / 255 : n);
    };
    const over = (fg: number[], bg: number[]) => [...fg.slice(0, 3).map((n, i) => n * fg[3] + bg[i] * (1 - fg[3])), 1];
    const luminance = (c: number[]) => c.slice(0, 3).reduce((sum, v, i) => {
      v /= 255; return sum + [.2126, .7152, .0722][i] * (v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4);
    }, 0);
    const ratio = (a: number[], b: number[]) => (Math.max(luminance(a), luminance(b)) + .05) / (Math.min(luminance(a), luminance(b)) + .05);
    const background = (element: Element): number[] | null => {
      const layers: number[][] = [];
      for (let at: Element | null = element; at; at = at.parentElement) {
        const style = getComputedStyle(at);
        if (style.backgroundImage !== "none" || Number(style.opacity) < 1) return null;
        const color = rgba(style.backgroundColor); layers.push(color);
        if (color[3] === 1) return layers.reverse().reduce((bg, fg) => over(fg, bg), [255, 255, 255, 1]);
      }
      return null;
    };
    const failures: string[] = []; let textChecked = 0, boundaryChecked = 0, skipped = 0, minText = Infinity, minBoundary = Infinity;
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const element = node.parentElement;
      if (!node.textContent?.trim() || !element?.checkVisibility() || element.closest('[aria-hidden="true"],script,style,video,[disabled]')) continue;
      if (element.closest(".feature,.show-hero,.card-visual,.poster-picture")) { skipped++; continue; }
      const bg = background(element); if (!bg) { skipped++; continue; }
      const style = getComputedStyle(element), contrast = ratio(over(rgba(style.color), bg), bg);
      textChecked++; minText = Math.min(minText, contrast); if (contrast < 4.5) failures.push(`text ${element.className || element.tagName}: ${contrast.toFixed(2)}`);
    }
    for (const element of document.querySelectorAll('input:not([type="checkbox"]), select, button:not(.primary-button,.poster-card,.nav-item,.icon-button)')) {
      if (!element.checkVisibility() || element.matches(":disabled")) continue;
      const bg = background(element), outer = element.parentElement && background(element.parentElement); if (!bg || !outer) continue;
      const style = getComputedStyle(element), contrast = Math.max(ratio(over(rgba(style.borderTopColor), bg), outer), ratio(bg, outer));
      boundaryChecked++; minBoundary = Math.min(minBoundary, contrast); if (contrast < 3) failures.push(`boundary ${element.tagName}: ${contrast.toFixed(2)}`);
    }
    return { textChecked, boundaryChecked, minTextContrast: textChecked ? Number(minText.toFixed(3)) : null,
      minBoundaryContrast: boundaryChecked ? Number(minBoundary.toFixed(3)) : null,
      skippedGradientsOrArtwork: skipped, failures };
  });
}
