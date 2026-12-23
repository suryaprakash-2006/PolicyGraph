import { AlertTriangle, Inbox, Loader2 } from "lucide-react";

export function LoadingPanel({ label = "Loading policy data..." }: { label?: string }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-slate-200 bg-white py-16 text-slate-500">
      <Loader2 className="h-6 w-6 animate-spin text-teal-700" aria-hidden="true" />
      <p className="mt-3 text-sm font-medium">{label}</p>
    </div>
  );
}

export function ErrorPanel({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div
      role="alert"
      className="flex flex-col items-start gap-3 rounded-xl border border-rose-200 bg-rose-50 p-5 text-rose-900"
    >
      <div className="flex items-center gap-2 font-semibold">
        <AlertTriangle className="h-5 w-5 text-rose-700" aria-hidden="true" />
        Unable to load data
      </div>
      <p className="text-sm text-rose-800">{message}</p>
      {onRetry ? (
        <button
          type="button"
          onClick={onRetry}
          className="rounded-lg border border-rose-300 bg-white px-3 py-1.5 text-xs font-semibold text-rose-800 hover:bg-rose-100"
        >
          Retry
        </button>
      ) : null}
    </div>
  );
}

export function EmptyPanel({ title, message }: { title: string; message: string }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-slate-300 bg-white px-6 py-12 text-center">
      <Inbox className="h-7 w-7 text-slate-400" aria-hidden="true" />
      <h3 className="mt-3 text-sm font-semibold text-slate-800">{title}</h3>
      <p className="mt-1 max-w-md text-xs text-slate-500">{message}</p>
    </div>
  );
}
