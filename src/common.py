"""Utilitaires partagés : config, .env, logs JSON (secrets masqués), HTTP robuste, alertes, suivi d'étapes."""
import contextlib
import json
import logging
import os
import re
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler

import duckdb
import requests
import yaml
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERSION = "0.7.3"


def _load_env():
    """Charge .env (jamais versionné) sans écraser les variables déjà définies."""
    p = os.path.join(ROOT, ".env")
    if not os.path.exists(p):
        return
    with open(p, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_env()
# Même identifiant de run pour l'orchestrateur et toutes ses étapes (héritage via l'environnement)
RUN_ID = os.environ.setdefault("ATLAS_RUN_ID", uuid.uuid4().hex[:8])
CONTACT = os.environ.get("ATLAS_CONTACT", "contact-non-renseigne")
USER_AGENT = f"dxb-atlas/{VERSION} (open-data research project; {CONTACT})"

# ---------------------------------------------------------------- secrets
_SECRETS = [
    (re.compile(r"(access_token=)[^&\s'\"]+", re.I), r"\1***"),
    (re.compile(r"MLY(?:\||%7C)\d+(?:\||%7C)[0-9a-fA-F]+", re.I), "MLY|***"),
    (re.compile(r"(Bearer\s+)[\w\-\.]+", re.I), r"\1***"),
    (re.compile(r"(https://(?:discord(?:app)?\.com/api|hooks\.slack\.com)/\S+)"), "<webhook>"),
]


def redact(text):
    """Masque tokens et webhooks : à appliquer à tout texte écrit dans un log ou une alerte."""
    text = str(text)
    for rx, rep in _SECRETS:
        text = rx.sub(rep, text)
    return text


# ---------------------------------------------------------------- chemins / config
def load_config():
    with open(os.path.join(ROOT, "config.yaml"), encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    if os.environ.get("ATLAS_AREA"):
        cfg["area"] = os.environ["ATLAS_AREA"]
    if cfg["area"] not in cfg["areas"]:
        raise KeyError(f"Zone inconnue '{cfg['area']}'. Zones : {', '.join(cfg['areas'])}")
    return cfg


def bbox(cfg=None):
    cfg = cfg or load_config()
    return cfg["areas"][cfg["area"]]


def path(*parts):
    p = os.path.join(ROOT, *parts)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    return p


# ---------------------------------------------------------------- logs
class _Json(logging.Formatter):
    def format(self, r):
        d = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "level": r.levelname,
             "run_id": RUN_ID, "step": r.name, "msg": redact(r.getMessage())}
        if r.exc_info:
            d["exc"] = redact(self.formatException(r.exc_info))
        return json.dumps(d, ensure_ascii=False)


class _Console(logging.Formatter):
    def format(self, r):
        return redact(super().format(r))


def get_logger(name):
    lg = logging.getLogger(name)
    if lg.handlers:
        return lg
    lg.setLevel(logging.INFO)
    lg.propagate = False
    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(_Console("%(asctime)s [%(levelname)s] %(name)s: %(message)s", "%H:%M:%S"))
    fh = RotatingFileHandler(path("logs", "atlas.jsonl"), maxBytes=5_000_000, backupCount=5, encoding="utf-8")
    fh.setFormatter(_Json())
    lg.addHandler(ch)
    lg.addHandler(fh)
    return lg


# ---------------------------------------------------------------- HTTP robuste
def http():
    """Session avec User-Agent identifiable (Overpass/Wikimedia l'exigent) et retries avec backoff."""
    s = requests.Session()
    retry = Retry(total=4, backoff_factor=1.5, status_forcelist=(429, 500, 502, 503, 504),
                  allowed_methods=frozenset({"GET", "POST"}), respect_retry_after_header=True,
                  raise_on_status=False)
    s.mount("https://", HTTPAdapter(max_retries=retry))
    s.headers.update({"User-Agent": USER_AGENT, "Accept": "*/*"})
    return s


# ---------------------------------------------------------------- alertes
def notify(message):
    """Webhook Discord/Slack optionnel (ALERT_WEBHOOK_URL). Ne doit jamais faire échouer le pipeline."""
    url = os.environ.get("ALERT_WEBHOOK_URL")
    if not url:
        return
    msg = redact(message)[:1800]
    try:
        requests.post(url, json={"content": msg, "text": msg}, timeout=10)
    except Exception as e:  # noqa: BLE001
        get_logger("notify").warning("alerte non envoyée : %s", redact(e))


# ---------------------------------------------------------------- suivi des étapes
def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextlib.contextmanager
def step(name):
    """Enregistre chaque étape (statut, durée, métriques, avertissements, erreur) dans logs/pipeline_runs.jsonl.

    rec["metrics"] : chiffres clés ; rec["warnings"] : problèmes non bloquants (statut 'degraded').
    """
    log = get_logger(name)
    rec = {"run_id": RUN_ID, "step": name, "started": now(), "status": "running",
           "metrics": {}, "warnings": [], "version": VERSION}
    t0 = time.time()
    log.info("debut")
    try:
        yield rec
        rec["status"] = "degraded" if rec["warnings"] else "ok"
    except Exception as e:
        rec["status"] = "failed"
        rec["error"] = redact(f"{type(e).__name__}: {e}")
        log.exception("echec")
        notify(f"[dxb-atlas] ECHEC {name} (run {RUN_ID}) : {rec['error']}")
        raise
    finally:
        rec["duration_s"] = round(time.time() - t0, 2)
        rec["ended"] = now()
        for w in rec["warnings"]:
            log.warning(w)
        with open(path("logs", "pipeline_runs.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
        log.info("fin : %s en %.1fs %s", rec["status"], rec["duration_s"], rec["metrics"])


# ---------------------------------------------------------------- base de données
def connect(cfg=None):
    cfg = cfg or load_config()
    con = duckdb.connect(path((cfg.get("area_db") or {}).get(cfg["area"], cfg["db_path"])))
    con.execute("INSTALL spatial; LOAD spatial;")
    return con


def table_exists(con, name):
    return con.execute("SELECT count(*) FROM information_schema.tables WHERE table_name = ?",
                       [name]).fetchone()[0] > 0


def geom_from_parquet_expr(con, parquet_path, col="geometry"):
    """GeoParquet : selon la version de DuckDB la colonne arrive en GEOMETRY ou en WKB (BLOB)."""
    types = {r[0]: r[1] for r in con.execute(
        f"DESCRIBE SELECT * FROM read_parquet('{parquet_path}')").fetchall()}
    return col if "GEOMETRY" in types.get(col, "").upper() else f"ST_GeomFromWKB({col})"


def git_commit():
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True,
                              text=True, timeout=5).stdout.strip() or None
    except Exception:  # noqa: BLE001
        return None


NAME_EXPRS = ("coalesce(names.common['en'], names.primary)", "coalesce(element_at(names.common, 'en')[1], names.primary)", "names.primary")


def pick_name_expr(con, parquet):
    """Expression SQL du nom d'un bâtiment Overture : l'anglais (`names.common['en']`) s'il existe, sinon le nom principal. Overture met souvent le nom arabe en `primary` :
    sans cela « Burj Khalifa » est introuvable dans l'index. Essaie chaque forme sur le fichier réel et garde la première qui s'exécute."""
    for expr in NAME_EXPRS:
        try:
            con.execute(f"SELECT {expr} FROM read_parquet('{parquet}') LIMIT 1").fetchall()
            return expr
        except Exception:  # noqa: BLE001  (colonne ou type absent : forme suivante)
            continue
    return NAME_EXPRS[-1]
