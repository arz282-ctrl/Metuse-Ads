export type Faq = {
  question: string;
  answer: string;
};

export const FAQS: Faq[] = [
  {
    question: "Which platforms does Metuse Ads work with?",
    answer:
      "Meta advertising through the official Marketing API and Conversions API — ad accounts, campaigns, budgets, and server-side events, synced into your workspace.",
  },
  {
    question: "Do I stay in control of spend?",
    answer:
      "Yes. Campaigns always launch paused, nothing executes without a version-bound human approval, and budget increases need explicit confirmation. Every mutation is audit-logged.",
  },
  {
    question: "How does client work stay separate?",
    answer:
      "Each client gets an isolated workspace with its own ad accounts, approvals, and audit trail. Teammates and reviewers only see the workspaces they belong to.",
  },
  {
    question: "What do I need to start?",
    answer:
      "Just an email address — signing up creates your first workspace immediately. Connect Meta ad accounts later through a guided OAuth flow whenever you're ready.",
  },
  {
    question: "Who is Metuse Ads for?",
    answer:
      "Agencies managing Meta ads for clients, and store owners who want prompt-to-campaign drafts with guardrails instead of a black-box AI spending their budget.",
  },
];
