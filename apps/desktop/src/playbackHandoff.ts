let saveCurrentPlayer: (() => Promise<void>) | null = null;

export function registerPlayerHandoff(save: () => Promise<void>): () => void {
  saveCurrentPlayer = save;
  return () => { if (saveCurrentPlayer === save) saveCurrentPlayer = null; };
}

export async function prepareForVlc(): Promise<void> {
  await saveCurrentPlayer?.();
}
