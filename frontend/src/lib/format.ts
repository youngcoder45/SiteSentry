import type { ImageRegion } from "@/types/domain";

export function formatLabel(value: string): string {
  return value
    .replaceAll("_", " ")
    .replace(/\b\w/g, (character) => character.toUpperCase());
}

export function formatDateTime(value: string | null): string {
  if (!value) {
    return "—";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return new Intl.DateTimeFormat("en-GB", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

export function formatConfidence(value: number | null): string {
  if (value === null) {
    return "—";
  }
  return `${Math.round(value * 100)}%`;
}

export function formatRegion(region: ImageRegion | null): string {
  if (!region) {
    return "full frame";
  }
  return `x ${Math.round(region.x * 100)}% · y ${Math.round(region.y * 100)}% · w ${Math.round(
    region.width * 100,
  )}% · h ${Math.round(region.height * 100)}%`;
}
