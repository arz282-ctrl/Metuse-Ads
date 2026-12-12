"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  CheckCircle2,
  FlaskConical,
  Loader2,
  Play,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { ApiClientError, apiClient } from "@/lib/api-client";
import { adsApi, type AdDraftRecord } from "@/lib/ads-api";
import { metaApi } from "@/lib/meta-api";
import type { ClientRecord } from "@/lib/types";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Alert, Badge } from "@/components/ui/badge";

const STEPS = ["Connect", "Sync", "Draft", "Approve & launch", "Measure"] as const;

function Stepper({ current }: { current: number }) {
  return (
    <ol className="flex flex-wrap items-center gap-2" aria-label="Playground progress">
      {STEPS.map((label, i) => {
        const done = i < current;
        const active = i === current;
        return (
          <li key={label} className="flex items-center gap-2">
            <span
              className={
                "flex h-6 w-6 items-center justify-center rounded-full text-[11px] font-bold " +
                (done
                  ? "bg-accent text-accent-foreground"
                  : active
                    ? "bg-primary text-primary-foreground"
                    : "bg-muted text-muted-foreground")
              }
            >
              {done ? <CheckCircle2 className="h-3.5 w-3.5" /> : i + 1}
            </span>
            <span className={"text-xs font-medium " + (active ? "text-foreground" : "text-muted-foreground")}>
              {label}
            </span>
            {i < STEPS.length - 1 && <span className="mx-1 h-px w-6 bg-border" aria-hidden />}
          </li>
        );
      })}
    </ol>
  );
}

