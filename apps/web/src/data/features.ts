import {
  BarChart3,
  Link2,
  ShieldCheck,
  Sparkles,
  type LucideIcon,
} from "lucide-react";

export type Feature = {
  index: string;
  title: string;
  blurb: string;
  points: string[];
  icon: LucideIcon;
};

/** Single source of truth for the landing features list and /features. */
export const FEATURES: Feature[] = [
  {
    index: "01",
    title: "Meta connect",
    blurb: "Link ad accounts and Pages with guided OAuth in minutes.",
    points: ["Agency and creator connection types", "Per-workspace encrypted token vault"],
    icon: Link2,
  },
  {
    index: "02",
    title: "Prompt-to-campaign drafts",
    blurb: "Describe the campaign; get a validated draft with budget guardrails.",
    points: ["Objective, audience, budget, and copy checked", "Drafts never spend until approved"],
    icon: Sparkles,
  },
  {
    index: "03",
    title: "Approval gates",
    blurb: "Clients approve exact versions; edits invalidate stale sign-off.",
    points: ["Version-bound approval with hash binding", "PAUSED-first launches, zero surprise spend"],
    icon: ShieldCheck,
  },
  {
    index: "04",
    title: "Measure with CAPI",
    blurb: "Sync delivery, track spend, and send server-side conversions.",
    points: ["Campaign, ad set, and ad snapshots", "Conversions API with hashed PII"],
    icon: BarChart3,
  },
];
