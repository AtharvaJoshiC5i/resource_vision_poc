import { useMemo, type CSSProperties, type ReactNode } from "react";
import { ArrowRight, Info } from "lucide-react";

import type { BenchData, BenchPerson } from "../../api/types";
import { quietButtonClass } from "../../components/ui/primitives";
import { Tooltip } from "../../components/ui/Tooltip";
import { integer } from "../../lib/format";
import { countBy, filterPeople, percent, type BenchFilters } from "./benchFilters";

type Tone = "primary" | "success" | "warning" | "future" | "muted";

const TONE: Record<Tone, { text: string; bar: string }> = {
  primary: { text: "text-primary", bar: "bg-primary" },
  success: { text: "text-success-ink", bar: "bg-success" },
  warning: { text: "text-warning-ink", bar: "bg-warning" },
  future: { text: "text-purple-indigo", bar: "bg-lavender-medium" },
  muted: { text: "text-muted", bar: "bg-border" },
};

/** Aging circles run from fresh (green) to long (red). */
const AGING_COLOUR: Record<string, string> = {
  "0-15": "var(--color-success)",
  "16-30": "var(--color-warning)",
  "31-60": "color-mix(in srgb, var(--color-warning) 45%, var(--color-error))",
  "60+": "var(--color-error)",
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
  value: number | null;
  share: number | null;
  caption: string;
  tone: Tone;
  hint?: string;
}) {
  const style = TONE[tone];
  return (
    <div className="rv-frame min-w-0 rounded-xl px-3.5 py-2.5">
      <p className="flex min-w-0 items-center gap-1.5 text-xs font-medium text-ink">
        <span className="truncate">{label}</span>
        {hint ? (
          <Tooltip content={hint}>
            <span tabIndex={0} aria-label={`About ${label}`} className="inline-flex shrink-0 text-muted outline-none">
              <Info aria-hidden="true" className="h-3 w-3" />
            </span>
          </Tooltip>
        ) : null}
      </p>
      <p className={`mt-0.5 text-xl font-semibold leading-7 tracking-[-0.019em] tabular-nums ${style.text}`}>
        {value === null ? "—" : integer(value)}
      </p>
      <div className="mt-1.5 h-1 overflow-hidden rounded-full bg-canvas" aria-hidden="true">
        <div className={`h-full rounded-full ${style.bar}`} style={{ width: `${Math.min(100, Math.max(0, (share ?? 0) * 100))}%` }} />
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
      <span className="text-[0.6875rem] tabular-nums text-muted">{percent(count, total)} of bench</span>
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
    return <p className="px-1 py-6 text-center text-xs text-muted">No one is on the bench this month</p>;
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

/** Keeps every value of the full bench in a stable order, with counts from the people in view. */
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
  data: BenchData;
  filters: BenchFilters;
  onChange: (updates: Partial<Record<"bu" | "skill" | "age", string[]>>) => void;
  onOpenPool: () => void;
}) {
  const { summary } = data;
  const bench = useMemo(() => data.people.filter((p) => p.status === "ready"), [data.people]);
  const scoped = { ...filters, status: "ready" as const, loc: [], q: "" };

  const units = stableCounts(bench, filterPeople(bench, scoped, ["bu"]), (p) => p.business_unit);
  const skills = stableCounts(bench, filterPeople(bench, scoped, ["skill"]), (p) => p.primary_skill);
  const agingPeople = filterPeople(bench, scoped, ["age"]);
  const inView = filterPeople(bench, scoped).length;
  const unknownAge = agingPeople.filter((p) => p.aging === null).length;
  const selectionCount = filters.bu.length + filters.skill.length + filters.age.length;

  const toggleOne = (key: "bu" | "skill", name: string) =>
    onChange({ [key]: filters[key].length === 1 && filters[key][0] === name ? [] : [name] });
  const toggleAge = (id: string) =>
    onChange({ age: filters.age.includes(id) ? filters.age.filter((a) => a !== id) : [...filters.age, id] });

  const share = (n: number | null) => (n === null || !summary.total ? null : n / summary.total);
  const ofWorkforce = (n: number) => `${percent(n, summary.total)} of workforce`;
  const showing = `Showing ${integer(inView)} of ${integer(summary.bench)}`;

  return (
    <div className="space-y-2.5">
      <div className="grid grid-cols-2 gap-2.5 md:grid-cols-3 lg:grid-cols-5">
        <SummaryCard
          label="Total workforce"
          value={summary.total}
          share={summary.total ? 1 : 0}
          caption="Across all business units"
          tone="primary"
          hint={`Employees on the HR record and employed in ${data.month_label}.`}
        />
        <SummaryCard
          label="On project (Billable)"
          value={summary.on_project}
          share={share(summary.on_project)}
          caption={ofWorkforce(summary.on_project)}
          tone="success"
          hint={`Based on hours planned in Project Track for ${data.month_label}. Billability is not recorded yet.`}
        />
        <SummaryCard
          label="Available (Bench)"
          value={summary.bench}
          share={share(summary.bench)}
          caption={ofWorkforce(summary.bench)}
          tone="warning"
          hint={`No hours recorded for ${data.month_label}, or only zero-hour rows. Leaves the bench as soon as hours are added.`}
        />
        <SummaryCard
          label="In transition (Future Bench)"
          value={summary.future_bench}
          share={share(summary.future_bench)}
          caption={ofWorkforce(summary.future_bench)}
          tone="future"
          hint={`Has hours in ${data.month_label} but none in the next ${data.future_bench_months} months${
            data.future_window_label ? ` (${data.future_window_label})` : ""
          }.`}
        />
        <SummaryCard
          label="Support & Enablement"
          value={summary.support}
          share={null}
          caption="Awaiting bench data"
          tone="muted"
          hint="Needs the bench dataset. Not derived from Project Track or ZingHR."
        />
      </div>

      <p className="flex flex-wrap items-center gap-x-2 gap-y-1 px-1 text-[0.6875rem] text-muted">
        <span>
          Derived from Project Track hours and ZingHR for {data.month_label}. Future bench looks {data.future_bench_months}{" "}
          {data.future_bench_months === 1 ? "month" : "months"} ahead.
        </span>
        {summary.not_classified > 0 ? (
          <span>
            {integer(summary.not_classified)} {summary.not_classified === 1 ? "person has" : "people have"} hours this month
            but no valid HR record, so {summary.not_classified === 1 ? "is" : "are"} not counted.
          </span>
        ) : null}
      </p>

      {selectionCount > 0 ? (
        <div className="rv-frame flex flex-wrap items-center justify-between gap-2 rounded-xl px-3.5 py-1.5">
          <p className="text-xs text-ink-soft">
            <span className="font-semibold tabular-nums text-ink">{integer(inView)}</span> bench{" "}
            {inView === 1 ? "employee matches" : "employees match"} your selection
          </p>
          <div className="flex items-center gap-1">
            <button type="button" className={quietButtonClass} onClick={() => onChange({ bu: [], skill: [], age: [] })}>
              Clear selection
            </button>
            <button type="button" className={quietButtonClass} onClick={onOpenPool}>
              Show in table
              <ArrowRight aria-hidden="true" className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      ) : null}

      <div className="grid grid-cols-1 items-start gap-2.5 lg:grid-cols-2">
        <Panel
          title="Available (Bench) by Business Unit"
          meta={showing}
          footer="Click a unit to view details. Click again to clear the selection."
        >
          <ShareGrid items={units} selected={filters.bu} onToggle={(name) => toggleOne("bu", name)} />
        </Panel>

        <div className="grid min-w-0 gap-2.5">
          <Panel
            title="Available (Bench) by Primary Skill"
            meta={showing}
            footer="Click a skill to filter the table. Click again to clear. Primary skill is the ZingHR primary practice."
          >
            <ShareGrid items={skills} selected={filters.skill} onToggle={(name) => toggleOne("skill", name)} />
          </Panel>

          <Panel
            title="Bench Aging"
            meta="Select one or more ranges to filter the workforce"
            footer={
              data.history.available
                ? `Estimated from monthly hours: counted from the month after the last hours, to today.${
                    unknownAge ? ` ${unknownAge} with no recorded hours not included.` : ""
                  }`
                : "Bench days are not known: hours before the reporting window could not be read."
            }
          >
            <div role="group" aria-label="Bench aging ranges" className="grid grid-cols-2 gap-2 sm:grid-cols-4">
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
