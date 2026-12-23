"""Shared look for the portfolio's Streamlit apps: fonts, spacing, cards, header and footer.

Colours come from .streamlit/config.toml; this file adds what the theme cannot set.
"""
from html import escape

import streamlit as st

AUTHOR = "Jaydeep Dandiwala"
GITHUB = "https://github.com/Jaydeep655"

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700&family=JetBrains+Mono:wght@500;600&display=swap');
:root {
  --accent: %(accent)s;
  --accent-soft: %(soft)s;
  --ink: #0F172A;
  --ink-muted: #475569;
  --line: #E2E8F0;
  --surface: #FFFFFF;
  --radius: 12px;
  --font-body: 'IBM Plex Sans', system-ui, -apple-system, 'Segoe UI', sans-serif;
  --font-mono: 'JetBrains Mono', ui-monospace, 'Cascadia Mono', monospace;
}
html, body, .stApp, .stMarkdown, p, li, label, input, textarea, button, h1, h2, h3, h4,
[data-testid="stMetricValue"], [data-testid="stMetricLabel"], [data-testid="stCaptionContainer"] {
  font-family: var(--font-body);
}
.block-container { max-width: 1180px; padding-top: 2.5rem; padding-bottom: 3rem; }
[data-testid="stHeader"] { background: transparent; }
h2, h3 { font-weight: 600; letter-spacing: -0.01em; color: var(--ink); }
p, li { line-height: 1.6; }

/* Header */
.app-hero { padding: 0 0 1.25rem; margin-bottom: 1.5rem; border-bottom: 1px solid var(--line); }
.app-hero .app-project { font-size: 0.875rem; font-weight: 500; color: var(--accent); margin: 0 0 0.5rem; }
.app-hero h1 { font-size: clamp(1.75rem, 3.2vw, 2.4rem); font-weight: 700; line-height: 1.15;
  letter-spacing: -0.02em; color: var(--ink); margin: 0 0 0.6rem; padding: 0; }
.app-hero .app-lede { font-size: 1.0625rem; color: var(--ink-muted); max-width: 68ch; margin: 0 0 1rem; }
.app-tags { display: flex; flex-wrap: wrap; gap: 0.5rem; list-style: none; margin: 0; padding: 0; }
.app-tags li { font-size: 0.8125rem; font-weight: 500; color: var(--ink); background: var(--surface);
  border: 1px solid var(--line); border-radius: 999px; padding: 0.2rem 0.7rem; margin: 0; }
.app-hero h1 a, .app-hero [data-testid="stHeaderActionElements"] { display: none !important; }

/* Cards and metrics */
[data-testid="stMetric"] { background: var(--surface); border: 1px solid var(--line);
  border-radius: var(--radius); padding: 0.9rem 1.1rem; }
[data-testid="stMetricValue"] { font-family: var(--font-mono); font-weight: 600; font-size: 1.6rem;
  font-variant-numeric: tabular-nums; color: var(--ink); }
[data-testid="stMetricLabel"] p { font-size: 0.875rem; color: var(--ink-muted); }
.app-card { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius);
  padding: 1.25rem 1.35rem; margin-bottom: 1rem; }
.app-card h3 { font-size: 1rem; margin: 0 0 0.25rem; }
.app-label { font-size: 0.875rem; font-weight: 500; color: var(--ink-muted); margin: 0 0 0.35rem; }
.app-big { font-family: var(--font-mono); font-size: 2.6rem; font-weight: 600; line-height: 1.1;
  font-variant-numeric: tabular-nums; color: var(--ink); margin: 0; }
.app-big.app-word { font-family: var(--font-body); font-weight: 700; letter-spacing: -0.02em; }
.app-pill { display: inline-block; font-size: 0.875rem; font-weight: 600; border-radius: 999px;
  padding: 0.2rem 0.75rem; margin-top: 0.5rem; }
.tone-good { background: #DCFCE7; color: #14532D; }
.tone-warn { background: #FEF3C7; color: #78350F; }
.tone-bad  { background: #FEE2E2; color: #7F1D1D; }
.tone-info { background: var(--accent-soft); color: var(--ink); }
.app-meter { height: 10px; border-radius: 999px; background: #E2E8F0; overflow: hidden; margin: 0.9rem 0 0.4rem; }
.app-meter > span { display: block; height: 100%%; background: var(--accent); border-radius: 999px; }
.app-split { display: flex; height: 12px; border-radius: 999px; overflow: hidden; margin: 0.9rem 0 0.4rem; }
.app-split > span { display: block; height: 100%%; }
.app-hint { font-size: 0.875rem; color: var(--ink-muted); margin: 0.25rem 0 0; }

/* Sidebar */
[data-testid="stSidebar"] { border-right: 1px solid var(--line); }
[data-testid="stSidebar"] h2 { font-size: 1.05rem; margin-bottom: 0.1rem; }
[data-testid="stSidebar"] .app-hint { margin-bottom: 0.75rem; }

/* Controls */
.stButton > button, .stDownloadButton > button { border-radius: 10px; min-height: 2.75rem; font-weight: 500;
  transition: background-color 150ms ease, border-color 150ms ease, color 150ms ease; cursor: pointer; }
.stButton > button:focus-visible, a:focus-visible, input:focus-visible, textarea:focus-visible {
  outline: 2px solid var(--accent) !important; outline-offset: 2px; }
[data-testid="stExpander"] details { border-radius: var(--radius); border-color: var(--line); }
[data-testid="stChatMessage"] { border-radius: var(--radius); }

/* Footer */
.app-footer { margin-top: 3rem; padding-top: 1.25rem; border-top: 1px solid var(--line);
  display: flex; flex-wrap: wrap; gap: 0.5rem 1.5rem; font-size: 0.875rem; color: var(--ink-muted); }
.app-footer a { color: var(--ink); font-weight: 500; text-decoration: underline;
  text-decoration-color: var(--line); text-underline-offset: 3px; }
.app-footer a:hover { text-decoration-color: var(--accent); }

@media (max-width: 640px) {
  .block-container { padding-top: 1.5rem; }
  .app-big { font-size: 2.1rem; }
}
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { transition: none !important; animation: none !important; scroll-behavior: auto !important; }
}
</style>
"""


def setup(accent, soft):
    st.markdown(CSS % {"accent": accent, "soft": soft}, unsafe_allow_html=True)


def hero(project, title, lede, tags):
    chips = "".join(f"<li>{escape(t)}</li>" for t in tags)
    st.markdown(
        f'<header class="app-hero"><p class="app-project">{escape(project)}</p><h1>{escape(title)}</h1>'
        f'<p class="app-lede">{escape(lede)}</p><ul class="app-tags" aria-label="Built with">{chips}</ul></header>',
        unsafe_allow_html=True,
    )


def html(markup):
    st.markdown(markup, unsafe_allow_html=True)


def hint(text, where=st):
    where.markdown(f'<p class="app-hint">{escape(text)}</p>', unsafe_allow_html=True)


def footer(repo):
    html(
        f'<footer class="app-footer"><span>Built by {AUTHOR}</span>'
        f'<a href="{GITHUB}/{repo}" target="_blank" rel="noopener">Source code on GitHub</a>'
        f'<a href="{GITHUB}" target="_blank" rel="noopener">More projects</a></footer>'
    )
