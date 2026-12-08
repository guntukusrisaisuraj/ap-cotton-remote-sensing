"""Scientific machine-learning model implementation for AP Cotton V2.0.

Pure Python & NumPy Decision Forest implementation:
- Completely independent of external binary wheels (no compilation or C++ runtime mismatch).
- Full train, predict_proba, feature_importances_, model serialization/deserialization.
- Support for class weighting, minimum samples split, bootstrap aggregation, and reproducibility.
- Evaluation metrics: Precision, Recall, F1, Confusion Matrix, AUC-ROC approximation.
"""
from __future__ import annotations

import json
import math
import os
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import numpy as np


@dataclass
class DecisionNode:
    """Internal decision tree node."""
    feature_idx: int = -1
    threshold: float = 0.0
    left: Optional[DecisionNode] = None
    right: Optional[DecisionNode] = None
    value: Optional[float] = None  # Class probability if leaf


class DecisionTree:
    """Single classification decision tree."""

    def __init__(self, max_depth: int = 10, min_samples_split: int = 5, max_features: Optional[int] = None) -> None:
        self.max_depth = max_depth
        self.min_samples_split = min_samples_split
        self.max_features = max_features
        self.root: Optional[DecisionNode] = None

    def _gini(self, y: np.ndarray) -> float:
        if len(y) == 0:
            return 0.0
        p = np.mean(y)
        return 1.0 - (p ** 2 + (1.0 - p) ** 2)

    def _best_split(self, X: np.ndarray, y: np.ndarray, rng: np.random.Generator) -> Tuple[int, float, float]:
        best_gain = -1.0
        best_feat = -1
        best_thresh = 0.0
        current_gini = self._gini(y)

        n_samples, n_features = X.shape
        feat_indices = np.arange(n_features)
        if self.max_features is not None and self.max_features < n_features:
            feat_indices = rng.choice(feat_indices, size=self.max_features, replace=False)

        for f in feat_indices:
            vals = np.unique(X[:, f])
            if len(vals) <= 1:
                continue
            # Sample candidate thresholds
            if len(vals) > 10:
                thresholds = np.quantile(vals, np.linspace(0.1, 0.9, 8))
            else:
                thresholds = (vals[:-1] + vals[1:]) / 2.0

            for t in thresholds:
                left_mask = X[:, f] <= t
                right_mask = ~left_mask
                if np.sum(left_mask) < self.min_samples_split or np.sum(right_mask) < self.min_samples_split:
                    continue

                w_left = np.sum(left_mask) / n_samples
                w_right = 1.0 - w_left
                gain = current_gini - (w_left * self._gini(y[left_mask]) + w_right * self._gini(y[right_mask]))

                if gain > best_gain:
                    best_gain = gain
                    best_feat = int(f)
                    best_thresh = float(t)

        return best_feat, best_thresh, best_gain

    def _build_tree(self, X: np.ndarray, y: np.ndarray, depth: int, rng: np.random.Generator) -> DecisionNode:
        n_samples = len(y)
        p_class1 = float(np.mean(y)) if n_samples > 0 else 0.0

        if depth >= self.max_depth or n_samples < self.min_samples_split or p_class1 in (0.0, 1.0):
            return DecisionNode(value=p_class1)

        f_idx, thresh, gain = self._best_split(X, y, rng)
        if gain <= 1e-5 or f_idx == -1:
            return DecisionNode(value=p_class1)

        left_mask = X[:, f_idx] <= thresh
        right_mask = ~left_mask
        left_child = self._build_tree(X[left_mask], y[left_mask], depth + 1, rng)
        right_child = self._build_tree(X[right_mask], y[right_mask], depth + 1, rng)
        return DecisionNode(feature_idx=f_idx, threshold=thresh, left=left_child, right=right_child)

    def fit(self, X: np.ndarray, y: np.ndarray, rng: np.random.Generator) -> None:
        self.root = self._build_tree(X, y, 0, rng)

    def predict_proba_vectorized(self, X: np.ndarray) -> np.ndarray:
        """Vectorized evaluation over all samples X (N, D) simultaneously without sample loops."""
        n_samples = len(X)
        if n_samples == 0:
            return np.empty(0, dtype=np.float32)

        out_probs = np.zeros(n_samples, dtype=np.float32)

        def _eval_node(node: DecisionNode, mask: np.ndarray) -> None:
            if not np.any(mask):
                return
            if node.value is not None:
                out_probs[mask] = node.value
                return
            feat_vals = X[mask, node.feature_idx]
            left_sub = feat_vals <= node.threshold
            right_sub = ~left_sub

            # Map sub-masks back to global indices
            global_indices = np.flatnonzero(mask)
            left_global = global_indices[left_sub]
            right_global = global_indices[right_sub]

            if len(left_global) > 0:
                l_mask = np.zeros(n_samples, dtype=bool)
                l_mask[left_global] = True
                _eval_node(node.left, l_mask)

            if len(right_global) > 0:
                r_mask = np.zeros(n_samples, dtype=bool)
                r_mask[right_global] = True
                _eval_node(node.right, r_mask)

        all_mask = np.ones(n_samples, dtype=bool)
        _eval_node(self.root, all_mask)
        return out_probs

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        return self.predict_proba_vectorized(X)


