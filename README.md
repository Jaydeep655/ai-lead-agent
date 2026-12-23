# AI lead agent

**Live demo:** https://jaydeep-lead-agent.streamlit.app

Describe the customers you want in plain English. The agent finds local businesses on OpenStreetMap, reads their
homepages for signs they need a website or booking app, scores each one with reasons, and drafts an outreach email
for you to approve. It exports a CSV for a CRM and **never sends anything itself**.

## How it works

```
goal ──► LLM agent (gpt-oss-120b on Groq) ──► find_businesses ──► inspect_websites ──► rank_leads
                                               OpenStreetMap       plain code           fixed points
                                                                                            │
           CSV for a CRM ◄── you edit and approve ◄── code fact-checks the draft ◄── LLM writes
```

The work is split so that the model plans and writes, and code decides what is true:

| Job | Done by | Why |
|---|---|---|
| Turn a goal into a search | LLM with three tools | Goals are written in free text |
| Detect signals, score leads | Rules in `leads/site.py` and `leads/score.py` | Free, repeatable and explainable |
| Summarise results | Code | Early versions let the model do it, and it misreported which signals the leads had |
| Write the email | LLM, then a rule-based check | Unsupported numbers, links or claims trigger one rewrite, then a template |

## Signals

Website down, no website listed, social page only, no online booking, not mobile ready, looks outdated, not secure,
weak search setup. Every point in a score comes with its evidence.

## Safety

- **Prompt injection:** text from websites never reaches the model, only signal names and counts.
- **Unsafe addresses:** map data is user-edited, so private network addresses are refused, including after redirects,
  and the connection goes to the exact IP that was checked.
- **Privacy:** only general business emails (`info@`, `contact@`) are collected from sites. `robots.txt` is respected.
- **Resold domains:** real runs turned up a dentist's old domain full of casino spam and another redirecting to a tattoo
  studio. Pages that are no longer about the business are now skipped, not scored.

## Limits

- "No website listed" means it is missing from the map data, not that the business has none.
- Only the homepage is read, and sites built entirely in JavaScript are not judged on their content.
- Lead quality has not been measured against a hand-labelled set yet.
- Rules on cold contact differ by country. Check them before emailing anyone.

## Run it

```bash
pip install -r requirements.txt
echo 'GROQ_API_KEY = "..."' > .streamlit/secrets.toml   # free key from console.groq.com; optional
streamlit run app.py
pytest                                                  # offline, no key needed
```

Without a key, the filter search, sample data and template emails still work.

Business data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL.
Built by [Jaydeep Dandiwala](https://github.com/Jaydeep655).
