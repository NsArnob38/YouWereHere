import { useId } from "react";

// Locally drawn atmosphere, not fetched artwork or a claimed catalog identity.
export function MediaArtwork({ seed = "", hero = false }: { seed?: string; hero?: boolean }) {
  const id = useId().replaceAll(":", "");
  const tone = Array.from(seed).reduce((value, char) => value + char.charCodeAt(0), 0) % 4;
  return <div className={`media-art tone-${tone}${hero ? " hero-art" : ""}`} aria-hidden="true">
    <svg viewBox="0 0 1000 500" preserveAspectRatio="xMidYMid slice">
      <defs>
        <linearGradient id={`${id}-sky`} x2="0" y2="1"><stop stopColor="var(--art-dark)" /><stop offset="1" stopColor="var(--art-sky)" /></linearGradient>
        <linearGradient id={`${id}-sun`} x2="0.5" y2="1"><stop stopColor="var(--art-light)" /><stop offset="1" stopColor="var(--art-accent)" /></linearGradient>
      </defs>
      <path fill={`url(#${id}-sky)`} d="M0 0h1000v500H0z" />
      <circle cx="715" cy="180" r="91" fill={`url(#${id}-sun)`} opacity=".86" />
      <circle cx="715" cy="180" r="119" fill="none" stroke="var(--art-light)" strokeOpacity=".16" />
      <ellipse cx="715" cy="180" rx="190" ry="45" fill="none" stroke="var(--art-light)" strokeOpacity=".3" transform="rotate(-25 715 180)" />
      <path d="m0 320 110-79 115 56 140-118 190 150 116-102 85 58 134-139 110 77v277H0Z" fill="var(--art-accent)" opacity=".3" />
      <path d="m0 380 190-100 150 88 170-107 137 110 173-102 180 94v137H0Z" fill="var(--art-dark)" opacity=".75" />
      <path d="m0 440 248-83 214 49 179-70 359 96v68H0Z" fill="#11131b" />
      <path d="m460 500 220-155-102 155" fill="var(--art-light)" opacity=".11" />
      <g fill="#fff" opacity=".45"><circle cx="98" cy="87" r="1.5" /><circle cx="280" cy="120" r="1" /><circle cx="506" cy="62" r="1.5" /><circle cx="830" cy="51" r="1" /><circle cx="934" cy="147" r="1.5" /></g>
    </svg>
  </div>;
}
