import { Reveal } from "@/components/motion/Reveal";
import { SectionHeading } from "@/components/marketing/section-heading";

const PAINS = [
  {
    index: "01",
    title: "Ads Manager eats hours",
    body: "Objectives, audiences, budgets, and copy — rebuilt by hand for every client, every campaign.",
  },
  {
    index: "02",
    title: "AI tools spend without asking",
    body: "Handing an agent your ad account feels reckless when any misclick can burn budget.",
  },
  {
    index: "03",
    title: "Attribution is guesswork",
    body: "Browser pixels miss conversions. Without server-side events, winning ads look like losers.",
  },
];

export function Problem() {
  return (
    <section aria-labelledby="problem-heading" className="mx-auto max-w-6xl px-4 py-16 sm:px-6 lg:py-24">
      <SectionHeading
        label="The problem"
        title={<span id="problem-heading">Agencies stall on Meta ads operations</span>}
      />
      <div className="mt-10 divide-y divide-border border-y border-border">
        {PAINS.map((pain, position) => (
          <Reveal key={pain.index} delay={position * 0.08}>
            <div className="grid gap-2 py-7 sm:grid-cols-[4rem_1fr_1.2fr] sm:items-baseline sm:gap-6">
              <span className="text-sm font-bold text-primary">{pain.index}</span>
              <h3 className="text-lg font-bold tracking-tight sm:text-xl">{pain.title}</h3>
              <p className="text-sm leading-relaxed text-muted-foreground sm:text-base">
                {pain.body}
              </p>
            </div>
          </Reveal>
        ))}
      </div>
    </section>
  );
}
