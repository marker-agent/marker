"""채점기 지표 검산: 우리 binary_metrics()와 scikit-learn이 같은 숫자를 내는지 본다.
계산 방식은 바꾸지 않고, 직접 센 혼동행렬 · 재현율 · 정밀도가 맞는지만 확인한다. 양성 = 틀림."""

import pytest
from judge.run_m0 import binary_metrics
from sklearn.metrics import confusion_matrix, precision_score, recall_score

LABELS = [
    "맞음",
    "틀림",
]  # 사이킷런 혼동행렬 줄 · 칸 순서. "틀림"(양성)을 뒤에 둬야 [[TN, FP], [FN, TP]]가 된다

CASES = {
    "보통": [("틀림", "틀림")] * 5
    + [("틀림", "맞음")] * 2
    + [("맞음", "틀림")] * 3
    + [("맞음", "맞음")] * 4,
    "다 맞힘": [("틀림", "틀림")] * 3 + [("맞음", "맞음")] * 3,
    "전부 틀림으로 찍음": [("틀림", "틀림")] * 4 + [("맞음", "틀림")] * 6,
    "틀린 답이 없음": [("맞음", "맞음")] * 3 + [("맞음", "틀림")] * 2,
    "틀렸다고 한 게 없음": [("틀림", "맞음")] * 2 + [("맞음", "맞음")] * 3,
}


def sklearn_confusion(pairs):
    """사이킷런 혼동행렬 [[TN, FP], [FN, TP]]를 우리 순서(TP · FN · FP · TN)로 바꾼다."""
    human = [h for h, _ in pairs]
    judge = [j for _, j in pairs]
    (tn, fp), (fn, tp) = confusion_matrix(human, judge, labels=LABELS).tolist()
    return {"TP": tp, "FN": fn, "FP": fp, "TN": tn}


@pytest.mark.parametrize("name", CASES)
def test_confusion_matches_sklearn(name):
    pairs = CASES[name]
    assert binary_metrics(pairs)["confusion"] == sklearn_confusion(pairs)


@pytest.mark.parametrize("name", CASES)
def test_recall_precision_match_sklearn(name):
    pairs = CASES[name]
    ours = binary_metrics(pairs)
    human = [h for h, _ in pairs]
    judge = [j for _, j in pairs]
    # 0으로 나누는 경우 우리는 None, 사이킷런은 nan(zero_division=nan)으로 맞춰 비교한다
    for key, fn in (("recall", recall_score), ("precision", precision_score)):
        theirs = fn(human, judge, pos_label="틀림", zero_division=float("nan"))
        if ours[key] is None:
            assert theirs != theirs, (
                f"{key}: 우리는 계산 불가(None), 사이킷런은 {theirs}"
            )
        else:
            assert ours[key] == round(theirs, 3)


def test_confusion_order_is_ours():
    """순서 실수 방지: 칸마다 개수를 다르게 넣어 TP · FN · FP · TN이 제자리인지 본다."""
    pairs = (
        [("틀림", "틀림")] * 1
        + [("틀림", "맞음")] * 2
        + [("맞음", "틀림")] * 3
        + [("맞음", "맞음")] * 4
    )
    assert sklearn_confusion(pairs) == {"TP": 1, "FN": 2, "FP": 3, "TN": 4}
    assert binary_metrics(pairs)["confusion"] == {"TP": 1, "FN": 2, "FP": 3, "TN": 4}


def test_wilson_interval_known_values():
    """Wilson 95% 구간: m0.3 금융 결과로 확인한 값 (재현율 78/78, 정밀도 78/91)."""
    from judge.run_m0 import wilson

    assert wilson(78, 78) == [0.953, 1.0]
    assert wilson(78, 91) == [0.771, 0.915]
    assert wilson(0, 0) is None
    lo, hi = wilson(1, 2)
    assert lo < 0.5 < hi and 0 <= lo and hi <= 1


def test_binary_metrics_has_ci():
    pairs = [("틀림", "틀림")] * 78 + [("맞음", "틀림")] * 13
    b = binary_metrics(pairs)
    assert b["recall_ci"] == [0.953, 1.0] and b["precision_ci"] == [0.771, 0.915]
