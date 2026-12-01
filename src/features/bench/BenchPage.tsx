import { FilterX } from "lucide-react";

import type { BenchEmployees } from "../../api/types";
import { buttonClass, ErrorBlock, LoadingBlock, PageHeader } from "../../components/ui/primitives";
import { DashboardPage } from "../../components/layout/pageZones";
import { useApi } from "../../hooks/useApi";
import { hasFilters, NO_FILTERS, offeredFilters, useBenchFilters } from "./benchFilters";
import { TalentAllocation } from "./TalentAllocation";
import { TalentPool } from "./TalentPool";

const POOL_ID = "talent-pool";

/** Workforce overview and the non-billable employees, with one set of filters across the tiles and the table. */
export function BenchPage() {
  const { filters: requested, url } = useBenchFilters();
  // One request feeds the cards and the table, so their counts cannot come from different moments.
  const { data, error, reload } = useApi<BenchEmployees>("/bench-management/non-billable-employees");
  const filters = data ? offeredFilters(requested, data) : requested;

  const showPool = () => {
    document.getElementById(POOL_ID)?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  return (
    <DashboardPage>
      <PageHeader compact title="Bench Management" subtitle="Workforce overview and non-billable employees.">
        <button type="button" className={buttonClass} disabled={!hasFilters(filters)} onClick={() => url.setValues(NO_FILTERS)}>
          <FilterX aria-hidden="true" className="h-3.5 w-3.5" />
          Clear all filters
        </button>
      </PageHeader>

      {error ? <ErrorBlock message={error} onRetry={reload} /> : null}
      {!error && !data ? <LoadingBlock height={420} label="Loading bench" /> : null}
      {!error && data ? (
        <>
          <TalentAllocation data={data} filters={filters} onChange={(updates) => url.setValues(updates)} onOpenPool={showPool} />
          <div id={POOL_ID} className="scroll-mt-4">
            <TalentPool data={data} filters={filters} onChange={(updates) => url.setValues(updates)} />
          </div>
        </>
      ) : null}
    </DashboardPage>
  );
}
