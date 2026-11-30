import type { AvailabilityOverview, AvailabilityStatus } from "../../api/types";
import { KpiBand, KpiGroup, KpiStat } from "./KpiBand";

type Kpis = AvailabilityOverview["kpis"];
type StatusKey = Exclude<keyof Kpis["employee_months"], "total">;

const STATUS_STATS: { status: AvailabilityStatus; label: string; key: StatusKey }[] = [
  { status: "Fully Available", label: "Fully available", key: "fully_available" },
  { status: "Partially Available", label: "Partially available", key: "partially_available" },
  { status: "Fully Committed", label: "Fully committed", key: "fully_committed" },
  { status: "Over-allocated", label: "Over-allocated", key: "over_allocated" },
];

/**
 * Whole-organisation figures over the full reporting window: headcount (people) beside planned
 * employee-months by status (one count per employed person in each month).
 */
export function OrgKpiStrip({ kpis }: { kpis: Kpis | undefined }) {
  const loading = !kpis;

  return (
    <KpiBand label="Reporting window totals">
      <KpiGroup title="Headcount" columns={2}>
        <KpiStat label="Total employees" value={kpis?.total_employees} loading={loading} />
        <KpiStat label="With allocations" value={kpis?.employees_with_allocations} loading={loading} />
      </KpiGroup>

      <KpiGroup title="Employee-months by status" columns={4}>
        {STATUS_STATS.map(({ status, label, key }) => (
          <KpiStat key={status} label={label} value={kpis?.employee_months?.[key]} status={status} loading={loading} />
        ))}
      </KpiGroup>
    </KpiBand>
  );
}
