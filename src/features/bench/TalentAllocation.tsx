import type { CSSProperties, ReactNode } from "react";
import { ArrowRight, Info } from "lucide-react";

import type { BenchEmployees, BenchPerson } from "../../api/types";
import { quietButtonClass } from "../../components/ui/primitives";
import { Tooltip } from "../../components/ui/Tooltip";
import { integer } from "../../lib/format";
import { countBy, filterPeople, hasFilters, NO_FILTERS, percent, wholePercent, type BenchFilters } from "./benchFilters";

type Tone = "primary" | "success" | "warning" | "future" | "caution";

const TONE: Record<Tone, { text: string; bar: string }> = {
  primary: { text: "text-primary", bar: "bg-primary" },
  success: { text: "text-success-ink", bar: "bg-success" },
  warning: { text: "text-warning-ink", bar: "bg-warning" },
  future: { text: "text-purple-indigo", bar: "bg-lavender-medium" },
  caution: { text: "text-[color-mix(in_srgb,var(--color-caution)_52%,var(--color-ink))]", bar: "bg-caution" },
};

/** Aging circles run from fresh (green) to long (red). */
const AGING_COLOUR: Record<string, string> = {
  "0-30": "var(--color-success)",
  "31-60": "var(--color-warning)",
  "61-90": "color-mix(in srgb, var(--color-warning) 45%, var(--color-error))",
  "91+": "var(--color-error)",
};

function SummaryCard({
  label,
  value,
  share,
  caption,
  tone,
  hint,
}: {
  label: string;
  value: number;
  share: number;
  caption: string;
  tone: Tone;
  hint?: string;
}) {
  const style = TONE[tone];
  return (
    <div className="rv-frame flex min-w-0 flex-col rounded-xl px-3.5 py-2.5">
      <p className="flex min-w-0 items-center gap-1.5 text-xs font-medium text-ink">
        <span className="min-w-0">{label}</span>
        {hint ? (
          <Tooltip content={hint}>
            <span tabIndex={0} aria-label={`About ${label}`} className="inline-flex shrink-0 text-muted outline-none">
              <Info aria-hidden="true" className="h-3 w-3" />
            </span>
          </Tooltip>
        ) : null}
      </p>
      <p className={`mt-auto pt-0.5 text-xl font-semibold leading-7 tracking-[-0.019em] tabular-nums ${style.text}`}>
        {integer(value)}
      </p>
      <div className="mt-1.5 h-1 overflow-hidden rounded-full bg-canvas" aria-hidden="true">
        <div className={`h-full rounded-full ${style.bar}`} style={{ width: `${Math.min(100, Math.max(0, share * 100))}%` }} />
      </div>
      <p className="mt-1.5 truncate text-[0.6875rem] text-muted">{caption}</p>
    </div>
  );
}

function Panel({
  title,
  meta,
  footer,
  children,
  className = "",
}: {
  title: string;
  meta?: ReactNode;
  footer?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`rv-frame flex min-w-0 flex-col rounded-xl ${className}`}>
      <header className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 px-3.5 pt-2.5">
        <h2 className="text-[0.8125rem] font-semibold tracking-[-0.011em] text-ink">{title}</h2>
        {meta ? <p className="text-[0.6875rem] text-muted">{meta}</p> : null}
      </header>
      <div className="min-w-0 flex-1 px-2.5 pt-2 pb-2">{children}</div>
      {footer ? <p className="px-3.5 pb-2.5 text-[0.6875rem] text-muted">{footer}</p> : null}
    </section>
  );
}