export default function PlaygroundPage() {
  const { activeWorkspace } = useAuth();
  const [step, setStep] = useState(0);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [clients, setClients] = useState<ClientRecord[]>([]);
  const [accounts, setAccounts] = useState<{ id: string; name: string }[]>([]);
  const [accountId, setAccountId] = useState("");
  const [prompt, setPrompt] = useState(
    "Sell handmade soap to eco buyers in Dhaka, $10 a day, leads objective."
  );
  const [draft, setDraft] = useState<AdDraftRecord | null>(null);
  const [approvalId, setApprovalId] = useState<string | null>(null);
  const [executedId, setExecutedId] = useState<string | null>(null);

  const fail = (e: unknown, fallback: string) => {
    setError(e instanceof ApiClientError ? e.message : fallback);
    setBusy(null);
  };

  const loadClients = useCallback(async () => {
    if (!activeWorkspace) return;
    try {
      setClients(await apiClient.listClients(activeWorkspace.workspace_id));
    } catch {
      setClients([]);
    }
  }, [activeWorkspace]);

  useEffect(() => {
    void loadClients();
  }, [loadClients]);

  async function handleConnect() {
    if (!activeWorkspace) return;
    setBusy("connect");
    setError(null);
    try {
      const cb = `${window.location.origin}/connections/callback`;
      const start = await metaApi.startUnifiedLogin(activeWorkspace.workspace_id, {
        connection_type: "agency_business",
        client_id: clients[0]?.id ?? null,
        redirect_uri: cb,
        include_ads: true,
      });
      await metaApi.completeUnifiedLogin(activeWorkspace.workspace_id, {
        code: "mock_agency_biz_manage",
        state: start.state,
        redirect_uri: start.redirect_uri,
      });
      setNotice("Mock ad account connected. Nothing touches real Meta.");
      setStep(1);
    } catch (e) {
      fail(e, "Mock connect failed.");
    } finally {
      setBusy(null);
    }
  }

  async function handleSync() {
    if (!activeWorkspace) return;
    setBusy("sync");
    setError(null);
    try {
      const res = await adsApi.syncAds(activeWorkspace.workspace_id);
      const list = await adsApi.listAccounts(activeWorkspace.workspace_id);
      setAccounts(list);
      if (list.length > 0) setAccountId(list[0].id);
      setNotice(`Synced ${res.accounts_synced} account(s), ${res.campaigns_synced} campaign(s).`);
      setStep(2);
    } catch (e) {
      fail(e, "Sync failed.");
    } finally {
      setBusy(null);
    }
  }

  async function handleDraft() {
    if (!activeWorkspace || !accountId) return;
    setBusy("draft");
    setError(null);
    try {
      const d = await adsApi.createPromptDraft(activeWorkspace.workspace_id, {
        ad_account_id: accountId,
        prompt: prompt.trim(),
      });
      setDraft(d);
      setApprovalId(null);
      setExecutedId(null);
      setNotice(d.validation_passed ? "Draft created and validated." : "Draft created — validation flagged issues.");
      setStep(3);
    } catch (e) {
      fail(e, "Prompt draft failed.");
    } finally {
      setBusy(null);
    }
  }

  async function handleApproveReject(decision: "approved" | "rejected") {
    if (!activeWorkspace || !approvalId) return;
    setBusy("decide");
    setError(null);
    try {
      const res = await adsApi.decideApproval(activeWorkspace.workspace_id, approvalId, {
        decision,
        notes: decision === "approved" ? "Approved in playground" : "Rejected in playground",
      });
      setNotice(`Approval ${res.status}.`);
      if (decision === "rejected") setDraft(null);
    } catch (e) {
      fail(e, "Decision failed.");
    } finally {
      setBusy(null);
    }
  }

  async function handleFlow(draftId: string) {
    if (!activeWorkspace) return;
    setBusy("flow");
    setError(null);
    try {
      await adsApi.validateDraft(activeWorkspace.workspace_id, draftId);
      const req = await adsApi.requestDraftApproval(activeWorkspace.workspace_id, draftId);
      setApprovalId(req.approval_id);
      setNotice("Validated. Approval requested — approve or reject below.");
    } catch (e) {
      fail(e, "Validate/request-approval failed.");
    } finally {
      setBusy(null);
    }
  }

  async function handleExecute() {
    if (!activeWorkspace || !draft) return;
    setBusy("execute");
    setError(null);
    try {
      const key = typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : `pg-${Date.now()}`;
      const res = await adsApi.executeDraft(activeWorkspace.workspace_id, draft.id, key);
      setExecutedId(res.draft.remote_campaign_id ?? res.draft.id);
      setNotice(`Launched PAUSED (remote: ${res.draft.remote_campaign_id ?? "created"}). Zero spend until unpaused.`);
      setStep(4);
    } catch (e) {
      fail(e, "Execute failed — was the draft approved?");
    } finally {
      setBusy(null);
    }
  }

  async function handleCapi(e: React.FormEvent) {
    e.preventDefault();
    if (!activeWorkspace || !accountId) return;
    setBusy("capi");
    setError(null);
    try {
      const receipt = await adsApi.sendCapiEvent(activeWorkspace.workspace_id, {
        ad_account_id: accountId,
        event_name: "Lead",
        email: "buyer@example.com",
        test_event_code: "TEST12345",
      });
      setNotice(`CAPI test event accepted (${receipt.events_received} received, trace ${receipt.fbtrace_id ?? "n/a"}).`);
    } catch (err) {
      fail(err, "CAPI event failed.");
    } finally {
      setBusy(null);
    }
  }

  if (!activeWorkspace) {
    return (
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Playground needs a workspace</CardTitle>
          <CardDescription>Create one first, then come back to try the ads flow.</CardDescription>
        </CardHeader>
        <CardContent>
          <Link href="/onboarding/workspace">
            <Button size="sm">Create workspace</Button>
          </Link>
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <FlaskConical className="h-5 w-5 text-primary" />
          <div>
            <h1 className="text-lg font-bold tracking-tight">Ads Playground</h1>
            <p className="text-xs text-muted-foreground">
              Try the full flow against mock Meta — connect, draft, approve, launch paused, measure.
            </p>
          </div>
        </div>
        <Link href="/ads">
          <Button size="sm" variant="outline">Open Ads Console</Button>
        </Link>
      </div>

      <Card>
        <CardContent className="pt-5">
          <Stepper current={step} />
        </CardContent>
      </Card>

      {error && <Alert variant="destructive">{error}</Alert>}
      {notice && (
        <Alert>
          <span className="flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4" /> {notice}
          </span>
        </Alert>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="text-sm">1 · Connect a mock ad account</CardTitle>
            <CardDescription>Simulates Meta OAuth + ad account picker. No real Meta involved.</CardDescription>
          </CardHeader>
          <CardContent>
            <Button size="sm" disabled={busy === "connect"} onClick={() => void handleConnect()}>
              {busy === "connect" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <ShieldCheck className="h-3.5 w-3.5" />}
              Connect mock account
            </Button>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-sm">2 · Sync accounts</CardTitle>
            <CardDescription>Pulls ad accounts and campaign snapshots into the workspace.</CardDescription>
          </CardHeader>
          <CardContent>
            <Button size="sm" variant="outline" disabled={busy === "sync"} onClick={() => void handleSync()}>
              {busy === "sync" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
              Sync now
            </Button>
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle className="text-sm">3 · Describe the campaign</CardTitle>
            <CardDescription>One prompt becomes a validated draft. Pick the synced account first.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="flex flex-wrap gap-2">
              <select
                aria-label="Ad account"
                value={accountId}
                onChange={(e) => setAccountId(e.target.value)}
                className="rounded-md border border-border bg-background px-2.5 py-1.5 text-xs"
              >
                <option value="">Select ad account…</option>
                {accounts.map((a) => (
                  <option key={a.id} value={a.id}>{a.name}</option>
                ))}
              </select>
              <input
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                placeholder="Describe the campaign…"
                className="min-w-[240px] flex-1 rounded-md border border-border bg-background px-2.5 py-1.5 text-xs"
              />
              <Button size="sm" disabled={busy === "draft" || !accountId} onClick={() => void handleDraft()}>
                {busy === "draft" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
                Draft it
              </Button>
            </div>
            {draft && (
              <div className="rounded-lg border border-border p-3">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm font-medium">{draft.name}</span>
                  <Badge variant="secondary">v{draft.version_number}</Badge>
                  {draft.validation_passed && <Badge variant="success">Validated</Badge>}
                  <Badge variant="outline">{draft.status}</Badge>
                </div>
                <p className="mt-1 text-xs text-muted-foreground">
                  Budget ${(draft.daily_budget_cents / 100).toFixed(2)}/day · {draft.objective}
                </p>
                <div className="mt-2 flex flex-wrap gap-2">
                  <Button size="sm" variant="outline" disabled={busy === "flow"} onClick={() => void handleFlow(draft.id)}>
                    Validate + request approval
                  </Button>
                  {approvalId && (
                    <>
                      <Button size="sm" variant="outline" disabled={busy === "decide"} onClick={() => void handleApproveReject("approved")}>
                        Approve
                      </Button>
                      <Button size="sm" variant="outline" disabled={busy === "decide"} onClick={() => void handleApproveReject("rejected")}>
                        Reject
                      </Button>
                      <Button size="sm" disabled={busy === "execute"} onClick={() => void handleExecute()}>
                        Execute paused
                      </Button>
                    </>
                  )}
                </div>
                {executedId && (
                  <p className="mt-2 text-xs text-muted-foreground">
                    Launched PAUSED · remote {executedId} · spend $0.00 until unpaused
                  </p>
                )}
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle className="text-sm">4 · Send a CAPI test event</CardTitle>
            <CardDescription>Server-side attribution check against Events Manager test code.</CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={(e) => void handleCapi(e)} className="flex flex-wrap gap-2">
              <Button size="sm" variant="outline" disabled={busy === "capi" || !accountId} type="submit">
                {busy === "capi" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
                Send Lead test event
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
