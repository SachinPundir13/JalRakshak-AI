"""Targeted tests for the detection split logic (pure Python; no images, DB or torch needed)."""
from ai.inspection.detection.prepare_split import SPLITS, UnionFind, assign_splits, parse_label_text, verify_no_leakage


def test_parse_label_text_drops_invalid_rows_only():
    valid, invalid = parse_label_text("2 0.5 0.5 0.2 0.2\n2 0.36 1.0 0.2 0.0\n9 0.5 0.5 0.1 0.1\n0 0.5 0.5 0.1\n3 0.5 0.5 0.1 0.1\n")
    assert [v[0] for v in valid] == [2, 3]
    assert [i[1] for i in invalid] == ["nonpositive_box_size", "class_out_of_range", "field_count"]


def test_parse_label_text_allows_rounding_tolerance():
    valid, invalid = parse_label_text("1 0.5 0.5 1.0000004 0.2\n")
    assert len(valid) == 1 and not invalid


def _synthetic_groups(n=300):
    return {f"g{i:04d}": {"images": [f"g{i:04d}_{k}" for k in range(4)], "vec": [4, i % 5, 1, 0, 2, i % 3, 1]} for i in range(n)}


def test_assignment_is_deterministic_balanced_and_whole_group():
    groups = _synthetic_groups()
    first = assign_splits(groups, (0.7, 0.15, 0.15), seed=7)
    assert first == assign_splits(groups, (0.7, 0.15, 0.15), seed=7)
    assert first != assign_splits(groups, (0.7, 0.15, 0.15), seed=8)
    sizes = {s: sum(4 for g, sp in first.items() if sp == s) for s in SPLITS}
    total = sum(sizes.values())
    assert abs(sizes["train"] / total - 0.7) < 0.03
    assert abs(sizes["val"] / total - 0.15) < 0.03 and abs(sizes["test"] / total - 0.15) < 0.03


def test_union_find_families_never_split_and_leak_check_detects_violations():
    uf = UnionFind(["a", "b", "c", "d"])
    uf.union("a", "b"); uf.union("c", "d"); uf.union("b", "c")
    assert len({uf.find(x) for x in "abcd"}) == 1
    edges = [("exact_sha256", "a", "b"), ("perceptual_hash", "b", "c")]
    assert verify_no_leakage({"a": "train", "b": "train", "c": "train"}, edges)["violation_count"] == 0
    bad = verify_no_leakage({"a": "train", "b": "train", "c": "test"}, edges)
    assert bad["violation_count"] == 1 and bad["violations"][0]["kind"] == "perceptual_hash"


def test_error_summary_counts_tp_fp_fn_and_class_confusion(tmp_path):
    from types import SimpleNamespace
    from ai.inspection.detection.train_eval import _error_summary

    labels = tmp_path / "labels"; labels.mkdir()
    (labels / "a.txt").write_text("0 0.25 0.25 0.2 0.2\n1 0.75 0.75 0.2 0.2\n")   # two GT boxes
    (labels / "b.txt").write_text("2 0.5 0.5 0.4 0.4\n")                          # one GT box

    def box(cx, cy, w, h):
        return [cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2]

    class FakeTensor(list):
        def tolist(self): return list(self)

    def result(items):
        return SimpleNamespace(boxes=SimpleNamespace(conf=FakeTensor([i[0] for i in items]), cls=FakeTensor([i[1] for i in items]),
                                                     xyxyn=FakeTensor([i[2] for i in items])))

    class FakeModel:
        def predict(self, paths, **kw):
            out = []
            for p in paths:
                if p.endswith("a.jpg"):   # class 0 correct (TP); class 1 box predicted as class 3 (confusion+FP, FN)
                    out.append(result([(0.9, 0, box(.25, .25, .2, .2)), (0.8, 3, box(.75, .75, .2, .2))]))
                else:                       # missed entirely (FN) plus a background FP of class 4
                    out.append(result([(0.7, 4, box(.1, .9, .1, .1))]))
            return out

    args = SimpleNamespace(batch=4, imgsz=640, error_conf=0.25)
    s = _error_summary(FakeModel(), [tmp_path / "a.jpg", tmp_path / "b.jpg"], labels, args, "cpu")
    pc = s["per_class"]
    assert pc["Deformation"]["tp"] == 1
    assert pc["Disconnect"]["fp"] == 1 and pc["Misalignment"]["fp"] == 1
    assert pc["Obstacle"]["fn"] == 1 and pc["Rupture"]["fn"] == 1
    assert s["top_class_confusions_gt_to_pred"][0] == ("Obstacle->Disconnect", 1)
