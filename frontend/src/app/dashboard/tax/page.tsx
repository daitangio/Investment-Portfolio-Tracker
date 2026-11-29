"use client";

import { useEffect, useState } from "react";
import { useAuth } from "@/lib/auth/AuthContext";
import { useTaxJurisdictions } from "@/lib/hooks/useTax";
import ItalyPanel from "./ItalyPanel";
import { FileText, Loader2 } from "lucide-react";
import clsx from "clsx";

const CURRENT_YEAR = new Date().getFullYear();

export default function TaxPage() {
  const { user } = useAuth();
  const { data: jurisdictions = [], isLoading } = useTaxJurisdictions();
  const [year, setYear] = useState(CURRENT_YEAR);
  const [active, setActive] = useState<string | null>(null);

  // Default tab: the user's tax_country when it is available, else the first
  // available jurisdiction (IT today), else IT.
  useEffect(() => {
    if (active || jurisdictions.length === 0) return;
    const preferred = jurisdictions.find(
      (j) => j.available && j.code === (user?.tax_country ?? "IT"),
    );
    setActive((preferred ?? jurisdictions.find((j) => j.available) ?? { code: "IT" }).code);
  }, [jurisdictions, user?.tax_country, active]);

  const years = Array.from({ length: 6 }, (_, i) => CURRENT_YEAR - i);

  return (
    <div className="p-6 space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between flex-wrap gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-100 flex items-center gap-2">
            <FileText className="w-6 h-6 text-emerald-400" />
            Tax
          </h1>
          <p className="text-sm text-gray-500 mt-1">
            Per-jurisdiction tax reporting — calendar year {year}
          </p>
        </div>
        <div className="flex items-center gap-3">
          <select
            value={year}
            onChange={(e) => setYear(Number(e.target.value))}
            className="bg-gray-900 border border-gray-700 text-gray-200 text-sm rounded-lg px-3 py-2"
          >
            {years.map((y) => (
              <option key={y} value={y}>{y}</option>
            ))}
          </select>
        </div>
      </div>

      {/* Jurisdiction tabs */}
      {isLoading ? (
        <div className="flex items-center gap-2 text-gray-500 text-sm">
          <Loader2 className="w-4 h-4 animate-spin" /> Loading jurisdictions…
        </div>
      ) : (
        <div className="flex gap-2 border-b border-gray-800">
          {jurisdictions.map((j) => (
            <button
              key={j.code}
              onClick={() => setActive(j.code)}
              className={clsx(
                "px-4 py-2 text-sm border-b-2 -mb-px transition-colors",
                active === j.code
                  ? "border-emerald-400 text-gray-100"
                  : "border-transparent text-gray-500 hover:text-gray-300",
              )}
            >
              {j.label} ({j.code})
              {!j.available && (
                <span className="ml-2 text-xs text-gray-600">soon</span>
              )}
            </button>
          ))}
        </div>
      )}

      {/* Panel */}
      {jurisdictions.find((j) => j.code === active)?.available ? (
        active === "IT" ? (
          <ItalyPanel year={year} />
        ) : (
          <div className="bg-gray-900 border border-gray-800 rounded-xl p-16 text-center text-gray-500 text-sm">
            No panel implemented for this jurisdiction yet.
          </div>
        )
      ) : (
        active && (
          <div className="bg-gray-900 border border-gray-800 rounded-xl p-16 text-center">
            <p className="text-gray-400 font-medium mb-2">
              {jurisdictions.find((j) => j.code === active)?.label} tax reporting is not available yet.
            </p>
            <p className="text-gray-600 text-sm">This jurisdiction will appear here once implemented.</p>
          </div>
        )
      )}
    </div>
  );
}
