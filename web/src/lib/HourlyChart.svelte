<script lang="ts">
  import type { HourSlot } from "./hours";

  let { slots }: { slots: HourSlot[] } = $props();

  const width = 720;
  const height = 240;
  const left = 40;
  const bottom = 28;
  const top = 12;
  const plotHeight = height - bottom - top;

  let peak = $derived(Math.max(1, ...slots.map((slot) => slot.clicks ?? 0)));
  // The next multiple of 10 above the peak, so the middle tick is a whole number of clicks.
  let axisMax = $derived(Math.ceil(peak / 10) * 10);
  let barWidth = $derived((width - left) / Math.max(1, slots.length));

  function barHeight(clicks: number): number {
    return (clicks / axisMax) * plotHeight;
  }
</script>

<figure>
  <svg viewBox="0 0 {width} {height}" role="img" aria-labelledby="chart-title chart-desc">
    <title id="chart-title">Clicks per hour, last {slots.length} hours (UTC)</title>
    <desc id="chart-desc">
      Bar chart of published hourly click counts. Hours without a published count are marked with a
      dash.
    </desc>
    {#each [0, axisMax / 2, axisMax] as tick (tick)}
      {@const y = top + plotHeight - barHeight(tick)}
      <line x1={left} x2={width} y1={y} y2={y} class="grid" />
      <text x={left - 6} y={y + 4} text-anchor="end" class="tick">{tick}</text>
    {/each}
    {#each slots as slot, index (slot.hour)}
      {@const x = left + index * barWidth}
      {#if slot.clicks === null}
        <line x1={x + barWidth * 0.3} x2={x + barWidth * 0.7} y1={top + plotHeight - 3} y2={top + plotHeight - 3} class="missing" />
      {:else}
        <rect x={x + 2} y={top + plotHeight - barHeight(slot.clicks)} width={barWidth - 4} height={barHeight(slot.clicks)} class="bar">
          <title>{slot.hour}:00 UTC: {slot.clicks} clicks</title>
        </rect>
      {/if}
      {#if index % 6 === 0}
        <text x={x + barWidth / 2} y={height - 8} text-anchor="middle" class="tick">{slot.hour.slice(11)}:00</text>
      {/if}
    {/each}
    <line x1={left} x2={width} y1={top + plotHeight} y2={top + plotHeight} class="axis" />
  </svg>
</figure>

<details>
  <summary>Show as a table</summary>
  <table>
    <thead><tr><th scope="col">Hour (UTC)</th><th scope="col">Clicks</th></tr></thead>
    <tbody>
      {#each slots as slot (slot.hour)}
        <tr><td class="mono">{slot.hour.replace("T", " ")}:00</td><td class="mono">{slot.clicks ?? "not published"}</td></tr>
      {/each}
    </tbody>
  </table>
</details>

<style>
  figure {
    margin: 0;
  }

  svg {
    width: 100%;
    height: auto;
    display: block;
  }

  .bar {
    fill: var(--blue);
    stroke: var(--ink);
    stroke-width: 2;
  }

  .missing {
    stroke: var(--muted);
    stroke-width: 3;
  }

  .grid {
    stroke: var(--ink);
    stroke-opacity: 0.15;
  }

  .axis {
    stroke: var(--ink);
    stroke-width: 3;
  }

  .tick {
    font: 12px var(--font-mono);
    fill: var(--ink);
  }

  details {
    margin-top: var(--space-3);
  }

  summary {
    cursor: pointer;
    font-weight: 700;
  }

  table {
    border-collapse: collapse;
    margin-top: var(--space-2);
  }

  th,
  td {
    border: var(--border-thin);
    padding: var(--space-1) var(--space-3);
    text-align: left;
  }
</style>
