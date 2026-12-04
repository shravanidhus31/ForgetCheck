from contextlib import closing

import plotly.graph_objects as go
import streamlit as st

from app.components import select_request
from forgetcheck.db.repo import connect
from forgetcheck.registry.lineage import document_versions, lineage, record_status, training_links


def show_graph(result, links):
    target = f"Target · {result.target_id}"
    edges = [(target, f"Adapter · {adapter}") for adapter in result.adapters]
    edges.extend((f"Adapter · {adapter}", f"Version · {version}") for adapter, version in links)
    edges.extend((target, f"Document · {document}") for document in result.rag_docs)
    edges.extend((target, f"Cache · {key}") for key in result.cache_keys)
    if not edges:
        st.info("No adapter, document, or cache links are recorded for this target.")
        return
    labels = list(dict.fromkeys(node for edge in edges for node in edge))
    indices = {label: index for index, label in enumerate(labels)}
    figure = go.Figure(go.Sankey(
        node={"label": labels, "pad": 16},
        link={"source": [indices[left] for left, _ in edges],
              "target": [indices[right] for _, right in edges], "value": [1] * len(edges),
              "hovertemplate": "%{source.label} → %{target.label}<extra></extra>"},
    ))
    figure.update_layout(height=max(300, 22 * len(labels)), margin={"l": 12, "r": 12, "t": 12, "b": 12})
    st.plotly_chart(figure)


def show_target(con, target_id):
    result = lineage(con, target_id)
    try:
        status = record_status(con, target_id)
    except KeyError:
        st.caption("No case-level consent or licence record for this target.")
    else:
        st.markdown(f"**Consent:** {status['consent']} · **Licence:** {status['licence']} (LIVE registry)")
    st.write(f"Training membership: {'Recorded' if result.in_training else 'No matching manifest'}")
    show_graph(result, training_links(con, target_id))
    st.dataframe([
        {"Registry": label, "Affected IDs": ", ".join(values) or "—"}
        for label, values in (("Sites", result.sites), ("Training sets", result.manifests),
                              ("Adapters", result.adapters), ("Model versions", result.model_versions),
                              ("Cache keys", result.cache_keys))
    ], hide_index=True)
    documents = document_versions(con, target_id)
    if documents:
        st.subheader("Document versions")
        st.dataframe(documents, hide_index=True)
    else:
        st.caption("No matching document versions.")

from app import theme
theme.page('Lineage graph', "a", '')
with closing(connect()) as con:
    request = select_request(con, "lineage_request")
    if request is not None and request.target_ids:
        target = st.selectbox("Target (LIVE)", request.target_ids, key="lineage_target")
        st.caption("LIVE · Registry links and status. Graph links show recorded relationships.")
        show_target(con, target)
