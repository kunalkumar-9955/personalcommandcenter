"use client";

import { useState, useEffect } from "react";
import { AlertTriangle, Trash2, X } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";

interface RemoveFromInventoryModalProps {
  isOpen: boolean;
  projectName: string;
  onClose: () => void;
  onConfirm: (reason: string) => Promise<void> | void;
  isSubmitting?: boolean;
}

export function RemoveFromInventoryModal({
  isOpen,
  projectName,
  onClose,
  onConfirm,
  isSubmitting = false,
}: RemoveFromInventoryModalProps) {
  const [reason, setReason] = useState("");

  useEffect(() => {
    if (!isOpen) setReason("");
  }, [isOpen]);

  useEffect(() => {
    if (!isOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !isSubmitting) onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [isOpen, isSubmitting, onClose]);

  if (!isOpen) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="remove-modal-title"
    >
      <div className="w-full max-w-md rounded-xl border border-border bg-card p-6 shadow-2xl space-y-4">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-red-500/10 text-red-600 dark:text-red-400 border border-red-500/25">
              <AlertTriangle className="h-4 w-4" />
            </div>
            <div>
              <h3 id="remove-modal-title" className="text-sm font-semibold text-foreground">
                Remove from Inventory?
              </h3>
              <p className="text-xs text-muted-foreground">{projectName}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={isSubmitting}
            aria-label="Close modal"
            className="rounded-lg p-1 text-muted-foreground hover:bg-accent hover:text-foreground transition-colors"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="rounded-lg border border-emerald-500/25 bg-emerald-500/10 p-3.5 text-xs space-y-1.5">
          <p className="font-semibold text-emerald-700 dark:text-emerald-400">
            Safe Inventory Removal Only
          </p>
          <p className="text-muted-foreground leading-relaxed">
            This hides <strong className="text-foreground">{projectName}</strong> from your Project
            Command Center inventory and future auto-scans. It will{" "}
            <strong className="text-foreground">NOT</strong> delete local folders on your PC, GitHub
            repositories, Vercel/Render/Netlify deployments, or connected provider accounts.
          </p>
          <p className="text-muted-foreground">
            You can restore it anytime from <strong className="text-foreground">Removed Projects</strong>{" "}
            without triggering automatic deployment.
          </p>
        </div>

        <Input
          label="Reason (optional)"
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          placeholder="e.g., College coursework, archived experiment, template repo..."
        />

        <div className="flex items-center justify-end gap-2 pt-2 border-t border-border">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={onClose}
            disabled={isSubmitting}
          >
            Cancel
          </Button>
          <Button
            type="button"
            variant="destructive"
            size="sm"
            loading={isSubmitting}
            onClick={() => onConfirm(reason)}
          >
            <Trash2 className="h-3.5 w-3.5" />
            Remove from Inventory
          </Button>
        </div>
      </div>
    </div>
  );
}
