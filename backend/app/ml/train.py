"""Train the synthetic-label priority model and write artifact metadata."""

import hashlib
import json
import os
import sys
from datetime import date
from pathlib import Path

import joblib
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from app.ml.synthetic_data import FEATURE_COLUMNS, generate_synthetic_dataset


def sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def train(output_dir: str | None = None, seed: int = 4242) -> dict:
    if output_dir is None:
        output_dir = str(Path(__file__).resolve().parents[3] / "data" / "models")
    os.makedirs(output_dir, exist_ok=True)
    frame = generate_synthetic_dataset(seed=seed)
    train_x, test_x, train_y, test_y = train_test_split(
        frame[FEATURE_COLUMNS],
        frame["priority_band"],
        test_size=0.25,
        random_state=seed,
        stratify=frame["priority_band"],
    )
    pipeline = Pipeline([
        ("features", ColumnTransformer([
            ("numeric", StandardScaler(), FEATURE_COLUMNS),
        ])),
        ("classifier", HistGradientBoostingClassifier(random_state=seed)),
    ])
    pipeline.fit(train_x, train_y)
    predictions = pipeline.predict(test_x)

    labels = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    precision, recall, f1, _ = precision_recall_fscore_support(
        test_y, predictions, labels=labels, zero_division=0
    )
    cm = confusion_matrix(test_y, predictions, labels=labels).tolist()
    version = f"priority-synthetic-v1-{seed}"
    artifact_path = os.path.join(output_dir, "priority_model.joblib")
    joblib.dump(pipeline, artifact_path)
    checksum = sha256(artifact_path)
    metadata = {
        "model_version": version,
        "training_date": date.today().isoformat(),
        "feature_schema_version": "priority-features-v1",
        "dataset_provenance": "Synthetic policy-derived dataset; label_text=synthetic labels",
        "synthetic": True,
        "synthetic_labels": True,
        "scikit_learn_version": sklearn.__version__,
        "macro_f1": float(f1.mean()),
        "per_class_precision": dict(zip(labels, map(float, precision))),
        "per_class_recall": dict(zip(labels, map(float, recall))),
        "per_class_f1": dict(zip(labels, map(float, f1))),
        "macro_precision": float(precision.mean()),
        "macro_recall": float(recall.mean()),
        "confusion_matrix": {"labels": labels, "matrix": cm},
        "feature_schema": FEATURE_COLUMNS,
        "artifact_checksum": checksum,
    }
    metadata_path = os.path.join(output_dir, "priority_model_metadata.json")
    with open(metadata_path, "w", encoding="utf-8") as handle:
        json.dump(metadata, handle, indent=2)
    return metadata


if __name__ == "__main__":
    directory = sys.argv[1] if len(sys.argv) > 1 else None
    print(json.dumps(train(directory), indent=2))
