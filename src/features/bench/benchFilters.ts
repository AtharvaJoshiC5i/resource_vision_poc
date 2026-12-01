import { useMemo } from "react";

import type { BenchEmployees, BenchPerson } from "../../api/types";
import { useUrlFilters } from "../../hooks/useUrlFilters";

export const NOT_RECORDED = "Not recorded";

export type FilterKey = "bu" | "practice" | "age" | "loc" | "st" | "sub";

/** Filters shared by the summary tiles and the table, kept in the URL. Names match the export's parameters. */
export type BenchFilters = Record<FilterKey, string[]> & { q: string };

/** Every filter unset, for "Clear all filters". */
export const NO_FILTERS: Record<FilterKey, string[]> & { q: null } = {
  bu: [],
  practice: [],
  age: [],
  loc: [],
  st: [],
  sub: [],
  q: null,
};

export function useBenchFilters() {
  const url = useUrlFilters();
  const filters = useMemo<BenchFilters>(
    () => ({
      bu: url.getAll("bu"),
      practice: url.getAll("practice"),
      age: url.getAll("age"),
      loc: url.getAll("loc"),
      st: url.getAll("st"),
      sub: url.getAll("sub"),
      q: url.getOne("q"),
    }),
    [url],
  );
  return { filters, url };
}

/** Dot and pill colours for the four statuses. */
export const STATUS_STYLE: Record<string, { dot: string; pill: string }> = {
  "NB-Bench": { dot: "bg-purple-indigo", pill: "bg-lavender-soft text-purple-indigo" },
  "True Bench": { dot: "bg-primary", pill: "bg-primary-soft text-primary" },
  "BU Bench": { dot: "bg-warning", pill: "bg-warning-soft text-warning-ink" },
  "NB-Exclude": { dot: "bg-lavender-medium", pill: "bg-canvas text-ink-soft" },
};

export function statusStyle(status: string): { dot: string; pill: string } {
  return STATUS_STYLE[status] ?? { dot: "bg-border", pill: "bg-canvas text-ink-soft" };
}

/** Drops status and day-range values the page no longer offers (an old link would otherwise empty the table). */
export function offeredFilters(f: BenchFilters, data: BenchEmployees): BenchFilters {
  return {
    ...f,
    st: f.st.filter((value) => data.statuses.includes(value)),
    age: f.age.filter((value) => data.aging_buckets.some((bucket) => bucket.id === value)),
  };
}

export function hasFilters(f: BenchFilters): boolean {
  return Boolean(f.q) || [f.bu, f.practice, f.age, f.loc, f.st, f.sub].some((values) => values.length > 0);
}

export function personLocation(p: BenchPerson): string {
  return p.location || NOT_RECORDED;
}

function matchesQuery(p: BenchPerson, query: string): boolean {
  const words = query.toLocaleLowerCase().split(/\s+/).filter(Boolean);
  if (words.length === 0) return true;
  const haystack = [p.name, p.code, p.business_unit, p.primary_practice, p.location, p.status, p.sub_status, ...p.skills.map((s) => s.name)]
    .filter(Boolean)
    .join(" ")
    .toLocaleLowerCase();
  return words.every((w) => haystack.includes(w));
}

/** Same rules as the server export: values within a filter are OR, filters are AND. `skip` leaves filters out. */
export function filterPeople(people: BenchPerson[], f: BenchFilters, skip: FilterKey[] = []): BenchPerson[] {
  const passes = (key: FilterKey, value: string | null) =>
    skip.includes(key) || f[key].length === 0 || (value !== null && f[key].includes(value));
  return people.filter(
    (p) =>
      passes("bu", p.business_unit) &&
      passes("practice", p.primary_practice) &&
      passes("age", p.aging) &&
      passes("loc", personLocation(p)) &&
      passes("st", p.status) &&
      passes("sub", p.sub_status) &&
      matchesQuery(p, f.q),
  );
}

/** Counts per value, largest first, ties by name. */
export function countBy(people: BenchPerson[], pick: (p: BenchPerson) => string): { name: string; count: number }[] {
  const counts = new Map<string, number>();
  for (const p of people) counts.set(pick(p), (counts.get(pick(p)) ?? 0) + 1);
  return [...counts.entries()]
    .map(([name, count]) => ({ name, count }))
    .sort((a, b) => b.count - a.count || a.name.localeCompare(b.name));
}

export function percent(part: number, whole: number): string {
  if (!whole) return "0%";
  const value = (part / whole) * 100;
  return `${value < 10 && value > 0 ? value.toFixed(1) : Math.round(value)}%`;
}

/** A share as a whole number: .5 and above rounds up, below .5 rounds down. */
export function wholePercent(part: number, whole: number): string {
  return `${whole ? Math.round((part * 100) / whole) : 0}%`;
}

/** Why a bench-days figure is what it is, for the tooltip. */
export function benchDaysHint(p: BenchPerson): string {
  return p.bench_since
    ? `Weekdays since the bench start date, ${formatDay(p.bench_since)}.`
    : "No bench start date recorded in the project sample.";
}

/** "2026-03-04" as "04 Mar 2026". */
export function formatDay(iso: string): string {
  return new Date(`${iso}T00:00:00`).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });
}
