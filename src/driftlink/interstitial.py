"""The page shown instead of a redirect when a link's destination has changed."""

from __future__ import annotations

from html import escape

from driftlink.store import Link

# Everything is inline and the policy forbids scripts, so the page works with
# no other requests and an injected <script> could not run even if escaping
# were ever missed.
CONTENT_SECURITY_POLICY = "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'"

STYLE = """
:root { --ink: #111; --paper: #fffdf5; --warn: #ffd23f; --gone: #ff6b6b; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--paper); color: var(--ink);
  font: 18px/1.5 system-ui, sans-serif; }
main { max-width: 44rem; margin: 3rem auto; padding: 0 1rem; }
.banner { border: 4px solid var(--ink); box-shadow: 8px 8px 0 var(--ink);
  background: var(--warn); padding: 1.25rem 1.5rem; }
.banner.gone { background: var(--gone); }
h1 { margin: 0 0 .5rem; font-size: 2rem; line-height: 1.1; }
.compare { display: grid; gap: 1rem; margin: 2rem 0; }
@media (min-width: 40rem) { .compare { grid-template-columns: 1fr 1fr; } }
section { border: 3px solid var(--ink); padding: 1rem; background: #fff; }
h2 { margin: 0 0 .5rem; font: 700 .85rem/1 ui-monospace, monospace;
  text-transform: uppercase; }
.go { display: inline-block; border: 4px solid var(--ink); background: var(--ink);
  color: var(--paper); padding: .75rem 1.25rem; font-weight: 700; text-decoration: none;
  overflow-wrap: anywhere; }
.go:focus-visible { outline: 4px solid #1d4ed8; outline-offset: 4px; }
code { font-family: ui-monospace, monospace; }
"""


def render(link: Link) -> str:
    notice = link.drift
    if notice is None:
        raise ValueError("render needs a link with a drift notice")
    if notice.gone:
        heading = "This page is gone"
        summary = (
            f"The destination has answered 404 or 410 since {escape(notice.since)}."
            " It may have moved or been removed."
        )
    else:
        heading = "This page has changed"
        summary = (
            f"Since this link was made ({escape(notice.baseline_at)}), the text of the"
            f" destination changed by {notice.drift_bits} of 64 fingerprint bits."
            f" First noticed {escape(notice.since)}."
        )
    url = escape(link.url, quote=True)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>{heading} · driftlink</title>
<style>{STYLE}</style>
</head>
<body>
<main>
<div class="banner{" gone" if notice.gone else ""}" role="alert">
<h1>{heading}</h1>
<p>{summary}</p>
</div>
<div class="compare">
<section aria-labelledby="then"><h2 id="then">When shared</h2>
<p><strong>{escape(notice.baseline_title) or "(no title)"}</strong></p>
<p>{escape(notice.baseline_excerpt)}</p></section>
<section aria-labelledby="now"><h2 id="now">Last check</h2>
<p><strong>{escape(notice.current_title) or "(no title)"}</strong></p>
<p>{escape(notice.current_excerpt)}</p></section>
</div>
<p><a class="go" href="{url}" rel="noreferrer">Continue to <code>{url}</code></a></p>
</main>
</body>
</html>
"""
