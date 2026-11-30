import { useMemo } from "react";

import type { BenchPerson, BenchStatusId } from "../../api/types";
import { useUrlFilters } from "../../hooks/useUrlFilters";

export const NOT_RECORDED = "Not recorded";

/** Filters shared by both tabs, kept in the URL so a selection on Talent Allocation carries into Talent Pool. */
export interface BenchFilters {
  status: BenchStatusId;
  bu: string[];
  skill: string[];
  age: string[];
  loc: string[];
  q: string;
}

export function useBenchFilters() {
  const url = useUrlFilters();
  const filters = useMemo<BenchFilters>(() => {
    const status = url.getOne("status");
    return {
      status: status === "future" ? "future" : "ready",
      bu: url.getAll("bu"),
      skill: url.getAll("skill"),
      age: url.getAll("age"),
      loc: url.getAll("loc"),
      q: url.getOne("q"),
    };
  }, [url]);
  return { filters, url };
}

export function personLocation(p: BenchPerson): string {
  return p.location || NOT_RECORDED;
}

function matchesQuery(p: BenchPerson, query: string): boolean {
  const words = query.toLocaleLowerCase().split(/\s+/).filter(Boolean);
  if (words.length === 0) return true;
  const haystack = [p.name, p.code, p.primary_skill, p.business_unit, p.location, p.grade, ...p.skills.map((s) => s.name)]
    .filter(Boolean)
    .join(" ")
    .toLocaleLowerCase();
  return words.every((w) => haystack.includes(w));
}

type FilterKey = "status" | "bu" | "skill" | "age" | "loc" | "q";

/** Same rules as the server export: values within a filter are OR, filters are AND. `skip` leaves filters out. */
export function filterPeople(people: BenchPerson[], f: BenchFilters, skip: FilterKey[] = []): BenchPerson[] {
  const use = (key: FilterKey) => !skip.includes(key);
  return people.filter(
    (p) =>
      (!use("status") || p.status === f.status) &&
      (!use("bu") || f.bu.length === 0 || f.bu.includes(p.business_unit)) &&
      (!use("skill") || f.skill.length === 0 || f.skill.includes(p.primary_skill)) &&
      (!use("age") || f.age.length === 0 || (p.aging !== null && f.age.includes(p.aging))) &&
      (!use("loc") || f.loc.length === 0 || f.loc.includes(personLocation(p))) &&
      (!use("q") || matchesQuery(p, f.q)),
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

/** Why a bench-days figure is what it is, for the tooltip. */
export function benchDaysHint(p: BenchPerson, historyAvailable: boolean): string {
  if (p.status === "future") return p.free_from ? `Has hours this month. No hours planned from ${p.free_from}.` : "Has hours this month.";
  if (p.bench_days !== null)
    return `Estimated: last hours recorded in ${p.last_hours_month}. Counted from the 1st of the next month to today.`;
  return historyAvailable
    ? "No hours recorded in Project Track, so there is no month to count from."
    : "Not known: hours before the reporting window could not be read.";
}
