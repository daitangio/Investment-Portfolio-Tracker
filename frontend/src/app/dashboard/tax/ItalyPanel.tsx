"use client";

import { useState } from "react";
import {
  Download, Landmark, Loader2,
} from "lucide-react";
import clsx from "clsx";
import {
  downloadItalyTaxCsv,
  useItalyDividends,
  useItalyGains,
  useItalyInterest,
  useItalyLosses,
  useItalyTaxSummary,
  type GainRow,
  type IncomeRow,
} from "@/lib/hooks/useTax";
import { formatCurrency, formatDate } from "@/lib/utils/formatters";

type Tab = "gains" | "dividends" | "interest" | "losses";

const TABS: { id: Tab; label: string }[] = [
  { id: "gains", label: "Plusvalenze" },
  { id: "dividends", label: "Dividendi" },
  { id: "interest", label: "Interessi (cedole)" },
  { id: "losses", label: "Minusvalenze" },
];

function AliquotaBadge({ rate }: { rate: number }) {
  const gov = Math.abs(rate - 0.125) < 1e-9;
  return (
    <span
      className={clsx(
        "text-xs font-medium px-2 py-0.5 rounded border",
        gov
          ? "bg-emerald-500/10 text-emerald-400 border-emerald-500/20"
          : "bg-orange-500/10 text-orange-400 border-orange-500/20",
      )}
    >
      {(rate * 100).toFixed(1)}%{gov ? " (Stato)" : ""}
    </span>
  );
}

function SummaryCard({
  label, value, accent, sub,
}: { label: string; value: string; accent: string; sub?: string }) {
  return (
    <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
      <div className="text-xs text-gray-500 uppercase tracking-wide">{label}</div>
      <div className={clsx("text-xl font-bold mt-1", accent)}>{value}</div>
      {sub && <div className="text-xs text-gray-600 mt-1">{sub}</div>}
    </div>
  );
}

