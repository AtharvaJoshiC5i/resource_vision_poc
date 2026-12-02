import { useId, type ReactNode } from "react";
import { ChevronDown, ListFilter, Search, X } from "lucide-react";

/** Dashboard page rhythm: `rv-density` tightens type and spacing without clipping content. */
export function DashboardPage({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`rv-density min-w-0 w-full space-y-3 md:space-y-4 ${className}`}>{children}</div>;
}

/** Primary tables, charts and matrices, on the same scroll as the rest of the page. */
export function DashboardBody({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`min-w-0 space-y-3 md:space-y-4 ${className}`}>{children}</div>;
}

/** Detail page header block (breadcrumb + profile card). */
export function DetailChrome({ children }: { children: ReactNode }) {
  return <div className="space-y-3 md:space-y-4">{children}</div>;
}

export function DetailBody({ children }: { children: ReactNode }) {
  return <div className="space-y-3 md:space-y-4">{children}</div>;
}

/** Compact search box for the filter bar. Sits first in the row, so typing is the quickest way in. */
export function FilterSearch({
  id,
  value,
  onChange,
  placeholder,
  label,
  large = false,
}: {
  id: string;
  value: string;
  onChange: (value: string) => void;
  placeholder: string;
  label: string;
  /** The page's main search: a taller, wider box that stands apart from the filters. */
  large?: boolean;
}) {
  return (
    <div className={large ? "relative w-full" : "relative w-full sm:w-60"}>
      <label htmlFor={id} className="sr-only">
        {label}
      </label>
      <Search
        aria-hidden="true"
        className={`pointer-events-none absolute top-1/2 -translate-y-1/2 text-muted ${large ? "left-3 h-3.5 w-3.5" : "left-2.5 h-3.5 w-3.5"}`}
      />
      <input
        id={id}
        type="search"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder={placeholder}
        className={`rv-field w-full rounded-lg bg-surface text-ink transition-[box-shadow] placeholder:text-muted focus:outline-none touch:h-10 touch:text-[1rem] [&::-webkit-search-cancel-button]:hidden ${
          large ? "h-9 pl-9 pr-9 text-xs" : "h-8 pl-8 pr-8 text-xs"
        }`}
      />
      {value ? (
        <button
          type="button"
          onClick={() => onChange("")}
          aria-label="Clear search"
          className="absolute right-1.5 top-1/2 grid h-5 w-5 -translate-y-1/2 place-items-center rounded-md text-muted transition-colors hover:bg-canvas hover:text-ink"
        >
          <X aria-hidden="true" className="h-3 w-3" />
        </button>
      ) : null}
    </div>
  );
}

/**
 * Dashboard command surface, one card top to bottom: title, KPI band, then an always-visible
 * filter bar sitting directly above the content it scopes. Filters are compact buttons in one row (MultiSelect `variant="pill"`); each applied
 * filter shows its value and its own clear control, and "Clear all" resets the lot.
 */
export function DashboardControlDeck({
  pageTitle,
  pageSubtitle,
  metricsTitle = "Reporting window totals",
  footnote,
  kpis,
  filterCount = 0,
  filterNote,
  filterLayout = "row",
  search,
  onReset,
  children,
}: {
  pageTitle?: string;
  pageSubtitle?: string;
  metricsTitle?: string;
  footnote?: ReactNode;
  kpis: ReactNode;
  filterCount?: number;
  /** One line under the filter bar explaining what the filters affect. */
  filterNote?: string;
  /** `grid` shows every filter at once in equal cells, with the title and Clear all in a left column. */
  filterLayout?: "row" | "grid";
  /** The page's main search, shown in its own band above the filters. */
  search?: ReactNode;
  onReset?: () => void;
  children: ReactNode;
}) {
  const footnoteId = useId();
  const filtersId = useId();

  const filtersTitle = (
    <span id={filtersId} className="inline-flex h-8 shrink-0 items-center gap-1.5 text-xs font-medium text-ink-soft">
      <ListFilter aria-hidden="true" className="h-4 w-4 text-muted" />
      Filters
      {filterCount > 0 ? (
        <span className="grid h-4.5 min-w-4.5 place-items-center rounded-full bg-primary px-1 text-[0.6875rem] font-medium leading-none tabular-nums text-surface">
          {filterCount}
        </span>
      ) : null}
    </span>
  );
  const clearAll =
    filterCount > 0 && onReset ? (
      <button
        type="button"
        onClick={onReset}
        className="inline-flex h-8 shrink-0 items-center rounded-lg px-2.5 text-xs font-medium text-primary transition-colors hover:bg-primary-soft hover:text-purple-indigo touch:h-10"
      >
        Clear all
      </button>
    ) : null;

  return (
    <section className="rv-control-deck rv-frame overflow-hidden rounded-xl">
      {pageTitle || pageSubtitle ? (
        <header className="rv-control-deck__header rv-rule-b px-4 pb-3.5 pt-4 sm:px-5">
          {pageTitle ? (
            <h1 className="rv-page-header__title text-lg font-semibold leading-snug text-ink sm:text-xl">
              {pageTitle}
            </h1>
          ) : null}
          {pageSubtitle ? (
            <p className="rv-page-header__subtitle mt-1 max-w-3xl text-xs leading-relaxed text-muted">
              {pageSubtitle}
            </p>
          ) : null}
        </header>
      ) : null}

      <div className="rv-control-deck__kpis" role="group" aria-label={metricsTitle}>
        {kpis}
      </div>

      {search ? (
        <div className="rv-control-deck__search rv-rule-t px-4 py-2 sm:px-5">
          <div className="max-w-sm">{search}</div>
        </div>
      ) : null}

      <div className="rv-filter-bar px-4 py-2.5 sm:px-5">
        <div className="rv-filter-bar__stack flex flex-col gap-1.5">
          {filterLayout === "grid" ? (
            <div role="group" aria-labelledby={filtersId} className="rv-filter-bar__primary rv-filter-layout">
              <div className="rv-filter-layout__head">
                {filtersTitle}
                {clearAll}
              </div>
              <div className="rv-filter-grid">{children}</div>
            </div>
          ) : (
            <div role="group" aria-labelledby={filtersId} className="rv-filter-bar__primary flex flex-wrap items-center gap-x-2 gap-y-1.5">
              <span className="mr-0.5 inline-flex shrink-0">{filtersTitle}</span>
              {children}
              {clearAll ? <span className="ml-auto inline-flex sm:ml-0">{clearAll}</span> : null}
            </div>
          )}
          {filterNote ? (
            <p className="rv-control-deck__filter-note text-xs leading-snug text-muted sm:text-right">{filterNote}</p>
          ) : null}
        </div>
      </div>

      {footnote ? (
        <details className="rv-control-deck__footnote rv-rule-t group px-4 py-2 text-xs text-muted sm:px-5">
          <summary className="inline-flex cursor-pointer list-none items-center gap-1.5 rounded-md py-0.5 text-xs font-medium text-muted transition-colors hover:text-ink-soft [&::-webkit-details-marker]:hidden">
            <ChevronDown aria-hidden="true" className="h-3.5 w-3.5 transition-transform group-open:rotate-180" />
            About these totals
          </summary>
          <p id={footnoteId} className="mt-1.5 max-w-4xl pb-1 leading-relaxed">
            {footnote}
          </p>
        </details>
      ) : null}
    </section>
  );
}
