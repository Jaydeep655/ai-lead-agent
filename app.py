import threading
from datetime import date

import pandas as pd
import streamlit as st

import ui
from leads import agent, score
from leads.agent import MAX_SITES, Desk
from leads.sources import CATEGORIES, SourceError

st.set_page_config(page_title="AI Lead Agent", page_icon=":material/travel_explore:", layout="wide")
ui.setup("#B45309", "#FEF3C7")

VISITOR_RUNS, VISITOR_DRAFTS, DAILY_AI = 6, 8, 40  # keeps the shared free AI key and the public map servers healthy
EXAMPLES = ["Restaurants in Ahmedabad that need a better website and that I can contact",
            "Find dentists in Leeds, UK without online booking",
            "Hair salons in Dublin for a booking app"]
STEPS = {"find_businesses": "Search the map for businesses", "inspect_websites": "Read their homepages",
         "rank_leads": "Score and shortlist"}


def api_key():
    try:
        return st.secrets["GROQ_API_KEY"]
    except Exception:
        return None


@st.cache_resource
def usage():
    return {"lock": threading.Lock(), "day": None, "count": 0}


def spend(name: str, limit: int) -> bool:
    """Count one AI action against this visitor's limit and the app's daily limit."""
    ss, u = st.session_state, usage()
    if ss.get(name, 0) >= limit:
        st.warning("You've reached this demo's limit for AI actions. Filter search and templates still work.")
        return False
    with u["lock"]:
        if u["day"] != date.today():
            u["day"], u["count"] = date.today(), 0
        if u["count"] >= DAILY_AI:
            st.warning("Today's free AI quota is used up. Filter search and templates still work.")
            return False
        u["count"] += 1
    ss[name] = ss.get(name, 0) + 1
    return True


def describe(step: dict) -> str:
    r = step["result"]
    if "error" in r:
        return r["error"]
    if step["tool"] == "find_businesses":
        return f"{r['found']} found, {r['with_website']} with a website listed. Source: {r['source']}."
    if step["tool"] == "inspect_websites":
        return f"{r['checked']} checked: " + ", ".join(f"{n} {s}" for s, n in r["site_status"].items()) + "."
    return f"{r['shortlisted']} shortlisted."


def remember(desk, run):
    ss = st.session_state
    ss.desk, ss.run, ss.drafts, ss.approved = desk, run, {}, {}
    ss.batch = ss.get("batch", 0) + 1


ss = st.session_state
key = api_key()

ui.hero("Agents and automation", "AI lead agent",
        "Describe the customers you want. The agent finds local businesses, reads their websites for signs they need "
        "one, scores each lead with reasons, and drafts an email for you to approve. It never sends anything.",
        ["LLM tool calling", "gpt-oss-120b on Groq", "OpenStreetMap", "Fact-checked drafts", "Human approval",
         "Streamlit"])

find, how = st.tabs(["Find leads", "How it works"])

