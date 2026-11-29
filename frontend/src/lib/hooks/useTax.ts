import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api/client";

export interface Jurisdiction {
  code: string;
  label: string;
  available: boolean;
}

export interface GainRow {
  transaction_id: string;
  asset_id: string | null;
  isin: string | null;
  symbol: string;
  name: string;
  asset_class: string;
  is_government_bond: boolean;
  transacted_at: string;
  gain_eur: number;
  aliquota: number;
  imposta: number;
}

export interface IncomeRow {
  transaction_id: string;
  asset_id: string | null;
  isin: string | null;
  symbol: string | null;
  name: string | null;
  asset_class: string | null;
  is_government_bond: boolean;
  transacted_at: string;
  gross_eur: number;
  tax_withheld_eur: number;
  aliquota: number;
  imposta: number;
}

export interface LossYear {
  year: number;
  amount_eur: number;
}

export interface LossesReport {
  year: number;
  losses_realized: number;
  net_gain_year: number;
  losses_used: number;
  carryforward: LossYear[];
}

export interface TaxSummary {
  year: number;
  total_gain: number;
  gain_gov_125: number;
  gain_other_26: number;
  tax_due: number;
  dividends: number;
  dividends_tax: number;
  interest: number;
  interest_tax: number;
  tax_withheld: number;
  losses_realized: number;
  losses_used: number;
  losses_carryforward: number;
  net_tax: number;
}

export function useTaxJurisdictions() {
  return useQuery<Jurisdiction[]>({
    queryKey: ["tax", "jurisdictions"],
    queryFn: async () => (await api.get("/tax/jurisdictions")).data,
  });
}

export function useItalyTaxSummary(year: number) {
  return useQuery<TaxSummary>({
    queryKey: ["tax", "it", "summary", year],
    queryFn: async () => (await api.get("/tax/it/summary", { params: { year } })).data,
  });
}

export function useItalyGains(year: number) {
  return useQuery<GainRow[]>({
    queryKey: ["tax", "it", "gains", year],
    queryFn: async () => (await api.get("/tax/it/gains", { params: { year } })).data,
  });
}

export function useItalyDividends(year: number) {
  return useQuery<IncomeRow[]>({
    queryKey: ["tax", "it", "dividends", year],
    queryFn: async () => (await api.get("/tax/it/dividends", { params: { year } })).data,
  });
}

export function useItalyInterest(year: number) {
  return useQuery<IncomeRow[]>({
    queryKey: ["tax", "it", "interest", year],
    queryFn: async () => (await api.get("/tax/it/interest", { params: { year } })).data,
  });
}

export function useItalyLosses(year: number) {
  return useQuery<LossesReport>({
    queryKey: ["tax", "it", "losses", year],
    queryFn: async () => (await api.get("/tax/it/losses", { params: { year } })).data,
  });
}

export async function downloadItalyTaxCsv(year: number): Promise<void> {
  const resp = await api.get("/tax/it/export", { params: { year }, responseType: "blob" });
  const blob = new Blob([resp.data], { type: "text/csv" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `italy-tax-${year}.csv`;
  a.click();
  URL.revokeObjectURL(url);
}
