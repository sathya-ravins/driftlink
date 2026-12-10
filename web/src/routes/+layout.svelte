<script lang="ts">
  import "../app.css";
  import { resolve } from "$app/paths";
  import type { Snippet } from "svelte";

  let { children }: { children: Snippet } = $props();
</script>

<a class="skip" href="#main">Skip to content</a>
<header>
  <a class="brand" href={resolve("/")}>drift<span>link</span></a>
  <p>Short links that tell you when the page changed.</p>
</header>
<main id="main">
  {@render children()}
</main>
<footer>
  <p>
    No accounts, no cookies, no visitor data. Click counts are hourly and carry random noise, so no
    single visit can be picked out.
  </p>
</footer>

<style>
  .skip {
    position: absolute;
    left: var(--space-3);
    top: -4rem;
    background: var(--yellow);
    border: var(--border);
    padding: var(--space-2) var(--space-3);
    z-index: 1;
  }

  .skip:focus {
    top: var(--space-3);
  }

  header,
  main,
  footer {
    max-width: 60rem;
    margin: 0 auto;
    padding: 0 var(--space-3);
  }

  header {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: var(--space-2) var(--space-4);
    padding-top: var(--space-5);
    padding-bottom: var(--space-5);
  }

  .brand {
    font: 800 var(--step-3) / 1 var(--font-mono);
    letter-spacing: -0.04em;
    text-decoration: none;
  }

  .brand span {
    background: var(--yellow);
    border: var(--border);
    padding: 0 var(--space-2);
    margin-left: var(--space-1);
  }

  header p {
    margin: 0;
    font-weight: 600;
  }

  footer {
    margin-top: var(--space-6);
    padding-bottom: var(--space-5);
    color: var(--muted);
    font-size: var(--step--1);
  }

  footer p {
    border-top: var(--border-thin);
    padding-top: var(--space-3);
    max-width: 40rem;
  }
</style>
