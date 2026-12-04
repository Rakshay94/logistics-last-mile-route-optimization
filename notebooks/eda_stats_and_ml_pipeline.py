"""EDA, Statistical Hypothesis Testing, Imputation & Scikit-Learn SLA Delay Pipeline."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import KNNImputer, SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import OneHotEncoder
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline

CSV_PATH = Path(__file__).resolve().parents[1] / "data" / "cleaned_dataset_5000.csv"


def run_statistical_hypothesis_test(df: pd.DataFrame) -> None:
    """Test H0: High load factor (>80%) has the same SLA breach rate as normal load factor (<=80%)."""
    high_load = df[df["load_factor_pct"] > 80.0]["sla_breached"]
    norm_load = df[df["load_factor_pct"] <= 80.0]["sla_breached"]

    contingency = [
        [int(high_load.sum()), int(len(high_load) - high_load.sum())],
        [int(norm_load.sum()), int(len(norm_load) - norm_load.sum())],
    ]
    chi2, p_val, _, _ = stats.chi2_contingency(contingency)

    p1 = float(high_load.mean())
    p2 = float(norm_load.mean())
    diff = p1 - p2
    se = float(np.sqrt(p1 * (1 - p1) / len(high_load) + p2 * (1 - p2) / len(norm_load)))
    ci_low, ci_high = diff - 1.96 * se, diff + 1.96 * se

    print("=== HYPOTHESIS TEST: High Load (>80%) vs Normal Load SLA Breach ===")
    print(f"High Load Breach Rate : {p1:.4f} (n={len(high_load)})")
    print(f"Normal Load Breach Rate: {p2:.4f} (n={len(norm_load)})")
    print(f"Difference (95% CI)   : {diff:.4f} [{ci_low:.4f}, {ci_high:.4f}]")
    print(f"Chi-Square={chi2:.2f}, p-value={p_val:.4e} -> {'REJECT H0' if p_val < 0.05 else 'FAIL TO REJECT H0'}")


def benchmark_imputation_methods(df: pd.DataFrame) -> None:
    """Compare SimpleImputer(median) vs KNNImputer on synthetic masked distance_km values."""
    rng = np.random.default_rng(42)
    sample = df[["distance_km", "payload_kg", "fuel_cost_inr"]].head(500).to_numpy().copy()
    true_vals = sample[:, 0].copy()
    mask = rng.random(len(sample)) < 0.15
    sample[mask, 0] = np.nan

    med_imp = SimpleImputer(strategy="median").fit_transform(sample)
    knn_imp = KNNImputer(n_neighbors=5).fit_transform(sample)

    mae_med = float(np.mean(np.abs(true_vals[mask] - med_imp[mask, 0])))
    mae_knn = float(np.mean(np.abs(true_vals[mask] - knn_imp[mask, 0])))
    print(f"\n=== IMPUTATION BENCHMARK (Masked Distance MAE) ===")
    print(f"Median Imputer MAE: {mae_med:.2f} km | KNN Imputer MAE: {mae_knn:.2f} km")


def train_and_compare_sla_models(df: pd.DataFrame) -> None:
    """Train LogisticRegression, RandomForest, and HistGradientBoosting for SLA breach prediction."""
    features = ["hub_code", "vehicle_type", "distance_km", "payload_kg", "load_factor_pct", "planned_mins"]
    X = df[features]
    y = df["sla_breached"]

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.25, random_state=42, stratify=y)

    cat_cols = ["hub_code", "vehicle_type"]
    num_cols = ["distance_km", "payload_kg", "load_factor_pct", "planned_mins"]

    preprocessor = ColumnTransformer(
        transformers=[
            ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), cat_cols),
            ("num", "passthrough", num_cols),
        ]
    )

    models = {
        "LogisticRegression": LogisticRegression(max_iter=500, class_weight="balanced"),
        "RandomForest": RandomForestClassifier(n_estimators=120, max_depth=8, random_state=42, class_weight="balanced"),
        "HistGradientBoosting": HistGradientBoostingClassifier(max_depth=6, random_state=42),
    }

    print("\n=== ML MODEL COMPARISON (SLA BREACH PREDICTION) ===")
    print(f"{'Model':<22} | {'Precision':>9} | {'Recall':>8} | {'F1':>8} | {'ROC-AUC':>8}")
    print("-" * 66)

    for name, clf in models.items():
        pipe = Pipeline([("prep", preprocessor), ("clf", clf)])
        pipe.fit(X_train, y_train)
        preds = pipe.predict(X_test)
        probs = pipe.predict_proba(X_test)[:, 1]
        prec = precision_score(y_test, preds, zero_division=0)
        rec = recall_score(y_test, preds, zero_division=0)
        f1 = f1_score(y_test, preds, zero_division=0)
        auc = roc_auc_score(y_test, probs)
        print(f"{name:<22} | {prec:>9.4f} | {rec:>8.4f} | {f1:>8.4f} | {auc:>8.4f}")


if __name__ == "__main__":
    data = pd.read_csv(CSV_PATH)
    run_statistical_hypothesis_test(data)
    benchmark_imputation_methods(data)
    train_and_compare_sla_models(data)