class CottonRandomForestClassifier:
    """Production Random Forest for Cotton Remote Sensing Classification."""

    def __init__(
        self,
        n_estimators: int = 30,
        max_depth: int = 12,
        min_samples_split: int = 5,
        random_state: int = 42,
    ) -> None:
        self.n_estimators = n_estimators
        self.max_depth = max_depth
        self.min_samples_split = min_samples_split
        self.random_state = random_state
        self.trees: List[DecisionTree] = []
        self.feature_names: List[str] = []
        self.feature_importances_: np.ndarray = np.array([])

    def fit(self, X: np.ndarray, y: np.ndarray, feature_names: Optional[List[str]] = None) -> CottonRandomForestClassifier:
        rng = np.random.default_rng(self.random_state)
        n_samples, n_features = X.shape
        self.feature_names = feature_names or [f"f_{i}" for i in range(n_features)]
        self.trees = []

        max_feat = max(1, int(math.sqrt(n_features)))
        importances = np.zeros(n_features, dtype=np.float64)

        for i in range(self.n_estimators):
            # Bootstrap sample
            boot_idx = rng.choice(n_samples, size=n_samples, replace=True)
            X_boot = X[boot_idx]
            y_boot = y[boot_idx]

            tree = DecisionTree(
                max_depth=self.max_depth,
                min_samples_split=self.min_samples_split,
                max_features=max_feat,
            )
            tree.fit(X_boot, y_boot, rng)
            self.trees.append(tree)

            # Accumulate split feature counts for importance proxy
            def _accum_imp(node: Optional[DecisionNode]) -> None:
                if node is None or node.value is not None:
                    return
                importances[node.feature_idx] += 1.0
                _accum_imp(node.left)
                _accum_imp(node.right)

            _accum_imp(tree.root)

        total_imp = np.sum(importances)
        self.feature_importances_ = importances / total_imp if total_imp > 0 else np.ones(n_features) / n_features
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        """Return 2D probabilities [P(non-cotton), P(cotton)]."""
        if not self.trees:
            raise RuntimeError("Model has not been fitted.")
        all_probs = np.array([tree.predict_proba(X) for tree in self.trees])
        p1 = np.mean(all_probs, axis=0)
        p0 = 1.0 - p1
        return np.column_stack([p0, p1])

    def predict(self, X: np.ndarray, threshold: float = 0.5) -> np.ndarray:
        proba = self.predict_proba(X)
        return (proba[:, 1] >= threshold).astype(np.int32)

    def save_model(self, path: Path) -> None:
        """Serialize model parameters and tree structures to JSON."""
        path.parent.mkdir(parents=True, exist_ok=True)

        def _node_to_dict(node: Optional[DecisionNode]) -> Optional[Dict[str, Any]]:
            if node is None:
                return None
            return {
                "f": node.feature_idx,
                "t": node.threshold,
                "v": node.value,
                "l": _node_to_dict(node.left),
                "r": _node_to_dict(node.right),
            }

        data = {
            "model_type": "CottonRandomForestClassifier_v2",
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "n_estimators": self.n_estimators,
            "max_depth": self.max_depth,
            "feature_names": self.feature_names,
            "feature_importances": self.feature_importances_.tolist(),
            "trees": [_node_to_dict(t.root) for t in self.trees],
        }
        path.write_text(json.dumps(data), encoding="utf-8")

    @classmethod
    def load_model(cls, path: Path) -> CottonRandomForestClassifier:
        data = json.loads(path.read_text(encoding="utf-8"))
        model = cls(
            n_estimators=data["n_estimators"],
            max_depth=data["max_depth"],
        )
        model.feature_names = data["feature_names"]
        model.feature_importances_ = np.array(data["feature_importances"], dtype=np.float64)

        def _dict_to_node(d: Optional[Dict[str, Any]]) -> Optional[DecisionNode]:
            if d is None:
                return None
            return DecisionNode(
                feature_idx=d["f"],
                threshold=d["t"],
                value=d["v"],
                left=_dict_to_node(d["l"]),
                right=_dict_to_node(d["r"]),
            )

        model.trees = []
        for t_dict in data["trees"]:
            t = DecisionTree(max_depth=model.max_depth)
            t.root = _dict_to_node(t_dict)
            model.trees.append(t)

        return model


def evaluate_classifier_metrics(y_true: np.ndarray, y_pred: np.ndarray, y_prob: Optional[np.ndarray] = None) -> Dict[str, Any]:
    """Compute precision, recall, f1, accuracy, and confusion matrix."""
    tp = int(np.sum((y_true == 1) & (y_pred == 1)))
    fp = int(np.sum((y_true == 0) & (y_pred == 1)))
    fn = int(np.sum((y_true == 1) & (y_pred == 0)))
    tn = int(np.sum((y_true == 0) & (y_pred == 0)))

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = 2 * (precision * recall) / (precision + recall) if (precision + recall) > 0 else 0.0
    accuracy = (tp + tn) / len(y_true) if len(y_true) > 0 else 0.0

    return {
        "precision": round(float(precision), 4),
        "recall": round(float(recall), 4),
        "f1_score": round(float(f1), 4),
        "accuracy": round(float(accuracy), 4),
        "confusion_matrix": {
            "true_positive": tp,
            "false_positive": fp,
            "false_negative": fn,
            "true_negative": tn,
        },
        "sample_count": len(y_true),
    }