/** One unit or skill: name, count, share of the bench in view, and a bar. Click to select, again to clear. */
function ShareTile({
  name,
  count,
  total,
  max,
  selected,
  onClick,
}: {
  name: string;
  count: number;
  total: number;
  max: number;
  selected: boolean;
  onClick: () => void;
}) {
  const empty = count === 0;
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={selected}
      className={[
        "group flex min-w-0 flex-col rounded-lg px-2.5 py-1.5 text-left transition-[background-color,box-shadow]",
        "outline-none focus-visible:ring-2 focus-visible:ring-primary/30",
        selected
          ? "bg-primary-soft ring-1 ring-primary/40"
          : "bg-surface ring-1 ring-hairline hover:bg-canvas/60",
        empty && !selected ? "opacity-55" : "",
      ].join(" ")}
    >
      <Tooltip content={name}>
        <span className="block truncate text-[0.6875rem] font-medium text-ink">{name}</span>
      </Tooltip>
      <span className="mt-0.5 text-sm font-semibold leading-5 tabular-nums text-ink">{integer(count)}</span>
      <span className="text-[0.6875rem] tabular-nums text-muted">{wholePercent(count, total)} of bench</span>
      <span className="mt-1.5 h-[3px] overflow-hidden rounded-full bg-canvas" aria-hidden="true">
        <span
          className={`block h-full rounded-full ${selected ? "bg-primary" : "bg-primary/70"}`}
          style={{ width: max ? `${Math.max(count ? 4 : 0, (count / max) * 100)}%` : "0%" }}
        />
      </span>
    </button>
  );
}

function ShareGrid({
  items,
  selected,
  onToggle,
}: {
  items: { name: string; count: number }[];
  selected: string[];
  onToggle: (name: string) => void;
}) {
  const total = items.reduce((sum, item) => sum + item.count, 0);
  const max = items.reduce((m, item) => Math.max(m, item.count), 0);
  if (items.length === 0) {
    return <p className="px-1 py-6 text-center text-xs text-muted">No non-billable employees</p>;
  }
  return (
    <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-3 lg:grid-cols-4">
      {items.map((item) => (
        <ShareTile
          key={item.name}
          name={item.name}
          count={item.count}
          total={total}
          max={max}
          selected={selected.includes(item.name)}
          onClick={() => onToggle(item.name)}
        />
      ))}
    </div>
  );
}

/** Keeps every value of the full list in a stable order, with counts from the people in view. */
function stableCounts(all: BenchPerson[], inView: BenchPerson[], pick: (p: BenchPerson) => string) {
  const counts = new Map(countBy(inView, pick).map((c) => [c.name, c.count]));
  return countBy(all, pick).map(({ name }) => ({ name, count: counts.get(name) ?? 0 }));
}

