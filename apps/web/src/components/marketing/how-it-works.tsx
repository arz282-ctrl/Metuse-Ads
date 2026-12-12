import { Reveal } from "@/components/motion/Reveal";
import { SectionHeading } from "@/components/marketing/section-heading";

const STEPS = [
  {
    index: "1",
    title: "Connect",
    body: "Link Meta ad accounts in a guided OAuth flow. Tokens stay encrypted and isolated per workspace.",
  },
  {
    index: "2",
    title: "Draft",
    body: "Describe the campaign in a prompt. You get a validated draft with budget guardrails — zero spend.",
  },
  {
    index: "3",
    title: "Approve & launch",
    body: "A human approves the exact version. Metuse launches it paused, then tracks spend and CAPI events.",
  },
];

export function HowItWorks() {
  return (
    <section
      aria-labelledby="how-heading"
      id="how-it-works"
      className="mx-auto max-w-6xl scroll-mt-20 px-4 py-16 sm:px-6 lg:py-24"
    >
      <SectionHeading
        label="How it works"
        title={<span id="how-heading">Live in an afternoon</span>}
        description="Three steps from signup to your first approved, scheduled, measured post."
      />
      <ol className="relative mt-10 grid gap-8 md:grid-cols-3 md:gap-6">
        <span
          aria-hidden
          className="absolute left-0 right-0 top-6 hidden border-t-2 border-dashed border-border md:block"
        />
        {STEPS.map((step, position) => (
          <Reveal key={step.index} delay={position * 0.12}>
            <li className="relative">
              <span className="relative z-10 flex h-12 w-12 items-center justify-center rounded-full bg-primary text-lg font-bold text-primary-foreground">
                {step.index}
              </span>
              <h3 className="mt-4 text-lg font-bold tracking-tight">{step.title}</h3>
              <p className="mt-1.5 max-w-sm text-sm leading-relaxed text-muted-foreground">
                {step.body}
              </p>
            </li>
          </Reveal>
        ))}
      </ol>
    </section>
  );
}
