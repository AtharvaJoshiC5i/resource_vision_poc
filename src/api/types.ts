/** Response shapes of the Resource Vision API (backend/app/rv/views.py). */

export type AvailabilityStatus =
  | "Fully Available"
  | "Partially Available"
  | "Fully Committed"
  | "Over-allocated";

export type ContractCategory =
  | "FTE-Based"
  | "Program-Based"
  | "Contract Not Specified";

export interface MonthOption {
  key: number;
  label: string;
  has_data: boolean;
}

export interface Meta {
  today: string;
  capacity_hours: number;
  window: MonthOption[];
  source: string;
  sources?: DataSourceOptions;
  data?: { load_summary?: { employees_without_hr_match?: number; sampled?: boolean; sample_rows_per_month?: number | null; months_loaded?: number; months_in_window?: number } };
  data_quality: Record<string, number>;
}

export interface DataSourceStatus {
  status: "idle" | "loading" | "failed";
  target: string | null;
  error: string | null;
  current?: string;
}

export interface DataSourceOptions {
  current: string;
  switch?: DataSourceStatus;
  options: { id: "azure" | "dbtez"; label: string; available: boolean }[];
}

export interface AvailabilityOptions {
  months: MonthOption[];
  contract_categories: ContractCategory[];
  divisions: string[];
  capabilities: string[];
  secondary_capabilities: string[];
  grades: string[];
  locations: string[];
  business_verticals: string[];
  clients: string[];
  tenures: string[];
}

/** Business Vertical (ZingHR), tenure band from date of joining, and clients in the current month. */
export interface ProfileTags {
  business_vertical: string | null;
  tenure: string;
  clients: string[];
}

export interface SkillOptions {
  available: boolean;
  names: string[];
  levels: string[];
  families: string[];
}

export interface EmployeeSearchHit {
  key: string;
  code: string;
  name: string;
  label: string;
}

export interface EmployeeSkill {
  name: string;
  level: string;
}

export interface AvailabilityMonth {
  month: number;
  label: string;
  has_data: boolean;
  total: number | null;
  statuses: Record<AvailabilityStatus, number | null>;
  contracts: Record<ContractCategory, number | null>;
  /** Employees with something assigned; null when Project Track has no data for the month. */
  contract_total: number | null;
}

export interface AvailabilityOverview {
  kpis: {
    total_employees: number;
    employees_with_allocations: number;
    /** Employee-months over the whole window, by the status of each employee-month. */
    employee_months: {
      total: number;
      fully_available: number;
      partially_available: number;
      fully_committed: number;
      over_allocated: number;
    };
    /** Distinct employees who had the status in at least one month. */
    fully_available: number;
    partially_available: number;
    fully_committed: number;
    over_allocated: number;
  };
  months: AvailabilityMonth[];
}

export type MatrixCell =
  | { month: number; state: "none" } // not employed that month
  | {
      month: number;
      state: "status";
      status: AvailabilityStatus;
      letter: "F" | "P" | "C" | "O";
      remaining_hours: number | null;
      planned_hours: number | null;
      reason: string;
      contract_category: ContractCategory | null;
      /** Repeated Project Track entries this month, to be checked. */
      repeated: boolean;
    };

export interface AvailabilityMatrix {
  months: { key: number; label: string }[];
  rows: ({
    key: string;
    code: string;
    name: string;
    hr_match: boolean;
    location: string | null;
    /** Months in view with repeated Project Track entries. */
    repeated_months: string[];
    cells: MatrixCell[];
  } & ProfileTags)[];
  page: number;
  pages: number;
  page_size: number;
  total: number;
}

export interface EmployeeOption {
  key: string;
  code: string;
  name: string;
  label: string;
}

export interface DirectoryRow {
  key: string;
  code: string;
  name: string;
  grade: string | null;
  capability: string | null;
  location: string | null;
  hr_match: boolean;
  business_vertical: string | null;
  tenure: string;
  /** Clients in the selected month. */
  clients: string[];
  /** Status for the current month; null when the employee is not employed that month. */
  status: AvailabilityStatus | null;
  projects: number | null;
  planned_hours: number | null;
  capacity_hours: number | null;
  remaining_hours: number | null;
  utilisation: number | null;
  available_from: { month: number; label: string; remaining_hours: number } | null;
}

export interface EmployeeDirectory {
  month: number;
  month_label: string;
  kpis: {
    total: number;
    over_allocated: number;
    fully_committed: number;
    partially_available: number;
    fully_available: number;
    not_employed: number;
  };
  rows: DirectoryRow[];
  attention: { total: number; items: { key: string; code: string; name: string; status: AvailabilityStatus; reason: string }[] };
  freeing: {
    months: number;
    total: number;
    items: { key: string; code: string; name: string; month: number; label: string; hours_freed: number }[];
  };
}

