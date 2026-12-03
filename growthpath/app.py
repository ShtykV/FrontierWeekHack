"""GrowthPath demo UI: five Foundry agents draft a Dataverse-shaped Individual Development Plan."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st  # noqa: E402

from growthpath.tools import _load  # noqa: E402

STAGE_ORDER = ["skills-gap-analyst", "learning-curator", "mentor-matcher",
               "certification-guardian", "pdp-composer"]

st.set_page_config(page_title="GrowthPath", page_icon="🌱", layout="wide")


def _employees() -> dict[str, dict]:
    return {c["fullname"]: c for c in _load("contact")}


@st.cache_resource
def _tracing() -> bool:
    """Configure Azure tracing once per server process. Only called for live actions."""
    from growthpath.tracing import setup_tracing
    setup_tracing()
    return True


def _generate_live(employee: str, target: str | None):
    from growthpath.orchestrator import generate_pdp, missing_env_message
    from growthpath.store import save_run
    problem = missing_env_message()
    if problem:
        raise ValueError(problem)  # shown with st.error by the caller
    _tracing()
    with st.spinner("Running 5 agents (" + " → ".join(STAGE_ORDER) + "). This takes 1-2 minutes..."):
        run = generate_pdp(employee, target)
    save_run(run)
    return run


def _status(run) -> None:
    if run.validation_errors:
        st.error("**Validation failed**\n\n" + "\n".join(f"- {e}" for e in run.validation_errors))
    elif run.idp is None:
        st.warning("No IDP draft was produced. See the Agents tab.")
    else:
        st.success("Validation: OK")
    if run.trace_id:
        st.caption("Trace ID")
        st.code(run.trace_id, language=None)


def _agents_tab(run) -> None:
    names = [n for n in STAGE_ORDER if n in run.stages or n in run.errors]
    names += [n for n in list(run.stages) + list(run.errors) if n not in names]
    if not names:
        st.info("No stage data in this run.")
    for name in dict.fromkeys(names):
        stage = run.stages.get(name)
        err = run.errors.get(name)
        with st.container(border=True):
            st.subheader(name)
            if err:
                st.error(err)
            if stage is None:
                if not err:
                    st.caption("Skipped.")
                continue
            c = st.columns(4)
            c[0].metric("Latency", f"{stage.latency_ms / 1000:.1f} s")
            c[1].metric("Tokens", stage.tokens)
            c[2].metric("Tool calls", len(stage.tool_calls))
            c[3].metric("Citations", len(stage.citations))
            if stage.json_retry:
                st.caption("JSON output needed one retry.")
            with st.expander("Output JSON"):
                st.json(stage.data)
            with st.expander(f"Tool calls ({len(stage.tool_calls)})"):
                for tc in stage.tool_calls:
                    st.markdown(f"**{tc.get('name')}**")
                    st.code(str(tc.get("arguments")), language="json")
                    st.code(str(tc.get("output"))[:3000], language="json")
            with st.expander(f"Citations ({len(stage.citations)})"):
                for ci in stage.citations:
                    st.markdown(f"**{ci.get('filename') or ci.get('file_id')}**")
                    st.caption(ci.get("quote") or "")
                if not stage.citations:
                    st.caption("No citations.")


WATCH_HELP = ("Switch to Live to run the certificate watch "
              "(calls Azure, ~3-5 min, updates saved plans)")


def _watch_tab(live: bool) -> None:
    try:
        from growthpath import cert_watch
    except Exception as exc:  # cert_watch may not exist yet
        st.info(f"Certificate watch is not available yet ({type(exc).__name__}: {exc}).")
        return
    st.write("Certificates that expire within 60 days, or have already expired.")
    try:
        rows = cert_watch.scan()
    except Exception as exc:
        st.error(f"Scan failed: {exc}")
        return
    if rows:
        st.dataframe(rows, width="stretch")
    else:
        st.success("No expiring or expired certificates.")
    if not live:
        st.caption(WATCH_HELP)
    if st.button("Run watch", key="run_watch", disabled=not rows or not live, help=WATCH_HELP):
        with st.spinner("Updating IDPs for affected employees..."):
            try:
                from growthpath.orchestrator import missing_env_message
                problem = missing_env_message()
                if problem:
                    raise ValueError(problem)
                _tracing()
                runs = cert_watch.watch()
                st.session_state["watch_runs"] = runs
            except Exception as exc:
                st.error(f"Watch failed: {exc}")
    for r in st.session_state.get("watch_runs", []):
        st.markdown(f"**{r.contact_id}** - "
                    + ("validation OK" if not r.validation_errors and r.idp else
                       "; ".join(r.validation_errors) or "no IDP"))


def main() -> None:
    emps = _employees()
    profiles = {p["sb_name"]: p["sb_jobprofileid"] for p in _load("sb_jobprofile")}
    with st.sidebar:
        st.title("🌱 GrowthPath")
        name = st.selectbox("Employee", list(emps), format_func=lambda n: f"{n} ({emps[n]['jobtitle']})")
        target_name = st.selectbox("Target job profile", ["(none)"] + list(profiles))
        mode = st.radio("Mode", ["Replay", "Live"], help="Replay opens a saved run. Live calls Azure.")
        if mode == "Replay":
            st.caption("Replay shows the saved run. The target profile is ignored.")
        go = st.button("Generate IDP", type="primary", key="generate", width="stretch")

    cid = emps[name]["contactid"]
    target = None if target_name == "(none)" else profiles[target_name]
    if go:
        st.session_state.pop("error", None)
        try:
            if mode == "Live":
                run = _generate_live(emps[name]["x_slug"], target)
            else:
                from growthpath.store import load_run
                run = load_run(cid)
            st.session_state["run"] = run
        except (FileNotFoundError, ValueError, LookupError) as exc:
            st.session_state.pop("run", None)
            st.session_state["error"] = str(exc)
        except Exception as exc:
            st.session_state.pop("run", None)
            st.session_state["error"] = f"{type(exc).__name__}: {exc}"

    st.title("Individual Development Plan")
    if st.session_state.get("error"):
        st.error(st.session_state["error"])
    run = st.session_state.get("run")
    if run is not None:
        shown = next((n for n, c in emps.items() if c["contactid"] == run.contact_id), run.contact_id)
        st.caption(f"Showing: {shown}")
        _status(run)
    else:
        st.info("Pick an employee and press **Generate IDP**.")

    tab_plan, tab_idp, tab_agents, tab_watch = st.tabs(
        ["Plan", "Dataverse draft", "Agents", "Certificate watch"])
    with tab_plan:
        if run is not None:
            st.markdown(run.markdown) if run.markdown else st.info("No plan was produced.")
    with tab_idp:
        if run is not None:
            st.json(run.idp) if run.idp else st.info("No Dataverse draft was produced.")
    with tab_agents:
        if run is not None:
            _agents_tab(run)
    with tab_watch:
        _watch_tab(mode == "Live")


main()
