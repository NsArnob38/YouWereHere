(() => {
  const world = globalThis as typeof globalThis & {
    mediaMarkYouTubeProbe?: (active: boolean, lease?: string) => boolean;
  };
  world.mediaMarkYouTubeProbe?.(true, "native");
})();