export interface EmployeeMonthRow {
  month: number;
  label: string;
  has_data: boolean;
  present: boolean;
  project_count: number | null;
  contract_category: ContractCategory | null;
  planned_hours: number | null;
  remaining_hours: number | null;
  status: AvailabilityStatus | null;
  status_reason: string | null;
}

export interface AllocationChild {
  sub_project: string;
  planned_hours: number | null;
}

export interface AllocationRow {
  month: number;
  label: string;
  project_id: string;
  client_bu: string;
  status: string;
  contract: string;
  start: string | null;
  end: string | null;
  planned_hours: number | null;
  children: AllocationChild[];
}

/** Copies of one Project Track row in a month: every compared field is the same. */
export interface RepeatedEntry {
  month: number;
  label: string;
  project_id: string | null;
  project_name: string;
  proposal_number: number | null;
  sub_project: string;
  hours: number[];
  total_hours: number;
}

export interface EmployeeDetail {
  profile: {
    key: string;
    code: string;
    name: string;
    initials: string;
    status: string | null;
    hr_match_status: string;
    primary_capability: string | null;
    secondary_capability: string | null;
    grade: string | null;
    division: string | null;
    department: string | null;
    location: string | null;
    country: string | null;
    manager: string | null;
    employment_type: string | null;
    joining_date: string | null;
    email: string | null;
    business_vertical: string | null;
    tenure: string;
    tenure_months: number | null;
    current_clients: string[];
  };
  months: EmployeeMonthRow[];
  totals: {
    project_count: number;
    contract_category: string;
    planned_hours: number | null;
    status: string | null;
  };
  allocations: {
    rows: AllocationRow[];
    totals: { planned_hours: number | null };
  };
  repeated_entries: RepeatedEntry[];
  skills: EmployeeSkill[] | null;
}

export interface ProjectOptions {
  months: MonthOption[];
  contract_categories: ContractCategory[];
  coverage: string[];
  projects: { id: string; label: string }[];
}

export interface ProjectRow {
  id: string;
  name: string;
  client_bu: string;
  contract_category: string;
  status: string;
  start: string | null;
  end: string | null;
  employees: number;
  planned_hours: number | null;
}

export interface ProjectsOverview {
  kpis: {
    total_projects: number;
    active_projects: number;
    projects_with_employees: number;
    employees_assigned: number;
  };
  rows: ProjectRow[];
}

export interface AccountUtilization {
  months: { key: number; label: string }[];
  totals: { accounts: number; employees: number; planned_hours: number | null };
  rows: {
    client: string;
    employees: number;
    projects: number;
    planned_hours: number | null;
    share: number | null;
    months: { month: number; label: string; planned_hours: number | null }[];
  }[];
}

export interface ProjectDetail {
  project: {
    id: string;
    name: string;
    status: string;
    client_bu: string;
    contract_category: string;
    contract_type: string;
    lead: string;
    description: string;
    start: string | null;
    end: string | null;
  };
  summary: {
    employees: number;
    planned_hours: number | null;
    start: string | null;
    end: string | null;
    months_with_planned_hours: number;
  };
  trend: { month: number; label: string; has_data: boolean; planned_hours: number | null }[];
  months: { key: number; label: string }[];
  employees: {
    key: string;
    code: string;
    label: string;
    name: string;
    grade: string | null;
    capability: string | null;
    location: string | null;
    employment_type: string | null;
    total: number | null;
    cells: { month: number; state: "hours" | "dash" | "blank"; hours: number | null }[];
  }[];
}

/* ----------------------------------------------------------------------------- bench */
export interface BenchOverview {
  as_of: string;
  total_employees: number;
  billable: number;
  non_billable: number;
  /** Leadership, Sales, Support and Data Governance. */
  support: number;
}

export interface BenchBlock {
  business_unit: string | null;
  account_lead: string | null;
  reason: string | null;
  expires_on: string | null;
  created_on: string | null;
}

export interface BenchPerson {
  key: string;
  code: string;
  name: string;
  location: string | null;
  total_experience_years: number | null;
  business_unit: string;
  primary_practice: string;
  bench_days: number | null;
  bench_since: string | null;
  aging: string | null;
  /** True Bench, BU Bench or NB-Exclude. */
  status: string;
  /** The saved or source value that `status` was mapped from. */
  recorded_status: string | null;
  sub_status: string;
  remarks: string | null;
  /** True when Status or Sub-Status was saved by a manager rather than taken from the source. */
  status_saved: boolean;
  skills: EmployeeSkill[];
  block: BenchBlock | null;
  block_eligible: boolean;
}

export interface BenchEmployees {
  as_of: string;
  /** Card totals from the same load as `employees`; `non_billable` is the number listed. */
  overview: BenchOverview;
  aging_buckets: { id: string; label: string }[];
  /** The label of the pill that stands for everyone in the table. */
  total_status: string;
  /** The statuses that divide that total, in pill order. */
  statuses: string[];
  bench_start_column: string | null;
  warnings: string[];
  employees: BenchPerson[];
}
