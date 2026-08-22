from backend.services.graph import GraphService


def test_search_links_apply_strict_similarity_threshold():
    links = GraphService().search_links(
        ["a", "b", "c"],
        [[1.0, 0.0], [0.8, 0.2], [0.0, 1.0]],
    )

    assert [(link["source"], link["target"]) for link in links] == [("a", "b")]


def test_catalog_links_rescue_orphan_nodes():
    links = GraphService().catalog_links(
        ["a", "b", "c"],
        [[1.0, 0.0], [0.9, 0.1], [0.0, 1.0]],
    )

    connected_ids = {
        node_id for link in links for node_id in (link["source"], link["target"])
    }
    assert connected_ids == {"a", "b", "c"}


def test_neighbor_links_connect_central_node_below_threshold():
    links = GraphService().neighbor_links(
        ["center", "a", "b"],
        [[1.0, 0.0], [0.0, 1.0], [0.0, 0.9]],
        "center",
    )

    central_links = [link for link in links if link["isCentralLink"]]
    assert len(central_links) == 2
    assert any(
        {link["source"], link["target"]} == {"a", "b"} and not link["isCentralLink"]
        for link in links
    )