with find:
    modes = ["Ask the AI agent", "Use filters"]
    mode = st.radio("How do you want to search?", modes, index=0 if key else 1, horizontal=True)
    use_sample = st.toggle("Use sample data (fictional businesses)",
                           help="Works even when the public map servers are busy.")
    if mode == modes[0]:
        if not key:
            st.info("The AI agent is switched off until a Groq API key is added to the app's secrets. "
                    "Filter search works without it.")
        pick = st.selectbox("Start from an example", EXAMPLES)
        with st.form("ask"):
            goal = st.text_area("Your goal", value=pick, max_chars=300, key=f"goal-{pick}")
            go = st.form_submit_button("Find leads", type="primary", disabled=not key)
        if go and goal.strip() and spend("runs", VISITOR_RUNS):
            desk = Desk(use_sample=use_sample)
            with st.status("The agent is working (usually 15 to 40 seconds)...", expanded=True) as box:
                try:
                    result = agent.run(goal, desk, agent.make_llm(key), lambda s: box.write(
                        f"**{STEPS.get(s['tool'], s['tool'])}:** {describe(s)}"))
                    box.update(label="Finished", state="complete", expanded=False)
                    remember(desk, result)
                except Exception as e:
                    box.update(label="Stopped", state="error")
                    st.error(str(e) if isinstance(e, RuntimeError) else
                             "The AI service did not answer. Try again in a minute, or use the filters.")
    else:
        with st.form("filters"):
            a, b, c = st.columns(3)
            category = a.selectbox("Business type", list(CATEGORIES))
            city = b.text_input("City", "Leeds, UK", max_chars=80)
            service = c.selectbox("What you sell", list(score.POINTS))
            required = st.multiselect("Must have these signals (optional)", score.SIGNALS)
            contactable = st.checkbox("Only leads with an email or phone number")
            go = st.form_submit_button("Find leads", type="primary")
        if go and city.strip():
            if ss.get("searches", 0) >= 15:
                st.warning("You've reached this demo's search limit. The sample data still works."
                           if not use_sample else "You've reached this demo's search limit.")
            else:
                ss.searches = ss.get("searches", 0) + 1
                desk, result = Desk(use_sample=use_sample), agent.Run()
                with st.spinner("Searching the map and reading websites..."):
                    for name, args in (("find_businesses", {"category": category, "city": city}),
                                       ("inspect_websites", {}),
                                       ("rank_leads", {"service": service, "required_signals": required,
                                                       "contactable_only": contactable})):
                        out = desk.call(name, args)
                        result.trace.append({"tool": name, "args": args, "result": out})
                        if "error" in out:
                            break
                if "error" in out:
                    st.error(out["error"] if desk.found or name == "find_businesses"
                             else "No businesses of this type were found there.")
                else:
                    remember(desk, result)

    if "desk" in ss:
        desk, result = ss.desk, ss.run
        st.divider()
        if result.reply:
            st.markdown("#### What the agent found")
            st.write(result.reply.replace("$", "\\$"))
        c1, c2, c3 = st.columns(3)
        c1.metric("Businesses found", len(desk.found))
        c2.metric("Checked", len(desk.checked), help=f"Up to {MAX_SITES} per search, to be polite to websites")
        c3.metric("Shortlisted", len(desk.ranked))
        with st.expander("Steps the agent took"):
            for s in result.trace:
                st.markdown(f"**{STEPS.get(s['tool'], s['tool'])}:** {describe(s)}")
                if s["args"]:
                    st.json(s["args"], expanded=False)
            if result.model:
                ui.hint(f"Model {result.model}, {result.seconds:.0f} seconds.")

        if desk.ranked:
            st.markdown("#### Shortlist")
            st.dataframe(pd.DataFrame([{
                "Score": x.score, "Business": x.name, "Signals": ", ".join(x.signals), "Website": x.website or None,
                "Email": x.email, "Phone": x.phone, "Approved": x.id in ss.approved} for x in desk.ranked]),
                hide_index=True, use_container_width=True, column_config={
                    "Score": st.column_config.ProgressColumn("Score", min_value=0, max_value=100, format="%d"),
                    "Website": st.column_config.LinkColumn("Website")})
            if not desk.use_sample:
                ui.hint("Business data © OpenStreetMap contributors. Signals are automatic checks of a homepage and "
                        "can be wrong, so look at a site before contacting anyone.")

            st.markdown("#### Review a lead")
            by_id = {x.id: x for x in desk.ranked}
            chosen = by_id[st.selectbox("Lead", list(by_id), key=f"lead-{ss.batch}",
                                        format_func=lambda i: f"{by_id[i].name} ({by_id[i].score})")]
            left, right = st.columns(2)
            with left:
                st.markdown("##### Why this score")
                st.dataframe(pd.DataFrame(chosen.reasons, columns=["Reason", "Points", "Evidence"]), hide_index=True,
                             use_container_width=True)
                if chosen.osm_url:
                    st.link_button("Open the map listing", chosen.osm_url)
            with right:
                st.markdown("##### Outreach email")
                n1, n2 = st.columns(2)
                sender = n1.text_input("Your name", "Your name", max_chars=60)
                company = n2.text_input("Your company", "Your company", max_chars=60)
                b1, b2 = st.columns(2)
                box = f"text-{ss.batch}-{chosen.id}"
                ai = b1.button("Draft with AI", type="primary", disabled=not key, use_container_width=True)
                plain = b2.button("Use template", use_container_width=True)
                if plain or (ai and spend("drafted", VISITOR_DRAFTS)):
                    try:
                        with st.spinner("Writing and checking the draft..."):
                            text, note = agent.write_email(chosen, desk.service, sender, company,
                                                           agent.make_llm(key) if ai else None)
                        ss.drafts[chosen.id], ss[box] = note, text
                        ss.approved.pop(chosen.id, None)
                    except Exception as e:
                        st.error(str(e) if isinstance(e, (RuntimeError, ValueError)) else
                                 "The AI service did not answer. Use the template or try again.")
                if chosen.id in ss.drafts:
                    ss.setdefault(box, ss.approved.get(chosen.id, ""))
                    text = st.text_area("Draft (edit before approving)", key=box, height=300)
                    ui.hint(ss.drafts[chosen.id])
                    if ss.approved.get(chosen.id) == text:
                        st.success("Approved. It will be included in the CSV.")
                    elif st.button("Approve draft", use_container_width=True):
                        ss.approved[chosen.id] = text
                        st.rerun()

            st.download_button("Download CSV for a CRM", score.to_csv(desk.ranked, ss.approved), "leads.csv",
                               "text/csv")
            ui.hint("Only approved emails are included. Check local rules on cold contact before you email anyone.")
        elif desk.checked:
            st.info("No business matched. Try fewer required signals, another city or another business type.")

with how:
    st.markdown(f"""
#### Three jobs, split between AI and plain code

1. **Plan (AI).** The model turns your goal into a search and calls three tools: find businesses, inspect websites,
   rank leads. It can loosen the filters once if nothing matches.
2. **Check and score (code).** Up to {MAX_SITES} homepages are read per search. Signals and points come from fixed
   rules, so every score can be explained and repeated.
3. **Write (AI, then code).** The model drafts an email from two observations at most. Code rejects a draft with
   unsupported numbers, links or claims, asks for one rewrite, then falls back to a template.
""")
    st.markdown("#### Points per signal")
    st.dataframe(pd.DataFrame(score.POINTS).rename_axis("Signal").reset_index(), hide_index=True)
    ui.hint("A public email adds 15 points and a phone number adds 10. Scores stop at 100.")
    st.markdown("""
#### Safety

- **Nothing is sent.** You edit and approve each draft, then export a CSV.
- **Website text never reaches the model**, so a page cannot slip it instructions.
- **Only general business emails** such as info@ are collected from websites, not personal ones.
- **robots.txt is respected**, and requests to private network addresses are blocked, including after redirects.

#### Limits

- Map data is incomplete. "No website listed" means it is missing from the map, not that the business has none.
- Only the homepage is read, so a booking page linked elsewhere can be missed.
- Sites built entirely in JavaScript are marked "script only" and are not judged on their content.
""")

ui.footer("ai-lead-agent")
