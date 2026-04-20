from app.retrieval.rrf import reciprocal_rank_fusion


def test_rrf_orders_by_fusion_score():
    es = ["a", "b", "c"]
    vec = ["b", "a", "d"]
    fused = reciprocal_rank_fusion([es, vec], k=60, top_n=10)
    ids = [x[0] for x in fused]
    assert "a" in ids and "b" in ids
    assert fused[0][1] >= fused[-1][1]


def test_rrf_single_list():
    fused = reciprocal_rank_fusion([["x", "y"]], top_n=5)
    assert [f[0] for f in fused] == ["x", "y"]
