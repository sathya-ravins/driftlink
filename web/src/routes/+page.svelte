<script lang="ts">
  import { resolve } from "$app/paths";
  import { onMount } from "svelte";
  import { ApiError, createLink, type Link } from "#lib/api.ts";
  import { loadSaved, remember, storeSaved, type SavedLink } from "#lib/history.ts";

  let url = $state("");
  let busy = $state(false);
  let error = $state("");
  let created = $state<Link | null>(null);
  let copied = $state(false);
  let saved = $state<SavedLink[]>([]);

  onMount(() => {
    saved = loadSaved(localStorage);
  });

  async function shorten(event: SubmitEvent) {
    event.preventDefault();
    busy = true;
    error = "";
    copied = false;
    try {
      created = await createLink(url.trim());
      saved = remember(saved, created);
      storeSaved(localStorage, saved);
      url = "";
    } catch (failure) {
      error = failure instanceof ApiError ? failure.message : "Something went wrong.";
    } finally {
      busy = false;
    }
  }

  async function copy(shortUrl: string) {
    await navigator.clipboard.writeText(shortUrl);
    copied = true;
  }
</script>

<svelte:head>
  <title>driftlink</title>
</svelte:head>

<form class="card shorten" onsubmit={shorten} novalidate>
  <label for="url">Long URL</label>
  <div class="row">
    <input
      id="url"
      type="url"
      inputmode="url"
      autocomplete="off"
      spellcheck="false"
      placeholder="https://"
      required
      bind:value={url}
      aria-invalid={error ? "true" : undefined}
      aria-describedby={error ? "url-error" : undefined}
    />
    <button class="button" type="submit" disabled={busy || !url.trim()}>
      {busy ? "Shortening…" : "Shorten"}
    </button>
  </div>
  {#if error}
    <p id="url-error" class="error" role="alert">{error}</p>
  {/if}
</form>

{#if created}
  {@const shortUrl = created.short_url}
  <section class="result" aria-labelledby="result-heading">
    <h2 id="result-heading" class="visually-hidden">Your short link</h2>
    <p class="short mono">
      <a href={created.short_url} rel="external">{created.short_url.replace(/^https?:\/\//, "")}</a>
    </p>
    <p class="target">→ <span class="mono">{created.url}</span></p>
    <div class="actions">
      <button class="button" type="button" onclick={() => copy(shortUrl)}>
        {copied ? "Copied" : "Copy link"}
      </button>
      <a class="button secondary" href={resolve("/links/[code]", { code: created.code })}>Clicks and drift</a>
    </div>
    <p class="note" aria-live="polite">
      We will fetch the page once now and check it again every day. If its text changes a lot,
      visitors see what changed before they go on.
    </p>
  </section>
{/if}

<section class="history" aria-labelledby="history-heading">
  <h2 id="history-heading">Made in this browser</h2>
  {#if saved.length === 0}
    <p class="empty">Links you shorten here are listed here. They are stored in this browser only.</p>
  {:else}
    <ul>
      {#each saved as link (link.code)}
        <li>
          <a class="code mono" href={resolve("/links/[code]", { code: link.code })}>{link.code}</a>
          <span class="url mono">{link.url}</span>
          <time class="mono" datetime={link.created_at}>{link.created_at.slice(0, 10)}</time>
        </li>
      {/each}
    </ul>
  {/if}
</section>

<style>
  .shorten label {
    display: block;
    font-weight: 800;
    font-size: var(--step-1);
    margin-bottom: var(--space-2);
  }

  .row {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-3);
  }

  input {
    flex: 1 1 18rem;
    min-width: 0;
    border: var(--border);
    padding: var(--space-3);
    font: var(--step-1) / 1.2 var(--font-mono);
    background: var(--paper);
  }

  button:disabled {
    background: #e5e5e5;
    cursor: not-allowed;
    box-shadow: none;
    transform: none;
  }

  .error {
    margin: var(--space-3) 0 0;
    border: var(--border-thin);
    background: var(--red);
    padding: var(--space-2) var(--space-3);
    font-weight: 700;
  }

  .result {
    margin-top: var(--space-5);
    border: var(--border);
    background: var(--yellow);
    box-shadow: var(--shadow);
    padding: var(--space-4);
  }

  .short {
    margin: 0;
    font-size: var(--step-4);
    font-weight: 800;
    line-height: 1;
    letter-spacing: -0.03em;
    overflow-wrap: anywhere;
  }

  .short a {
    text-decoration: none;
  }

  .target {
    margin: var(--space-3) 0;
    overflow-wrap: anywhere;
  }

  .actions {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-3);
  }

  .secondary {
    background: var(--card);
  }

  .note {
    margin: var(--space-3) 0 0;
    font-size: var(--step--1);
    max-width: 40rem;
  }

  .history {
    margin-top: var(--space-6);
  }

  .history h2 {
    font-size: var(--step-2);
    margin: 0 0 var(--space-3);
  }

  .empty {
    color: var(--muted);
  }

  ul {
    list-style: none;
    margin: 0;
    padding: 0;
    border: var(--border);
    background: var(--card);
  }

  li {
    display: grid;
    grid-template-columns: 6rem 1fr auto;
    gap: var(--space-3);
    align-items: baseline;
    padding: var(--space-3);
  }

  li + li {
    border-top: var(--border-thin);
  }

  .code {
    font-weight: 800;
  }

  .url {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    font-size: var(--step--1);
  }

  time {
    font-size: var(--step--1);
    color: var(--muted);
  }

  @media (max-width: 36rem) {
    li {
      grid-template-columns: 1fr auto;
    }

    .url {
      grid-column: 1 / -1;
      grid-row: 2;
    }
  }
</style>
