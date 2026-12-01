import { useMemo, useState } from "react";
import { ArrowDown, ArrowUp, ArrowUpDown, Check, FileSpreadsheet, Filter, LoaderCircle, Search, X } from "lucide-react";

import { ApiError, downloadFile } from "../../api/client";
import type { BenchEmployees, BenchPerson } from "../../api/types";
import { TablePagination } from "../../components/ui/TablePagination";
import { Tooltip } from "../../components/ui/Tooltip";
import { buttonClass, quietButtonClass } from "../../components/ui/primitives";
import { integer } from "../../lib/format";
import { AnchoredPopover } from "./AnchoredPopover";
import {
  benchDaysHint,
  countBy,
  filterPeople,
  formatDay,
  hasFilters,
  NO_FILTERS,
  NOT_RECORDED,
  personLocation,
  statusStyle,
  type BenchFilters,
  type FilterKey,
} from "./benchFilters";

const PAGE_SIZE = 25;
const DASH = "—";

type SortKey = "code" | "name" | "bench_days" | "location" | "total_experience_years" | "business_unit" | "primary_practice";

function compare(a: BenchPerson, b: BenchPerson, key: SortKey): number {
  if (key === "bench_days" || key === "total_experience_years") return (a[key] ?? -1) - (b[key] ?? -1);
  const pick = (p: BenchPerson) => (key === "location" ? personLocation(p) : p[key]);
  return pick(a).localeCompare(pick(b), undefined, { sensitivity: "base", numeric: true });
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
      triggerClassName={`grid h-4 w-4 shrink-0 place-items-center rounded transition-colors hover:bg-canvas ${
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
      className={`grid h-4 w-4 shrink-0 place-items-center rounded transition-colors hover:bg-canvas ${active ? "text-primary" : "text-muted"}`}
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
      triggerClassName={`${buttonClass} h-6 px-1.5! text-[0.65625rem]!`}
      trigger="Skills"
    >
      <div className="border-b border-hairline px-3 py-2.5">
        <p className="truncate text-xs font-medium text-ink">{person.name}</p>
        <p className="text-xs text-muted">Primary practice: {person.primary_practice}</p>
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

function Missing({ reason }: { reason: string }) {
  return (
    <Tooltip content={reason}>
      <span tabIndex={0} className="text-muted outline-none">
        {DASH}
      </span>
    </Tooltip>
  );
}

const PILL = "inline-flex min-h-5 items-center rounded-full px-2 text-[0.65625rem] font-medium whitespace-nowrap";

function StatusPill({ person }: { person: BenchPerson }) {
  const pill = `${PILL} ${statusStyle(person.status).pill}`;
  if (person.recorded_status === person.status) return <span className={pill}>{person.status}</span>;
  const recorded = person.recorded_status ? `Recorded status: ${person.recorded_status}.` : "No status recorded.";
  return (
    <Tooltip content={`${recorded} Shown as ${person.status}.`}>
      <span tabIndex={0} className={`${pill} outline-none`}>
        {person.status}
      </span>
    </Tooltip>
  );
}

/** How the people under one status pill split by Sub-Status, smallest count first. */
function SubStatusCounts({ people }: { people: BenchPerson[] }) {
  const counts = countBy(people, (p) => (p.sub_status === NOT_RECORDED ? "No Sub-Status" : p.sub_status)).sort(
    (a, b) => a.count - b.count || a.name.localeCompare(b.name),
  );
  return (
    <span className="block min-w-40 text-left">
      {counts.length === 0 ? <span className="block">No employees</span> : null}
      {counts.map(({ name, count }) => (
        <span key={name} className="flex items-baseline justify-between gap-4">
          <span>{name}</span>
          <span className="tabular-nums">{integer(count)}</span>
        </span>
      ))}
    </span>
  );
}

/** Block state and eligibility. Blocking itself is not available until sign-in exists. */
function BlockButton({ person }: { person: BenchPerson }) {
  const { block } = person;
  const hint = block
    ? [
        "Blocked",
        block.account_lead ? `Account lead: ${block.account_lead}` : null,
        block.business_unit ? `Business unit: ${block.business_unit}` : null,
        block.expires_on ? `Until ${formatDay(block.expires_on)}` : null,
        block.reason ? `Reason: ${block.reason}` : null,
      ]
        .filter(Boolean)
        .join(" · ")
    : person.block_eligible
      ? "Eligible to block. Blocking needs sign-in, which is not set up yet."
      : "Only True Bench employees with Sub-Status Available can be blocked.";
  return (
    <Tooltip content={hint}>
      <span tabIndex={0} className="inline-flex outline-none">
        <button type="button" disabled className={`${buttonClass} h-6 px-1.5! text-[0.65625rem]! text-error-ink`}>
          {block ? "Blocked" : "Block"}
        </button>
      </span>
    </Tooltip>
  );
}

const FILTER_NAMES: Record<FilterKey, string> = {
  bu: "Business unit",
  practice: "Primary practice",
  age: "Days on bench",
  loc: "Location",
  st: "Status",
  sub: "Sub-Status",
};

const PICK: Record<Exclude<FilterKey, "age">, (p: BenchPerson) => string> = {
  bu: (p) => p.business_unit,
  practice: (p) => p.primary_practice,
  loc: personLocation,
  st: (p) => p.status,
  sub: (p) => p.sub_status,
};

export function TalentPool({
  data,
  filters,
  onChange,
}: {
  data: BenchEmployees;
  filters: BenchFilters;
  onChange: (updates: Partial<Record<FilterKey, string[]> & { q: string | null }>) => void;
}) {
  const [sort, setSort] = useState<{ key: SortKey; dir: "asc" | "desc" }>({ key: "name", dir: "asc" });
  const [page, setPage] = useState(1);
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);

  const people = data.employees;
  const rows = useMemo(() => {
    const list = filterPeople(people, filters);
    const dir = sort.dir === "asc" ? 1 : -1;
    // In name order the status groups come first, in pill order, whichever way the names run.
    const group = (p: BenchPerson) => (sort.key === "name" ? data.statuses.indexOf(p.status) : 0);
    return [...list].sort((a, b) => group(a) - group(b) || compare(a, b, sort.key) * dir || a.name.localeCompare(b.name));
  }, [people, filters, sort, data.statuses]);

  const pages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
  const current = Math.min(page, pages);
  const visible = rows.slice((current - 1) * PAGE_SIZE, current * PAGE_SIZE);

  const optionsFor = (key: FilterKey) => {
    const pool = filterPeople(people, filters, [key]);
    if (key === "age") {
      return data.aging_buckets.map((b) => ({ value: b.id, label: b.label, count: pool.filter((p) => p.aging === b.id).length }));
    }
    const counted = countBy(pool, PICK[key]).map((c) => ({ value: c.name, label: c.name, count: c.count }));
    if (key !== "st") return counted;
    // The three statuses are always offered, in order.
    return data.statuses.map((s) => ({ value: s, label: s, count: counted.find((c) => c.value === s)?.count ?? 0 }));
  };
  const statusPool = filterPeople(people, filters, ["st"]);

  const set = (updates: Parameters<typeof onChange>[0]) => {
    setPage(1);
    onChange(updates);
  };
  const onSort = (key: SortKey) =>
    setSort((prev) =>
      prev.key === key
        ? { key, dir: prev.dir === "asc" ? "desc" : "asc" }
        : { key, dir: key === "bench_days" || key === "total_experience_years" ? "desc" : "asc" },
    );

  const ageLabel = (id: string) => data.aging_buckets.find((b) => b.id === id)?.label ?? id;
  const activeChips = (Object.keys(FILTER_NAMES) as FilterKey[]).flatMap((key) =>
    filters[key].map((value) => ({ key, value, label: `${FILTER_NAMES[key]}: ${key === "age" ? ageLabel(value) : value}` })),
  );

  const runExport = async () => {
    setExporting(true);
    setExportError(null);
    try {
      await downloadFile("/bench-management/non-billable-employees/export.xlsx", "Non-billable-employees.xlsx", {
        ...filters,
        q: filters.q || null,
      });
    } catch (err) {
      setExportError(err instanceof ApiError ? err.message : "The export could not be created.");
    } finally {
      setExporting(false);
    }
  };

  const head = "px-1 py-2 text-left align-middle text-[0.65625rem] leading-tight font-semibold text-ink xl:px-1.5";
  const cell = "px-1 py-1.5 align-middle text-[0.65625rem] text-ink-soft xl:px-1.5 xl:text-[0.6875rem]";

  const column = (label: string, sortKey: SortKey | null = null, filterKey: FilterKey | null = null, edge = "") => (
    <th scope="col" className={`${head} ${edge}`}>
      <span className="inline-flex items-center gap-0.5">
        {label}
        {filterKey ? (
          <ColumnFilter
            label={FILTER_NAMES[filterKey]}
            options={optionsFor(filterKey)}
            selected={filters[filterKey]}
            onChange={(v) => set({ [filterKey]: v })}
          />
        ) : null}
        {sortKey ? <SortButton label={label} sortKey={sortKey} sort={sort} onSort={onSort} /> : null}
      </span>
    </th>
  );
  const text = (value: string | null) => (value && value !== NOT_RECORDED ? value : <span className="text-muted">{DASH}</span>);

  return (
    <section aria-labelledby="talent-pool-heading" className="rv-frame min-w-0 rounded-xl">
      <header className="flex flex-wrap items-start justify-between gap-2 px-3.5 pt-3">
        <div className="min-w-0">
          <h2 id="talent-pool-heading" className="text-sm font-semibold tracking-[-0.011em] text-ink">
            Non-billable Employees
          </h2>
          <p className="mt-0.5 text-xs text-muted">Use the controls in the table header to filter employees</p>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <div role="group" aria-label="Bench status" className="flex flex-wrap gap-1.5">
            {[data.total_status, ...data.statuses].map((status) => {
              // The total pill stands for everyone, so it is selected when no status is.
              const total = status === data.total_status;
              const active = total ? filters.st.length === 0 : filters.st.includes(status);
              const inGroup = total ? statusPool : statusPool.filter((p) => p.status === status);
              const pill = (
                <button
                  key={status}
                  type="button"
                  aria-pressed={active}
                  onClick={() => set({ st: total || (active && filters.st.length === 1) ? [] : [status] })}
                  className={`inline-flex h-7 items-center gap-1.5 rounded-full px-2.5 text-xs outline-none transition-colors focus-visible:ring-2 focus-visible:ring-primary/30 ${
                    active ? "bg-primary-soft font-medium text-ink ring-1 ring-primary/40" : "bg-surface text-ink-soft ring-1 ring-hairline hover:bg-canvas"
                  }`}
                >
                  <span aria-hidden="true" className={`h-1.5 w-1.5 rounded-full ${statusStyle(status).dot}`} />
                  {status}
                  <span className={`text-[0.6875rem] tabular-nums ${active ? "rounded-full bg-surface/80 px-1.5 font-semibold" : ""}`}>
                    {integer(inGroup.length)}
                  </span>
                </button>
              );
              if (total) return pill;
              return (
                <Tooltip key={status} side="bottom" content={<SubStatusCounts people={inGroup} />}>
                  {pill}
                </Tooltip>
              );
            })}
          </div>
          <p className="text-[0.6875rem] whitespace-nowrap text-muted">
            Showing {integer(rows.length)} of {integer(people.length)}
          </p>
        </div>
      </header>

      <div className="mx-3.5 mt-3 border-t border-hairline pt-3">
        <label htmlFor="talent-pool-search" className="text-xs font-medium text-ink">
          Search by name / Employee ID / skill
        </label>
        <div className="mt-1.5 flex flex-col gap-2 sm:flex-row">
          <div className="relative min-w-0 flex-1">
            <Search aria-hidden="true" className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted" />
            <input
              id="talent-pool-search"
              type="search"
              value={filters.q}
              onChange={(event) => set({ q: event.target.value || null })}
              placeholder="Search by employee name, ID or skill"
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
        {hasFilters(filters) ? (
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
            <button type="button" className={quietButtonClass} onClick={() => set(NO_FILTERS)}>
              Clear all filters
            </button>
          </div>
        ) : null}
      </div>

      <div className="rv-scroll mt-3 overflow-x-auto">
        <table className="w-full border-collapse">
          <thead>
            <tr className="border-y border-hairline bg-canvas/50">
              {column("Emp ID", "code", null, "pl-2.5!")}
              {column("Name", "name")}
              {column("Bench Days", "bench_days", "age")}
              {column("Location", "location", "loc")}
              {column("Total Exp", "total_experience_years")}
              {column("Current BU", "business_unit", "bu")}
              {column("Primary Practice", "primary_practice", "practice")}
              {column("Status", null, "st")}
              {column("Sub-Status", null, "sub")}
              {column("Remarks")}
              {column("Actions", null, null, "pr-2.5!")}
            </tr>
          </thead>
          <tbody>
            {visible.length === 0 ? (
              <tr>
                <td colSpan={11} className="px-4 py-10 text-center text-xs text-muted">
                  {people.length === 0 ? "No non-billable employees" : "No employees match these filters"}
                </td>
              </tr>
            ) : (
              visible.map((p) => (
                <tr key={p.key} className="border-b border-hairline last:border-b-0 hover:bg-canvas/40">
                  <td className={`${cell} pl-2.5! whitespace-nowrap tabular-nums`}>{p.code}</td>
                  <td className={`${cell} font-medium whitespace-nowrap text-ink`}>{p.name}</td>
                  <td className={`${cell} tabular-nums`}>
                    {p.bench_days === null ? (
                      <Missing reason={benchDaysHint(p)} />
                    ) : (
                      <Tooltip content={benchDaysHint(p)}>
                        <span tabIndex={0} className="outline-none">
                          {integer(p.bench_days)}
                        </span>
                      </Tooltip>
                    )}
                  </td>
                  <td className={cell}>{text(p.location)}</td>
                  <td className={`${cell} tabular-nums whitespace-nowrap`}>
                    {p.total_experience_years === null ? (
                      <Missing reason="No readable total experience in the project sample." />
                    ) : (
                      `${p.total_experience_years.toFixed(1)} yrs`
                    )}
                  </td>
                  <td className={cell}>{text(p.business_unit)}</td>
                  <td className={cell}>{text(p.primary_practice)}</td>
                  <td className={cell}>
                    <StatusPill person={p} />
                  </td>
                  <td className={cell}>
                    {p.sub_status === NOT_RECORDED ? (
                      text(null)
                    ) : (
                      <span className={`${PILL} ${statusStyle(p.status).pill}`}>{p.sub_status}</span>
                    )}
                  </td>
                  <td className={cell}>
                    {p.remarks ? (
                      <Tooltip content={p.remarks}>
                        <span tabIndex={0} className="block max-w-18 truncate outline-none xl:max-w-24">
                          {p.remarks}
                        </span>
                      </Tooltip>
                    ) : (
                      text(null)
                    )}
                  </td>
                  <td className={`${cell} pr-2.5!`}>
                    <div className="flex items-center gap-1">
                      <SkillsButton person={p} />
                      <BlockButton person={p} />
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
