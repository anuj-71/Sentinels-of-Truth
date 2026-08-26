from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from backend.agents.alpha import default_alpha
from backend.agents.beta import default_beta
from backend.graph.state import InvestigationState


def build_graph(alpha_agent=None, beta_agent=None):
    alpha = alpha_agent or default_alpha
    beta = beta_agent or default_beta

    graph = StateGraph(InvestigationState)

    graph.add_node("alpha", alpha.run)
    graph.add_node("beta", beta.run)

    graph.add_edge(START, "alpha")
    graph.add_edge("alpha", "beta")
    graph.add_edge("beta", END)

    return graph.compile()


compiled_graph = build_graph()