export default function ItalyPanel({ year }: { year: number }) {
  const [tab, setTab] = useState<Tab>("gains");
  const [exporting, setExporting] = useState(false);

  const summary = useItalyTaxSummary(year);
  const gains = useItalyGains(year);
  const dividends = useItalyDividends(year);
  const interest = useItalyInterest(year);
  const losses = useItalyLosses(year);

  const s = summary.data;

  const onExport = async () => {
    setExporting(true);
    try {
      await downloadItalyTaxCsv(year);
    } finally {
      setExporting(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Regime note + export */}
      <div className="flex items-center justify-between flex-wrap gap-3">
        <p className="text-xs text-gray-500 flex items-center gap-1.5">
          <Landmark className="w-3.5 h-3.5" />
          Italy — regime amministrato: the broker (e.g. Intesa Sanpaolo) withholds the
          imposta sostitutiva at source. 12.5% on Italian government bonds, 26% on all
          other income. Calendar year {year}, amounts in EUR.
        </p>
        <button
          onClick={onExport}
          disabled={exporting}
          className="flex items-center gap-2 px-3 py-2 text-sm bg-gray-800 hover:bg-gray-700 text-gray-200 rounded-lg transition-colors disabled:opacity-50"
        >
          {exporting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Download className="w-4 h-4" />}
          Export CSV
        </button>
      </div>

      {/* Summary cards */}
      {summary.isLoading || !s ? (
        <div className="flex items-center gap-2 text-gray-500 text-sm">
          <Loader2 className="w-4 h-4 animate-spin" /> Computing {year} tax summary…
        </div>
      ) : (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <SummaryCard
            label="Plusvalenze (net)"
            value={formatCurrency(s.total_gain)}
            accent={s.total_gain >= 0 ? "text-emerald-400" : "text-red-400"}
            sub={`12.5%: ${formatCurrency(s.gain_gov_125)} · 26%: ${formatCurrency(s.gain_other_26)}`}
          />
          <SummaryCard
            label="Imposta dovuta"
            value={formatCurrency(s.tax_due)}
            accent="text-orange-300"
            sub={`Dividendi ${formatCurrency(s.dividends_tax)} · Interessi ${formatCurrency(s.interest_tax)}`}
          />
          <SummaryCard
            label="Ritenute banca"
            value={formatCurrency(s.tax_withheld)}
            accent="text-blue-300"
            sub="tax_withheld on transactions in the year"
          />
          <SummaryCard
            label="Minusvalenze residue"
            value={formatCurrency(-s.losses_carryforward)}
            accent="text-gray-200"
            sub={`used ${formatCurrency(s.losses_used)} of ${formatCurrency(s.losses_realized)} realized · net tax ${formatCurrency(s.net_tax)}`}
          />
        </div>
      )}

      {/* Tabs */}
      <div className="flex gap-2 border-b border-gray-800">
        {TABS.map((t) => (
          <button
            key={t.id}
            onClick={() => setTab(t.id)}
            className={clsx(
              "px-4 py-2 text-sm border-b-2 -mb-px transition-colors",
              tab === t.id
                ? "border-emerald-400 text-gray-100"
                : "border-transparent text-gray-500 hover:text-gray-300",
            )}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === "gains" && <GainsTable rows={gains.data ?? []} loading={gains.isLoading} />}
      {tab === "dividends" && <IncomeTable rows={dividends.data ?? []} loading={dividends.isLoading} kind="dividend" />}
      {tab === "interest" && <IncomeTable rows={interest.data ?? []} loading={interest.isLoading} kind="interest" />}
      {tab === "losses" && <LossesTable report={losses.data} loading={losses.isLoading} year={year} />}
    </div>
  );
}

function GainsTable({ rows, loading }: { rows: GainRow[]; loading: boolean }) {
  if (loading) return <Loader2 className="w-5 h-5 animate-spin text-gray-500" />;
  if (rows.length === 0) return <p className="text-sm text-gray-600">No realized gains in this year.</p>;
  return (
    <div className="overflow-x-auto bg-gray-900 border border-gray-800 rounded-xl">
      <table className="w-full text-sm">
        <thead>
          <tr className="text-left text-xs text-gray-500 uppercase tracking-wide border-b border-gray-800">
            <th className="px-4 py-3">Date</th>
            <th className="px-4 py-3">ISIN</th>
            <th className="px-4 py-3">Asset</th>
            <th className="px-4 py-3">Class</th>
            <th className="px-4 py-3 text-right">Gain</th>
            <th className="px-4 py-3">Aliquota</th>
            <th className="px-4 py-3 text-right">Imposta</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.transaction_id} className="border-b border-gray-800/60 last:border-0">
              <td className="px-4 py-2.5 text-gray-400">{formatDate(r.transacted_at)}</td>
              <td className="px-4 py-2.5 font-mono text-xs text-gray-400">{r.isin ?? r.symbol}</td>
              <td className="px-4 py-2.5 text-gray-200 max-w-[260px] truncate">{r.name}</td>
              <td className="px-4 py-2.5 text-gray-400">{r.asset_class}</td>
              <td className={clsx("px-4 py-2.5 text-right font-medium", r.gain_eur >= 0 ? "text-emerald-400" : "text-red-400")}>
                {formatCurrency(r.gain_eur)}
              </td>
              <td className="px-4 py-2.5"><AliquotaBadge rate={r.aliquota} /></td>
              <td className="px-4 py-2.5 text-right text-orange-300">{formatCurrency(r.imposta)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function IncomeTable({ rows, loading, kind }: { rows: IncomeRow[]; loading: boolean; kind: string }) {
  if (loading) return <Loader2 className="w-5 h-5 animate-spin text-gray-500" />;
  if (rows.length === 0)
    return <p className="text-sm text-gray-600">No {kind === "dividend" ? "dividends" : "interest"} in this year.</p>;
  return (
    <div className="overflow-x-auto bg-gray-900 border border-gray-800 rounded-xl">
      <table className="w-full text-sm">
        <thead>
          <tr className="text-left text-xs text-gray-500 uppercase tracking-wide border-b border-gray-800">
            <th className="px-4 py-3">Date</th>
            <th className="px-4 py-3">ISIN</th>
            <th className="px-4 py-3">Asset</th>
            <th className="px-4 py-3 text-right">Gross</th>
            <th className="px-4 py-3 text-right">Ritenuta</th>
            <th className="px-4 py-3">Aliquota</th>
            <th className="px-4 py-3 text-right">Imposta</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.transaction_id} className="border-b border-gray-800/60 last:border-0">
              <td className="px-4 py-2.5 text-gray-400">{formatDate(r.transacted_at)}</td>
              <td className="px-4 py-2.5 font-mono text-xs text-gray-400">{r.isin ?? r.symbol ?? "—"}</td>
              <td className="px-4 py-2.5 text-gray-200 max-w-[260px] truncate">{r.name ?? "—"}</td>
              <td className="px-4 py-2.5 text-right text-gray-200">{formatCurrency(r.gross_eur)}</td>
              <td className="px-4 py-2.5 text-right text-blue-300">{formatCurrency(r.tax_withheld_eur)}</td>
              <td className="px-4 py-2.5"><AliquotaBadge rate={r.aliquota} /></td>
              <td className="px-4 py-2.5 text-right text-orange-300">{formatCurrency(r.imposta)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function LossesTable({ report, loading, year }: { report?: import("@/lib/hooks/useTax").LossesReport; loading: boolean; year: number }) {
  if (loading) return <Loader2 className="w-5 h-5 animate-spin text-gray-500" />;
  if (!report) return null;
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <SummaryCard label={`Losses realized in ${year}`} value={formatCurrency(-report.losses_realized)} accent="text-red-400" />
        <SummaryCard label="Carry-forward used" value={formatCurrency(report.losses_used)} accent="text-emerald-400" sub="offset against this year's gains" />
        <SummaryCard label="Residual carry-forward" value={formatCurrency(-(report.carryforward.reduce((a, c) => a + c.amount_eur, 0)))} accent="text-gray-200" sub="usable within 4 years" />
      </div>
      {report.carryforward.length > 0 && (
        <div className="overflow-x-auto bg-gray-900 border border-gray-800 rounded-xl">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-gray-500 uppercase tracking-wide border-b border-gray-800">
                <th className="px-4 py-3">Originating year</th>
                <th className="px-4 py-3 text-right">Residual minusvalenza</th>
              </tr>
            </thead>
            <tbody>
              {report.carryforward.map((c) => (
                <tr key={c.year} className="border-b border-gray-800/60 last:border-0">
                  <td className="px-4 py-2.5 text-gray-300">{c.year}</td>
                  <td className="px-4 py-2.5 text-right text-red-400">{formatCurrency(-c.amount_eur)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
