import { useMemo, useState } from "react";
import { ArrowDown, ArrowUp, ArrowUpDown, Check, FileSpreadsheet, Filter, LoaderCircle, Search, X } from "lucide-react";

import { ApiError, downloadFile } from "../../api/client";
import type { BenchData, BenchPerson, BenchStatusId } from "../../api/types";
import { TablePagination } from "../../components/ui/TablePagination";
import { Tooltip } from "../../components/ui/Tooltip";
import { buttonClass, quietButtonClass } from "../../components/ui/primitives";
import { integer } from "../../lib/format";
import { AnchoredPopover } from "./AnchoredPopover";
import { benchDaysHint, countBy, filterPeople, personLocation, type BenchFilters } from "./benchFilters";

const PAGE_SIZE = 25;
const DASH = "—";
const NEEDS_BENCH_DATA = "Needs the bench dataset. Not available from Project Track or ZingHR yet.";

type SortKey = "code" | "name" | "bench_days" | "location" | "business_unit" | "primary_skill";
type FilterKey = "bu" | "skill" | "age" | "loc";

const STATUS_DOT: Record<BenchStatusId, string> = {
  on_hold: "bg-purple-indigo",
  ready: "bg-primary",
  future: "bg-warning",
  exclude: "bg-lavender-medium",
};

const STATUS_PILL: Record<"ready" | "future", string> = {
  ready: "bg-primary-soft text-primary",
  future: "bg-lavender-soft text-purple-indigo",
};

function compare(a: BenchPerson, b: BenchPerson, key: SortKey): number {
  if (key === "bench_days") return (a.bench_days ?? -1) - (b.bench_days ?? -1);
  const pick = (p: BenchPerson) => (key === "location" ? personLocation(p) : (p[key] ?? ""));
  return String(pick(a)).localeCompare(String(pick(b)), undefined, { sensitivity: "base", numeric: true });
}

/** Funnel button in a column header: a checklist of the column's values. */
function ColumnFilter({
  label,
  options,
  selected,
  onChange,
}: {
  label: string;
  options: { value: string; label: string; count: number }[];
  selected: string[];
  onChange: (values: string[]) => void;
}) {
  const active = selected.length > 0;
  return (
    <AnchoredPopover
      label={`Filter ${label}`}
      width={248}
      triggerClassName={`grid h-5 w-5 shrink-0 place-items-center rounded transition-colors hover:bg-canvas ${
        active ? "text-primary" : "text-muted"
      }`}
      trigger={<Filter aria-hidden="true" className="h-3 w-3" fill={active ? "currentColor" : "none"} />}
    >
      <div className="flex items-center justify-between border-b border-hairline px-3 py-2">
        <span className="text-xs font-medium text-ink">{label}</span>
        <button type="button" className="text-xs text-primary disabled:text-muted" disabled={!active} onClick={() => onChange([])}>
          Clear
        </button>
      </div>
      <ul className="rv-scroll overflow-y-auto p-1">
        {options.length === 0 ? <li className="px-2.5 py-4 text-center text-xs text-muted">No values</li> : null}
        {options.map((option) => {
          const on = selected.includes(option.value);
          return (
            <li key={option.value}>
              <button
                type="button"
                role="menuitemcheckbox"
                aria-checked={on}
                onClick={() => onChange(on ? selected.filter((v) => v !== option.value) : [...selected, option.value])}
                className="flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-left text-xs text-ink-soft hover:bg-canvas"
              >
                <span
                  aria-hidden="true"
                  className={`grid h-4 w-4 shrink-0 place-items-center rounded border ${on ? "border-primary bg-primary text-surface" : "border-border bg-surface"}`}
                >
                  {on ? <Check className="h-3 w-3" /> : null}
                </span>
                <span className="min-w-0 flex-1 truncate">{option.label}</span>
                <span className="text-xs tabular-nums text-muted">{option.count}</span>
              </button>
            </li>
          );
        })}
      </ul>
    </AnchoredPopover>
  );
}

