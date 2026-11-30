import { useState } from "react";
import { Check, Copy, Link2, Link2Off, Share2, Trash2 } from "lucide-react";
import type { ShareState } from "../hooks/useTripSharing";

interface Props extends ShareState {
  disabled: boolean;
  onSave: () => void;
  onRevoke: () => void;
  onDelete: () => void;
}

/** Save the plan and share a read-only link; revoke or delete it later from this device. */
export function SharePanel({ status, url, error, disabled, onSave, onRevoke, onDelete }: Props) {
  const [copied, setCopied] = useState(false);

  async function copy() {
    if (!url) return;
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // Clipboard blocked: the link is still selectable in the field.
    }
  }

  const busy = status === "saving" || status === "revoking" || status === "deleting";

  return (
    <div aria-label="Share" role="group" className="flex flex-col gap-3">
      {(status === "idle" || status === "deleted" || (status === "error" && !url)) && (
        <div className="flex flex-wrap items-center gap-3">
          <button type="button" className="btn-quiet" disabled={disabled} onClick={onSave}>
            <Share2 aria-hidden className="size-4" />
            {status === "error" ? "Try saving again" : "Save & share"}
          </button>
          {status === "deleted" && <p className="text-sm text-ink-muted">Saved trip deleted.</p>}
        </div>
      )}
      {status === "saving" && (
        <p role="status" className="text-sm text-ink-muted">
          Saving…
        </p>
      )}
      {url && status !== "deleted" && (
        <div className="space-y-2">
          <div className="flex flex-col gap-2 sm:flex-row">
            <label htmlFor="share-url" className="sr-only">
              Share link
            </label>
            <input
              id="share-url"
              readOnly
              value={url}
              onFocus={(e) => e.currentTarget.select()}
              className={`field font-mono text-sm ${status === "revoked" ? "line-through opacity-60" : ""}`}
            />
            {status !== "revoked" && (
              <button type="button" className="btn-primary shrink-0" onClick={copy}>
                {copied ? <Check aria-hidden className="size-4" /> : <Copy aria-hidden className="size-4" />}
                {copied ? "Copied" : "Copy link"}
              </button>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-1 text-sm">
            {status === "revoked" ? (
              <p className="flex items-center gap-1.5 text-ink-muted">
                <Link2Off aria-hidden className="size-4" /> Link turned off. Nobody can open it now.
              </p>
            ) : (
              <>
                <Link2 aria-hidden className="size-4 text-ok" />
                <span className="text-ink-muted">Anyone with the link can view this plan.</span>
                <button type="button" className="btn-ghost min-h-9" disabled={busy} onClick={onRevoke}>
                  Turn off link
                </button>
              </>
            )}
            <button type="button" className="btn-ghost min-h-9 text-danger" disabled={busy} onClick={onDelete}>
              <Trash2 aria-hidden className="size-4" />
              Delete saved trip
            </button>
          </div>
        </div>
      )}
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error.message}
        </p>
      )}
    </div>
  );
}
