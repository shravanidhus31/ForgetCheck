from contextlib import closing

import streamlit as st

from app.components import verdict_chip
from forgetcheck.contracts import ProvKind, RequestType
from forgetcheck.db.repo import connect
from forgetcheck.governance.requests import create_request, recent_requests, request_counts, requester_roles


def _request_fields(kind: RequestType) -> tuple[str, dict]:
    if kind == RequestType.REMOVE:
        return st.text_input("Case ID", key="REMOVE_target").strip(), {
            "reason": st.text_area("Reason", key="reason").strip(),
        }
    if kind == RequestType.CORRECT:
        return st.text_input("Record or fact ID", key="CORRECT_target").strip(), {
            "wrong_fact": st.text_area("Wrong fact", key="wrong_fact").strip(),
            "corrected_fact": st.text_area("Corrected fact", key="corrected_fact").strip(),
            "source": st.text_input("Source", key="source").strip(),
        }
    guideline = st.text_input("Guideline ID", key="UPDATE_target").strip()
    old = st.number_input("Old version", min_value=1, value=None, step=1, key="old_version")
    new = st.number_input("New version", min_value=1, value=None, step=1, key="new_version")
    effective = st.date_input("Effective date", value=None, key="effective_date")
    return guideline, {
        "guideline_id": guideline,
        "old_version": old,
        "new_version": new,
        "effective_date": effective.isoformat() if effective else None,
        "authority": st.text_input("Authority reference", key="authority").strip(),
    }


def _render_intake(con) -> None:
    st.subheader("New request")
    st.caption("Use case, fact, or guideline IDs. Keep patient identifiers out of the form.")
    kind = RequestType(st.radio(
        "Request type", [item.value for item in RequestType], horizontal=True, key="request_type",
    ))
    roles = requester_roles(con)
    with st.form(f"request_intake_{kind.value}"):
        role = st.selectbox(f"Acting role ({ProvKind.SIMULATED.value})", roles, index=None, key="requester_role")
        target, payload = _request_fields(kind)
        submitted = st.form_submit_button("Submit request", type="primary", disabled=not roles)
    if not roles:
        st.warning("No requester roles are configured.")
    if submitted:
        if not target or not role or not all(payload.values()):
            st.error("Complete all fields and choose a role.")
            return
        request = create_request(con, kind, [target], payload, role)
        message = f"{request.request_id} · {request.status.value} ({ProvKind.LIVE.value})"
        if request.authority_ok:
            st.success(message)
        else:
            st.error(f"{message} · Acting role is not authorized for {kind.value}.")


def _render_recent(con) -> None:
    st.subheader("Recent requests")
    st.caption(f"{ProvKind.LIVE.value} · Request status, deadline (UTC), and latest stored verifier verdict.")
    requests = recent_requests(con)
    if not requests:
        st.info("No requests have been submitted.")
        return
    widths = [1, 1, 1.2, 2.3, 2]
    for column, heading in zip(st.columns(widths), ("Request", "Type", "Status", "Deadline (UTC)", "Verdict")):
        column.markdown(f"**{heading}**")
    for request, verdict in requests:
        request_id, kind, status, deadline, verdict_cell = st.columns(widths)
        request_id.text(request.request_id)
        kind.text(request.type.value)
        status.text(request.status.value)
        deadline.text(request.deadline or "—")
        with verdict_cell:
            if verdict is None:
                st.caption("No stored verdict")
            else:
                verdict_chip(verdict)


from app import theme
theme.page('Command centre', "a", '')
overview = st.container(border=True)
with closing(connect()) as con:
    _render_intake(con)
    with overview:
        st.caption(f"{ProvKind.LIVE.value} · Request overview")
        by_type, by_status = request_counts(con)
        total, *types = st.columns(len(by_type) + 1)
        total.metric("All requests", sum(by_type.values()))
        for column, (kind, count) in zip(types, by_type.items()):
            column.metric(kind.value, count)
        with st.expander("Counts by status"):
            st.dataframe(
                [{"Status": status.value, "Requests": count} for status, count in by_status.items()],
                hide_index=True,
            )
    _render_recent(con)
