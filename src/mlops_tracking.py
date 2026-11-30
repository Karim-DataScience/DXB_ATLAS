"""Suivi d'expériences pour la phase segmentation satellite.

Utilise MLflow s'il est installé (pip install -r requirements-ml.txt), sinon écrit dans logs/experiments.jsonl.
Même API dans les deux cas, pour ne jamais bloquer un entraînement sur l'outillage.
"""
import contextlib
import json
import os

from common import RUN_ID, git_commit, now, path


class _Run:
    def __init__(self, ml):
        self.ml = ml
        self.events = []

    def _emit(self, kind, **kw):
        self.events.append({"ts": now(), "kind": kind, **kw})

    def log_params(self, d):
        self._emit("params", **d)
        if self.ml:
            self.ml.log_params(d)

    def log_metrics(self, d, step=None):
        self._emit("metrics", step=step, **d)
        if self.ml:
            self.ml.log_metrics(d, step=step)

    def log_artifact(self, p):
        self._emit("artifact", path=p)
        if self.ml:
            self.ml.log_artifact(p)


@contextlib.contextmanager
def experiment(name, params=None):
    try:
        import mlflow
        mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", "file:./mlruns"))
        mlflow.set_experiment(name)
        ctx = mlflow.start_run(run_name=RUN_ID)
        ml = mlflow
    except Exception:  # noqa: BLE001  (MLflow absent ou indisponible : repli fichier)
        ml, ctx = None, contextlib.nullcontext()
    with ctx:
        run = _Run(ml)
        run.log_params({"git_commit": git_commit() or "n/a", **(params or {})})
        try:
            yield run
        finally:
            with open(path("logs", "experiments.jsonl"), "a", encoding="utf-8") as f:
                f.write(json.dumps({"experiment": name, "run_id": RUN_ID, "events": run.events},
                                   ensure_ascii=False, default=str) + "\n")
