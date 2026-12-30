const POINTS = [
  ["Weather when you get there", "Each checkpoint uses the forecast for the hour the truck arrives, not the weather now."],
  ["The worst condition counts", "Wind, rain and snow are rated separately, and the highest risk sets the level."],
  ["Heavy loads change the wind rules", "Above 30,000 lb, 45 mph wind means No Travel. Above 40,000 lb, 35 mph wind is Severe."],
  ["Safety before speed", "Routes rank by Severe miles, then High miles, then average risk. Time only breaks a tie."],
  ["It can say no", "If every route meets No Travel conditions, the app tells you not to leave."],
];

/** Open before the first plan, then folded away under the results. */
export function HowItWorks({ open }: { open: boolean }) {
  return (
    <details className="how" open={open}>
      <summary>How the recommendation works</summary>
      <dl>
        {POINTS.map(([title, text]) => (
          <div key={title}>
            <dt>{title}</dt>
            <dd>{text}</dd>
          </div>
        ))}
      </dl>
    </details>
  );
}