export function TalentAllocation({
  data,
  filters,
  onChange,
  onOpenPool,
}: {
  data: BenchEmployees;
  filters: BenchFilters;
  onChange: (updates: Partial<typeof NO_FILTERS>) => void;
  onOpenPool: () => void;
}) {
  const { overview, employees: people } = data;
  // The tiles respond to each other and to the day ranges, not to the table's own search and columns.
  const scoped: BenchFilters = { ...filters, loc: [], st: [], sub: [], q: "" };

  const units = stableCounts(people, filterPeople(people, scoped, ["bu"]), (p) => p.business_unit);
  const practices = stableCounts(people, filterPeople(people, scoped, ["practice"]), (p) => p.primary_practice);
  const agingPeople = filterPeople(people, scoped, ["age"]);
  const inView = filterPeople(people, filters).length;

  const toggleOne = (key: "bu" | "practice", name: string) =>
    onChange({ [key]: filters[key].length === 1 && filters[key][0] === name ? [] : [name] });
  const toggleAge = (id: string) =>
    onChange({ age: filters.age.includes(id) ? filters.age.filter((a) => a !== id) : [...filters.age, id] });

  const total = overview.total_employees;
  const others = total - overview.billable - people.length - overview.support;
  const share = (n: number) => (total ? n / total : 0);
  const ofTotal = (n: number) => `${percent(n, total)} of workforce`;
  const showing = `Showing ${integer(filterPeople(people, scoped).length)} of ${integer(people.length)}`;

  return (
    <div className="space-y-2.5">
      <div className="grid grid-cols-2 gap-2.5 md:grid-cols-3 lg:grid-cols-5">
        <SummaryCard
          label="Total employees"
          value={total}
          share={total ? 1 : 0}
          caption="Entire Workforce"
          tone="primary"
          hint="Distinct employee IDs in the project employee sample."
        />
        <SummaryCard
          label="Billable"
          value={overview.billable}
          share={share(overview.billable)}
          caption={ofTotal(overview.billable)}
          tone="success"
          hint="Marked BILLABLE in the OPS dump."
        />
        <SummaryCard
          label="Non-billable/Bench"
          value={people.length}
          share={share(people.length)}
          caption={ofTotal(people.length)}
          tone="warning"
          hint="Marked NB-BENCH in the OPS dump. These are the employees listed in the table."
        />
        <SummaryCard
          label="Leadership / Sales / Support / Data Governance"
          value={overview.support}
          share={share(overview.support)}
          caption={ofTotal(overview.support)}
          tone="future"
          hint="Matched by an OPS support status, a corporate leadership, sales or support status, or a Data Governance business unit and practice. Billable and non-billable employees are not counted here."
        />
        <SummaryCard
          label="Others (AE, DV)"
          value={others}
          share={share(others)}
          caption={ofTotal(others)}
          tone="caution"
          hint="Total employees less the other three groups."
        />
      </div>

      {data.warnings.length > 0 ? (
        <ul className="space-y-0.5 px-1 text-[0.6875rem] text-warning-ink">
          {data.warnings.map((warning) => (
            <li key={warning}>{warning}</li>
          ))}
        </ul>
      ) : null}

      {hasFilters(filters) ? (
        <div className="rv-frame flex flex-wrap items-center justify-between gap-2 rounded-xl px-3.5 py-1.5">
          <p className="text-xs text-ink-soft">
            <span className="font-semibold tabular-nums text-ink">{integer(inView)}</span> non-billable{" "}
            {inView === 1 ? "employee matches" : "employees match"} your filters
          </p>
          <div className="flex items-center gap-1">
            <button type="button" className={quietButtonClass} onClick={() => onChange(NO_FILTERS)}>
              Clear all filters
            </button>
            <button type="button" className={quietButtonClass} onClick={onOpenPool}>
              Show in table
              <ArrowRight aria-hidden="true" className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      ) : null}

      <div className="grid grid-cols-1 items-start gap-2.5 lg:grid-cols-2">
        <Panel title="Non-billable by Business Unit" meta={showing} footer="Click a unit to filter the table. Click again to clear.">
          <ShareGrid items={units} selected={filters.bu} onToggle={(name) => toggleOne("bu", name)} />
        </Panel>

        <div className="grid min-w-0 gap-2.5">
          <Panel title="Non-billable by Primary Practice" meta={showing} footer="Click a practice to filter the table. Click again to clear.">
            <ShareGrid items={practices} selected={filters.practice} onToggle={(name) => toggleOne("practice", name)} />
          </Panel>

          <Panel
            title="Days on Bench"
            meta="Select one or more ranges to filter the table"
          >
            <div role="group" aria-label="Days on bench ranges" className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {data.aging_buckets.map((bucket) => {
                const count = agingPeople.filter((p) => p.aging === bucket.id).length;
                const selected = filters.age.includes(bucket.id);
                return (
                  <button
                    key={bucket.id}
                    type="button"
                    aria-pressed={selected}
                    onClick={() => toggleAge(bucket.id)}
                    style={{ "--rv-age": AGING_COLOUR[bucket.id] } as CSSProperties}
                    className={`flex flex-col items-center gap-1 rounded-lg px-2 py-1.5 outline-none transition-colors focus-visible:ring-2 focus-visible:ring-primary/30 ${
                      selected ? "bg-primary-soft ring-1 ring-primary/40" : "hover:bg-canvas/60"
                    }`}
                  >
                    <span className="grid h-8 min-w-8 place-items-center rounded-full border-2 border-(--rv-age) bg-surface px-1 text-xs font-semibold tabular-nums text-[color-mix(in_srgb,var(--rv-age)_72%,var(--color-ink))]">
                      {integer(count)}
                    </span>
                    <span className="text-xs text-ink-soft">{bucket.label}</span>
                  </button>
                );
              })}
            </div>
          </Panel>
        </div>
      </div>
    </div>
  );
}