function SortButton({
  label,
  sortKey,
  sort,
  onSort,
}: {
  label: string;
  sortKey: SortKey;
  sort: { key: SortKey; dir: "asc" | "desc" };
  onSort: (key: SortKey) => void;
}) {
  const active = sort.key === sortKey;
  const Icon = !active ? ArrowUpDown : sort.dir === "asc" ? ArrowUp : ArrowDown;
  return (
    <button
      type="button"
      onClick={() => onSort(sortKey)}
      aria-label={`Sort by ${label}`}
      className={`grid h-5 w-5 shrink-0 place-items-center rounded transition-colors hover:bg-canvas ${active ? "text-primary" : "text-muted"}`}
    >
      <Icon aria-hidden="true" className="h-3 w-3" />
    </button>
  );
}

function SkillsButton({ person }: { person: BenchPerson }) {
  return (
    <AnchoredPopover
      label={`Skills for ${person.name}`}
      width={264}
      align="end"
      triggerClassName={`${buttonClass} h-6 px-2 text-[0.6875rem]`}
      trigger="Skills"
    >
      <div className="border-b border-hairline px-3 py-2.5">
        <p className="truncate text-xs font-medium text-ink">{person.name}</p>
        <p className="text-xs text-muted">Primary skill: {person.primary_skill}</p>
      </div>
      {person.skills.length === 0 ? (
        <p className="px-3 py-4 text-xs text-muted">No skills recorded</p>
      ) : (
        <ul className="rv-scroll overflow-y-auto px-3 py-2">
          {person.skills.map((s) => (
            <li key={`${s.name}-${s.level}`} className="flex items-center justify-between gap-3 py-1 text-xs">
              <span className="min-w-0 truncate text-ink-soft">{s.name}</span>
              <span className="shrink-0 text-xs text-muted">{s.level}</span>
            </li>
          ))}
        </ul>
      )}
    </AnchoredPopover>
  );
}

function Unavailable({ reason = NEEDS_BENCH_DATA }: { reason?: string }) {
  return (
    <Tooltip content={reason}>
      <span tabIndex={0} className="text-muted outline-none">
        {DASH}
      </span>
    </Tooltip>
  );
}

