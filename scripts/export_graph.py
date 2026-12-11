"""Read the knowledge graph (kg_node / kg_edge) from PostgreSQL into NetworkX.
Writes ontology/knowledge_graph.graphml (for Gephi/yEd) and ontology/knowledge_graph.png.
"""
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx

from db import query

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "ontology"

COLORS = {"Parcel": "#d62728", "Khasra": "#ff9896", "Owner": "#1f77b4", "Village": "#2ca02c",
          "Tehsil": "#2ca02c", "District": "#2ca02c", "State": "#2ca02c",
          "Road": "#7f7f7f", "RailwayStation": "#8c564b", "RailwayLine": "#8c564b",
          "WaterBody": "#17becf", "PowerSubstation": "#bcbd22", "ClimateObservation": "#ff7f0e"}


def load_graph(parcel_id="P_118661_798"):
    nodes = query("SELECT node_id, node_type, label, properties::text AS properties FROM kg_node")
    edges = query("SELECT source_id, relation, target_id, properties::text AS properties FROM kg_edge")
    g = nx.MultiDiGraph(name=f"Knowledge graph for {parcel_id}")
    for n in nodes.itertuples(index=False):
        props = {k: str(v) for k, v in json.loads(n.properties).items() if v is not None}
        g.add_node(n.node_id, node_type=n.node_type, label=n.label, **props)
    for e in edges.itertuples(index=False):
        props = {k: str(v) for k, v in json.loads(e.properties).items() if v is not None}
        g.add_edge(e.source_id, e.target_id, relation=e.relation, **props)
    return g


def layout(g, parcel_id):
    """Hand-made layout: parcel in the middle, owners on the left, places above, assets right."""
    pos = {parcel_id: (0, 0)}
    owners = sorted(n for n, d in g.nodes(data=True) if d["node_type"] == "Owner")
    for i, n in enumerate(owners):  # half-circle on the left
        a = math.pi / 2 + math.pi * (i + 0.5) / len(owners)
        pos[n] = (4.2 * math.cos(a), 4.2 * math.sin(a))
    chain = ["VILLAGE_", "TEHSIL_", "DISTRICT_", "STATE_"]
    for i, prefix in enumerate(chain):
        for n in g.nodes:
            if n.startswith(prefix):
                pos[n] = (0.6 + 1.3 * i, 1.4 + 0.9 * i)
    others = [n for n in g.nodes if n not in pos]
    for i, n in enumerate(others):  # column on the right
        pos[n] = (4.3, 0.6 - 0.75 * i)
    return pos


def draw(g, parcel_id, path):
    pos = layout(g, parcel_id)
    fig, ax = plt.subplots(figsize=(16, 10))
    # One arrow per node pair; 'resides_in' (16 owner -> village lines) is in the data
    # but left out of the picture so it stays readable.
    simple = nx.DiGraph((u, v) for u, v, d in g.edges(data=True) if d["relation"] != "resides_in")
    nx.draw_networkx_edges(simple, pos, ax=ax, edge_color="#bbbbbb", arrows=True, arrowsize=10,
                           connectionstyle="arc3,rad=0.04")
    colors = [COLORS.get(g.nodes[n]["node_type"], "#999999") for n in simple.nodes]
    nx.draw_networkx_nodes(simple, pos, ax=ax, node_color=colors, node_size=520, edgecolors="white")
    labels = {n: g.nodes[n]["label"] for n in simple.nodes}
    label_pos = {n: (x, y + 0.13) for n, (x, y) in pos.items()}
    nx.draw_networkx_labels(simple, label_pos, labels, ax=ax, font_size=7.5,
                            verticalalignment="bottom", horizontalalignment="center")
    # Label only the parcel's own edges, with the relation (and distance / share)
    edge_labels = {}
    for u, v, d in g.edges(data=True):
        if u != parcel_id:
            continue
        text = d["relation"]
        if "distance_m" in d:
            text += f"\n{int(float(d['distance_m'])):,} m"
        elif "share" in d:
            text += f" {d['share']}"
        edge_labels[(u, v)] = text
    nx.draw_networkx_edge_labels(simple, pos, edge_labels, ax=ax, font_size=6.5, label_pos=0.55)
    for t, c in COLORS.items():
        ax.scatter([], [], color=c, label=t, s=60)
    ax.legend(loc="lower left", fontsize=8, frameon=False, ncol=2)
    ax.set_title(f"Knowledge graph: parcel {parcel_id} (Mataur, Sardhana, Meerut)\n"
                 "owner -> village 'resides_in' edges hidden for readability", fontsize=12)
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    OUT.mkdir(exist_ok=True)
    parcel_id = "P_118661_798"
    g = load_graph(parcel_id)
    nx.write_graphml(g, OUT / "knowledge_graph.graphml")
    draw(g, parcel_id, OUT / "knowledge_graph.png")
    print(f"{g.number_of_nodes()} nodes, {g.number_of_edges()} edges -> {OUT}")


if __name__ == "__main__":
    main()
