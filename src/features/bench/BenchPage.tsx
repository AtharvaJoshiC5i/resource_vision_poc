import type { BenchData } from "../../api/types";
import { ErrorBlock, LoadingBlock, PageHeader } from "../../components/ui/primitives";
import { DashboardPage } from "../../components/layout/pageZones";
import { useApi } from "../../hooks/useApi";
import { useBenchFilters } from "./benchFilters";
import { TalentAllocation } from "./TalentAllocation";
import { TalentPool } from "./TalentPool";

const POOL_ID = "talent-pool";

/** Bench resources across the organisation: the summary panels above the searchable table, sharing one set of filters. */
export function BenchPage() {
  const { filters, url } = useBenchFilters();
  const bench = useApi<BenchData>("/bench");

  const showPool = () => {
    document.getElementById(POOL_ID)?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  return (
    <DashboardPage>
      <PageHeader
        compact
        title="Bench"
        subtitle="Bench resources across the organisation, derived from Project Track hours and ZingHR until bench data is connected."
      >
        {bench.data ? <span className="rv-soft-tag text-ink-soft">As of {bench.data.month_label}</span> : null}
      </PageHeader>

      {bench.error ? <ErrorBlock message={bench.error} onRetry={bench.reload} /> : null}
      {!bench.error && !bench.data ? <LoadingBlock height={420} label="Loading bench" /> : null}
      {bench.data && !bench.error ? (
        <>
          <TalentAllocation
            data={bench.data}
            filters={filters}
            onChange={(updates) => url.setValues(updates)}
            onOpenPool={() => {
              url.setValues({ status: null });
              showPool();
            }}
          />
          <div id={POOL_ID} className="scroll-mt-4">
            <TalentPool data={bench.data} filters={filters} onChange={(updates) => url.setValues(updates)} />
          </div>
        </>
      ) : null}
    </DashboardPage>
  );
}