export function TalentPool({
  data,
  filters,
  onChange,
}: {
  data: BenchData;
  filters: BenchFilters;
  onChange: (updates: Partial<Record<"status" | "q" | FilterKey, string[] | string | null>>) => void;
}) {
  const [sort, setSort] = useState<{ key: SortKey; dir: "asc" | "desc" }>({ key: "bench_days", dir: "desc" });
  const [page, setPage] = useState(1);
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);

  const ofStatus = useMemo(() => data.people.filter((p) => p.status === filters.status), [data.people, filters.status]);
  const rows = useMemo(() => {
    const list = filterPeople(data.people, filters);
    const dir = sort.dir === "asc" ? 1 : -1;
    return [...list].sort((a, b) => compare(a, b, sort.key) * dir || a.name.localeCompare(b.name));
  }, [data.people, filters, sort]);

  const pages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
  const current = Math.min(page, pages);
  const visible = rows.slice((current - 1) * PAGE_SIZE, current * PAGE_SIZE);

  const optionsFor = (key: FilterKey) => {
    const pool = filterPeople(data.people, filters, [key]);
    if (key === "age") {
      return data.aging_buckets.map((b) => ({ value: b.id, label: b.label, count: pool.filter((p) => p.aging === b.id).length }));
    }
    const pick = key === "bu" ? (p: BenchPerson) => p.business_unit : key === "skill" ? (p: BenchPerson) => p.primary_skill : personLocation;
    return countBy(pool, pick).map((c) => ({ value: c.name, label: c.name, count: c.count }));
  };

  const set = (updates: Parameters<typeof onChange>[0]) => {
    setPage(1);
    onChange(updates);
  };
  const onSort = (key: SortKey) =>
    setSort((prev) => (prev.key === key ? { key, dir: prev.dir === "asc" ? "desc" : "asc" } : { key, dir: key === "bench_days" ? "desc" : "asc" }));

  const ageLabel = (id: string) => data.aging_buckets.find((b) => b.id === id)?.label ?? id;
  const activeChips = [
    ...filters.bu.map((v) => ({ key: "bu" as const, value: v, label: `Business unit: ${v}` })),
    ...filters.skill.map((v) => ({ key: "skill" as const, value: v, label: `Primary skill: ${v}` })),
    ...filters.loc.map((v) => ({ key: "loc" as const, value: v, label: `Location: ${v}` })),
    ...filters.age.map((v) => ({ key: "age" as const, value: v, label: `Bench aging: ${ageLabel(v)}` })),
  ];

  const runExport = async () => {
    setExporting(true);
    setExportError(null);
    try {
      await downloadFile("/bench/export.xlsx", "Talent-Pool.xlsx", {
        status: filters.status,
        bu: filters.bu,
        skill: filters.skill,
        age: filters.age,
        loc: filters.loc,
        q: filters.q || null,
      });
    } catch (err) {
      setExportError(err instanceof ApiError ? err.message : "The export could not be created.");
    } finally {
      setExporting(false);
    }
  };

  const head = "px-2.5 py-2 text-left text-[0.6875rem] font-semibold whitespace-nowrap text-ink";
  const headInner = "inline-flex items-center gap-1";
  const cell = "px-2.5 py-1.5 align-middle text-xs text-ink-soft";

  return (
    <section aria-labelledby="talent-pool-heading" className="rv-frame min-w-0 rounded-xl">
      <header className="flex flex-col gap-2 px-3.5 pt-3 xl:flex-row xl:items-start xl:justify-between">
        <div className="min-w-0">
          <h2 id="talent-pool-heading" className="text-sm font-semibold tracking-[-0.011em] text-ink">
            Available (Bench) Talent
          </h2>
          <p className="mt-0.5 text-xs text-muted">Use the filters below to find and manage bench employees.</p>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <div role="group" aria-label="Bench status" className="flex flex-wrap gap-1.5">
            {data.statuses.map((s) => {
              const available = s.count !== null;
              const active = available && filters.status === s.id;
              const chip = (
                <button
                  type="button"
                  aria-pressed={active}
                  disabled={!available}
                  onClick={() => set({ status: s.id === "ready" ? null : s.id })}
                  className={`inline-flex h-7 items-center gap-1.5 rounded-full px-2.5 text-xs transition-colors disabled:cursor-not-allowed ${
                    active
                      ? "bg-primary-soft font-medium text-ink ring-1 ring-primary/40"
                      : available
                        ? "bg-surface text-ink-soft ring-1 ring-hairline hover:bg-canvas"
                        : "bg-canvas/60 text-muted ring-1 ring-hairline"
                  }`}
                >
                  <span aria-hidden="true" className={`h-1.5 w-1.5 rounded-full ${available ? STATUS_DOT[s.id] : "bg-border"}`} />
                  {s.label}
                  <span className={`tabular-nums ${active ? "rounded-full bg-surface/80 px-1.5 text-[0.6875rem] font-semibold" : "text-[0.6875rem]"}`}>
                    {available ? integer(s.count) : DASH}
                  </span>
                </button>
              );
              const hint = !available
                ? NEEDS_BENCH_DATA
                : s.id === "future"
                  ? `Hours this month, none in the next ${data.future_bench_months} months${data.future_window_label ? ` (${data.future_window_label})` : ""}.`
                  : `No hours recorded for ${data.month_label}.`;
              return (
                <Tooltip key={s.id} content={hint}>
                  {available ? chip : <span tabIndex={0} className="inline-flex outline-none">{chip}</span>}
                </Tooltip>
              );
            })}
          </div>
          <p className="text-[0.6875rem] whitespace-nowrap text-muted">
            Showing {integer(rows.length)} of {integer(ofStatus.length)}
          </p>
        </div>
      </header>

      <div className="mx-3.5 mt-3 border-t border-hairline pt-3">
        <label htmlFor="talent-pool-search" className="text-xs font-medium text-ink">
          Search by name / Employee ID / skill / designation
        </label>
        <div className="mt-1.5 flex flex-col gap-2 sm:flex-row">
          <div className="relative min-w-0 flex-1">
            <Search aria-hidden="true" className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted" />
            <input
              id="talent-pool-search"
              type="search"
              value={filters.q}
              onChange={(event) => set({ q: event.target.value || null })}
              placeholder='Search by employee name, ID, skill, or designation (e.g., "Data Engineering")'
              className="rv-field h-8 w-full rounded-lg bg-surface pr-8 pl-8 text-xs text-ink placeholder:text-muted focus:outline-none [&::-webkit-search-cancel-button]:hidden"
            />
            {filters.q ? (
              <button
                type="button"
                aria-label="Clear search"
                onClick={() => set({ q: null })}
                className="absolute top-1/2 right-2 grid h-6 w-6 -translate-y-1/2 place-items-center rounded-md text-muted hover:bg-canvas hover:text-ink"
              >
                <X aria-hidden="true" className="h-3.5 w-3.5" />
              </button>
            ) : null}
          </div>
          <button
            type="button"
            onClick={() => void runExport()}
            disabled={exporting}
            className={`${buttonClass} shrink-0 text-success-ink`}
          >
            {exporting ? (
              <LoaderCircle aria-hidden="true" className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <FileSpreadsheet aria-hidden="true" className="h-3.5 w-3.5" />
            )}
            {exporting ? "Preparing Excel" : "Export to Excel"}
          </button>
        </div>
        {exportError ? (
          <p role="alert" className="mt-1.5 text-xs text-error-ink">
            {exportError}
          </p>
        ) : null}
        {activeChips.length > 0 ? (
          <div className="mt-2 flex flex-wrap items-center gap-1.5">
            {activeChips.map((chip) => (
              <span key={`${chip.key}-${chip.value}`} className="inline-flex h-6 items-center gap-1 rounded-full bg-primary-soft pr-1 pl-2 text-[0.6875rem] text-ink">
                {chip.label}
                <button
                  type="button"
                  aria-label={`Remove ${chip.label}`}
                  onClick={() => set({ [chip.key]: filters[chip.key].filter((v) => v !== chip.value) })}
                  className="grid h-5 w-5 place-items-center rounded-full text-muted hover:bg-surface hover:text-ink"
                >
                  <X aria-hidden="true" className="h-3 w-3" />
                </button>
              </span>
            ))}
            <button type="button" className={quietButtonClass} onClick={() => set({ bu: [], skill: [], loc: [], age: [] })}>
              Clear all
            </button>
          </div>
        ) : null}
      </div>

      <div className="rv-scroll mt-3 overflow-x-auto">
        <table className="w-full min-w-[64rem] border-collapse">
          <thead>
            <tr className="border-y border-hairline bg-canvas/50">
              <th scope="col" className={`${head} pl-3.5`}>
                <span className={headInner}>Employee ID<SortButton label="Employee ID" sortKey="code" sort={sort} onSort={onSort} /></span>
              </th>
              <th scope="col" className={head}>
                <span className={headInner}>Employee Name<SortButton label="Employee Name" sortKey="name" sort={sort} onSort={onSort} /></span>
              </th>
              <th scope="col" className={head}>
                <span className={headInner}>
                  Bench Days
                  <ColumnFilter label="Bench aging" options={optionsFor("age")} selected={filters.age} onChange={(v) => set({ age: v })} />
                  <SortButton label="Bench Days" sortKey="bench_days" sort={sort} onSort={onSort} />
                </span>
              </th>
              <th scope="col" className={head}>
                <span className={headInner}>
                  Location
                  <ColumnFilter label="Location" options={optionsFor("loc")} selected={filters.loc} onChange={(v) => set({ loc: v })} />
                  <SortButton label="Location" sortKey="location" sort={sort} onSort={onSort} />
                </span>
              </th>
              <th scope="col" className={head}>Total Exp</th>
              <th scope="col" className={head}>
                <span className={headInner}>
                  Current BU
                  <ColumnFilter label="Current BU" options={optionsFor("bu")} selected={filters.bu} onChange={(v) => set({ bu: v })} />
                  <SortButton label="Current BU" sortKey="business_unit" sort={sort} onSort={onSort} />
                </span>
              </th>
              <th scope="col" className={head}>
                <span className={headInner}>
                  Primary Skill
                  <ColumnFilter label="Primary skill" options={optionsFor("skill")} selected={filters.skill} onChange={(v) => set({ skill: v })} />
                  <SortButton label="Primary Skill" sortKey="primary_skill" sort={sort} onSort={onSort} />
                </span>
              </th>
              <th scope="col" className={head}>Status</th>
              <th scope="col" className={head}>Sub-Status</th>
              <th scope="col" className={head}>Remarks</th>
              <th scope="col" className={`${head} pr-3.5`}>Actions</th>
            </tr>
          </thead>
          <tbody>
            {visible.length === 0 ? (
              <tr>
                <td colSpan={11} className="px-4 py-10 text-center text-xs text-muted">
                  {ofStatus.length === 0 ? "No one is in this group this month" : "No employees match these filters"}
                </td>
              </tr>
            ) : (
              visible.map((p) => (
                <tr key={p.key} className="border-b border-hairline last:border-b-0 hover:bg-canvas/40">
                  <td className={`${cell} pl-3.5 tabular-nums text-ink-soft`}>{p.code}</td>
                  <td className={`${cell} font-medium text-ink`}>{p.name}</td>
                  <td className={`${cell} tabular-nums`}>
                    <Tooltip content={benchDaysHint(p, data.history.available)}>
                      <span tabIndex={0} className="outline-none">
                        {p.bench_days === null ? <span className="text-muted">{DASH}</span> : integer(p.bench_days)}
                      </span>
                    </Tooltip>
                  </td>
                  <td className={cell}>{p.location || <span className="text-muted">{DASH}</span>}</td>
                  <td className={`${cell} tabular-nums whitespace-nowrap`}>
                    {p.total_experience_years === null ? (
                      <Unavailable reason="No joining date in ZingHR." />
                    ) : (
                      <Tooltip content="Time since the ZingHR joining date. Experience before joining is not included.">
                        <span tabIndex={0} className="outline-none">
                          {p.total_experience_years.toFixed(1)} yrs
                        </span>
                      </Tooltip>
                    )}
                  </td>
                  <td className={cell}>{p.business_unit}</td>
                  <td className={cell}>{p.primary_skill}</td>
                  <td className={cell}>
                    <span className={`inline-flex h-5 items-center rounded-md px-1.5 text-[0.6875rem] font-medium whitespace-nowrap ${STATUS_PILL[p.status]}`}>
                      {p.status_label}
                    </span>
                  </td>
                  <td className={cell}>
                    <Unavailable />
                  </td>
                  <td className={cell}>
                    <Unavailable />
                  </td>
                  <td className={`${cell} pr-3.5`}>
                    <div className="flex items-center gap-1.5">
                      <SkillsButton person={p} />
                      <Tooltip content="Blocking needs the bench dataset and a sign-in. Not available yet.">
                        <span tabIndex={0} className="inline-flex outline-none">
                          <button type="button" disabled className={`${buttonClass} h-6 px-2 text-[0.6875rem] text-error-ink`}>
                            Block
                          </button>
                        </span>
                      </Tooltip>
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
      <div className="px-3.5 py-2">
        <TablePagination page={current} pages={pages} total={rows.length} pageSize={PAGE_SIZE} onChange={setPage} itemLabel="employees" />
      </div>
    </section>
  );
}
