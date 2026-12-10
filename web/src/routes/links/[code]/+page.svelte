<script lang="ts">
  import { ApiError, linkStats, type LinkStats } from "#lib/api.ts";
  import HourlyChart from "#lib/HourlyChart.svelte";
  import { lastClosedHours, noiseStandardDeviation } from "#lib/hours.ts";
  import type { PageProps } from "./$types";

  let { data }: PageProps = $props();

  let stats = $state<LinkStats | null>(null);
  let error = $state("");

  $effect(() => {
    const code = data.code;
    stats = null;
    error = "";
    linkStats(code)
      .then((loaded) => (stats = loaded))
      .catch((failure) => {
        error = failure instanceof ApiError ? failure.message : "Something went wrong.";
      });
  });

  let slots = $derived(stats ? lastClosedHours(stats.hourly_clicks, new Date()) : []);
  let total = $derived(slots.reduce((sum, slot) => sum + (slot.clicks ?? 0), 0));
  let spread = $derived(stats ? noiseStandardDeviation(stats.privacy_epsilon) : 0);
</script>

<svelte:head>
  <title>{data.code} · driftlink</title>
</svelte:head>

{#if error}
  <p class="card failed" role="alert">{error}</p>
{:else if !stats}
  <p aria-live="polite">Loading {data.code}…</p>
{:else}
  <section class="head">
    <h1 class="mono">{stats.code}</h1>
    {#if stats.drift === null}
      <p class="badge ok">Page unchanged</p>
    {:else if stats.drift.gone}
      <p class="badge gone">Page gone since <time datetime={stats.drift.since}>{stats.drift.since.slice(0, 10)}</time></p>
    {:else}
      <p class="badge changed">
        Page changed: {stats.drift.drift_bits} of 64 bits, since
        <time datetime={stats.drift.since}>{stats.drift.since.slice(0, 10)}</time>
      </p>
    {/if}
  </section>

  <dl class="card facts">
    <dt>Short link</dt>
    <dd class="mono"><a href={stats.short_url} rel="external">{stats.short_url}</a></dd>
    <dt>Goes to</dt>
    <dd class="mono"><a href={stats.url} rel="external noreferrer">{stats.url}</a></dd>
    <dt>Created</dt>
    <dd class="mono"><time datetime={stats.created_at}>{stats.created_at.replace("T", " ").slice(0, 16)} UTC</time></dd>
  </dl>

  <section class="card clicks" aria-labelledby="clicks-heading">
    <div class="clicks-head">
      <h2 id="clicks-heading">Clicks, last 24 hours</h2>
      <p class="total mono">{total}</p>
    </div>
    <HourlyChart {slots} />
    <p class="privacy">
      Each hour's count has random noise added (epsilon {stats.privacy_epsilon}), about ±{spread.toFixed(1)}
      clicks, so you can see when a link is used but not whether one particular visit happened. Small
      counts read slightly high because negative results are shown as 0. The current hour appears once
      it is over.
    </p>
  </section>
{/if}

<style>
  .head {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-3) var(--space-4);
    margin-bottom: var(--space-4);
  }

  h1 {
    margin: 0;
    font-size: var(--step-4);
    line-height: 1;
    letter-spacing: -0.03em;
  }

  .badge {
    margin: 0;
    border: var(--border);
    box-shadow: var(--shadow-small);
    padding: var(--space-2) var(--space-3);
    font-weight: 800;
  }

  .ok {
    background: var(--green);
  }

  .changed {
    background: var(--yellow);
  }

  .gone,
  .failed {
    background: var(--red);
    font-weight: 700;
  }

  .facts {
    display: grid;
    grid-template-columns: max-content 1fr;
    gap: var(--space-2) var(--space-4);
    margin: 0 0 var(--space-5);
  }

  dt {
    font-weight: 800;
  }

  dd {
    margin: 0;
    overflow-wrap: anywhere;
  }

  .clicks-head {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: var(--space-3);
  }

  h2 {
    margin: 0 0 var(--space-3);
    font-size: var(--step-2);
  }

  .total {
    margin: 0;
    font-size: var(--step-3);
    font-weight: 800;
  }

  .privacy {
    margin: var(--space-3) 0 0;
    font-size: var(--step--1);
    max-width: 44rem;
  }

  @media (max-width: 36rem) {
    .facts {
      grid-template-columns: 1fr;
    }

    dd {
      margin-bottom: var(--space-2);
    }
  }
</style>
