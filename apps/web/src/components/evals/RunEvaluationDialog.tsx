"use client";

import * as React from "react";
import { Modal } from "@/components/ui/Modal";
import { Button } from "@/components/ui/Button";
import { Field, Select, inputCls } from "@/components/ui/fields";
import { useDemo } from "@/components/DemoState";
import { AGENTS } from "@/lib/mock-data/calls";
import { POLICIES } from "@/lib/mock-data/policies";

export function RunEvaluationDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { toast } = useDemo();
  const [scope, setScope] = React.useState("24h");
  const [agent, setAgent] = React.useState("");
  const [idem, setIdem] = React.useState("");
  const [submitting, setSubmitting] = React.useState(false);

  React.useEffect(() => {
    if (open) {
      setScope("24h");
      setAgent("");
      setIdem(`manual-${Math.random().toString(16).slice(2, 10)}`);
      setSubmitting(false);
    }
  }, [open]);

  const submit = () => {
    setSubmitting(true);
    window.setTimeout(() => {
      toast("Evaluation request simulated — no run was created. Backend not connected.");
      setSubmitting(false);
      onClose();
    }, 500);
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Run evaluation"
      description="Re-evaluate calls against the current policy set."
      footer={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="primary" onClick={submit} disabled={submitting}>
            {submitting ? "Submitting…" : "Start run (simulated)"}
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <div className="rounded-md border border-warn-line bg-warn-soft px-3 py-2 text-[13px] text-warn">
          Mock action: submitting will not create a run or change any data.
        </div>
        <Field label="Input scope" htmlFor="run-scope">
          <Select
            label="Input scope"
            value={scope}
            onChange={setScope}
            options={[
              { value: "24h", label: "Calls from the last 24 hours" },
              { value: "7d", label: "Calls from the last 7 days" },
              { value: "errors", label: "Only calls with evaluation_error" },
            ]}
          />
        </Field>
        <Field label="Agent" htmlFor="run-agent">
          <Select label="Agent" value={agent} onChange={setAgent} placeholder="All agents" options={AGENTS.map((a) => ({ value: a.id, label: a.label }))} />
        </Field>
        <Field label="Policy set" htmlFor="run-policies" hint={`${POLICIES.filter((p) => p.enabled).length} enabled policies at current versions.`}>
          <input id="run-policies" readOnly value="Current policy set" className={inputCls} />
        </Field>
        <Field label="Idempotency key" htmlFor="run-idem" hint="Resubmitting with the same key replays the original run instead of creating a new one.">
          <input id="run-idem" value={idem} onChange={(e) => setIdem(e.target.value)} className={`${inputCls} font-mono text-[13px]`} />
        </Field>
      </div>
    </Modal>
  );
}
