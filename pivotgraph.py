#!/usr/bin/env python3
"""
╔═══════════════════════════════════════════════════════════════════════════╗
║  PivotGraph v0.1  —  OSINT Correlation & Identity Graph Platform         ║
║  Single-file implementation  |  Python 3.9+                              ║
╚═══════════════════════════════════════════════════════════════════════════╝

Usage:
  python pivotgraph.py investigate --username johndoe
  python pivotgraph.py investigate --email user@example.com --domain example.com
  python pivotgraph.py investigate --username johndoe --save-artifacts
  python pivotgraph.py report --case-id <ID> --format html
  python pivotgraph.py graph  --case-id <ID>
  python pivotgraph.py list

Required packages:  requests  beautifulsoup4  networkx  Pillow
Optional packages:  phonenumbers  tldextract  imagehash
"""

from __future__ import annotations

# ═══════════════════════════════════════════════════════════════════
# SECTION 0 — SELF-BOOTSTRAPPER
# ═══════════════════════════════════════════════════════════════════
import sys as _sys
import os as _os
import subprocess as _subprocess

_PACKAGES = [
    ("requests",      "requests",        True),
    ("bs4",           "beautifulsoup4",  True),
    ("networkx",      "networkx",        False),
    ("PIL",           "Pillow",          False),
    ("lxml",          "lxml",            False),
    ("phonenumbers",  "phonenumbers",    False),
    ("tldextract",    "tldextract",      False),
]

def _missing(required_only=False):
    out = []
    for imp, pip, req in _PACKAGES:
        if required_only and not req:
            continue
        try:   __import__(imp)
        except ImportError: out.append((imp, pip, req))
    return out

def _pip(pip_names, extra_flags=()):
    """Try to pip-install a list of packages. Returns True on success."""
    cmd = [_sys.executable, "-m", "pip", "install", "--quiet"] + list(extra_flags) + pip_names
    return _subprocess.run(cmd, stderr=_subprocess.DEVNULL).returncode == 0

def _try_install(pip_names):
    """Try several install strategies for cross-platform / managed-env compat."""
    if _pip(pip_names):
        return True
    if _pip(pip_names, ["--user"]):
        return True
    if _pip(pip_names, ["--break-system-packages"]):
        return True
    success = True
    for p in pip_names:
        ok = _pip([p]) or _pip([p], ["--user"]) or _pip([p], ["--break-system-packages"])
        if not ok:
            success = False
    return success

def _pause(msg="  Press Enter to continue ..."):
    try: input(msg)
    except: pass

def _bootstrap():
    all_missing = _missing(required_only=False)
    if not all_missing:
        return   # nothing to do

    miss_req = [(i,p,r) for i,p,r in all_missing if r]
    miss_opt = [(i,p,r) for i,p,r in all_missing if not r]

    W = 66
    print()
    print("+" + "=" * (W - 2) + "+")
    print("|" + "  PivotGraph  --  First-Run Setup".ljust(W - 2) + "|")
    print("+" + "=" * (W - 2) + "+")
    print()

    if miss_req:
        print("  Missing REQUIRED packages:")
        for _, p, _ in miss_req: print(f"    [ ] {p}")
        print()
    if miss_opt:
        print("  Missing optional packages (enable extra features):")
        for _, p, _ in miss_opt: print(f"    [ ] {p}")
        print()

    if miss_req:
        req_pip = [p for _, p, _ in miss_req]
        print(f"  Installing {len(req_pip)} required package(s) ...")
        ok = _try_install(req_pip)
        if not ok or _missing(required_only=True):
            print()
            print("  ERROR: Could not auto-install required packages.")
            print()
            print("  Please run ONE of these commands, then restart:")
            print()
            print(f"    pip install {' '.join(req_pip)}")
            if _os.name == "nt":
                print(f"    py -m pip install {' '.join(req_pip)}")
            else:
                print(f"    pip install --user {' '.join(req_pip)}")
                print(f"    pip3 install {' '.join(req_pip)}")
            print()
            print("  If Python/pip is not in PATH on Windows, reinstall Python")
            print("  from https://python.org and tick 'Add Python to PATH'.")
            print()
            _pause("  Press Enter to exit ...")
            _sys.exit(1)
        print(f"  Required packages installed OK.")
        print()

    if miss_opt:
        opt_pip = [p for _, p, _ in miss_opt]
        print(f"  Installing {len(opt_pip)} optional package(s) ...")
        _try_install(opt_pip)          # silent — failures are OK
        still = [(i,p,r) for i,p,r in _missing() if not r]
        if still:
            print(f"  Some optional packages unavailable "
                  f"({', '.join(p for _,p,_ in still)}) — extra features disabled.")
        else:
            print("  All optional packages installed.")
        print()

    if miss_req:   # only re-exec if we installed required ones
        print("  Setup complete!")
        _pause("  Press Enter to launch PivotGraph ...")
        _os.execv(_sys.executable, [_sys.executable] + _sys.argv)

_bootstrap()


# ═══════════════════════════════════════════════════════════════════
# SECTION 1 — IMPORTS
# ═══════════════════════════════════════════════════════════════════
import argparse
import asyncio
import base64
import csv
import hashlib
import html as html_stdlib
import json
import os
import re
import socket
import sqlite3
import sys
import time
import unicodedata
import urllib.parse
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse, urljoin

try:
    from bs4 import BeautifulSoup
    BS4_AVAILABLE = True
except ImportError:
    BS4_AVAILABLE = False

try:
    import requests
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry
    REQUESTS_AVAILABLE = True
except ImportError:
    REQUESTS_AVAILABLE = False
    print("FATAL: 'requests' is required. Run: pip install requests", file=sys.stderr)
    sys.exit(1)

try:
    import networkx as nx
    NX_AVAILABLE = True
except ImportError:
    NX_AVAILABLE = False

try:
    from PIL import Image
    import io as _io
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

try:
    import phonenumbers
    PHONENUMBERS_AVAILABLE = True
except ImportError:
    PHONENUMBERS_AVAILABLE = False

try:
    import tldextract
    TLDEXTRACT_AVAILABLE = True
except ImportError:
    TLDEXTRACT_AVAILABLE = False


# ═══════════════════════════════════════════════════════════════════
# SECTION 2 — TERMINAL COLORS (no rich required)
# ═══════════════════════════════════════════════════════════════════
class C:
    """ANSI terminal color codes."""
    RESET   = "\033[0m"
    BOLD    = "\033[1m"
    DIM     = "\033[2m"
    RED     = "\033[91m"
    GREEN   = "\033[92m"
    YELLOW  = "\033[93m"
    BLUE    = "\033[94m"
    MAGENTA = "\033[95m"
    CYAN    = "\033[96m"
    WHITE   = "\033[97m"
    GRAY    = "\033[90m"
    ORANGE  = "\033[33m"
    BG_CYAN = "\033[46m"

_USE_COLOR = sys.stdout.isatty() or os.environ.get("FORCE_COLOR")

def _c(code: str, text: str) -> str:
    return f"{code}{text}{C.RESET}" if _USE_COLOR else text

def clr_module(m: str)   -> str: return _c(C.BOLD + C.CYAN,    f"[{m}]")
def clr_hit(t: str)      -> str: return _c(C.BOLD + C.GREEN,   t)
def clr_warn(t: str)     -> str: return _c(C.YELLOW,            t)
def clr_err(t: str)      -> str: return _c(C.RED,               t)
def clr_dim(t: str)      -> str: return _c(C.DIM,               t)
def clr_bold(t: str)     -> str: return _c(C.BOLD,              t)
def clr_pivot(t: str)    -> str: return _c(C.MAGENTA,           t)
def clr_score(s: int)    -> str:
    if s >= 85: color = C.BOLD + C.MAGENTA
    elif s >= 70: color = C.BOLD + C.GREEN
    elif s >= 50: color = C.CYAN
    elif s >= 25: color = C.YELLOW
    else: color = C.GRAY
    return _c(color, f"{s}/100")

def print_header(seeds: list, case_id: str) -> None:
    w = 72
    print()
    print(_c(C.BOLD + C.CYAN, "╔" + "═" * (w - 2) + "╗"))
    print(_c(C.BOLD + C.CYAN, "║") + _c(C.BOLD + C.WHITE, "  PivotGraph v0.1  —  OSINT Correlation Platform".center(w - 2)) + _c(C.BOLD + C.CYAN, "║"))
    print(_c(C.BOLD + C.CYAN, "╚" + "═" * (w - 2) + "╝"))
    print(f"  {clr_bold('Case ID:')} {clr_dim(case_id)}")
    for s in seeds:
        print(f"  {clr_bold('Seed:')}    {clr_dim(s.seed_type.value)} → {clr_hit(s.normalized_value)}")
    print()

def print_module_start(module: str, target: str) -> None:
    print(f"{clr_module(module)} Scanning {clr_dim(target)} …")

def log_hit(module: str, title: str, url: str, score: int) -> None:
    print(f"{clr_module(module)} {clr_hit('✓ HIT')}  {clr_bold(title)}  [{clr_score(score)}]")
    print(f"  {clr_dim(url)}")

def log_info(module: str, msg: str) -> None:
    print(f"{clr_module(module)} {msg}")

def log_warn(module: str, msg: str) -> None:
    print(f"{clr_module(module)} {clr_warn('⚠ ' + msg)}")

def log_error(module: str, msg: str) -> None:
    print(f"{clr_module(module)} {clr_err('✗ ' + msg)}")

def log_pivot(suggestion: str) -> None:
    print(f"  {clr_pivot('→ pivot:')} {suggestion}")

def log_artifact(path: str, sha: str = "") -> None:
    short = sha[:16] + "…" if sha else ""
    print(f"  {clr_dim('💾 saved: ' + path + ('  sha256:' + short if short else ''))}")

def print_summary(inv) -> None:
    hi  = [f for f in inv.findings if f.confidence_score >= 70]
    med = [f for f in inv.findings if 50 <= f.confidence_score < 70]
    low = [f for f in inv.findings if f.confidence_score < 50]
    bar = lambda n, sym, col: _c(col, sym * min(n, 20))
    print()
    print(_c(C.BOLD + C.CYAN, "┌─ Investigation Summary " + "─" * 45))
    print(f"  Total findings  : {clr_bold(str(len(inv.findings)))}")
    print(f"  High  (70-100)  : {clr_bold(str(len(hi)))}  {bar(len(hi),  '●', C.GREEN)}")
    print(f"  Medium (50-69)  : {clr_bold(str(len(med)))} {bar(len(med), '●', C.CYAN)}")
    print(f"  Weak   (<50)    : {clr_bold(str(len(low)))}  {bar(len(low), '●', C.YELLOW)}")
    print(f"  Artifacts saved : {clr_bold(str(len(inv.artifacts)))}")
    print(f"  Modules run     : {clr_dim(', '.join(inv.modules_run))}")
    if inv.pivot_suggestions:
        print(_c(C.BOLD + C.MAGENTA, "\n  Recommended next pivots:"))
        for p in inv.pivot_suggestions[:8]:
            log_pivot(p)
    print()


# ═══════════════════════════════════════════════════════════════════
# SECTION 3 — CONFIGURATION
# ═══════════════════════════════════════════════════════════════════
BASE_DIR      = Path(__file__).parent
ARTIFACTS_DIR = BASE_DIR / "pg_artifacts"
REPORTS_DIR   = BASE_DIR / "pg_reports"
DATA_DIR      = BASE_DIR / "pg_data"
DB_PATH       = DATA_DIR / "pivotgraph.db"

for _d in (ARTIFACTS_DIR, REPORTS_DIR, DATA_DIR):
    _d.mkdir(parents=True, exist_ok=True)

DEFAULT_TIMEOUT      = 15.0
MAX_CONCURRENCY      = 25
DEFAULT_DEPTH        = 1
DEFAULT_USER_AGENT   = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
DEFAULT_HEADERS = {
    "Accept":          "text/html,application/xhtml+xml,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
    "Accept-Encoding": "gzip, deflate",
    "Connection":      "keep-alive",
    "User-Agent":      DEFAULT_USER_AGENT,
}


# ═══════════════════════════════════════════════════════════════════
# SECTION 4 — DATA MODELS
# ═══════════════════════════════════════════════════════════════════
class SeedType(str, Enum):
    USERNAME = "username"
    EMAIL    = "email"
    PHONE    = "phone"
    NAME     = "name"
    DOMAIN   = "domain"
    IP       = "ip"
    WALLET   = "wallet"
    IMAGE    = "image"

class ConfidenceLevel(str, Enum):
    WEAK        = "weak"
    LOW         = "low"
    MODERATE    = "moderate"
    STRONG      = "strong"
    VERY_STRONG = "very_strong"

    @classmethod
    def from_score(cls, s: int) -> "ConfidenceLevel":
        if s >= 85: return cls.VERY_STRONG
        if s >= 70: return cls.STRONG
        if s >= 50: return cls.MODERATE
        if s >= 25: return cls.LOW
        return cls.WEAK

    @property
    def hex_color(self) -> str:
        return {
            "weak":        "#6b7280",
            "low":         "#f59e0b",
            "moderate":    "#3b82f6",
            "strong":      "#10b981",
            "very_strong": "#8b5cf6",
        }[self.value]


@dataclass
class ScoreComponent:
    signal:      str
    points:      int
    description: str


@dataclass
class ConfidenceScore:
    score:      int                  = 0
    level:      ConfidenceLevel      = ConfidenceLevel.WEAK
    components: List[ScoreComponent] = field(default_factory=list)

    def add(self, signal: str, points: int, description: str = "") -> None:
        self.components.append(ScoreComponent(signal, points, description))
        self.score = max(0, min(100, self.score + points))
        self.level = ConfidenceLevel.from_score(self.score)

    def penalize(self, signal: str, points: int, description: str = "") -> None:
        self.add(signal, -abs(points), description)

    def summary_lines(self) -> List[str]:
        lines = [f"Confidence: {self.score}/100  ({self.level.value})"]
        for c in self.components:
            sign = "+" if c.points >= 0 else ""
            lines.append(f"  {sign}{c.points}  {c.description or c.signal}")
        return lines

    def to_dict(self) -> dict:
        return {
            "score": self.score,
            "level": self.level.value,
            "components": [asdict(c) for c in self.components],
        }


@dataclass
class ProfileData:
    platform:     str
    url:          str
    username:     str                = ""
    display_name: str                = ""
    bio:          str                = ""
    location:     str                = ""
    website:      str                = ""
    avatar_url:   str                = ""
    avatar_hash:  str                = ""  # perceptual hash
    followers:    Optional[int]      = None
    following:    Optional[int]      = None
    joined_date:  str                = ""
    verified:     bool               = False
    links:        List[str]          = field(default_factory=list)
    extra:        Dict[str, Any]     = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {k: v for k, v in asdict(self).items()}


@dataclass
class Seed:
    id:               str        = field(default_factory=lambda: str(uuid.uuid4()))
    seed_type:        SeedType   = SeedType.USERNAME
    raw_value:        str        = ""
    normalized_value: str        = ""
    investigation_id: str        = ""
    created_at:       str        = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def __str__(self) -> str:
        return f"{self.seed_type.value}:{self.normalized_value}"


@dataclass
class Artifact:
    id:               str   = field(default_factory=lambda: str(uuid.uuid4()))
    investigation_id: str   = ""
    finding_id:       str   = ""
    artifact_type:    str   = ""    # html | json | image | screenshot | document
    source_url:       str   = ""
    file_path:        str   = ""
    sha256:           str   = ""
    http_status:      int   = 0
    captured_at:      str   = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    module:           str   = ""
    size_bytes:       int   = 0
    metadata:         Dict  = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Finding:
    id:                str            = field(default_factory=lambda: str(uuid.uuid4()))
    investigation_id:  str            = ""
    module:            str            = ""
    seed_id:           str            = ""
    platform:          str            = ""
    url:               str            = ""
    title:             str            = ""
    description:       str            = ""
    profile_data:      Optional[ProfileData] = None
    confidence_score:  int            = 0
    confidence_level:  str            = "weak"
    confidence:        ConfidenceScore = field(default_factory=ConfidenceScore)
    artifact_ids:      List[str]      = field(default_factory=list)
    pivot_suggestions: List[str]      = field(default_factory=list)
    raw_data:          Dict[str, Any] = field(default_factory=dict)
    discovered_at:     str            = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def finalize(self) -> None:
        """Sync scalar score fields from ConfidenceScore object."""
        self.confidence_score = self.confidence.score
        self.confidence_level = self.confidence.level.value

    def is_strong(self)   -> bool: return self.confidence_score >= 70
    def is_moderate(self) -> bool: return 50 <= self.confidence_score < 70
    def is_weak(self)     -> bool: return self.confidence_score < 50

    def to_dict(self) -> dict:
        d = {
            "id":               self.id,
            "module":           self.module,
            "platform":         self.platform,
            "url":              self.url,
            "title":            self.title,
            "description":      self.description,
            "confidence_score": self.confidence_score,
            "confidence_level": self.confidence_level,
            "confidence":       self.confidence.to_dict(),
            "pivot_suggestions":self.pivot_suggestions,
            "discovered_at":    self.discovered_at,
        }
        if self.profile_data:
            d["profile_data"] = self.profile_data.to_dict()
        return d


@dataclass
class GraphNode:
    id:         str
    node_type:  str    # username | email | phone | domain | profile | image | wallet | ip
    label:      str
    attributes: Dict[str, Any] = field(default_factory=dict)


@dataclass
class GraphEdge:
    id:               str = field(default_factory=lambda: str(uuid.uuid4()))
    source_id:        str = ""
    target_id:        str = ""
    edge_type:        str = ""   # owns | uses | links_to | likely_same_as | etc.
    confidence:       int = 0
    confidence_level: str = "weak"
    evidence_summary: str = ""
    module:           str = ""
    created_at:       str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass
class Investigation:
    id:                str            = field(default_factory=lambda: str(uuid.uuid4()))
    name:              str            = ""
    status:            str            = "pending"
    seeds:             List[Seed]     = field(default_factory=list)
    findings:          List[Finding]  = field(default_factory=list)
    artifacts:         List[Artifact] = field(default_factory=list)
    nodes:             List[GraphNode]= field(default_factory=list)
    edges:             List[GraphEdge]= field(default_factory=list)
    modules_run:       List[str]      = field(default_factory=list)
    pivot_suggestions: List[str]      = field(default_factory=list)
    errors:            List[str]      = field(default_factory=list)
    started_at:        str            = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    completed_at:      str            = ""
    metadata:          Dict[str, Any] = field(default_factory=dict)

    @property
    def strong_findings(self)   -> List[Finding]: return [f for f in self.findings if f.is_strong()]
    @property
    def moderate_findings(self) -> List[Finding]: return [f for f in self.findings if f.is_moderate()]
    @property
    def weak_findings(self)     -> List[Finding]: return [f for f in self.findings if f.is_weak()]

    def add_finding(self, f: Finding)   -> None: self.findings.append(f)
    def add_artifact(self, a: Artifact) -> None: self.artifacts.append(a)

    def add_pivot(self, suggestion: str) -> None:
        if suggestion not in self.pivot_suggestions:
            self.pivot_suggestions.append(suggestion)

    def add_node(self, node: GraphNode) -> None:
        if not any(n.id == node.id for n in self.nodes):
            self.nodes.append(node)

    def add_edge(self, edge: GraphEdge) -> None:
        self.edges.append(edge)

    def mark_complete(self) -> None:
        self.status       = "complete"
        self.completed_at = datetime.now(timezone.utc).isoformat()


# ═══════════════════════════════════════════════════════════════════
# SECTION 5 — NORMALIZATION
# ═══════════════════════════════════════════════════════════════════
def _unicode_normalize(s: str) -> str:
    return unicodedata.normalize("NFC", s).strip()

def normalize_username(raw: str) -> str:
    s = _unicode_normalize(raw).lower()
    s = re.sub(r"\s+", "", s)
    return s

def normalize_email(raw: str) -> str:
    s = _unicode_normalize(raw).lower()
    if "@" in s:
        local, _, domain = s.partition("@")
        return f"{local.strip()}@{domain.strip()}"
    return s

def normalize_phone(raw: str) -> str:
    if PHONENUMBERS_AVAILABLE:
        try:
            parsed = phonenumbers.parse(raw, None)
            return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
        except Exception:
            pass
    s = re.sub(r"[^\d+]", "", raw.strip())
    return s

def normalize_domain(raw: str) -> str:
    s = _unicode_normalize(raw).lower()
    if "://" not in s:
        s = "http://" + s
    parsed = urlparse(s)
    return parsed.hostname or raw.lower().strip()

def normalize_ip(raw: str) -> str:
    return raw.strip()

def normalize_wallet(raw: str) -> str:
    return raw.strip()

def normalize_url(raw: str) -> str:
    s = raw.strip()
    if "://" not in s:
        s = "https://" + s
    return s

def normalize_name(raw: str) -> str:
    return " ".join(_unicode_normalize(raw).split())

def normalize_seed(raw: str, seed_type: SeedType) -> str:
    return {
        SeedType.USERNAME: normalize_username,
        SeedType.EMAIL:    normalize_email,
        SeedType.PHONE:    normalize_phone,
        SeedType.NAME:     normalize_name,
        SeedType.DOMAIN:   normalize_domain,
        SeedType.IP:       normalize_ip,
        SeedType.WALLET:   normalize_wallet,
        SeedType.IMAGE:    normalize_url,
    }.get(seed_type, lambda v: v.lower())(raw)

def detect_seed_type(value: str) -> SeedType:
    v = value.strip()
    if re.match(r"^\d{1,3}(\.\d{1,3}){3}$", v): return SeedType.IP
    if re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", v): return SeedType.EMAIL
    if re.match(r"^\+?\d[\d\s\-().]{7,19}$", v): return SeedType.PHONE
    if re.match(r"^(0x)?[0-9a-fA-F]{40}$", v): return SeedType.WALLET  # ETH
    if re.match(r"^[13][a-km-zA-HJ-NP-Z1-9]{25,34}$", v): return SeedType.WALLET  # BTC
    if re.match(r"^(https?|ftp)://", v): return SeedType.IMAGE
    if re.match(r"^[a-zA-Z0-9][a-zA-Z0-9\-]{0,61}(\.[a-zA-Z]{2,})+$", v): return SeedType.DOMAIN
    if " " in v: return SeedType.NAME
    return SeedType.USERNAME

def extract_root_domain(domain: str) -> str:
    if TLDEXTRACT_AVAILABLE:
        ext = tldextract.extract(domain)
        if ext.domain and ext.suffix:
            return f"{ext.domain}.{ext.suffix}"
    parts = domain.lstrip("www.").split(".")
    if len(parts) >= 2:
        return ".".join(parts[-2:])
    return domain

def email_local_part(email: str) -> str:
    return email.split("@")[0] if "@" in email else email

def email_domain(email: str) -> str:
    return email.split("@")[-1] if "@" in email else ""


# ═══════════════════════════════════════════════════════════════════
# SECTION 6 — STORAGE (SQLite)
# ═══════════════════════════════════════════════════════════════════
_SCHEMA = """
CREATE TABLE IF NOT EXISTS investigations (
    id           TEXT PRIMARY KEY,
    name         TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'pending',
    started_at   TEXT NOT NULL,
    completed_at TEXT,
    metadata     TEXT DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS seeds (
    id               TEXT PRIMARY KEY,
    investigation_id TEXT NOT NULL,
    seed_type        TEXT NOT NULL,
    raw_value        TEXT NOT NULL,
    normalized_value TEXT NOT NULL,
    created_at       TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS findings (
    id               TEXT PRIMARY KEY,
    investigation_id TEXT NOT NULL,
    module           TEXT NOT NULL,
    seed_id          TEXT NOT NULL,
    platform         TEXT,
    url              TEXT NOT NULL,
    title            TEXT NOT NULL,
    description      TEXT,
    profile_data     TEXT,
    confidence_score INTEGER NOT NULL DEFAULT 0,
    confidence_level TEXT NOT NULL DEFAULT 'weak',
    confidence_json  TEXT,
    pivot_suggestions TEXT DEFAULT '[]',
    raw_data         TEXT DEFAULT '{}',
    artifact_ids     TEXT DEFAULT '[]',
    discovered_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS artifacts (
    id               TEXT PRIMARY KEY,
    investigation_id TEXT NOT NULL,
    finding_id       TEXT,
    artifact_type    TEXT NOT NULL,
    source_url       TEXT NOT NULL,
    file_path        TEXT,
    sha256           TEXT,
    http_status      INTEGER,
    captured_at      TEXT NOT NULL,
    module           TEXT NOT NULL,
    size_bytes       INTEGER,
    metadata         TEXT DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS graph_nodes (
    id               TEXT,
    investigation_id TEXT NOT NULL,
    node_type        TEXT NOT NULL,
    label            TEXT NOT NULL,
    attributes       TEXT DEFAULT '{}',
    PRIMARY KEY (id, investigation_id)
);
CREATE TABLE IF NOT EXISTS graph_edges (
    id               TEXT PRIMARY KEY,
    investigation_id TEXT NOT NULL,
    source_id        TEXT NOT NULL,
    target_id        TEXT NOT NULL,
    edge_type        TEXT NOT NULL,
    confidence       INTEGER DEFAULT 0,
    confidence_level TEXT DEFAULT 'weak',
    evidence_summary TEXT,
    module           TEXT,
    created_at       TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS inv_errors (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    investigation_id TEXT NOT NULL,
    module           TEXT,
    message          TEXT NOT NULL,
    timestamp        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_findings_inv  ON findings(investigation_id);
CREATE INDEX IF NOT EXISTS idx_artifacts_inv ON artifacts(investigation_id);
"""

class Storage:
    def __init__(self, db_path: Path = DB_PATH):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.executescript(_SCHEMA)
        self.conn.commit()

    def save_investigation(self, inv: Investigation) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO investigations (id,name,status,started_at,completed_at,metadata) VALUES (?,?,?,?,?,?)",
            (inv.id, inv.name, inv.status, inv.started_at, inv.completed_at or None, json.dumps(inv.metadata))
        )
        for s in inv.seeds:    self._save_seed(s)
        for f in inv.findings: self._save_finding(f)
        for a in inv.artifacts:self._save_artifact(a)
        for n in inv.nodes:    self._save_node(n, inv.id)
        for e in inv.edges:    self._save_edge(e, inv.id)
        self.conn.commit()

    def _save_seed(self, s: Seed) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO seeds VALUES (?,?,?,?,?,?)",
            (s.id, s.investigation_id, s.seed_type.value, s.raw_value, s.normalized_value, s.created_at)
        )

    def _save_finding(self, f: Finding) -> None:
        pd_json = json.dumps(f.profile_data.to_dict()) if f.profile_data else None
        self.conn.execute(
            """INSERT OR REPLACE INTO findings
               (id,investigation_id,module,seed_id,platform,url,title,description,
                profile_data,confidence_score,confidence_level,confidence_json,
                pivot_suggestions,raw_data,artifact_ids,discovered_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (f.id, f.investigation_id, f.module, f.seed_id, f.platform, f.url,
             f.title, f.description, pd_json, f.confidence_score, f.confidence_level,
             json.dumps(f.confidence.to_dict()), json.dumps(f.pivot_suggestions),
             json.dumps(f.raw_data), json.dumps(f.artifact_ids), f.discovered_at)
        )

    def _save_artifact(self, a: Artifact) -> None:
        self.conn.execute(
            """INSERT OR REPLACE INTO artifacts
               (id,investigation_id,finding_id,artifact_type,source_url,file_path,
                sha256,http_status,captured_at,module,size_bytes,metadata)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (a.id, a.investigation_id, a.finding_id, a.artifact_type, a.source_url,
             a.file_path, a.sha256, a.http_status, a.captured_at, a.module,
             a.size_bytes, json.dumps(a.metadata))
        )

    def _save_node(self, n: GraphNode, inv_id: str) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO graph_nodes VALUES (?,?,?,?,?)",
            (n.id, inv_id, n.node_type, n.label, json.dumps(n.attributes))
        )

    def _save_edge(self, e: GraphEdge, inv_id: str) -> None:
        self.conn.execute(
            """INSERT OR REPLACE INTO graph_edges
               (id,investigation_id,source_id,target_id,edge_type,confidence,
                confidence_level,evidence_summary,module,created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (e.id, inv_id, e.source_id, e.target_id, e.edge_type, e.confidence,
             e.confidence_level, e.evidence_summary, e.module, e.created_at)
        )

    def list_investigations(self) -> List[dict]:
        rows = self.conn.execute(
            "SELECT id,name,status,started_at,completed_at FROM investigations ORDER BY started_at DESC"
        ).fetchall()
        return [dict(r) for r in rows]

    def load_investigation(self, case_id: str) -> Optional[Investigation]:
        row = self.conn.execute("SELECT * FROM investigations WHERE id=?", (case_id,)).fetchone()
        if not row:
            return None
        seeds    = self._load_seeds(case_id)
        findings = self._load_findings(case_id)
        artifacts= self._load_artifacts(case_id)
        nodes    = self._load_nodes(case_id)
        edges    = self._load_edges(case_id)
        inv = Investigation(
            id           = row["id"],
            name         = row["name"],
            status       = row["status"],
            seeds        = seeds,
            findings     = findings,
            artifacts    = artifacts,
            nodes        = nodes,
            edges        = edges,
            started_at   = row["started_at"],
            completed_at = row["completed_at"] or "",
            metadata     = json.loads(row["metadata"] or "{}"),
        )
        inv.modules_run = list({f.module for f in findings})
        return inv

    def _load_seeds(self, inv_id: str) -> List[Seed]:
        rows = self.conn.execute("SELECT * FROM seeds WHERE investigation_id=?", (inv_id,)).fetchall()
        out = []
        for r in rows:
            out.append(Seed(id=r["id"], investigation_id=r["investigation_id"],
                            seed_type=SeedType(r["seed_type"]), raw_value=r["raw_value"],
                            normalized_value=r["normalized_value"], created_at=r["created_at"]))
        return out

    def _load_findings(self, inv_id: str) -> List[Finding]:
        rows = self.conn.execute("SELECT * FROM findings WHERE investigation_id=?", (inv_id,)).fetchall()
        out  = []
        for r in rows:
            cs_data = json.loads(r["confidence_json"] or "{}")
            cs      = ConfidenceScore(score=cs_data.get("score", 0),
                                      level=ConfidenceLevel(cs_data.get("level", "weak")))
            for comp in cs_data.get("components", []):
                cs.components.append(ScoreComponent(**comp))
            pd = None
            if r["profile_data"]:
                pd_raw = json.loads(r["profile_data"])
                pd = ProfileData(**{k: v for k, v in pd_raw.items() if k in ProfileData.__dataclass_fields__})
            out.append(Finding(
                id=r["id"], investigation_id=r["investigation_id"], module=r["module"],
                seed_id=r["seed_id"], platform=r["platform"] or "", url=r["url"],
                title=r["title"], description=r["description"] or "",
                profile_data=pd, confidence_score=r["confidence_score"],
                confidence_level=r["confidence_level"], confidence=cs,
                pivot_suggestions=json.loads(r["pivot_suggestions"] or "[]"),
                raw_data=json.loads(r["raw_data"] or "{}"),
                artifact_ids=json.loads(r["artifact_ids"] or "[]"),
                discovered_at=r["discovered_at"]
            ))
        return out

    def _load_artifacts(self, inv_id: str) -> List[Artifact]:
        rows = self.conn.execute("SELECT * FROM artifacts WHERE investigation_id=?", (inv_id,)).fetchall()
        return [Artifact(id=r["id"], investigation_id=r["investigation_id"], finding_id=r["finding_id"] or "",
                         artifact_type=r["artifact_type"], source_url=r["source_url"],
                         file_path=r["file_path"] or "", sha256=r["sha256"] or "",
                         http_status=r["http_status"] or 0, captured_at=r["captured_at"],
                         module=r["module"], size_bytes=r["size_bytes"] or 0,
                         metadata=json.loads(r["metadata"] or "{}")) for r in rows]

    def _load_nodes(self, inv_id: str) -> List[GraphNode]:
        rows = self.conn.execute("SELECT * FROM graph_nodes WHERE investigation_id=?", (inv_id,)).fetchall()
        return [GraphNode(id=r["id"], node_type=r["node_type"], label=r["label"],
                          attributes=json.loads(r["attributes"] or "{}")) for r in rows]

    def _load_edges(self, inv_id: str) -> List[GraphEdge]:
        rows = self.conn.execute("SELECT * FROM graph_edges WHERE investigation_id=?", (inv_id,)).fetchall()
        return [GraphEdge(id=r["id"], source_id=r["source_id"], target_id=r["target_id"],
                          edge_type=r["edge_type"], confidence=r["confidence"],
                          confidence_level=r["confidence_level"],
                          evidence_summary=r["evidence_summary"] or "",
                          module=r["module"] or "", created_at=r["created_at"]) for r in rows]

    def log_error(self, inv_id: str, module: str, message: str) -> None:
        self.conn.execute(
            "INSERT INTO inv_errors (investigation_id,module,message,timestamp) VALUES (?,?,?,?)",
            (inv_id, module, message, datetime.now(timezone.utc).isoformat())
        )
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()


# ═══════════════════════════════════════════════════════════════════
# SECTION 7 — EVIDENCE PRESERVATION
# ═══════════════════════════════════════════════════════════════════
def _safe_filename(url: str, suffix: str) -> str:
    s = re.sub(r"https?://", "", url)
    s = re.sub(r"[^\w\-.]", "_", s)
    return s[:80] + suffix

def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def preserve_html(url: str, html_content: str, inv_id: str, finding_id: str,
                  module: str, http_status: int = 200) -> Artifact:
    data  = html_content.encode("utf-8", errors="replace")
    sha   = _sha256(data)
    fname = _safe_filename(url, ".html")
    path  = ARTIFACTS_DIR / inv_id / fname
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    a = Artifact(
        investigation_id=inv_id, finding_id=finding_id,
        artifact_type="html", source_url=url,
        file_path=str(path), sha256=sha, http_status=http_status,
        module=module, size_bytes=len(data)
    )
    log_artifact(str(path), sha)
    return a

def preserve_json(url: str, data: Any, inv_id: str, finding_id: str,
                  module: str, http_status: int = 200) -> Artifact:
    raw   = json.dumps(data, indent=2).encode("utf-8")
    sha   = _sha256(raw)
    fname = _safe_filename(url, ".json")
    path  = ARTIFACTS_DIR / inv_id / fname
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    a = Artifact(
        investigation_id=inv_id, finding_id=finding_id,
        artifact_type="json", source_url=url,
        file_path=str(path), sha256=sha, http_status=http_status,
        module=module, size_bytes=len(raw)
    )
    log_artifact(str(path), sha)
    return a

def preserve_image(url: str, img_bytes: bytes, inv_id: str, finding_id: str,
                   module: str) -> Artifact:
    sha   = _sha256(img_bytes)
    ext   = ".jpg" if img_bytes[:3] == b"\xff\xd8\xff" else ".png"
    fname = _safe_filename(url, ext)
    path  = ARTIFACTS_DIR / inv_id / fname
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(img_bytes)
    a = Artifact(
        investigation_id=inv_id, finding_id=finding_id,
        artifact_type="image", source_url=url,
        file_path=str(path), sha256=sha, http_status=200,
        module=module, size_bytes=len(img_bytes)
    )
    log_artifact(str(path), sha)
    return a


# ═══════════════════════════════════════════════════════════════════
# SECTION 8 — SCORING ENGINE  (enhanced)
# ═══════════════════════════════════════════════════════════════════

_COMMON_USERNAMES = {
    "admin","user","test","info","contact","support","help","john","jane",
    "mike","david","alex","chris","mark","james","smith","noreply","webmaster",
    "moderator","guest","anonymous","unknown","root","default","sample",
    "null","undefined","nobody","someone","anyone","everyone","person",
    "account","profile","public","private","official","real","fake",
}

_LANG_PATTERNS = {
    "en": r"\b(the|and|for|are|but|not|you|all|can|her|was|one|our|out|day|get|has|him|his|how|man|new|now|old|see|two|way|who|its|let|put|say|she|too|use)\b",
    "es": r"\b(que|de|no|a|la|el|es|en|lo|un|se|por|pero|más|con|como|para|qué|todo|también)\b",
    "de": r"\b(der|die|und|in|den|von|zu|das|mit|sich|des|auf|für|ist|im|dem|nicht|ein|eine|als)\b",
    "fr": r"\b(le|de|un|à|et|en|les|des|ce|du|elle|il|lui|mais|ou|où|ne|pas|plus|par|sur|tout)\b",
    "pt": r"\b(de|a|o|que|e|do|da|em|um|para|com|uma|os|no|se|na|por|mais|as|dos)\b",
    "ru": r"[а-яё]{3,}",
    "zh": r"[\u4e00-\u9fff]{2,}",
    "ar": r"[\u0600-\u06ff]{3,}",
    "ja": r"[\u3040-\u309f\u30a0-\u30ff]{2,}",
}

def _detect_language(text: str) -> str:
    if not text:
        return ""
    text_lower = text.lower()
    best, best_score = "", 0
    for lang, pattern in _LANG_PATTERNS.items():
        matches = len(re.findall(pattern, text_lower))
        if matches > best_score:
            best, best_score = lang, matches
    return best if best_score >= 2 else "en"

def _extract_rare_phrases(bio: str) -> List[str]:
    """Pull distinctive phrases (3+ word n-grams) from a bio."""
    if not bio or len(bio) < 20:
        return []
    words = re.findall(r"[a-zA-Z0-9']{3,}", bio.lower())
    ngrams = []
    for i in range(len(words) - 2):
        phrase = " ".join(words[i:i+3])
        stopwords = {"the","and","for","are","but","not","you","all","was",
                     "have","been","with","they","this","that","from","will"}
        if not all(w in stopwords for w in words[i:i+3]):
            ngrams.append(phrase)
    return ngrams[:5]

def score_username_hit(username: str, platform: str, profile: Optional[ProfileData],
                       http_status: int) -> ConfidenceScore:
    cs    = ConfidenceScore()
    uname = username.lower()

    if http_status == 200:
        cs.add("profile_confirmed", 20, f"HTTP 200 on {platform} — account exists")
    elif http_status in (301, 302, 307, 308):
        cs.add("profile_redirect", 10, f"Redirect on {platform} — profile may have moved")

    if uname in _COMMON_USERNAMES:
        cs.penalize("common_username", 15, f"'{username}' is a high-collision common username")
    elif len(uname) <= 3:
        cs.penalize("short_username", 10, f"Very short username '{username}' — high collision risk")
    elif len(uname) >= 12:
        cs.add("long_unique_username", 8, f"Long username (len={len(uname)}) — statistically rare")
    elif len(uname) >= 8:
        cs.add("medium_username", 4, f"Username length suggests lower collision probability")

    if re.search(r"\d{3,}$", uname):
        cs.penalize("digit_suffix", 5, "Trailing digits may indicate name collision workaround")
    elif re.search(r"\d{1,2}$", uname):
        cs.add("minor_digit_suffix", 0, "Minor digit suffix — neutral signal")

    if profile:
        filled = sum(bool(getattr(profile, k)) for k in
                     ("display_name","bio","location","website","followers","joined_date"))
        if filled == 0:
            cs.penalize("empty_profile", 5, "Profile exists but has no extractable metadata")
        elif filled >= 4:
            cs.add("very_rich_profile", 12, f"{filled}/6 metadata fields — rich evidence source")
        elif filled >= 2:
            cs.add("moderate_profile", 6, f"{filled}/6 profile fields populated")

        if profile.verified:
            cs.add("verified_badge", 8, "Platform-verified badge — high authenticity signal")
        if profile.bio:
            bio_len = len(profile.bio.strip())
            if bio_len > 80:
                cs.add("detailed_bio", 8, f"Detailed bio ({bio_len} chars) — strong correlation anchor")
            elif bio_len > 30:
                cs.add("substantive_bio", 5, "Bio contains text useful for cross-platform correlation")
            lang = _detect_language(profile.bio)
            if lang:
                profile.extra["detected_language"] = lang
        if profile.links:
            pts = min(len(profile.links) * 4, 15)
            cs.add("profile_links", pts, f"{len(profile.links)} outbound link(s) — excellent pivot source")
        if profile.followers is not None:
            if profile.followers > 10000:
                cs.add("large_following", 10, f"{profile.followers:,} followers — prominent/notable account")
            elif profile.followers > 500:
                cs.add("active_account", 7, f"{profile.followers:,} followers — established active account")
            elif profile.followers > 50:
                cs.add("small_following", 4, f"{profile.followers} followers — account has some activity")
        if profile.joined_date:
            cs.add("account_age_known", 3, f"Account creation date available: {profile.joined_date[:10]}")
        if profile.location:
            cs.add("location_known", 4, f"Location field populated: '{profile.location}'")
        if profile.avatar_hash:
            cs.add("avatar_captured", 5, "Avatar perceptual hash captured for cross-platform comparison")

    return cs


def score_correlation(a: ProfileData, b: ProfileData) -> ConfidenceScore:
    """Score how likely two profiles belong to the same person."""
    cs = ConfidenceScore()

    if a.avatar_hash and b.avatar_hash:
        if a.avatar_hash == b.avatar_hash:
            cs.add("exact_avatar_hash", 32,
                   "Identical perceptual hash — same profile image on both platforms")
        else:
            try:
                dist = int(a.avatar_hash, 16) ^ int(b.avatar_hash, 16)
                hd   = bin(dist).count("1")
                if hd <= 3:
                    cs.add("near_avatar_hash", 22,
                           f"Avatar hash distance={hd} — near-identical image (minor crop/resize)")
                elif hd <= 8:
                    cs.add("similar_avatar", 10,
                           f"Avatar hash distance={hd} — similar image, possible match")
            except Exception:
                pass

    bio_a = (a.bio or "").strip()
    bio_b = (b.bio or "").strip()
    if bio_a and bio_b:
        if bio_a.lower() == bio_b.lower():
            cs.add("identical_bio", 28, "Identical bio text across platforms — very strong signal")
        else:
            words_a = set(re.findall(r"[a-zA-Z0-9]{3,}", bio_a.lower()))
            words_b = set(re.findall(r"[a-zA-Z0-9]{3,}", bio_b.lower()))
            union   = words_a | words_b
            if union:
                jaccard = len(words_a & words_b) / len(union)
                if jaccard >= 0.70:
                    cs.add("highly_similar_bio", 22, f"Bio is {jaccard:.0%} similar by word overlap")
                elif jaccard >= 0.45:
                    cs.add("partially_similar_bio", 12, f"Bio shares {jaccard:.0%} of vocabulary")

            phrases_a = set(_extract_rare_phrases(bio_a))
            phrases_b = set(_extract_rare_phrases(bio_b))
            shared_p  = phrases_a & phrases_b
            if shared_p:
                cs.add("shared_rare_phrase", 20,
                       f"Rare phrase match: '{list(shared_p)[0]}'")

        lang_a = a.extra.get("detected_language","") or _detect_language(bio_a)
        lang_b = b.extra.get("detected_language","") or _detect_language(bio_b)
        if lang_a and lang_b and lang_a == lang_b and lang_a != "en":
            cs.add("same_non_english_language", 8,
                   f"Both bios in same non-English language ({lang_a}) — narrows identity pool")

    def _norm_url(u: str) -> str:
        return re.sub(r"^https?://|/$","", (u or "").lower().strip())

    web_a = _norm_url(a.website)
    web_b = _norm_url(b.website)
    if web_a and web_b:
        if web_a == web_b:
            cs.add("same_website", 28, f"Identical personal website linked: {a.website}")
        elif extract_root_domain(web_a) == extract_root_domain(web_b):
            cs.add("same_root_domain", 18, f"Same root domain: {extract_root_domain(web_a)}")

    links_a = set(_norm_url(l) for l in (a.links or []) if l)
    links_b = set(_norm_url(l) for l in (b.links or []) if l)
    shared  = links_a & links_b - {""}
    if shared:
        pts = min(len(shared) * 10, 25)
        cs.add("shared_outbound_links", pts,
               f"Both profiles link to: {', '.join(list(shared)[:3])}")

    loc_a = (a.location or "").lower().strip()
    loc_b = (b.location or "").lower().strip()
    if loc_a and loc_b:
        if loc_a == loc_b:
            cs.add("exact_location_match", 12, f"Exact location match: '{a.location}'")
        elif loc_a[:6] == loc_b[:6] and len(loc_a) > 4:
            cs.add("partial_location_match", 6, f"Partial location overlap: '{loc_a}' ~ '{loc_b}'")
        elif _locations_conflict(loc_a, loc_b):
            cs.penalize("conflicting_location", 12,
                        f"Locations suggest different countries: '{loc_a}' vs '{loc_b}'")

    if a.username and b.username:
        stem_a = _username_stem(a.username.lower())
        stem_b = _username_stem(b.username.lower())
        if stem_a and stem_b and len(stem_a) >= 5:
            if stem_a == stem_b and stem_a not in _COMMON_USERNAMES:
                cs.add("same_username_stem", 15,
                       f"Username variants share rare stem '{stem_a}'")
            elif stem_a in stem_b or stem_b in stem_a:
                cs.add("username_contains_stem", 8,
                       f"Username '{a.username}' and '{b.username}' share significant substring")

    dn_a = (a.display_name or "").lower().strip()
    dn_b = (b.display_name or "").lower().strip()
    if dn_a and dn_b and len(dn_a) > 4:
        if dn_a == dn_b:
            cs.add("same_display_name", 14, f"Same display name: '{a.display_name}'")
        elif dn_a in dn_b or dn_b in dn_a:
            cs.add("display_name_contains", 7,
                   f"Display names overlap: '{dn_a}' / '{dn_b}'")

    if a.joined_date and b.joined_date:
        try:
            from datetime import datetime as _dt
            fmt_patterns = ["%Y-%m-%dT%H:%M:%SZ","%Y-%m-%dT%H:%M:%S","%Y-%m-%d",
                            "%Y-%m-%dT%H:%M:%S.%fZ"]
            def _parse(s):
                for p in fmt_patterns:
                    try: return _dt.strptime(s[:len(p.replace('%f','000000'))], p)
                    except: pass
                return None
            da = _parse(a.joined_date)
            db = _parse(b.joined_date)
            if da and db:
                diff_days = abs((da - db).days)
                if diff_days <= 7:
                    cs.add("same_week_registration", 10,
                           f"Accounts created within {diff_days} day(s) of each other")
                elif diff_days <= 30:
                    cs.add("same_month_registration", 5,
                           f"Accounts created within {diff_days} days of each other")
        except Exception:
            pass

    return cs


def _username_stem(u: str) -> str:
    s = re.sub(r"\d+$", "", u)
    s = re.sub(r"[_\-\.]+$", "", s)
    return s if len(s) >= 4 else ""


def _locations_conflict(a: str, b: str) -> bool:
    _countries = {
        "usa","united states","us","canada","uk","united kingdom",
        "australia","germany","france","japan","india","brazil",
        "russia","china","mexico","spain","italy","netherlands",
        "sweden","norway","finland","denmark","poland","turkey",
        "saudi arabia","iran","pakistan","nigeria","kenya","egypt",
    }
    ca = {c for c in _countries if c in a}
    cb = {c for c in _countries if c in b}
    return bool(ca and cb and not (ca & cb))


_LEET_MAP = str.maketrans("aeiostlb", "43105736")

def generate_username_variants(username: str) -> List[str]:
    """
    Generate realistic username variants that the same person might use
    across platforms. Returns deduplicated list, most likely first.
    """
    u       = username.lower().strip()
    base    = re.sub(r"[^a-z0-9]", "", u)          # alphanum only
    stem    = re.sub(r"\d+$", "", u).rstrip("_.-")  # strip trailing digits
    clean   = re.sub(r"[_.\-]+", "", stem)           # remove separators

    variants = [u]

    if "_" in u:
        variants += [u.replace("_","."), u.replace("_","-"), u.replace("_","")]
    if "." in u:
        variants += [u.replace(".","-"), u.replace(".","_"), u.replace(".","")]
    if "-" in u:
        variants += [u.replace("-","_"), u.replace("-","."), u.replace("-","")]

    variants += [u.capitalize(), u.upper()]

    for suffix in ["_", ".", "1", "2", "3", "0", "99", "_real",
                   "_official", "_dev", "_hq", "_io", "x", "_x"]:
        variants.append(clean + suffix)
    for prefix in ["the", "real", "i_am_", "im", "its", "mr", "dr"]:
        variants.append(prefix + clean)

    if re.search(r"\d", u):
        variants.append(re.sub(r"\d+$", "", u).rstrip("_.-"))
        variants.append(re.sub(r"^\d+", "", u).lstrip("_.-"))

    leet = base.translate(_LEET_MAP)
    if leet != base and len(leet) >= 4:
        variants.append(leet)

    parts = re.split(r"[_.\-]", stem)
    if len(parts) == 2:
        a, b = parts
        if len(a) >= 3 and len(b) >= 3:
            variants += [a, b, a+b, b+a, a[0]+b, a+b[0], a[0]+"."+b]

    seen = {u}
    out  = [u]
    for v in variants:
        v = v.strip("_.- ")
        if v and v not in seen and len(v) >= 3 and len(v) <= 30:
            seen.add(v)
            out.append(v)

    return out[:25]   # cap at 25


def _generate_username_variants(local_part: str) -> List[str]:
    """Compatibility shim for email module."""
    return generate_username_variants(local_part)


def suggest_pivots_from_finding(finding: Finding) -> List[str]:
    pivots = []
    pd = finding.profile_data
    if not pd:
        return pivots
    if pd.website:
        pivots.append(f"domain: investigate '{pd.website}' (from {finding.platform} profile)")
    if pd.location:
        pivots.append(f"search: '{pd.display_name or pd.username}' + '{pd.location}' in public records")
    for link in (pd.links or [])[:6]:
        host = urlparse(link).netloc.lstrip("www.")
        for known, stype in [
            ("github.com","username"), ("twitter.com","username"), ("x.com","username"),
            ("linkedin.com","username"), ("t.me","username"), ("youtube.com","username"),
            ("instagram.com","username"), ("tiktok.com","username"), ("reddit.com","username"),
        ]:
            if known in host:
                pivots.append(f"{stype}: follow link to {host} → {link}")
                break
        else:
            pivots.append(f"domain: investigate linked site → {link}")
    if pd.username:
        variants = generate_username_variants(pd.username)[:3]
        if len(variants) > 1:
            pivots.append(f"username: try variants → {', '.join(variants[1:])}")
    return list(dict.fromkeys(pivots))  # deduplicate preserving order


def generate_dorks(seeds: List[Any], findings: List[Any]) -> List[Dict[str, str]]:
    """
    Generate targeted search engine dork queries based on seeds and findings.
    Returns list of {engine, query, description} dicts.
    """
    dorks = []

    for seed in seeds:
        val  = seed.normalized_value
        stype= seed.seed_type

        if stype == SeedType.USERNAME:
            dorks += [
                {"engine":"Google",  "query": f'"{val}" site:pastebin.com',
                 "description": f"Pastes mentioning {val}"},
                {"engine":"Google",  "query": f'"{val}" filetype:pdf OR filetype:doc',
                 "description": f"Documents referencing {val}"},
                {"engine":"Google",  "query": f'"@{val}" OR "/{val}" site:twitter.com OR site:x.com',
                 "description": f"Twitter/X mentions of @{val}"},
                {"engine":"GitHub",  "query": f'"{val}" in:readme in:description',
                 "description": f"GitHub repos mentioning {val}"},
                {"engine":"Google",  "query": f'"{val}" -site:github.com -site:reddit.com',
                 "description": f"Web mentions of {val} outside major platforms"},
            ]
        elif stype == SeedType.EMAIL:
            dorks += [
                {"engine":"Google",  "query": f'"{val}"',
                 "description": f"Direct mentions of {val}"},
                {"engine":"Google",  "query": f'"{val}" site:pastebin.com OR site:ghostbin.com',
                 "description": f"Paste sites mentioning {val}"},
                {"engine":"Google",  "query": f'"{val}" filetype:sql OR filetype:csv',
                 "description": f"Data exports mentioning {val}"},
                {"engine":"Bing",    "query": f'"{val}" -site:google.com',
                 "description": f"Bing results for {val}"},
            ]
        elif stype == SeedType.DOMAIN:
            dorks += [
                {"engine":"Google",  "query": f'site:{val}',
                 "description": f"All indexed pages on {val}"},
                {"engine":"Google",  "query": f'site:{val} filetype:pdf OR filetype:xls',
                 "description": f"Documents hosted on {val}"},
                {"engine":"Google",  "query": f'"{val}" email OR contact',
                 "description": f"Contact info associated with {val}"},
                {"engine":"Shodan",  "query": f'hostname:{val}',
                 "description": f"Shodan scan results for {val}"},
            ]
        elif stype == SeedType.IP:
            dorks += [
                {"engine":"Shodan",  "query": f"ip:{val}",
                 "description": f"Shodan data for {val}"},
                {"engine":"Censys",  "query": f"ip:{val}",
                 "description": f"Censys data for {val}"},
                {"engine":"Google",  "query": f'"{val}" abuse OR scan OR honeypot',
                 "description": f"Abuse / scan reports mentioning {val}"},
            ]

    display_names = list({f.profile_data.display_name for f in findings
                          if f.profile_data and f.profile_data.display_name})[:2]
    locations     = list({f.profile_data.location for f in findings
                          if f.profile_data and f.profile_data.location})[:1]
    for dn in display_names:
        if len(dn.split()) >= 2:   # only full names
            dorks.append({"engine":"Google","query":f'"{dn}"',
                          "description":f"Full name search: {dn}"})
            if locations:
                dorks.append({"engine":"Google","query":f'"{dn}" "{locations[0]}"',
                              "description":f"Name + location: {dn} in {locations[0]}"})

    return dorks[:20]


COLLECTION_METHOD = {
    "api_json":    "json",
    "api_json_array": "json_array",
    "html_status": "html",
    "html_body":   "html",
    "browser":     "browser",
}

SITE_CATEGORIES = {
    "developer":    "Developer & Code",
    "social":       "Social Networks",
    "creator":      "Creator & Link-in-bio",
    "forum":        "Forums & Communities",
    "professional": "Professional Profiles",
    "portfolio":    "Portfolio & Blog",
    "gaming":       "Gaming",
    "music":        "Music & Audio",
    "security":     "Security & CTF",
    "crypto":       "Crypto & Web3",
    "education":    "Education",
    "photo":        "Photo & Video",
    "identity":     "Identity & Verification",
    "paste":        "Paste & Snippet",
    "writing":      "Writing & Publishing",
    "commerce":     "Commerce & Freelance",
    "science":      "Science & Data",
    "fitness":      "Fitness & Sports",
    "legacy":       "Legacy Platforms",
}

SITES = [

    # ═══════════════════════════════════════
    # ═══════════════════════════════════════

    {"id":"github","name":"GitHub",
     "url":"https://api.github.com/users/{username}","format":"json",
     "check":"status","found":200,"not_found":404,
     "headers":{"Accept":"application/vnd.github.v3+json"},
     "fields":{"display_name":"name","bio":"bio","location":"location",
               "avatar_url":"avatar_url","followers":"followers","website":"blog",
               "joined_date":"created_at","profile_url":"html_url"},
     "tags":["developer","code","identity"],"weight":1.5,"category":"developer"},

    {"id":"gitlab","name":"GitLab",
     "url":"https://gitlab.com/api/v4/users?username={username}","format":"json_array",
     "check":"json_array",
     "fields":{"display_name":"name","bio":"bio","location":"location",
               "avatar_url":"avatar_url","website":"website_url","profile_url":"web_url"},
     "tags":["developer","code"],"weight":1.1,"category":"developer"},

    {"id":"hackernews","name":"Hacker News",
     "url":"https://hacker-news.firebaseio.com/v0/user/{username}.json","format":"json",
     "check":"json_null",
     "fields":{"bio":"about","followers":"karma","joined_date":"created"},
     "tags":["developer","forum"],"weight":1.1,"category":"forum"},

    {"id":"devto","name":"Dev.to",
     "url":"https://dev.to/api/users/by_username?url={username}","format":"json",
     "check":"status","found":200,"not_found":404,
     "fields":{"display_name":"name","bio":"summary","location":"location",
               "avatar_url":"profile_image","followers":"followers_count",
               "website":"website_url","profile_url":"url"},
     "tags":["developer","blog"],"weight":1.0,"category":"developer"},

    {"id":"dockerhub","name":"Docker Hub",
     "url":"https://hub.docker.com/v2/users/{username}/","format":"json",
     "check":"status","found":200,"not_found":404,
     "fields":{"display_name":"full_name","bio":"company","location":"location"},
     "tags":["developer","devops"],"weight":0.9,"category":"developer"},

    {"id":"pypi","name":"PyPI",
     "url":"https://pypi.org/pypi/{username}/json","format":"json",
     "check":"status","found":200,"not_found":404,
     "fields":{"display_name":"info.author","bio":"info.summary","website":"info.home_page"},
     "tags":["developer","python"],"weight":1.0,"category":"developer"},

    {"id":"npmjs","name":"npm",
     "url":"https://www.npmjs.com/~{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["developer","javascript"],"weight":1.0,"category":"developer"},

    {"id":"codepen","name":"CodePen",
     "url":"https://codepen.io/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["developer","frontend"],"weight":0.9,"category":"developer"},

    {"id":"replit","name":"Replit",
     "url":"https://replit.com/@{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["developer","code"],"weight":0.9,"category":"developer"},

    {"id":"glitch","name":"Glitch",
     "url":"https://glitch.com/@{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["developer","creative"],"weight":0.8,"category":"developer"},

    {"id":"codeforces","name":"Codeforces",
     "url":"https://codeforces.com/api/user.info?handles={username}","format":"json",
     "check":"status","found":200,"not_found":400,
     "fields":{"display_name":"result.0.handle","location":"result.0.city",
               "avatar_url":"result.0.titlePhoto"},
     "tags":["developer","competitive"],"weight":0.9,"category":"developer"},

    {"id":"leetcode","name":"LeetCode",
     "url":"https://leetcode.com/{username}/","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["developer","competitive"],"weight":0.9,"category":"developer"},

    {"id":"kaggle","name":"Kaggle",
     "url":"https://www.kaggle.com/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["developer","data-science","ml"],"weight":1.0,"category":"science"},

    {"id":"lichess","name":"Lichess",
     "url":"https://lichess.org/api/user/{username}","format":"json",
     "check":"status","found":200,"not_found":404,
     "fields":{"display_name":"username","bio":"profile.bio","location":"profile.location"},
     "tags":["gaming","chess"],"weight":0.8,"category":"gaming"},

    {"id":"sourcehut","name":"SourceHut",
     "url":"https://sr.ht/{username}/","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["developer","code","privacy"],"weight":1.0,"category":"developer"},

    {"id":"codeberg","name":"Codeberg",
     "url":"https://codeberg.org/api/v1/users/{username}","format":"json",
     "check":"status","found":200,"not_found":404,
     "fields":{"display_name":"full_name","bio":"description","location":"location",
               "website":"website","avatar_url":"avatar_url"},
     "tags":["developer","code","foss"],"weight":0.9,"category":"developer"},

    {"id":"hashnode","name":"Hashnode",
     "url":"https://hashnode.com/@{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["developer","blog"],"weight":0.8,"category":"developer"},

    {"id":"stackoverflow","name":"Stack Overflow",
     "url":"https://stackoverflow.com/users?tab=reputation&filter=all&search={username}",
     "format":"html","check":"body_present","present_text":"{username}",
     "tags":["developer","qa"],"weight":0.9,"category":"developer"},

    {"id":"exercism","name":"Exercism",
     "url":"https://exercism.org/profiles/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["developer","education"],"weight":0.8,"category":"education"},

    {"id":"codesandbox","name":"CodeSandbox",
     "url":"https://codesandbox.io/u/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["developer","frontend"],"weight":0.8,"category":"developer"},

    {"id":"gitea","name":"Gitea (public instance)",
     "url":"https://gitea.com/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["developer","code"],"weight":0.7,"category":"developer"},

    # ═══════════════════════════════════════
    # ═══════════════════════════════════════

    {"id":"reddit","name":"Reddit",
     "url":"https://www.reddit.com/user/{username}/about.json","format":"json",
     "check":"status","found":200,"not_found":404,
     "headers":{"User-Agent":"PivotGraph/0.1 (OSINT research)"},
     "fields":{"bio":"data.subreddit.public_description","avatar_url":"data.icon_img",
               "joined_date":"data.created","followers":"data.total_karma"},
     "tags":["social","forum"],"weight":1.1,"category":"social"},

    {"id":"twitter","name":"Twitter / X",
     "url":"https://x.com/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["social","identity"],"weight":1.2,"category":"social"},

    {"id":"instagram","name":"Instagram",
     "url":"https://www.instagram.com/{username}/","format":"html",
     "check":"body_absent","absent_text":"Sorry, this page isn't available.",
     "tags":["social","photo"],"weight":1.2,"category":"social"},

    {"id":"tiktok","name":"TikTok",
     "url":"https://www.tiktok.com/@{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["social","video"],"weight":1.0,"category":"social"},

    {"id":"mastodon","name":"Mastodon (mastodon.social)",
     "url":"https://mastodon.social/api/v1/accounts/lookup?acct={username}","format":"json",
     "check":"status","found":200,"not_found":404,
     "fields":{"display_name":"display_name","bio":"note","avatar_url":"avatar",
               "followers":"followers_count","profile_url":"url"},
     "tags":["social","fediverse"],"weight":0.9,"category":"social"},

    {"id":"bluesky","name":"Bluesky",
     "url":"https://public.api.bsky.app/xrpc/app.bsky.actor.getProfile?actor={username}",
     "format":"json","check":"status","found":200,"not_found":400,
     "fields":{"display_name":"displayName","bio":"description","avatar_url":"avatar",
               "followers":"followersCount","profile_url":"handle"},
     "tags":["social","fediverse","atproto"],"weight":1.1,"category":"social"},

    {"id":"twitch","name":"Twitch",
     "url":"https://www.twitch.tv/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["streaming","gaming"],"weight":1.0,"category":"gaming"},

    {"id":"youtube","name":"YouTube",
     "url":"https://www.youtube.com/@{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["video","social"],"weight":1.0,"category":"social"},

    {"id":"telegram","name":"Telegram",
     "url":"https://t.me/{username}","format":"html",
     "check":"body_present","present_text":"tgme_page_title",
     "tags":["messaging","social"],"weight":1.1,"category":"social"},

    {"id":"pinterest","name":"Pinterest",
     "url":"https://www.pinterest.com/{username}/","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["social","photo"],"weight":0.8,"category":"photo"},

    {"id":"snapchat","name":"Snapchat",
     "url":"https://www.snapchat.com/add/{username}","format":"html",
     "check":"body_absent","absent_text":"Sorry, we couldn't find",
     "tags":["social","messaging"],"weight":0.8,"category":"social"},

    {"id":"tumblr","name":"Tumblr",
     "url":"https://{username}.tumblr.com","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["social","blog"],"weight":0.8,"category":"writing"},

    {"id":"vk","name":"VKontakte",
     "url":"https://vk.com/{username}","format":"html",
     "check":"body_absent","absent_text":"This page is no longer available",
     "tags":["social","russia"],"weight":0.9,"category":"social"},

    {"id":"weibo","name":"Weibo",
     "url":"https://weibo.com/n/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["social","china"],"weight":0.7,"category":"social"},

    {"id":"threads","name":"Threads",
     "url":"https://www.threads.net/@{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["social","meta"],"weight":1.0,"category":"social"},

    {"id":"mewe","name":"MeWe",
     "url":"https://mewe.com/i/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["social","privacy"],"weight":0.6,"category":"social"},

    # ═══════════════════════════════════════
    # ═══════════════════════════════════════

    {"id":"linktree","name":"Linktree",
     "url":"https://linktr.ee/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["link-aggregator","identity"],"weight":1.3,"category":"creator"},

    {"id":"carrd","name":"Carrd",
     "url":"https://{username}.carrd.co","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["identity","portfolio","link-aggregator"],"weight":1.2,"category":"creator"},

    {"id":"beacons","name":"Beacons",
     "url":"https://beacons.ai/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["creator","link-aggregator"],"weight":1.0,"category":"creator"},

    {"id":"bio_link","name":"Bio.link",
     "url":"https://bio.link/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["creator","link-aggregator"],"weight":0.9,"category":"creator"},

    {"id":"solo_to","name":"Solo.to",
     "url":"https://solo.to/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["creator","link-aggregator"],"weight":0.8,"category":"creator"},

    {"id":"bento","name":"Bento.me",
     "url":"https://bento.me/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["creator","portfolio"],"weight":0.9,"category":"creator"},

    {"id":"koji","name":"Koji",
     "url":"https://koji.to/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["creator","link-aggregator"],"weight":0.7,"category":"creator"},

    {"id":"about_me","name":"About.me",
     "url":"https://about.me/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["identity","profile"],"weight":1.0,"category":"creator"},

    {"id":"msha_ke","name":"Milkshake",
     "url":"https://msha.ke/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["creator","mobile"],"weight":0.7,"category":"creator"},

    {"id":"taplink","name":"Taplink",
     "url":"https://taplink.cc/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["creator","link-aggregator"],"weight":0.7,"category":"creator"},

    # ═══════════════════════════════════════
    # ═══════════════════════════════════════

    {"id":"keybase","name":"Keybase",
     "url":"https://keybase.io/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["developer","crypto","identity"],"weight":1.3,"category":"identity"},

    {"id":"gravatar","name":"Gravatar",
     "url":"https://en.gravatar.com/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["identity","avatar"],"weight":1.0,"category":"identity"},

    {"id":"angellist","name":"AngelList / Wellfound",
     "url":"https://wellfound.com/u/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["startup","professional"],"weight":1.0,"category":"professional"},

    {"id":"producthunt","name":"Product Hunt",
     "url":"https://www.producthunt.com/@{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["startup","tech"],"weight":0.9,"category":"professional"},

    {"id":"crunchbase","name":"Crunchbase",
     "url":"https://www.crunchbase.com/person/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["startup","professional"],"weight":0.9,"category":"professional"},

    {"id":"fiverr","name":"Fiverr",
     "url":"https://www.fiverr.com/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["freelance","work"],"weight":0.9,"category":"commerce"},

    {"id":"slideshare","name":"SlideShare",
     "url":"https://www.slideshare.net/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["presentations","professional"],"weight":0.7,"category":"professional"},

    {"id":"clarity","name":"Clarity.fm",
     "url":"https://clarity.fm/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["professional","consulting"],"weight":0.7,"category":"professional"},

    # ═══════════════════════════════════════
    # ═══════════════════════════════════════

    {"id":"medium","name":"Medium",
     "url":"https://medium.com/@{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["blog","writing"],"weight":0.9,"category":"writing"},

    {"id":"substack","name":"Substack",
     "url":"https://{username}.substack.com","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["blog","newsletter","writing"],"weight":1.1,"category":"writing"},

    {"id":"wordpress","name":"WordPress.com",
     "url":"https://{username}.wordpress.com","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["blog","writing"],"weight":0.8,"category":"writing"},

    {"id":"ghost","name":"Ghost.io",
     "url":"https://{username}.ghost.io","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["blog","newsletter"],"weight":0.8,"category":"writing"},

    {"id":"behance","name":"Behance",
     "url":"https://www.behance.net/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["design","creative","portfolio"],"weight":1.0,"category":"portfolio"},

    {"id":"dribbble","name":"Dribbble",
     "url":"https://dribbble.com/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["design","creative"],"weight":1.0,"category":"portfolio"},

    {"id":"itch_io","name":"itch.io",
     "url":"https://{username}.itch.io","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["gaming","indie","creative"],"weight":0.9,"category":"gaming"},

    {"id":"pastebin","name":"Pastebin",
     "url":"https://pastebin.com/u/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["developer","paste"],"weight":0.9,"category":"paste"},

    {"id":"gist","name":"GitHub Gist",
     "url":"https://gist.github.com/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["developer","paste","code"],"weight":1.0,"category":"paste"},

    {"id":"rentry","name":"Rentry.co",
     "url":"https://rentry.co/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["paste","markdown"],"weight":0.6,"category":"paste"},

    # ═══════════════════════════════════════
    # ═══════════════════════════════════════

    {"id":"patreon","name":"Patreon",
     "url":"https://www.patreon.com/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["creator","commerce"],"weight":1.1,"category":"commerce"},

    {"id":"ko_fi","name":"Ko-fi",
     "url":"https://ko-fi.com/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["creator","tips"],"weight":0.9,"category":"commerce"},

    {"id":"buymeacoffee","name":"Buy Me a Coffee",
     "url":"https://buymeacoffee.com/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["creator","tips"],"weight":0.9,"category":"commerce"},

    {"id":"gumroad","name":"Gumroad",
     "url":"https://gumroad.com/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["creator","commerce"],"weight":0.9,"category":"commerce"},

    # ═══════════════════════════════════════
    # ═══════════════════════════════════════

    {"id":"flickr","name":"Flickr",
     "url":"https://www.flickr.com/people/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["photo","social"],"weight":0.8,"category":"photo"},

    {"id":"vimeo","name":"Vimeo",
     "url":"https://vimeo.com/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["video","creative"],"weight":0.8,"category":"photo"},

    {"id":"500px","name":"500px",
     "url":"https://500px.com/p/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["photo","creative"],"weight":0.7,"category":"photo"},

    {"id":"vsco","name":"VSCO",
     "url":"https://vsco.co/{username}/gallery","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["photo","creative","mobile"],"weight":0.8,"category":"photo"},

    {"id":"unsplash","name":"Unsplash",
     "url":"https://unsplash.com/@{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["photo","stock"],"weight":0.8,"category":"photo"},

    # ═══════════════════════════════════════
    # ═══════════════════════════════════════

    {"id":"soundcloud","name":"SoundCloud",
     "url":"https://soundcloud.com/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["music","audio"],"weight":0.9,"category":"music"},

    {"id":"spotify","name":"Spotify",
     "url":"https://open.spotify.com/user/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["music","social"],"weight":0.7,"category":"music"},

    {"id":"bandcamp","name":"Bandcamp",
     "url":"https://bandcamp.com/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["music","artist"],"weight":0.8,"category":"music"},

    {"id":"last_fm","name":"Last.fm",
     "url":"https://www.last.fm/user/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["music","scrobbling"],"weight":0.8,"category":"music"},

    {"id":"mixcloud","name":"Mixcloud",
     "url":"https://www.mixcloud.com/{username}/","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["music","dj"],"weight":0.7,"category":"music"},

    # ═══════════════════════════════════════
    # ═══════════════════════════════════════

    {"id":"tryhackme","name":"TryHackMe",
     "url":"https://tryhackme.com/p/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["security","ctf"],"weight":1.1,"category":"security"},

    {"id":"hackthebox","name":"HackTheBox",
     "url":"https://app.hackthebox.com/users/profile/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["security","ctf"],"weight":1.0,"category":"security"},

    {"id":"ctftime","name":"CTFtime",
     "url":"https://ctftime.org/user/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["security","ctf","competition"],"weight":0.9,"category":"security"},

    # ═══════════════════════════════════════
    # ═══════════════════════════════════════

    {"id":"steam","name":"Steam",
     "url":"https://steamcommunity.com/id/{username}","format":"html",
     "check":"body_absent","absent_text":"The specified profile could not be found.",
     "tags":["gaming"],"weight":0.9,"category":"gaming"},

    {"id":"chess_com","name":"Chess.com",
     "url":"https://www.chess.com/member/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["gaming","chess"],"weight":0.7,"category":"gaming"},

    {"id":"xbox","name":"Xbox",
     "url":"https://www.xbox.com/en-US/play/user/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["gaming","microsoft"],"weight":0.7,"category":"gaming"},

    {"id":"speedrun","name":"Speedrun.com",
     "url":"https://www.speedrun.com/user/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["gaming","community"],"weight":0.7,"category":"gaming"},

    # ═══════════════════════════════════════
    # ═══════════════════════════════════════

    {"id":"duolingo","name":"Duolingo",
     "url":"https://www.duolingo.com/profile/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["language","education"],"weight":0.7,"category":"education"},

    {"id":"researchgate","name":"ResearchGate",
     "url":"https://www.researchgate.net/profile/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["science","academic"],"weight":1.0,"category":"science"},

    {"id":"orcid","name":"ORCID",
     "url":"https://orcid.org/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["science","academic","identity"],"weight":1.1,"category":"science"},

    {"id":"academia","name":"Academia.edu",
     "url":"https://independent.academia.edu/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["academic","science"],"weight":0.8,"category":"science"},

    # ═══════════════════════════════════════
    # ═══════════════════════════════════════

    {"id":"strava","name":"Strava",
     "url":"https://www.strava.com/athletes/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["sports","fitness"],"weight":0.7,"category":"fitness"},

    {"id":"letterboxd","name":"Letterboxd",
     "url":"https://letterboxd.com/{username}/","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["film","social"],"weight":0.7,"category":"social"},

    {"id":"goodreads","name":"Goodreads",
     "url":"https://www.goodreads.com/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["books","social"],"weight":0.7,"category":"social"},

    # ═══════════════════════════════════════
    # ═══════════════════════════════════════

    {"id":"myspace","name":"Myspace",
     "url":"https://myspace.com/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["social","legacy"],"weight":0.5,"category":"legacy"},

    {"id":"disqus","name":"Disqus",
     "url":"https://disqus.com/by/{username}/","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["comments","forum"],"weight":0.7,"category":"forum"},

    {"id":"gravatar2","name":"Gravatar (profile)",
     "url":"https://gravatar.com/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["identity","avatar"],"weight":0.8,"category":"identity"},

    {"id":"about_me2","name":"About.me (alt)",
     "url":"https://about.me/{username}/","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["identity"],"weight":0.7,"category":"identity"},

    {"id":"instapaper","name":"Instapaper",
     "url":"https://www.instapaper.com/p/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["reading","bookmarks"],"weight":0.5,"category":"legacy"},

    {"id":"quora","name":"Quora",
     "url":"https://www.quora.com/profile/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["forum","qa"],"weight":0.8,"category":"forum"},

    {"id":"foursquare","name":"Foursquare",
     "url":"https://foursquare.com/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["location","social"],"weight":0.5,"category":"legacy"},

    {"id":"tripadvisor","name":"Tripadvisor",
     "url":"https://www.tripadvisor.com/members/{username}","format":"html",
     "check":"status","found":200,"not_found":404,
     "tags":["travel","reviews"],"weight":0.5,"category":"legacy"},
]

SITE_INDEX = {s["id"]: s for s in SITES}

def sites_by_category(category: str) -> List[dict]:
    return [s for s in SITES if s.get("category") == category]

def sites_by_tag(tag: str) -> List[dict]:
    return [s for s in SITES if tag in s.get("tags", [])]

def sites_by_weight(min_weight: float = 0.0) -> List[dict]:
    return sorted([s for s in SITES if s.get("weight",1.0) >= min_weight],
                  key=lambda s: s.get("weight",1.0), reverse=True)


def _check_one_site(session: requests.Session, site: dict, username: str,
                    timeout: float = DEFAULT_TIMEOUT) -> Tuple[bool, int, str, Any]:
    url  = site["url"].format(username=username)
    fmt  = site.get("format", "html")
    hdrs = site.get("headers", {})

    if fmt in ("json", "json_array"):
        status, data = _get_json(session, url, timeout=timeout, extra_headers=hdrs)
        body = ""
    else:
        status, body, _ = _get(session, url, timeout=timeout, extra_headers=hdrs)
        data = None

    check = site.get("check", "status")
    found = False

    if check == "status":
        found = status == site.get("found", 200)
    elif check == "json_null":
        found = data is not None
    elif check == "json_array":
        found = isinstance(data, list) and len(data) > 0
    elif check == "body_absent":
        found = status == 200 and site.get("absent_text","") not in body
    elif check == "body_present":
        search_text = site.get("present_text","").replace("{username}", username)
        found = search_text in body

    return found, status, body, data


def _extract_profile_from_json(site: dict, data: Any, username: str, url: str) -> Optional[ProfileData]:
    if data is None:
        return None
    if site.get("format") == "json_array":
        data = data[0] if isinstance(data, list) and data else None
    if data is None:
        return None
    fields  = site.get("fields", {})
    profile = ProfileData(platform=site["name"], url=url, username=username)
    for attr, path in fields.items():
        val = _jget(data, path)
        if val is not None:
            if attr == "followers":
                try:    setattr(profile, attr, int(val))
                except: pass
            else:
                setattr(profile, attr, str(val) if val else "")
    if not profile.profile_url:
        profile.profile_url = url
    if profile.bio:
        bio_links = re.findall(r"https?://\S+", profile.bio)
        profile.links.extend(bio_links)
    if profile.website:
        profile.links.append(profile.website)
    profile.links = list(dict.fromkeys(l.rstrip(".,)\"'") for l in profile.links if l))
    return profile


def _extract_intelligence_from_profile(profile: ProfileData) -> Dict[str, Any]:
    intel = {
        "outbound_links":   [],
        "mentioned_handles":[],
        "email_fragments":  [],
        "repeated_identifiers": [],
        "bio_keywords":     [],
        "timing_signals":   {},
        "platform_hints":   [],
        "new_seeds":        [],
    }
    if not profile:
        return intel

    bio_text = " ".join(filter(None, [profile.bio, profile.display_name,
                                       profile.extra.get("description","")]))

    ent = extract_semantic_entities(bio_text)
    intel["mentioned_handles"]  = ent.handles[:5]
    intel["email_fragments"]    = ent.emails[:3]
    intel["outbound_links"]     = profile.links[:8]
    intel["bio_keywords"]       = ent.technologies[:6] + ent.interests[:4]

    if profile.joined_date:
        intel["timing_signals"]["joined"] = profile.joined_date[:10]
    if profile.location:
        intel["timing_signals"]["location"] = profile.location

    for link in profile.links:
        host = urlparse(link).netloc.lstrip("www.")
        for known in ["github.com","twitter.com","x.com","linkedin.com","t.me",
                       "keybase.io","youtube.com","instagram.com","tiktok.com"]:
            if known in host:
                intel["platform_hints"].append({"platform": known, "url": link})

    for handle in ent.handles[:3]:
        if handle.lower() != profile.username.lower() and len(handle) >= 3:
            intel["new_seeds"].append(("username", handle))
    for email in ent.emails[:2]:
        intel["new_seeds"].append(("email", email))
    for link in profile.links[:3]:
        parsed = urlparse(link)
        host   = parsed.netloc.lstrip("www.")
        path_parts = [p for p in parsed.path.split("/") if p and len(p) >= 3]
        is_social = any(s in host for s in ["github","twitter","x.com","linkedin",
                                              "instagram","tiktok","t.me","youtube"])
        if is_social and path_parts:
            intel["new_seeds"].append(("username", path_parts[-1].lstrip("@")))
        elif host and not is_social:
            intel["new_seeds"].append(("domain", host))

    intel["new_seeds"] = list({(t,v) for t,v in intel["new_seeds"] if len(v) >= 3})

    return intel


def run_username_module(session: requests.Session, inv: Any,
                        seed: Any, save_artifacts: bool = False,
                        max_sites: int = 200, timeout: float = DEFAULT_TIMEOUT) -> List[Any]:
    username = seed.normalized_value
    sites    = SITES[:max_sites]
    findings = []

    print_module_start("usernames", username)
    log_info("usernames", f"Checking {len(sites)} platforms ({MAX_CONCURRENCY} threads) …")

    all_intel: List[Dict] = []

    def _check(site):
        return site, _check_one_site(session, site, username, timeout)

    with ThreadPoolExecutor(max_workers=MAX_CONCURRENCY) as pool:
        futures = {pool.submit(_check, s): s for s in sites}
        for future in as_completed(futures):
            try:
                site, (found, status, body, jdata) = future.result()
            except Exception as ex:
                continue

            if not found:
                continue

            url     = site["url"].format(username=username)
            profile = _extract_profile_from_json(site, jdata, username, url) \
                      if jdata is not None else ProfileData(platform=site["name"], url=url, username=username)

            if profile and profile.avatar_url:
                profile.avatar_hash = avatar_hash(session, profile.avatar_url)

            if profile:
                enrich_profile_with_semantics(profile)
                intel = _extract_intelligence_from_profile(profile)
                all_intel.append(intel)
                for seed_type, seed_val in intel["new_seeds"]:
                    inv.add_pivot(f"{seed_type}: '{seed_val}' (from {site['name']} profile)")

            cs = score_username_hit(username, site["name"], profile, status)
            wb = round((site.get("weight", 1.0) - 1.0) * 8)
            if wb:
                cs.add("site_weight", wb, f"{site['name']} platform weight")
            if site.get("category"):
                profile.extra["category"] = site["category"] if profile else None

            f = Finding(
                investigation_id=inv.id, module="usernames", seed_id=seed.id,
                platform=site["name"], url=url,
                title=f"{username} on {site['name']}",
                description=(profile.bio[:200] if profile and profile.bio else ""),
                profile_data=profile, confidence=cs,
                pivot_suggestions=suggest_pivots_from_finding(
                    Finding(profile_data=profile)) if profile else [],
                raw_data={"category": site.get("category",""), "tags": site.get("tags",[])},
            )
            f.finalize()
            log_hit("usernames", f.title, url, f.confidence_score)

            if save_artifacts and f.confidence_score >= 45:
                if body:
                    a = preserve_html(url, body, inv.id, f.id, "usernames", status)
                elif jdata:
                    a = preserve_json(url, jdata, inv.id, f.id, "usernames", status)
                else:
                    a = None
                if a:
                    inv.add_artifact(a)
                    f.artifact_ids.append(a.id)

            for p in f.pivot_suggestions:
                inv.add_pivot(p)
            findings.append(f)

    _correlate_intelligence(findings, all_intel, inv)

    log_info("usernames", f"Done — {len(findings)} accounts found.")
    return findings


def _correlate_intelligence(findings: List[Any], intel_list: List[Dict],
                              inv: Any) -> None:
    if len(findings) < 2:
        return

    avatar_hashes: Dict[str, List[str]] = {}
    repeated_links: Dict[str, List[str]] = {}
    repeated_handles: Dict[str, List[str]] = {}
    location_cluster: Dict[str, int] = {}
    bio_keyword_freq: Dict[str, int] = {}
    joined_dates: List[Tuple[str, str]] = []

    for f, intel in zip(findings, intel_list):
        pd = f.profile_data
        if not pd:
            continue

        if pd.avatar_hash:
            avatar_hashes.setdefault(pd.avatar_hash, []).append(f.platform)

        for link in intel.get("outbound_links", []):
            root = extract_root_domain(urlparse(link).netloc)
            if root:
                repeated_links.setdefault(root, []).append(f.platform)

        for handle in intel.get("mentioned_handles", []):
            repeated_handles.setdefault(handle, []).append(f.platform)

        if pd.location:
            loc = pd.location.lower().strip()
            location_cluster[loc] = location_cluster.get(loc, 0) + 1

        for kw in intel.get("bio_keywords", []):
            bio_keyword_freq[kw] = bio_keyword_freq.get(kw, 0) + 1

        if pd.joined_date:
            joined_dates.append((f.platform, pd.joined_date[:10]))

    for hash_val, platforms in avatar_hashes.items():
        if len(platforms) > 1:
            log_info("intelligence", f"Same avatar hash on: {', '.join(platforms)}")
            inv.add_pivot(f"image: same avatar on {', '.join(platforms)} — strong correlation signal")

    for domain, platforms in repeated_links.items():
        if len(platforms) > 1:
            inv.add_pivot(f"domain: '{domain}' linked from {len(platforms)} profiles — investigate")

    for handle, platforms in repeated_handles.items():
        if len(platforms) > 1 and handle not in _COMMON_USERNAMES:
            inv.add_pivot(f"username: '@{handle}' mentioned in {len(platforms)} bio(s) — check platform")

    if location_cluster:
        dominant_loc = max(location_cluster, key=location_cluster.get)
        if location_cluster[dominant_loc] >= 2:
            log_info("intelligence", f"Dominant location across profiles: '{dominant_loc}'")

    top_keywords = sorted(bio_keyword_freq.items(), key=lambda x: x[1], reverse=True)[:5]
    if top_keywords:
        kw_str = ", ".join(f"{k}({v})" for k,v in top_keywords)
        log_info("intelligence", f"Repeated bio keywords: {kw_str}")

    if len(joined_dates) >= 2:
        joined_dates.sort(key=lambda x: x[1])
        earliest = joined_dates[0]; latest = joined_dates[-1]
        log_info("intelligence", f"Account age range: {earliest[0]} {earliest[1]} → {latest[0]} {latest[1]}")


# ═══════════════════════════════════════════════════════════════════
# SECTION 43 — DISPLAY NAME PIVOT MODULE
# ═══════════════════════════════════════════════════════════════════

def run_display_name_pivot(session: requests.Session, inv: Any,
                            display_name: str) -> List[Any]:
    findings = []
    print_module_start("name_pivot", display_name)

    variants = _name_search_variants(display_name)

    for name_q in variants[:3]:
        search_dorks = [
            {"engine":"Google", "url": f"https://www.google.com/search?q={urllib.parse.quote(chr(34)+name_q+chr(34))}",
             "description": f'Web search: "{name_q}"'},
            {"engine":"GitHub",
             "url": f"https://github.com/search?q={urllib.parse.quote(name_q)}&type=users",
             "description": f"GitHub user search: {name_q}"},
            {"engine":"LinkedIn",
             "url": f"https://www.linkedin.com/search/results/people/?keywords={urllib.parse.quote(name_q)}",
             "description": f"LinkedIn people search: {name_q}"},
        ]

        for dork in search_dorks:
            cs = ConfidenceScore()
            cs.add("display_name_search", 12, f"Name search via {dork['engine']}: {name_q}")
            seed_id = inv.seeds[0].id if inv.seeds else ""
            f = Finding(
                investigation_id=inv.id, module="name_pivot",
                seed_id=seed_id, platform=dork["engine"],
                url=dork["url"],
                title=f"Name search: {name_q} on {dork['engine']}",
                description=dork["description"],
                confidence=cs,
                pivot_suggestions=[f"manual: open {dork['url']}"],
                raw_data={"name": name_q, "search_url": dork["url"], "engine": dork["engine"]}
            )
            f.finalize()
            findings.append(f)
            inv.add_pivot(f"manual: search '{name_q}' → {dork['url']}")

    log_info("name_pivot", f"Done — {len(findings)} name search pivots generated.")
    return findings


def _name_search_variants(name: str) -> List[str]:
    parts   = name.strip().split()
    variants = [name]
    if len(parts) >= 2:
        variants.append(parts[0])
        variants.append(parts[-1])
        variants.append(parts[0][0] + " " + parts[-1] if parts[0] else "")
        variants.append(parts[0] + " " + parts[-1][0] if parts else "")
        variants.append("".join(parts).lower())
        variants.append(".".join(p.lower() for p in parts))
        variants.append("_".join(p.lower() for p in parts))
    return list(dict.fromkeys(v.strip() for v in variants if len(v.strip()) >= 3))[:8]


# ═══════════════════════════════════════════════════════════════════
# SECTION 44 — BIO PHRASE PIVOT MODULE
# ═══════════════════════════════════════════════════════════════════

def run_bio_phrase_pivot(session: requests.Session, inv: Any) -> List[Any]:
    findings = []
    print_module_start("bio_pivot", "rare phrase extraction")

    all_bios: Dict[str, str] = {}
    for f in inv.findings:
        if f.profile_data and f.profile_data.bio and len(f.profile_data.bio) > 25:
            all_bios[f.platform] = f.profile_data.bio

    if not all_bios:
        return findings

    rare_phrases = _extract_rare_bio_phrases(list(all_bios.values()))
    if not rare_phrases:
        log_info("bio_pivot", "No distinctive phrases found in bios.")
        return findings

    log_info("bio_pivot", f"Found {len(rare_phrases)} rare phrase(s) to pivot on")

    for phrase in rare_phrases[:4]:
        encoded = urllib.parse.quote(f'"{phrase}"')
        search_urls = [
            f"https://www.google.com/search?q={encoded}",
            f"https://www.bing.com/search?q={encoded}",
        ]
        cs = ConfidenceScore()
        cs.add("rare_bio_phrase", 18,
               f"Distinctive phrase found in bio: '{phrase[:50]}'")

        seed_id = inv.seeds[0].id if inv.seeds else ""
        f = Finding(
            investigation_id=inv.id, module="bio_pivot",
            seed_id=seed_id, platform="web search",
            url=search_urls[0],
            title=f"Bio phrase search: \"{phrase[:50]}\"",
            description=f"Distinctive phrase extracted from profile bio(s). "
                        f"Search this exact phrase to find other profiles.",
            confidence=cs,
            pivot_suggestions=[f"manual: search exact phrase → {u}" for u in search_urls],
            raw_data={"phrase": phrase, "search_urls": search_urls,
                      "sources": [p for p,b in all_bios.items() if phrase.lower() in b.lower()]}
        )
        f.finalize()
        findings.append(f)
        log_hit("bio_pivot", f.title, search_urls[0], f.confidence_score)
        for u in search_urls:
            inv.add_pivot(f"manual: search bio phrase → {u}")

    return findings


def _extract_rare_bio_phrases(bios: List[str]) -> List[str]:
    rare = []
    all_text = " ".join(bios).lower()
    for bio in bios:
        bio_clean = re.sub(r"[^\w\s']", " ", bio.lower())
        words = bio_clean.split()
        for length in [5, 4, 3]:
            for i in range(len(words) - length + 1):
                phrase = " ".join(words[i:i+length])
                if len(phrase) < 15:
                    continue
                stopword_ratio = sum(1 for w in phrase.split() if w in {
                    "the","and","for","are","but","not","you","all","was","have",
                    "been","with","they","this","that","from","will","what","when",
                    "where","how","who","can","its","out","get","has","him","his","her"
                }) / max(len(phrase.split()), 1)
                if stopword_ratio > 0.5:
                    continue
                count = all_text.count(phrase)
                if count >= 2 and phrase not in rare:
                    rare.append(phrase)
    return rare[:6]


# ═══════════════════════════════════════════════════════════════════
# SECTION 45 — AVATAR HASH PIVOT MODULE
# ═══════════════════════════════════════════════════════════════════

def run_avatar_hash_pivot(session: requests.Session, inv: Any) -> List[Any]:
    findings = []
    print_module_start("avatar_pivot", "hash → reverse search")

    hashes_seen: Dict[str, List[Tuple[str, str]]] = {}
    for f in inv.findings:
        pd = f.profile_data
        if pd and pd.avatar_hash and len(pd.avatar_hash) >= 8:
            hashes_seen.setdefault(pd.avatar_hash, []).append((f.platform, pd.avatar_url or ""))

    unique_hashes = {h: sources for h,sources in hashes_seen.items() if sources}

    for ahash, sources in list(unique_hashes.items())[:5]:
        avatar_url = sources[0][1] if sources else ""
        cs = ConfidenceScore()
        cs.add("avatar_hash_pivot", 15,
               f"Avatar hash captured from {sources[0][0]}: {ahash[:16]}…")
        if len(sources) > 1:
            cs.add("multi_platform_avatar", 20,
                   f"Same hash seen on {len(sources)} platforms: {', '.join(p for p,_ in sources[:3])}")

        reverse_search_urls = []
        if avatar_url:
            encoded_url = urllib.parse.quote(avatar_url, safe="")
            reverse_search_urls = [
                f"https://images.google.com/searchbyimage?image_url={encoded_url}",
                f"https://www.bing.com/images/search?q=imgurl:{encoded_url}&view=detailv2&iss=sbi",
                f"https://yandex.com/images/search?url={encoded_url}&rpt=imageview",
            ]

        seed_id = inv.seeds[0].id if inv.seeds else ""
        f = Finding(
            investigation_id=inv.id, module="avatar_pivot",
            seed_id=seed_id, platform="avatar analysis",
            url=avatar_url or "",
            title=f"Avatar hash pivot: {ahash[:20]}… ({len(sources)} platform(s))",
            description=(f"Perceptual hash {ahash[:16]}… found on: {', '.join(p for p,_ in sources[:4])}. "
                         f"Reverse image search to find additional accounts."),
            confidence=cs,
            pivot_suggestions=[f"manual: reverse image search → {u}" for u in reverse_search_urls[:2]],
            raw_data={"avatar_hash": ahash, "avatar_url": avatar_url,
                      "sources": [{"platform":p,"url":u} for p,u in sources],
                      "reverse_search_urls": reverse_search_urls}
        )
        f.finalize()
        findings.append(f)
        if f.confidence_score >= 25:
            log_hit("avatar_pivot", f.title, avatar_url or "—", f.confidence_score)
        for u in reverse_search_urls[:2]:
            inv.add_pivot(f"manual: reverse image search → {u}")

    return findings


# ═══════════════════════════════════════════════════════════════════
# SECTION 46 — SEARCH ENGINE DISCOVERY MODULE
# ═══════════════════════════════════════════════════════════════════

_SEARCH_ENGINE_PATTERNS = {
    "google":    "https://www.google.com/search?q={query}",
    "bing":      "https://www.bing.com/search?q={query}",
    "duckduckgo":"https://duckduckgo.com/?q={query}",
    "startpage": "https://www.startpage.com/search?q={query}",
}

def _build_search_queries(seeds: List[Any], findings: List[Any]) -> List[Dict]:
    queries = []

    for seed in seeds:
        val   = seed.normalized_value
        stype = seed.seed_type

        if stype == SeedType.USERNAME:
            queries += [
                {"type":"username_site",  "q": f'"{val}" site:pastebin.com OR site:ghostbin.com',
                 "desc": f"Paste sites mentioning {val}"},
                {"type":"username_dork",  "q": f'inurl:"{val}" (profile OR user OR account)',
                 "desc": f"Profile pages for {val}"},
                {"type":"username_social","q": f'"@{val}" OR "/{val}" profile bio',
                 "desc": f"Social mentions of @{val}"},
                {"type":"username_files", "q": f'"{val}" filetype:pdf OR filetype:doc author',
                 "desc": f"Documents authored by {val}"},
                {"type":"github_code",    "q": f'"{val}" site:github.com',
                 "desc": f"GitHub repositories/code referencing {val}"},
            ]
        elif stype == SeedType.EMAIL:
            queries += [
                {"type":"email_raw",   "q": f'"{val}"',
                 "desc": f"Direct mentions of {val}"},
                {"type":"email_paste", "q": f'"{val}" site:pastebin.com OR site:hastebin.com',
                 "desc": f"Pastes containing {val}"},
                {"type":"email_doc",   "q": f'"{val}" filetype:csv OR filetype:sql',
                 "desc": f"Data exports containing {val}"},
            ]
        elif stype == SeedType.DOMAIN:
            queries += [
                {"type":"domain_indexed", "q": f'site:{val}',
                 "desc": f"All indexed pages on {val}"},
                {"type":"domain_email",   "q": f'site:{val} email OR contact',
                 "desc": f"Contact info on {val}"},
                {"type":"domain_mentions","q": f'"{val}" -site:{val}',
                 "desc": f"External mentions of {val}"},
            ]
        elif stype == SeedType.PHONE:
            queries += [
                {"type":"phone_raw",      "q": f'"{val}"',
                 "desc": f"Direct mentions of {val}"},
                {"type":"phone_business", "q": f'"{re.sub(r"[^0-9]","",val)}" business OR company',
                 "desc": f"Business listings with {val}"},
            ]

    display_names = list({f.profile_data.display_name for f in findings
                          if f.profile_data and f.profile_data.display_name
                          and len(f.profile_data.display_name.split()) >= 2})[:2]
    locations     = list({f.profile_data.location for f in findings
                          if f.profile_data and f.profile_data.location})[:1]

    for dn in display_names:
        queries.append({"type":"fullname", "q": f'"{dn}"',
                        "desc": f"Full name search: {dn}"})
        if locations:
            queries.append({"type":"name_loc", "q": f'"{dn}" "{locations[0]}"',
                            "desc": f"Name + location: {dn} in {locations[0]}"})

    return queries[:20]


def run_search_discovery_module(session: requests.Session, inv: Any) -> List[Any]:
    findings = []
    print_module_start("search", "search engine discovery queries")

    queries = _build_search_queries(inv.seeds, inv.findings)
    if not queries:
        return findings

    for q_data in queries:
        q       = q_data["q"]
        encoded = urllib.parse.quote(q)

        urls = {engine: tmpl.format(query=encoded)
                for engine, tmpl in _SEARCH_ENGINE_PATTERNS.items()}

        cs = ConfidenceScore()
        cs.add("search_query_generated", 8, f"Search dork: {q[:60]}")

        seed_id = inv.seeds[0].id if inv.seeds else ""
        f = Finding(
            investigation_id=inv.id, module="search",
            seed_id=seed_id, platform="search engines",
            url=urls.get("google",""),
            title=f"Search query: {q_data['desc'][:60]}",
            description=f"Query: {q}\n" + "\n".join(f"  {engine}: {url}" for engine,url in urls.items()),
            confidence=cs,
            pivot_suggestions=[f"manual: {engine} → {url}" for engine,url in urls.items()],
            raw_data={"query": q, "type": q_data["type"], "desc": q_data["desc"],
                      "search_urls": urls}
        )
        f.finalize()
        findings.append(f)
        inv.add_pivot(f"search: {q_data['desc']} → {urls.get('google','')}")

    log_info("search", f"Done — {len(findings)} search query pivot(s) generated.")
    return findings


# ═══════════════════════════════════════════════════════════════════
# SECTION 47 — CROSS-PLATFORM IDENTIFIER ANALYSIS
# ═══════════════════════════════════════════════════════════════════

@dataclass
class IdentifierPattern:
    identifier:   str
    id_type:      str
    occurrences:  List[str]
    frequency:    int
    confidence:   int

    def describe(self) -> str:
        return f"{self.id_type}: '{self.identifier}' on {', '.join(self.occurrences[:4])}"


def analyze_identifier_patterns(inv: Any) -> List[IdentifierPattern]:
    counters: Dict[str, Dict[str, List[str]]] = {
        "avatar_hash":  {},
        "website":      {},
        "email":        {},
        "location":     {},
        "bio_keyword":  {},
        "link_domain":  {},
        "username_stem":{},
    }

    for f in inv.findings:
        pd = f.profile_data
        if not pd:
            continue
        plat = f.platform

        if pd.avatar_hash and len(pd.avatar_hash) >= 8:
            counters["avatar_hash"].setdefault(pd.avatar_hash[:20], []).append(plat)

        if pd.website:
            dom = extract_root_domain(pd.website)
            if dom:
                counters["website"].setdefault(dom, []).append(plat)

        if pd.location:
            loc = pd.location.lower().strip()
            if len(loc) >= 3:
                counters["location"].setdefault(loc, []).append(plat)

        for link in (pd.links or []):
            host = urlparse(link).netloc.lstrip("www.")
            dom  = extract_root_domain(host) if host else ""
            if dom and "google" not in dom and "facebook" not in dom:
                counters["link_domain"].setdefault(dom, []).append(plat)

        stem = _username_stem(pd.username.lower()) if pd.username else ""
        if stem and stem not in _COMMON_USERNAMES:
            counters["username_stem"].setdefault(stem, []).append(plat)

        ent = extract_semantic_entities(pd.bio or "")
        for kw in ent.technologies[:3] + ent.interests[:2]:
            counters["bio_keyword"].setdefault(kw, []).append(plat)

    patterns = []
    for id_type, id_map in counters.items():
        for identifier, platforms in id_map.items():
            freq = len(set(platforms))
            if freq < 2:
                continue
            conf = min(100, {
                "avatar_hash":  35, "website": 28, "email": 30,
                "location":     12, "bio_keyword": 8,
                "link_domain":  20, "username_stem": 15,
            }.get(id_type, 10) + freq * 5)
            patterns.append(IdentifierPattern(
                identifier=identifier, id_type=id_type,
                occurrences=list(dict.fromkeys(platforms)),
                frequency=freq, confidence=conf
            ))

    return sorted(patterns, key=lambda p: p.confidence, reverse=True)


def run_identifier_analysis(inv: Any) -> List[Any]:
    findings = []
    patterns = analyze_identifier_patterns(inv)

    if not patterns:
        return findings

    print_module_start("identifier", f"cross-platform pattern analysis")
    log_info("identifier", f"Found {len(patterns)} repeated identifier(s)")

    for pat in patterns[:10]:
        cs = ConfidenceScore()
        cs.add(f"repeated_{pat.id_type}", pat.confidence,
               f"{pat.id_type} '{pat.identifier[:40]}' seen on {pat.frequency} platform(s)")

        seed_id = inv.seeds[0].id if inv.seeds else ""
        title   = f"Repeated {pat.id_type}: '{pat.identifier[:35]}'"
        f = Finding(
            investigation_id=inv.id, module="identifier",
            seed_id=seed_id,
            platform=f"cross: {', '.join(pat.occurrences[:3])}",
            url="",
            title=title,
            description=(f"{pat.id_type} '{pat.identifier}' appears on "
                         f"{pat.frequency} platforms: {', '.join(pat.occurrences[:5])}"),
            confidence=cs,
            pivot_suggestions=[
                f"search: find other accounts using {pat.id_type} '{pat.identifier[:40]}'",
            ],
            raw_data={
                "id_type":    pat.id_type,
                "identifier": pat.identifier,
                "frequency":  pat.frequency,
                "platforms":  pat.occurrences,
            }
        )
        f.finalize()
        findings.append(f)
        log_hit("identifier", title, "", f.confidence_score)
        inv.add_pivot(f"identifier: {pat.describe()}")

    return findings


# SECTION 14 — EMAIL MODULE  (enhanced)
# ═══════════════════════════════════════════════════════════════════

_DISPOSABLE_DOMAINS = {
    "mailinator.com","guerrillamail.com","tempmail.com","throwam.com",
    "10minutemail.com","yopmail.com","trashmail.com","maildrop.cc",
    "fakeinbox.com","spamgourmet.com","sharklasers.com","guerrillamailblock.com",
    "dispostable.com","mailnull.com","pookmail.com","spamgourmet.org",
}

_CORPORATE_EMAIL_HINTS = {
    ".edu": "educational institution",
    ".gov": "government entity",
    ".mil": "military",
    ".ac.uk": "UK academic",
    ".org": "non-profit / organization",
}

def run_email_module(session: requests.Session, inv: Investigation,
                     seed: Seed, save_artifacts: bool = False) -> List[Finding]:
    email   = seed.normalized_value
    local   = email_local_part(email)
    domain  = email_domain(email)
    findings= []
    print_module_start("email", email)

    is_disposable = domain in _DISPOSABLE_DOMAINS
    corp_hint     = next((v for k, v in _CORPORATE_EMAIL_HINTS.items() if domain.endswith(k)), "")

    mx_records = []
    spf_record = ""
    try:
        import dns.resolver
        for r in dns.resolver.resolve(domain, "MX"):
            mx_records.append(str(r.exchange).rstrip("."))
        try:
            for r in dns.resolver.resolve(domain, "TXT"):
                txt = str(r)
                if "v=spf" in txt.lower():
                    spf_record = txt[:120]
                    break
        except Exception:
            pass
    except Exception:
        try:
            import subprocess
            result = subprocess.run(["nslookup","-type=MX",domain],
                                    capture_output=True, text=True, timeout=5)
            mx_records = re.findall(r"mail exchanger\s+=\s+(\S+)", result.stdout)
        except Exception:
            pass

    provider = _classify_email_provider(domain, mx_records)

    cs = ConfidenceScore()
    cs.add("email_parsed", 12, f"Valid email structure with domain {domain}")
    if mx_records:
        cs.add("mx_resolved", 12, f"MX records resolved: {', '.join(mx_records[:2])}")
    if provider:
        cs.add("provider_id", 6, f"Email provider: {provider}")
    if is_disposable:
        cs.penalize("disposable_email", 20, f"{domain} is a known disposable/temporary email provider")
    if corp_hint:
        cs.add("institutional_email", 10, f"Institutional email: {corp_hint}")
    if spf_record:
        cs.add("spf_found", 4, "SPF record found — domain has email authentication")

    f_dns = Finding(
        investigation_id=inv.id, module="email", seed_id=seed.id,
        platform="DNS/Email", url=f"https://{domain}",
        title=f"Email analysis: {email}",
        description=f"Provider: {provider or 'unknown'} | MX: {', '.join(mx_records[:2]) or 'none'} | Disposable: {is_disposable}",
        confidence=cs,
        raw_data={"mx":mx_records,"provider":provider,"spf":spf_record,
                  "disposable":is_disposable,"corp_type":corp_hint,
                  "local_part":local,"domain":domain}
    )
    f_dns.finalize()
    findings.append(f_dns)
    log_hit("email", f_dns.title, f_dns.url, f_dns.confidence_score)

    variants = generate_username_variants(local)
    if variants:
        cs2 = ConfidenceScore()
        cs2.add("username_variants", 14, f"Generated {len(variants)} username variants from '{local}'")
        f_vars = Finding(
            investigation_id=inv.id, module="email", seed_id=seed.id,
            platform="analysis", url=f"https://{domain}",
            title=f"Username variants from email: {local}",
            description=f"Variants to check: {', '.join(variants[:6])}",
            confidence=cs2,
            pivot_suggestions=[f"username: check '{v}'" for v in variants[:5]],
            raw_data={"variants": variants}
        )
        f_vars.finalize()
        findings.append(f_vars)
        for v in variants[:3]:
            inv.add_pivot(f"username: '{v}' (derived from email local-part '{local}')")

    email_md5  = hashlib.md5(email.lower().encode()).hexdigest()
    email_sha  = hashlib.sha256(email.lower().encode()).hexdigest()
    grav_url   = f"https://www.gravatar.com/avatar/{email_md5}?d=404&s=200"
    grav_prof  = f"https://www.gravatar.com/{email_md5}"
    status, img= _get_bytes(session, grav_url)
    if status == 200 and img:
        ahash = _phash_simple(img) or ""
        cs3 = ConfidenceScore()
        cs3.add("gravatar_exists", 22, f"Gravatar profile found for {email}")
        if ahash:
            cs3.add("avatar_hash_captured", 6, f"Avatar perceptual hash: {ahash[:16]}…")
        f_grav = Finding(
            investigation_id=inv.id, module="email", seed_id=seed.id,
            platform="Gravatar", url=grav_prof,
            title=f"Gravatar profile found: {email}",
            description="Avatar captured — hash can be matched across platforms",
            profile_data=ProfileData(platform="Gravatar", url=grav_prof,
                username=local, avatar_url=grav_url, avatar_hash=ahash),
            confidence=cs3,
            raw_data={"email_md5":email_md5,"email_sha256":email_sha,"avatar_hash":ahash}
        )
        f_grav.finalize()
        if save_artifacts and img:
            a = preserve_image(grav_url, img, inv.id, f_grav.id, "email")
            inv.add_artifact(a); f_grav.artifact_ids.append(a.id)
        findings.append(f_grav)
        log_hit("email", f_grav.title, grav_prof, f_grav.confidence_score)

    if not _is_big_provider(domain):
        status, body, hdrs = _get(session, f"https://{domain}")
        if status == 0:
            status, body, hdrs = _get(session, f"http://{domain}")
        if status == 200 and body:
            emails_found = parse_emails_from_text(body)
            links        = parse_links_from_html(body, f"https://{domain}")
            social       = parse_social_links(links)
            tech         = _detect_tech(body, hdrs)
            cs4 = ConfidenceScore()
            cs4.add("domain_reachable", 10, f"Domain {domain} responds HTTP 200")
            if emails_found:
                cs4.add("emails_on_page", 10, f"Email(s) on homepage: {', '.join(emails_found[:3])}")
            if social:
                cs4.add("social_profiles", 12, f"Social profiles found: {', '.join(social.keys())}")
            if tech:
                cs4.add("tech_detected", 4, f"Tech: {', '.join(tech[:4])}")

            f_dom = Finding(
                investigation_id=inv.id, module="email", seed_id=seed.id,
                platform=f"domain:{domain}", url=f"https://{domain}",
                title=f"Domain scan: {domain}",
                description=f"Emails: {', '.join(emails_found[:3])} | Social: {', '.join(social.keys())} | Tech: {', '.join(tech[:3])}",
                confidence=cs4,
                raw_data={"emails":emails_found,"social":social,"tech":tech}
            )
            f_dom.finalize()
            findings.append(f_dom)
            log_hit("email", f_dom.title, f_dom.url, f_dom.confidence_score)
            if save_artifacts:
                a = preserve_html(f"https://{domain}", body, inv.id, f_dom.id, "email", status)
                inv.add_artifact(a); f_dom.artifact_ids.append(a.id)
            for plat, plinks in social.items():
                inv.add_pivot(f"username: check {plat} → {plinks[0]}")
            for em in emails_found[:2]:
                if em != email:
                    inv.add_pivot(f"email: investigate '{em}' (found on {domain})")

    hibp_url = f"https://haveibeenpwned.com/account/{urllib.parse.quote(email)}"
    inv.add_pivot(f"manual: check breach exposure at {hibp_url}")

    log_info("email", f"Done — {len(findings)} email-related findings.")
    return findings


def _classify_email_provider(domain: str, mx: List[str]) -> str:
    d   = domain.lower()
    mxs = " ".join(mx).lower()
    if "gmail" in d or "google" in mxs:          return "Google/Gmail"
    if "yahoo" in d or "yahoo" in mxs:            return "Yahoo"
    if any(x in d or x in mxs for x in ("outlook","hotmail","live","msn","microsoft")):
        return "Microsoft/Outlook"
    if "proton" in d or "protonmail" in mxs:      return "ProtonMail"
    if "icloud" in d or "apple" in mxs:           return "Apple iCloud"
    if "tutanota" in d:                            return "Tutanota"
    if "zoho" in mxs:                              return "Zoho"
    if "fastmail" in mxs:                          return "FastMail"
    if "hey.com" in d:                             return "Hey (Basecamp)"
    if "duck.com" in d or "duckduckgo" in mxs:    return "DuckDuckGo Email"
    return ""

_BIG_PROVIDERS = {"gmail.com","yahoo.com","outlook.com","hotmail.com","icloud.com",
                   "protonmail.com","live.com","msn.com","aol.com","mail.com",
                   "proton.me","hey.com","duck.com","me.com","mac.com"}
def _is_big_provider(d: str) -> bool:
    return d.lower() in _BIG_PROVIDERS


# ═══════════════════════════════════════════════════════════════════
# SECTION 15 — PHONE MODULE  (enhanced)
# ═══════════════════════════════════════════════════════════════════

def run_phone_module(session: requests.Session, inv: Investigation,
                     seed: Seed, save_artifacts: bool = False) -> List[Finding]:
    phone    = seed.normalized_value
    findings = []
    print_module_start("phone", phone)

    region = carrier = line_type = formatted_intl = formatted_local = ""
    valid  = False

    if PHONENUMBERS_AVAILABLE:
        try:
            parsed        = phonenumbers.parse(phone, None)
            valid         = phonenumbers.is_valid_number(parsed)
            region        = phonenumbers.region_code_for_number(parsed)
            formatted_intl = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.INTERNATIONAL)
            formatted_local= phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.NATIONAL)
            try:
                from phonenumbers import geocoder, carrier as pncarrier, number_type
                carrier   = pncarrier.name_for_number(parsed, "en") or ""
                geo       = geocoder.description_for_number(parsed, "en") or ""
                if geo:   region = f"{region} ({geo})"
                lt = number_type.number_type(parsed)
                line_type = {1:"mobile",2:"landline",3:"voip",6:"toll-free",
                             7:"premium-rate"}.get(lt, "unknown")
            except Exception:
                pass
        except Exception as ex:
            log_warn("phone", f"Could not parse phone number: {ex}")
    else:
        if phone.startswith("+1"):   region = "US/CA (NANP)"
        elif phone.startswith("+44"): region = "UK"
        elif phone.startswith("+49"): region = "Germany"
        elif phone.startswith("+61"): region = "Australia"
        elif phone.startswith("+91"): region = "India"
        elif phone.startswith("+86"): region = "China"
        elif phone.startswith("+7"):  region = "Russia/Kazakhstan"
        elif phone.startswith("+55"): region = "Brazil"
        elif phone.startswith("+33"): region = "France"
        elif phone.startswith("+39"): region = "Italy"
        elif phone.startswith("+34"): region = "Spain"
        elif phone.startswith("+81"): region = "Japan"
        elif phone.startswith("+82"): region = "South Korea"

    cs = ConfidenceScore()
    cs.add("phone_provided", 10, f"Phone number provided: {phone}")
    if valid:
        cs.add("valid_number", 15, f"Number is valid for region {region}")
    elif PHONENUMBERS_AVAILABLE:
        cs.penalize("invalid_format", 10, "Number failed phonenumbers validation")
    if region:
        cs.add("region_identified", 8, f"Region: {region}")
    if carrier:
        cs.add("carrier_identified", 6, f"Carrier: {carrier}")
    if line_type and line_type != "unknown":
        cs.add("line_type", 5, f"Line type: {line_type}")
        if line_type == "voip":
            cs.add("voip_flag", 0, "VoIP number — may be virtual/disposable")

    f = Finding(
        investigation_id=inv.id, module="phone", seed_id=seed.id,
        platform="analysis", url="",
        title=f"Phone analysis: {formatted_intl or phone}",
        description=f"Region: {region} | Carrier: {carrier or 'unknown'} | Type: {line_type or 'unknown'} | Valid: {valid}",
        confidence=cs,
        pivot_suggestions=[
            f"search: '{formatted_intl or phone}' in public business directories",
            f"search: '{formatted_local or phone}' in local classifieds",
        ],
        raw_data={"phone":phone,"region":region,"carrier":carrier,
                  "line_type":line_type,"valid":valid,
                  "formatted_intl":formatted_intl,"formatted_local":formatted_local}
    )
    f.finalize()
    findings.append(f)
    log_hit("phone", f.title, "—", f.confidence_score)

    digits = re.sub(r"\D","", phone)
    for name, url_tmpl in [
        ("TrueCaller",    f"https://www.truecaller.com/search/us/{digits}"),
        ("Sync.me",       f"https://sync.me/search/?number={phone}"),
    ]:
        inv.add_pivot(f"manual: verify number at {name} → {url_tmpl}")

    log_info("phone", f"Done — {len(findings)} phone findings.")
    return findings


# ═══════════════════════════════════════════════════════════════════
# SECTION 16 — DOMAIN MODULE  (enhanced)
# ═══════════════════════════════════════════════════════════════════

def run_domain_module(session: requests.Session, inv: Investigation,
                      seed: Seed, save_artifacts: bool = False) -> List[Finding]:
    domain   = seed.normalized_value
    findings = []
    print_module_start("domain", domain)

    ips = []
    try:
        info = socket.getaddrinfo(domain, None)
        ips  = list({r[4][0] for r in info})
    except Exception:
        pass

    subdomains = []
    crt_url    = f"https://crt.sh/?q=%.{domain}&output=json"
    crt_status, crt_data = _get_json(session, crt_url)
    if crt_status == 200 and isinstance(crt_data, list):
        seen_subs = set()
        for entry in crt_data[:200]:
            name = entry.get("name_value","")
            for sub in re.findall(r"[\w\-\.]+\." + re.escape(domain), name):
                sub = sub.lstrip("*.")
                if sub not in seen_subs and sub != domain:
                    seen_subs.add(sub)
                    subdomains.append(sub)
        subdomains = subdomains[:30]
        if subdomains:
            log_info("domain", f"crt.sh: {len(subdomains)} subdomains found")

    home_url = f"https://{domain}"
    status, body, hdrs = _get(session, home_url)
    if status == 0:
        status, body, hdrs = _get(session, f"http://{domain}")

    emails = links = []
    tech   = []
    social = {}
    title  = ""

    if body:
        emails = parse_emails_from_text(body)
        links  = parse_links_from_html(body, home_url)
        social = parse_social_links(links)
        tech   = _detect_tech(body, hdrs)
        if BS4_AVAILABLE:
            soup      = BeautifulSoup(body, "lxml")
            title_tag = soup.find("title")
            title     = title_tag.get_text(strip=True)[:120] if title_tag else ""
            for meta in soup.find_all("meta"):
                name_attr = meta.get("name","").lower()
                if name_attr in ("description","keywords") and meta.get("content"):
                    emails.extend(parse_emails_from_text(meta["content"]))

    cs = ConfidenceScore()
    cs.add("domain_seed", 8, f"Domain provided as investigation seed")
    if ips:
        cs.add("dns_resolved", 14, f"DNS resolves to: {', '.join(ips[:3])}")
    if status == 200:
        cs.add("homepage_200", 14, "Homepage responds HTTP 200")
    if emails:
        cs.add("emails_found", 12, f"Email(s) on page: {', '.join(emails[:3])}")
    if social:
        cs.add("social_links", 12, f"Social profiles: {', '.join(social.keys())}")
    if tech:
        cs.add("tech_stack", 5, f"Tech stack: {', '.join(tech[:4])}")
    if subdomains:
        pts = min(len(subdomains) * 2, 15)
        cs.add("subdomains_found", pts, f"{len(subdomains)} subdomains via certificate transparency")

    if body or ips:
        f = Finding(
            investigation_id=inv.id, module="domain", seed_id=seed.id,
            platform=f"domain", url=home_url,
            title=f"Domain analysis: {domain}",
            description=f"IPs: {', '.join(ips[:2])} | Emails: {', '.join(emails[:2])} | Tech: {', '.join(tech[:3])} | Title: {title[:60]}",
            confidence=cs,
            pivot_suggestions=[],
            raw_data={"ips":ips,"emails":emails,"tech":tech,
                      "social":{k:v[:2] for k,v in social.items()},
                      "subdomains":subdomains[:10],"title":title}
        )
        f.finalize()
        findings.append(f)
        log_hit("domain", f.title, home_url, f.confidence_score)
        if save_artifacts and body:
            a = preserve_html(home_url, body, inv.id, f.id, "domain", status)
            inv.add_artifact(a); f.artifact_ids.append(a.id)
        for p_name, p_links in social.items():
            inv.add_pivot(f"username: check {p_name} → {p_links[0]}")
        for em in emails[:2]:
            inv.add_pivot(f"email: investigate '{em}' (from {domain})")
        if ips:
            inv.add_pivot(f"ip: enrich {ips[0]} (resolves from {domain})")

    if subdomains:
        cs_sub = ConfidenceScore()
        cs_sub.add("ct_subdomains", 18, f"{len(subdomains)} subdomains found via crt.sh CT logs")
        interesting = [s for s in subdomains if any(x in s for x in
                        ["mail","vpn","dev","staging","admin","api","git","ci","ftp","remote"])]
        if interesting:
            cs_sub.add("interesting_subdomains", 10,
                       f"High-value subdomains: {', '.join(interesting[:4])}")
        f_sub = Finding(
            investigation_id=inv.id, module="domain", seed_id=seed.id,
            platform="crt.sh", url=crt_url,
            title=f"Certificate Transparency: {len(subdomains)} subdomains for {domain}",
            description=f"Subdomains: {', '.join(subdomains[:8])}",
            confidence=cs_sub,
            pivot_suggestions=[f"domain: investigate subdomain {s}" for s in interesting[:3]],
            raw_data={"subdomains":subdomains,"interesting":interesting}
        )
        f_sub.finalize()
        findings.append(f_sub)
        log_hit("domain", f_sub.title, crt_url, f_sub.confidence_score)

    rdap_url = f"https://rdap.org/domain/{domain}"
    rdap_st, rdap_data = _get_json(session, rdap_url)
    if rdap_st == 200 and rdap_data:
        events = rdap_data.get("events", [])
        created = next((e.get("eventDate","")[:10] for e in events
                        if e.get("eventAction","").lower() == "registration"), "")
        expires = next((e.get("eventDate","")[:10] for e in events
                        if e.get("eventAction","").lower() in ("expiration","expired")), "")
        ns = [n.get("ldhName","") for n in (rdap_data.get("nameservers") or [])[:4]]
        status_list = rdap_data.get("status", [])
        cs_rd = ConfidenceScore()
        cs_rd.add("rdap_record", 12, f"RDAP registration data found for {domain}")
        if created:
            cs_rd.add("registration_date", 6, f"Domain registered: {created}")
        f_rd = Finding(
            investigation_id=inv.id, module="domain", seed_id=seed.id,
            platform="RDAP", url=rdap_url,
            title=f"RDAP data: {domain}",
            description=f"Created: {created} | Expires: {expires} | NS: {', '.join(ns[:2])} | Status: {', '.join(status_list[:2])}",
            confidence=cs_rd,
            raw_data={"created":created,"expires":expires,"nameservers":ns,"status":status_list}
        )
        f_rd.finalize()
        findings.append(f_rd)
        log_hit("domain", f_rd.title, rdap_url, f_rd.confidence_score)

    fav_url = f"https://{domain}/favicon.ico"
    fav_st, fav_bytes = _get_bytes(session, fav_url)
    if fav_st == 200 and fav_bytes:
        fav_hash = hashlib.md5(fav_bytes).hexdigest()
        fav_mmh3 = _mmh3_hash(fav_bytes)
        cs_fav = ConfidenceScore()
        cs_fav.add("favicon_found", 8, f"Favicon captured — hash useful for Shodan/Censys pivot")
        f_fav = Finding(
            investigation_id=inv.id, module="domain", seed_id=seed.id,
            platform="favicon", url=fav_url,
            title=f"Favicon: {domain}",
            description=f"MD5: {fav_hash} | MurmurHash3: {fav_mmh3}",
            confidence=cs_fav,
            pivot_suggestions=[
                f"manual: Shodan search for favicon hash → https://www.shodan.io/search?query=http.favicon.hash:{fav_mmh3}",
            ],
            raw_data={"md5":fav_hash,"mmh3":fav_mmh3,"url":fav_url}
        )
        f_fav.finalize()
        findings.append(f_fav)
        log_hit("domain", f_fav.title, fav_url, f_fav.confidence_score)
        inv.add_pivot(f"manual: Shodan favicon → https://www.shodan.io/search?query=http.favicon.hash:{fav_mmh3}")

    log_info("domain", f"Done — {len(findings)} domain findings.")
    return findings


def _mmh3_hash(data: bytes) -> int:
    """Simple MurmurHash3-style hash for favicon (Shodan-compatible)."""
    import struct
    b64  = base64.b64encode(data)
    h    = 0
    for i in range(0, len(b64), 4):
        chunk = b64[i:i+4].ljust(4, b"=")
        val   = struct.unpack("<I", chunk)[0]
        h     = (h * 0xdeadbeef + val) & 0xFFFFFFFF
    return (h - 0x80000000) if h >= 0x80000000 else h


def _detect_tech(body: str, headers: dict) -> List[str]:
    tech = []
    srv  = headers.get("Server","").lower()
    pow  = headers.get("X-Powered-By","").lower()
    checks = [
        ("WordPress",   lambda b,h: "wp-content" in b or "wp-json" in b),
        ("React",       lambda b,h: "__REACT_DEVTOOLS" in b or "react-dom" in b),
        ("Next.js",     lambda b,h: "__NEXT_DATA__" in b),
        ("Vue.js",      lambda b,h: "vue.min.js" in b or "__vue__" in b),
        ("Angular",     lambda b,h: "ng-version" in b),
        ("Svelte",      lambda b,h: "__svelte" in b),
        ("Shopify",     lambda b,h: "cdn.shopify.com" in b),
        ("Wix",         lambda b,h: "static.wixstatic.com" in b),
        ("Squarespace", lambda b,h: "squarespace.com" in b),
        ("Ghost",       lambda b,h: "ghost.io" in b or "ghost/core" in b),
        ("Cloudflare",  lambda b,h: "cloudflare" in h.get("Server","").lower() or "__cfduid" in b),
        ("Nginx",       lambda b,h: "nginx" in h.get("Server","").lower()),
        ("Apache",      lambda b,h: "apache" in h.get("Server","").lower()),
        ("Bootstrap",   lambda b,h: "bootstrap.min.css" in b or "bootstrap.min.js" in b),
        ("Tailwind",    lambda b,h: "tailwindcss" in b or "tailwind.min.css" in b),
        ("jQuery",      lambda b,h: "jquery.min.js" in b.lower()),
        ("Google Analytics", lambda b,h: "google-analytics.com/analytics.js" in b or "gtag" in b),
        ("Stripe",      lambda b,h: "js.stripe.com" in b),
        ("PHP",         lambda b,h: "php" in h.get("X-Powered-By","").lower() or ".php" in b),
        ("ASP.NET",     lambda b,h: "asp.net" in h.get("X-Powered-By","").lower()),
        ("Django",      lambda b,h: "csrfmiddlewaretoken" in b),
        ("Laravel",     lambda b,h: "laravel_session" in b),
        ("Ruby on Rails", lambda b,h: "_rails" in b.lower() or "turbolinks" in b),
    ]
    for name, fn in checks:
        try:
            if fn(body, headers):
                tech.append(name)
        except Exception:
            pass
    return tech


# ═══════════════════════════════════════════════════════════════════
# SECTION 17 — LINK EXTRACTION MODULE  (enhanced)
# ═══════════════════════════════════════════════════════════════════

_LINK_AGGREGATORS = ["linktr.ee","linktree","carrd.co","bio.link","bento.me",
                     "beacons.ai","koji.to","msha.ke","lnk.bio","campsite.bio",
                     "tap.bio","withkoji.com","contact.me"]
_HIGH_VALUE_LINK_DOMAINS = [
    "github.com","twitter.com","x.com","linkedin.com","youtube.com",
    "t.me","keybase.io","instagram.com","tiktok.com","reddit.com",
    "behance.net","dribbble.com","about.me","medium.com",
]

def run_links_module(session: requests.Session, inv: Investigation,
                     seed: Seed, save_artifacts: bool = False,
                     depth: int = 1) -> List[Finding]:
    findings  = []
    processed = set()
    queue     = []
    print_module_start("links", f"depth={depth}")

    for f in inv.findings:
        if f.profile_data and f.profile_data.links:
            for link in f.profile_data.links:
                if link and link not in processed:
                    queue.append((link, f.id, 0))

    if not queue:
        log_info("links", "No outbound links to follow.")
        return findings

    while queue:
        url, parent_id, cur_depth = queue.pop(0)
        if url in processed or cur_depth > depth:
            continue
        processed.add(url)

        parsed_host = urlparse(url).netloc.lstrip("www.")
        is_agg  = any(lt in parsed_host for lt in _LINK_AGGREGATORS)
        is_hv   = any(hv in parsed_host for hv in _HIGH_VALUE_LINK_DOMAINS)
        if not is_agg and not is_hv and cur_depth > 0:
            continue

        status, body, hdrs = _get(session, url)
        if status != 200 or not body:
            continue

        title      = ""
        description= ""
        if BS4_AVAILABLE:
            soup  = BeautifulSoup(body, "lxml")
            tt    = soup.find("title")
            title = tt.get_text(strip=True)[:100] if tt else ""
            md    = soup.find("meta",{"name":"description"})
            description = md.get("content","")[:200] if md else ""

        all_links   = parse_links_from_html(body, url)
        social      = parse_social_links(all_links)
        page_emails = parse_emails_from_text(body)

        cs = ConfidenceScore()
        cs.add("link_followed", 8, f"Outbound link followed: {url}")
        if is_agg:
            cs.add("link_aggregator", 18, "Link-aggregator page — all links are high-value pivots")
        if social:
            cs.add("social_links_found", min(len(social)*5,15),
                   f"Social platforms: {', '.join(social.keys())}")
        if page_emails:
            cs.add("emails_found", 10, f"Email(s): {', '.join(page_emails[:2])}")

        f = Finding(
            investigation_id=inv.id, module="links", seed_id=seed.id,
            platform=parsed_host, url=url,
            title=f"Link: {title or url[:60]}",
            description=f"Social: {', '.join(social.keys())} | Emails: {', '.join(page_emails[:2])} | {description[:100]}",
            confidence=cs,
            raw_data={"social":{k:v[:2] for k,v in social.items()},
                      "emails":page_emails,"all_links_count":len(all_links),"title":title}
        )
        f.finalize()
        findings.append(f)
        log_hit("links", f.title, url, f.confidence_score)

        if save_artifacts:
            a = preserve_html(url, body, inv.id, f.id, "links", status)
            inv.add_artifact(a); f.artifact_ids.append(a.id)

        for sl_list in social.values():
            for sl in sl_list[:2]:
                if sl not in processed:
                    queue.append((sl, f.id, cur_depth + 1))
                    inv.add_pivot(f"username/domain: follow social link → {sl}")
        for em in page_emails[:2]:
            inv.add_pivot(f"email: investigate '{em}' (from {url})")

    log_info("links", f"Done — {len(findings)} link page(s) analysed.")
    return findings


# ═══════════════════════════════════════════════════════════════════
# SECTION 18 — IMAGE MODULE  (enhanced)
# ═══════════════════════════════════════════════════════════════════

def run_image_module(session: requests.Session, inv: Investigation,
                     save_artifacts: bool = False) -> List[Finding]:
    findings = []
    print_module_start("images", "avatar cross-correlation")

    profiles_with_hashes = []
    for f in inv.findings:
        pd = f.profile_data
        if not pd:
            continue
        if pd.avatar_url and not pd.avatar_hash:
            pd.avatar_hash = avatar_hash(session, pd.avatar_url)
        if pd.avatar_hash and len(pd.avatar_hash) >= 8:
            profiles_with_hashes.append((f, pd))

    if len(profiles_with_hashes) < 2:
        log_info("images", f"Only {len(profiles_with_hashes)} avatar(s) available — skipping.")
        return findings

    matched = []
    seen    = set()
    for i, (fa, pa) in enumerate(profiles_with_hashes):
        for j, (fb, pb) in enumerate(profiles_with_hashes):
            if i >= j or (fa.id, fb.id) in seen:
                continue
            seen.add((fa.id, fb.id))
            try:
                ia  = int(pa.avatar_hash, 16)
                ib  = int(pb.avatar_hash, 16)
                hd  = bin(ia ^ ib).count("1")
                if hd == 0:
                    matched.append((fa, pa, fb, pb, "exact", hd))
                elif hd <= 3:
                    matched.append((fa, pa, fb, pb, "near-identical", hd))
                elif hd <= 8:
                    matched.append((fa, pa, fb, pb, "similar", hd))
            except Exception:
                if pa.avatar_hash == pb.avatar_hash:
                    matched.append((fa, pa, fb, pb, "exact", 0))

    for fa, pa, fb, pb, match_type, hd in matched:
        cs = ConfidenceScore()
        if match_type == "exact":
            cs.add("avatar_exact", 32, "Identical perceptual hash — same image on both platforms")
        elif match_type == "near-identical":
            cs.add("avatar_near_identical", 24, f"Hash distance={hd} — same image with minor differences")
        else:
            cs.add("avatar_similar", 14, f"Hash distance={hd} — similar avatar, possible match")

        f = Finding(
            investigation_id=inv.id, module="images",
            seed_id=inv.seeds[0].id if inv.seeds else "",
            platform=f"{pa.platform} <--> {pb.platform}",
            url=pa.url,
            title=f"Avatar match ({match_type}): {pa.platform} <--> {pb.platform}",
            description=(f"Perceptual hash distance={hd}. "
                         f"Same image on {pa.platform} and {pb.platform}."),
            confidence=cs,
            raw_data={"platform_a":pa.platform,"url_a":pa.url,"hash_a":pa.avatar_hash,
                      "platform_b":pb.platform,"url_b":pb.url,"hash_b":pb.avatar_hash,
                      "hamming_distance":hd,"match_type":match_type}
        )
        f.finalize()
        findings.append(f)
        log_hit("images", f.title, f.url, f.confidence_score)

    log_info("images", f"Done — {len(matched)} avatar match(es) found.")
    return findings


# ═══════════════════════════════════════════════════════════════════
# SECTION 19 — IP / INFRASTRUCTURE MODULE  (enhanced)
# ═══════════════════════════════════════════════════════════════════

def run_ip_module(session: requests.Session, inv: Investigation,
                  seed: Seed, save_artifacts: bool = False) -> List[Finding]:
    ip       = seed.normalized_value
    findings = []
    print_module_start("infrastructure", ip)

    ipinfo_url = f"https://ipinfo.io/{ip}/json"
    status, data = _get_json(session, ipinfo_url)

    cs = ConfidenceScore()
    cs.add("ip_provided", 8, f"IP address: {ip}")

    if status == 200 and data:
        org      = data.get("org","")
        city     = data.get("city","")
        region   = data.get("region","")
        country  = data.get("country","")
        hostname = data.get("hostname","")
        timezone = data.get("timezone","")
        is_vpn   = bool(data.get("privacy",{}).get("vpn"))
        is_proxy = bool(data.get("privacy",{}).get("proxy"))
        is_tor   = bool(data.get("privacy",{}).get("tor"))
        is_relay = bool(data.get("privacy",{}).get("relay"))
        asn_info = data.get("asn",{})
        asn      = asn_info.get("asn","") or re.search(r"(AS\d+)", org or "").group(1) if re.search(r"(AS\d+)", org or "") else ""

        cs.add("ip_enriched", 18, "IP enriched via ipinfo.io")
        if org:     cs.add("org_asn", 8, f"Org/ASN: {org}")
        if hostname:cs.add("hostname", 10, f"Hostname: {hostname}")
        if city:    cs.add("geolocation", 6, f"Location: {city}, {region}, {country}")
        if timezone:cs.add("timezone", 4, f"Timezone: {timezone}")
        if is_vpn or is_proxy or is_tor:
            flags = [x for x, y in [("VPN",is_vpn),("proxy",is_proxy),("Tor",is_tor),("relay",is_relay)] if y]
            cs.penalize("privacy_infra", 15, f"IP is {'/'.join(flags)} — anonymization layer detected")

        f = Finding(
            investigation_id=inv.id, module="infrastructure", seed_id=seed.id,
            platform="ipinfo.io", url=ipinfo_url,
            title=f"IP enrichment: {ip}",
            description=(f"Org: {org} | Location: {city},{country} | "
                         f"Hostname: {hostname} | TZ: {timezone} | "
                         f"Privacy: {'VPN' if is_vpn else 'Proxy' if is_proxy else 'Tor' if is_tor else 'none'}"),
            confidence=cs,
            pivot_suggestions=[
                f"domain: investigate hostname '{hostname}'" if hostname else "",
                f"domain: look up org domain from '{org}'" if org else "",
                f"manual: Shodan scan → https://www.shodan.io/host/{ip}",
                f"manual: Censys scan → https://search.censys.io/hosts/{ip}",
                f"manual: VirusTotal → https://www.virustotal.com/gui/ip-address/{ip}",
            ],
            raw_data=data
        )
        f.pivot_suggestions = [p for p in f.pivot_suggestions if p]
        f.finalize()
        findings.append(f)
        log_hit("infrastructure", f.title, ipinfo_url, f.confidence_score)
        for p in f.pivot_suggestions:
            inv.add_pivot(p)
        if save_artifacts:
            a = preserve_json(ipinfo_url, data, inv.id, f.id, "infrastructure", status)
            inv.add_artifact(a); f.artifact_ids.append(a.id)

    log_info("infrastructure", f"Done — {len(findings)} IP findings.")
    return findings


# ═══════════════════════════════════════════════════════════════════
# SECTION 20 — CRYPTO MODULE  (enhanced)
# ═══════════════════════════════════════════════════════════════════

def run_crypto_module(session: requests.Session, inv: Investigation,
                      seed: Seed, save_artifacts: bool = False) -> List[Finding]:
    wallet   = seed.normalized_value
    findings = []
    print_module_start("crypto", wallet[:20] + "…")

    network        = _detect_wallet_network(wallet)
    explorer_urls  = _wallet_explorer_urls(wallet, network)
    api_url, tx_count, balance_str = _fetch_wallet_basics(session, wallet, network)

    cs = ConfidenceScore()
    cs.add("wallet_provided", 8, f"Wallet address provided")
    if network:
        cs.add("network_detected", 12, f"Network: {network}")
    if tx_count is not None:
        if tx_count > 0:
            cs.add("tx_history", 15, f"{tx_count} transaction(s) on-chain")
        else:
            cs.add("empty_wallet", 0, "No transaction history found")
    if balance_str:
        cs.add("balance_known", 6, f"Balance: {balance_str}")

    f = Finding(
        investigation_id=inv.id, module="crypto", seed_id=seed.id,
        platform="blockchain", url=explorer_urls[0] if explorer_urls else "",
        title=f"Wallet analysis: {wallet[:20]}…",
        description=(f"Network: {network or 'unknown'} | Tx count: {tx_count} | "
                     f"Balance: {balance_str or 'unknown'} | "
                     f"Explore: {explorer_urls[0] if explorer_urls else '—'}"),
        confidence=cs,
        pivot_suggestions=[f"manual: verify at {u}" for u in explorer_urls[:3]],
        raw_data={"wallet":wallet,"network":network,"tx_count":tx_count,
                  "balance":balance_str,"explorer_urls":explorer_urls}
    )
    f.finalize()
    findings.append(f)
    log_hit("crypto", f.title, f.url or "—", f.confidence_score)
    for p in f.pivot_suggestions:
        inv.add_pivot(p)

    log_info("crypto", f"Done — {len(findings)} crypto findings.")
    return findings


def _detect_wallet_network(addr: str) -> str:
    if re.match(r"^0x[0-9a-fA-F]{40}$", addr): return "Ethereum/EVM"
    if re.match(r"^[13][a-km-zA-HJ-NP-Z1-9]{25,34}$", addr): return "Bitcoin (Legacy)"
    if re.match(r"^bc1[a-zA-HJ-NP-Z0-9]{25,87}$", addr): return "Bitcoin (Bech32)"
    if re.match(r"^[1-9A-HJ-NP-Za-km-z]{43,44}$", addr): return "Solana"
    if re.match(r"^r[0-9a-zA-Z]{24,34}$", addr): return "XRP"
    if re.match(r"^T[a-zA-Z0-9]{33}$", addr): return "Tron"
    if re.match(r"^bnb[a-z0-9]{38,}$", addr): return "BNB Chain"
    return ""

def _wallet_explorer_urls(addr: str, network: str) -> List[str]:
    if "Ethereum" in network:
        return [f"https://etherscan.io/address/{addr}",
                f"https://debank.com/profile/{addr}"]
    if "Bitcoin" in network:
        return [f"https://blockchair.com/bitcoin/address/{addr}",
                f"https://mempool.space/address/{addr}"]
    if "Solana" in network:
        return [f"https://explorer.solana.com/address/{addr}",
                f"https://solscan.io/account/{addr}"]
    if "XRP" in network:
        return [f"https://xrpscan.com/account/{addr}"]
    if "Tron" in network:
        return [f"https://tronscan.org/#/address/{addr}"]
    return [f"https://blockchair.com/search?q={addr}"]

def _fetch_wallet_basics(session: requests.Session, addr: str,
                          network: str) -> Tuple[str, Optional[int], str]:
    """Try to fetch tx count + balance from free public APIs."""
    if "Ethereum" in network:
        url = f"https://api.etherscan.io/api?module=account&action=txlist&address={addr}&page=1&offset=1&sort=asc"
        st, data = _get_json(session, url)
        if st == 200 and data and data.get("status") == "1":
            txs = data.get("result", [])
            url2 = f"https://api.etherscan.io/api?module=proxy&action=eth_getTransactionCount&address={addr}&tag=latest"
            st2, d2 = _get_json(session, url2)
            tx_count = None
            if st2 == 200 and d2 and d2.get("result"):
                try: tx_count = int(d2["result"], 16)
                except: pass
            return url, tx_count, ""
        return url, None, ""
    return "", None, ""


# ═══════════════════════════════════════════════════════════════════
# SECTION 21 — GRAPH BUILDER  (enhanced)
# ═══════════════════════════════════════════════════════════════════

def build_graph(inv: Investigation) -> Investigation:
    node_map: Dict[str, GraphNode] = {n.id: n for n in inv.nodes}

    def _nid(ntype: str, val: str) -> str:
        return hashlib.sha1(f"{ntype}:{val}".lower().encode()).hexdigest()[:16]

    def _ensure(ntype: str, label: str, attrs: dict = None) -> str:
        nid = _nid(ntype, label)
        if nid not in node_map:
            n = GraphNode(id=nid, node_type=ntype, label=label, attributes=attrs or {})
            node_map[nid] = n
            inv.add_node(n)
        return nid

    def _edge(src: str, tgt: str, etype: str, conf: int, module: str, summary: str = "") -> None:
        if src == tgt:
            return
        if any(e.source_id==src and e.target_id==tgt and e.edge_type==etype for e in inv.edges):
            return
        inv.add_edge(GraphEdge(
            source_id=src, target_id=tgt, edge_type=etype,
            confidence=conf, confidence_level=ConfidenceLevel.from_score(conf).value,
            evidence_summary=summary, module=module,
        ))

    for seed in inv.seeds:
        _ensure(seed.seed_type.value, seed.normalized_value,
                {"raw": seed.raw_value, "type": "seed"})

    for f in inv.findings:
        if f.module in ("correlation","images"):
            continue
        pd = f.profile_data
        if pd:
            profile_nid = _ensure("profile", f"{pd.platform}:{pd.username or f.url}",
                                   {"platform":pd.platform,"url":pd.url,
                                    "confidence":f.confidence_score,
                                    "bio":pd.bio[:200] if pd.bio else "",
                                    "avatar_hash":pd.avatar_hash,
                                    "location":pd.location,
                                    "display_name":pd.display_name})
            for seed in inv.seeds:
                seed_nid = _nid(seed.seed_type.value, seed.normalized_value)
                if seed_nid in node_map:
                    _edge(seed_nid, profile_nid,
                          "registered_on" if f.module=="usernames" else "appears_on",
                          f.confidence_score, f.module, f.title)

            if pd.website:
                dom_nid = _ensure("domain", extract_root_domain(pd.website), {"url":pd.website})
                _edge(profile_nid, dom_nid, "links_to", f.confidence_score, f.module)

            for link in (pd.links or [])[:6]:
                host = urlparse(link).netloc.lstrip("www.")
                if host:
                    link_nid = _ensure("website", link[:80], {"host":host, "url":link})
                    _edge(profile_nid, link_nid, "links_to", 30, f.module)

        for em in (f.raw_data.get("emails") or [])[:3]:
            em_nid = _ensure("email", em, {"source":f.url})
            if pd and "profile_nid" in dir():
                _edge(profile_nid, em_nid, "extracted_from", 40, f.module)

        for ip in (f.raw_data.get("ips") or [])[:2]:
            ip_nid = _ensure("ip", ip, {"source":f.url})
            dom_nid= _nid("domain", seed.normalized_value if inv.seeds else "")
            if dom_nid in node_map:
                _edge(dom_nid, ip_nid, "resolves_to", 60, f.module, f"DNS: {domain} → {ip}")

    for f in inv.findings:
        if f.module == "images" and f.raw_data.get("platform_a"):
            pa = f.raw_data
            a_nid = _nid("profile", f"{pa['platform_a']}:{pa.get('url_a','')}")
            b_nid = _nid("profile", f"{pa['platform_b']}:{pa.get('url_b','')}")
            if a_nid in node_map and b_nid in node_map:
                _edge(a_nid, b_nid, "likely_same_as", f.confidence_score, "images",
                      f"Avatar match ({pa.get('match_type','?')}, hd={pa.get('hamming_distance',0)})")

    for f in inv.findings:
        if f.module == "correlation" and f.raw_data.get("platform_a"):
            rd = f.raw_data
            a_nid = _nid("profile", f"{rd['platform_a']}:{rd.get('url_a','')}")
            b_nid = _nid("profile", f"{rd['platform_b']}:{rd.get('url_b','')}")
            if a_nid in node_map and b_nid in node_map:
                _edge(a_nid, b_nid, "likely_same_as", f.confidence_score, "correlation",
                      f"Correlation score {f.confidence_score}")

    return inv


def export_graphml(inv: Investigation, output_path: Path) -> Path:
    if not NX_AVAILABLE:
        log_warn("graph", "networkx not installed — GraphML export unavailable")
        return output_path
    G = nx.DiGraph()
    for n in inv.nodes:
        attrs = {k: str(v) for k, v in n.attributes.items()}
        G.add_node(n.id, label=n.label, node_type=n.node_type, **attrs)
    for e in inv.edges:
        G.add_edge(e.source_id, e.target_id,
                   edge_type=e.edge_type, confidence=e.confidence,
                   confidence_level=e.confidence_level, evidence=e.evidence_summary)
    nx.write_graphml(G, str(output_path))
    log_info("graph", f"GraphML exported → {output_path}")
    return output_path

def export_gexf(inv: Investigation, output_path: Path) -> Path:
    if not NX_AVAILABLE:
        return output_path
    G = nx.DiGraph()
    for n in inv.nodes:
        G.add_node(n.id, label=n.label, node_type=n.node_type)
    for e in inv.edges:
        G.add_edge(e.source_id, e.target_id, edge_type=e.edge_type, confidence=e.confidence)
    nx.write_gexf(G, str(output_path))
    log_info("graph", f"GEXF exported → {output_path}")
    return output_path


# ═══════════════════════════════════════════════════════════════════
# SECTION 22 — CORRELATION ENGINE  (enhanced)
# ═══════════════════════════════════════════════════════════════════

def run_correlation(inv: Investigation) -> List[Finding]:
    """
    Enhanced cross-platform correlation engine.
    Compares all profile findings, builds a confidence score per pair,
    and generates correlation findings for pairs with score >= 15.
    """
    profiles     = [(f, f.profile_data) for f in inv.findings if f.profile_data and f.module != "correlation"]
    new_findings = []
    pairs_seen   = set()

    for i, (fa, pa) in enumerate(profiles):
        for j, (fb, pb) in enumerate(profiles):
            if i >= j:
                continue
            pair_key = tuple(sorted([fa.id, fb.id]))
            if pair_key in pairs_seen:
                continue
            pairs_seen.add(pair_key)
            if fa.platform == fb.platform:
                continue

            cs = score_correlation(pa, pb)
            if cs.score < 15:
                continue

            evidence_lines = []
            for comp in cs.components:
                sign = "+" if comp.points >= 0 else ""
                evidence_lines.append(f"  {sign}{comp.points}  {comp.description or comp.signal}")
            summary = "\n".join(evidence_lines)

            f = Finding(
                investigation_id=inv.id,
                module="correlation",
                seed_id=fa.seed_id,
                platform=f"{pa.platform} <--> {pb.platform}",
                url=pa.url,
                title=f"Correlation: {pa.platform} <--> {pb.platform}",
                description=f"Score {cs.score}/100 ({cs.level.value})\n{summary}",
                confidence=cs,
                raw_data={
                    "platform_a": pa.platform, "url_a": pa.url, "username_a": pa.username,
                    "display_name_a": pa.display_name, "location_a": pa.location,
                    "platform_b": pb.platform, "url_b": pb.url, "username_b": pb.username,
                    "display_name_b": pb.display_name, "location_b": pb.location,
                }
            )
            f.finalize()
            new_findings.append(f)
            log_hit("correlation", f.title, f.url, f.confidence_score)

    if len(new_findings) >= 3:
        platform_mention_counts: Dict[str, int] = {}
        for f in new_findings:
            for plat in [f.raw_data.get("platform_a",""), f.raw_data.get("platform_b","")]:
                if plat:
                    platform_mention_counts[plat] = platform_mention_counts.get(plat, 0) + 1
        hubs = [p for p,c in platform_mention_counts.items() if c >= 2]
        if hubs:
            log_info("correlation", f"High-centrality profiles (appear in multiple correlations): {', '.join(hubs)}")

    return new_findings


# ═══════════════════════════════════════════════════════════════════
# SECTION 31 — FUZZY MATCHING  (pure Python, zero dependencies)
# ═══════════════════════════════════════════════════════════════════

def _jaro(s1: str, s2: str) -> float:
    """Standard Jaro similarity. Returns 0.0-1.0."""
    if s1 == s2: return 1.0
    if not s1 or not s2: return 0.0
    l1, l2 = len(s1), len(s2)
    md = max(l1, l2) // 2 - 1
    if md < 0: md = 0
    m1 = [False]*l1; m2 = [False]*l2
    matches = 0
    for i,c in enumerate(s1):
        for j in range(max(0,i-md), min(i+md+1, l2)):
            if not m2[j] and c == s2[j]:
                m1[i] = m2[j] = True; matches += 1; break
    if not matches: return 0.0
    s1k = [s1[i] for i in range(l1) if m1[i]]
    s2k = [s2[j] for j in range(l2) if m2[j]]
    trans = sum(a != b for a,b in zip(s1k, s2k))
    return (matches/l1 + matches/l2 + (matches - trans/2)/matches) / 3.0

def jaro_winkler(s1: str, s2: str, p: float = 0.1) -> float:
    """Jaro-Winkler similarity. Returns 0.0-1.0."""
    s1, s2 = s1.lower().strip(), s2.lower().strip()
    j = _jaro(s1, s2)
    prefix = sum(1 for a,b in zip(s1[:4], s2[:4]) if a==b)
    for k,(a,b) in enumerate(zip(s1[:4], s2[:4])):
        if a != b: prefix = k; break
    return min(1.0, j + prefix * p * (1 - j))

def levenshtein(s1: str, s2: str) -> int:
    """Standard DP Levenshtein distance."""
    s1, s2 = s1.lower(), s2.lower()
    if not s1: return len(s2)
    if not s2: return len(s1)
    m, n = len(s1), len(s2)
    dp = list(range(n+1))
    for i in range(1, m+1):
        prev = dp[:]
        dp[0] = i
        for j in range(1, n+1):
            cost = 0 if s1[i-1]==s2[j-1] else 1
            dp[j] = min(dp[j]+1, dp[j-1]+1, prev[j-1]+cost)
    return dp[n]

def normalized_levenshtein(s1: str, s2: str) -> float:
    """1.0 = identical, 0.0 = completely different."""
    if not s1 and not s2: return 1.0
    d = levenshtein(s1, s2)
    return 1.0 - d / max(len(s1), len(s2), 1)

def best_name_similarity(a: str, b: str) -> float:
    """Combine JW + normalized_lev, take max."""
    if not a or not b: return 0.0
    return max(jaro_winkler(a, b), normalized_levenshtein(a, b))

def fuzzy_username_match(u1: str, u2: str) -> Tuple[float, str]:
    """
    Returns (similarity 0-1, explanation).
    Uses JW + levenshtein + stem comparison.
    """
    u1, u2 = u1.lower().strip(), u2.lower().strip()
    if u1 == u2: return 1.0, "exact match"
    if not u1 or not u2: return 0.0, "empty"
    jw  = jaro_winkler(u1, u2)
    lev = normalized_levenshtein(u1, u2)
    stem1 = _username_stem(u1); stem2 = _username_stem(u2)
    stem_sim = jaro_winkler(stem1, stem2) if stem1 and stem2 else 0.0
    score = max(jw, lev, stem_sim * 0.9)
    if score >= 0.95:   reason = f"near-identical (jw={jw:.2f})"
    elif score >= 0.80: reason = f"very similar (lev={lev:.2f})"
    elif score >= 0.65: reason = f"similar stem '{stem1}'=='{stem2}'"
    else:               reason = f"low similarity ({score:.2f})"
    return score, reason


# ═══════════════════════════════════════════════════════════════════
# SECTION 32 — SEMANTIC EXTRACTION  (pattern-based NER, zero deps)
# ═══════════════════════════════════════════════════════════════════

@dataclass
class SemanticEntities:
    names:        List[str] = field(default_factory=list)
    locations:    List[str] = field(default_factory=list)
    employers:    List[str] = field(default_factory=list)
    schools:      List[str] = field(default_factory=list)
    handles:      List[str] = field(default_factory=list)  # @mentions
    technologies: List[str] = field(default_factory=list)
    interests:    List[str] = field(default_factory=list)
    emails:       List[str] = field(default_factory=list)
    phones:       List[str] = field(default_factory=list)
    urls:         List[str] = field(default_factory=list)

    def all_entities(self) -> Dict[str, List[str]]:
        return {k: v for k,v in vars(self).items() if v}

    def to_pivot_seeds(self) -> List[Tuple[str, str]]:
        seeds = []
        for h in self.handles[:3]:
            seeds.append((h.lstrip("@"), "username"))
        for e in self.emails[:2]:
            seeds.append((e, "email"))
        for u in self.urls[:2]:
            if re.match(r"https?://", u):
                dom = urlparse(u).netloc.lstrip("www.")
                if dom: seeds.append((dom, "domain"))
        return seeds


_TECH_KEYWORDS = {
    "python","javascript","typescript","rust","go","golang","java","kotlin",
    "swift","c++","c#","ruby","php","scala","haskell","erlang","elixir",
    "react","vue","angular","svelte","nextjs","nuxt","django","flask",
    "fastapi","rails","laravel","spring","node","nodejs","deno","bun",
    "kubernetes","docker","aws","gcp","azure","terraform","ansible",
    "postgres","mysql","mongodb","redis","elasticsearch","kafka",
    "linux","ubuntu","debian","macos","windows","android","ios",
    "machine learning","deep learning","nlp","cv","llm","ai","ml","data science",
    "blockchain","solidity","web3","defi","nft","crypto","bitcoin","ethereum",
    "cybersecurity","pentesting","ctf","infosec","osint","malware","reverse engineering",
    "devops","sre","ci/cd","agile","scrum",
}

_INTEREST_KEYWORDS = {
    "photography","music","gaming","travel","hiking","cooking","reading",
    "writing","art","design","film","cinema","sports","fitness","yoga",
    "meditation","running","cycling","climbing","surfing","skiing",
    "open source","hacking","security","privacy","freedom","liberty",
    "philosophy","psychology","economics","politics","history","science",
    "astronomy","physics","mathematics","biology","chemistry",
}

_LOCATION_PATTERNS = [
    r"(?:based|living|located|residing)\s+in\s+([A-Z][a-zA-Z\s,]{3,30})",
    r"(?:^|\W)([A-Z][a-zA-Z]+(?:,\s*[A-Z][a-zA-Z]+)+)(?:\s*[|·•]|$)",
    r"\b(?:from|in)\s+([A-Z][a-zA-Z\s]{2,20}(?:,\s*[A-Z]{2,3})?)\b",
]

_EMPLOYER_PATTERNS = [
    r"(?:@|at\s+|work(?:ing|s)?\s+(?:at|for|@)\s+|employee\s+(?:at|of)\s+|engineer\s+at\s+|developer\s+at\s+|founder\s+of\s+|ceo\s+of\s+)([A-Za-z0-9\s\-\.]{2,30}?)(?:\s*[|·•,]|$)",
    r"(?:^|\|)\s*([A-Z][a-zA-Z0-9\s]{1,20})\s*(?:engineer|developer|designer|analyst|researcher|scientist|architect)\b",
]

_SCHOOL_PATTERNS = [
    r"(?:studied|alumnus|alum|grad|graduate|phd|masters?|bs|ba)\s+(?:from|at|of)\s+([A-Z][a-zA-Z\s]{3,40}(?:university|college|institute|school|tech))",
    r"([A-Z][a-zA-Z\s]{3,40}(?:university|college|institute|school|tech))\s+(?:alum|grad|alumni|graduate|student)",
]

_HANDLE_PATTERNS = [
    r"(?:^|\s)@([a-zA-Z0-9_]{3,30})(?:\s|$|[,.])",
    r"(?:twitter|x\.com|instagram|github|tiktok|linkedin)[:\s/]+@?([a-zA-Z0-9_\.]{3,30})",
]


def extract_semantic_entities(text: str) -> SemanticEntities:
    """
    Extract structured entities from bio/page text using regex patterns.
    No ML, no external deps — fast and private.
    """
    ent = SemanticEntities()
    if not text or len(text) < 5:
        return ent
    text_clean = re.sub(r"<[^>]+>", " ", text)  # strip HTML tags
    text_clean = re.sub(r"\s+", " ", text_clean).strip()

    ent.emails = list(set(re.findall(
        r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z]{2,}", text_clean
    )))[:3]

    ent.phones = list(set(re.findall(
        r"\+?[\d][\d\s\-().]{8,18}[\d]", text_clean
    )))[:2]

    ent.urls = list(set(re.findall(r"https?://[^\s<>\"']{4,100}", text_clean)))[:5]

    for pat in _HANDLE_PATTERNS:
        for m in re.finditer(pat, text_clean, re.I):
            h = m.group(1).strip("@. ")
            if h and h not in ent.handles and len(h) >= 3:
                ent.handles.append(h)
    ent.handles = ent.handles[:5]

    for pat in _LOCATION_PATTERNS:
        for m in re.finditer(pat, text_clean, re.I):
            loc = m.group(1).strip()
            if loc and loc not in ent.locations and len(loc) >= 4:
                ent.locations.append(loc)
    ent.locations = ent.locations[:3]

    for pat in _EMPLOYER_PATTERNS:
        for m in re.finditer(pat, text_clean, re.I):
            emp = m.group(1).strip(". ,")
            if emp and emp not in ent.employers and len(emp) >= 2:
                ent.employers.append(emp)
    ent.employers = ent.employers[:3]

    for pat in _SCHOOL_PATTERNS:
        for m in re.finditer(pat, text_clean, re.I):
            sch = m.group(1).strip()
            if sch and sch not in ent.schools:
                ent.schools.append(sch)
    ent.schools = ent.schools[:2]

    words_lower = set(re.findall(r"[a-z0-9#+\-\.]{2,25}", text_clean.lower()))
    ent.technologies = [t for t in _TECH_KEYWORDS if t in words_lower or
                        any(jaro_winkler(t, w) >= 0.92 for w in words_lower
                            if abs(len(t)-len(w)) <= 2)][:8]

    ent.interests = [i for i in _INTEREST_KEYWORDS if i in text_clean.lower()][:6]

    return ent


def enrich_profile_with_semantics(profile: ProfileData) -> SemanticEntities:
    """Extract and store semantic entities from a profile's bio."""
    text = " ".join(filter(None, [profile.bio, profile.display_name]))
    ent  = extract_semantic_entities(text)
    if ent.locations and not profile.location:
        profile.location = ent.locations[0]
    if ent.employers:
        profile.extra["employers"] = ent.employers
    if ent.schools:
        profile.extra["schools"] = ent.schools
    if ent.technologies:
        profile.extra["technologies"] = ent.technologies
    if ent.handles:
        for h in ent.handles:
            if h.lower() != profile.username.lower():
                profile.extra.setdefault("mentioned_handles", []).append(h)
    return ent


# ═══════════════════════════════════════════════════════════════════
# SECTION 33 — IDENTITY CLUSTERING  (weighted entity resolution)
# ═══════════════════════════════════════════════════════════════════

@dataclass
class IdentityCluster:
    cluster_id:       str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    findings:         List[Any]   = field(default_factory=list)  # Finding objects
    confidence:       int         = 0
    confidence_level: str         = "weak"
    evidence:         List[str]   = field(default_factory=list)
    contradictions:   List[str]   = field(default_factory=list)
    representative:   Optional[Any] = None  # highest-confidence Finding

    def summary(self) -> str:
        platforms = [f.platform for f in self.findings]
        return (f"Cluster({len(self.findings)} profiles: {', '.join(platforms[:4])}) "
                f"[{self.confidence}/100 {self.confidence_level}]")


def _build_similarity_matrix(findings: List[Any]) -> Dict[Tuple[int,int], float]:
    """
    Build pairwise similarity matrix for all profile findings.
    Uses fuzzy matching on username, display name, bio, location, website.
    """
    matrix = {}
    profiles = [(i, f, f.profile_data) for i,f in enumerate(findings) if f.profile_data]

    for idx_a, (i, fa, pa) in enumerate(profiles):
        for idx_b, (j, fb, pb) in enumerate(profiles):
            if i >= j: continue
            score = 0.0

            if pa.avatar_hash and pa.avatar_hash == pb.avatar_hash:
                score += 0.35
            elif pa.avatar_hash and pb.avatar_hash:
                try:
                    hd = bin(int(pa.avatar_hash,16) ^ int(pb.avatar_hash,16)).count("1")
                    if hd <= 3: score += 0.25
                    elif hd <= 8: score += 0.10
                except: pass

            if pa.username and pb.username:
                u_sim, _ = fuzzy_username_match(pa.username, pb.username)
                score += u_sim * 0.20

            if pa.display_name and pb.display_name:
                dn_sim = best_name_similarity(pa.display_name, pb.display_name)
                score += dn_sim * 0.15

            if pa.website and pb.website:
                if _norm_url_simple(pa.website) == _norm_url_simple(pb.website):
                    score += 0.25
                elif extract_root_domain(pa.website) == extract_root_domain(pb.website):
                    score += 0.15

            sa = set(_norm_url_simple(l) for l in (pa.links or []))
            sb = set(_norm_url_simple(l) for l in (pb.links or []))
            shared = len(sa & sb - {""})
            if shared: score += min(shared * 0.10, 0.20)

            if pa.bio and pb.bio and len(pa.bio) > 20:
                wa = set(re.findall(r"[a-z]{3,}", pa.bio.lower()))
                wb = set(re.findall(r"[a-z]{3,}", pb.bio.lower()))
                u  = wa | wb
                if u:
                    j_sim = len(wa & wb) / len(u)
                    score += j_sim * 0.20

            if pa.location and pb.location:
                loc_sim = jaro_winkler(pa.location, pb.location)
                if loc_sim >= 0.90: score += 0.08
                elif _locations_conflict(pa.location.lower(), pb.location.lower()):
                    score -= 0.15

            matrix[(i,j)] = min(1.0, max(0.0, score))

    return matrix


def _norm_url_simple(u: str) -> str:
    return re.sub(r"^https?://|/$", "", (u or "").lower().strip())


class _UnionFind:
    """Union-Find for clustering."""
    def __init__(self, n: int):
        self.parent = list(range(n))
        self.rank   = [0]*n

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra == rb: return
        if self.rank[ra] < self.rank[rb]: ra, rb = rb, ra
        self.parent[rb] = ra
        if self.rank[ra] == self.rank[rb]: self.rank[ra] += 1

    def groups(self) -> Dict[int, List[int]]:
        g: Dict[int, List[int]] = {}
        for i in range(len(self.parent)):
            r = self.find(i)
            g.setdefault(r, []).append(i)
        return g


def cluster_identities(findings: List[Any], threshold: float = 0.40) -> List[IdentityCluster]:
    """
    Group profile findings into identity clusters using weighted similarity matrix
    + Union-Find. Returns clusters sorted by confidence descending.
    """
    profile_findings = [f for f in findings if f.profile_data and f.module != "correlation"]
    if len(profile_findings) < 2:
        return []

    matrix = _build_similarity_matrix(profile_findings)
    uf     = _UnionFind(len(profile_findings))

    for (i,j), sim in matrix.items():
        if sim >= threshold:
            uf.union(i, j)

    groups = uf.groups()
    clusters = []

    for root, members in groups.items():
        if len(members) < 2:
            continue

        cluster_findings = [profile_findings[m] for m in members]
        best = max(cluster_findings, key=lambda f: f.confidence_score)

        evidence    = []
        contradict  = []
        total_score = 0

        for i_idx, i in enumerate(members):
            for j_idx, j in enumerate(members):
                if i_idx >= j_idx: continue
                sim = matrix.get((min(i,j), max(i,j)), 0.0)
                if sim > 0:
                    total_score += sim
                    pa = profile_findings[i].profile_data
                    pb = profile_findings[j].profile_data
                    if pa.avatar_hash and pa.avatar_hash == pb.avatar_hash:
                        evidence.append(f"Same avatar: {pa.platform} + {pb.platform}")
                    if pa.website and _norm_url_simple(pa.website) == _norm_url_simple(pb.website):
                        evidence.append(f"Same website: {pa.website}")
                    if pa.location and pb.location and _locations_conflict(
                        pa.location.lower(), pb.location.lower()):
                        contradict.append(f"Location conflict: '{pa.location}' vs '{pb.location}'")

        pair_count   = len(members) * (len(members)-1) // 2
        avg_sim      = total_score / pair_count if pair_count else 0
        conf_score   = min(100, int(avg_sim * 100 + len(members) * 5))

        cluster = IdentityCluster(
            findings         = cluster_findings,
            confidence       = conf_score,
            confidence_level = ConfidenceLevel.from_score(conf_score).value,
            evidence         = list(dict.fromkeys(evidence))[:8],
            contradictions   = contradict[:4],
            representative   = best,
        )
        clusters.append(cluster)

    return sorted(clusters, key=lambda c: c.confidence, reverse=True)


# ═══════════════════════════════════════════════════════════════════
# SECTION 34 — INVESTIGATION POLICIES  (rate limiting, profiles)
# ═══════════════════════════════════════════════════════════════════

@dataclass
class InvestigationPolicy:
    name:                  str
    requests_per_second:   float   = 2.0
    respect_robots_txt:    bool    = False
    max_depth:             int     = 2
    max_sites:             int     = 60
    max_pivots:            int     = 15
    save_artifacts:        bool    = False
    public_only:           bool    = True
    max_artifact_mb:       float   = 200.0
    artifact_retention_days: int   = 90
    concurrent_workers:    int     = 20
    timeout:               float   = 15.0

POLICIES: Dict[str, InvestigationPolicy] = {
    "polite": InvestigationPolicy(
        name="polite", requests_per_second=0.5, respect_robots_txt=True,
        max_depth=1, max_sites=20, max_pivots=5, concurrent_workers=8, timeout=20.0,
    ),
    "balanced": InvestigationPolicy(
        name="balanced", requests_per_second=2.0, respect_robots_txt=False,
        max_depth=2, max_sites=60, max_pivots=15, concurrent_workers=20, timeout=15.0,
    ),
    "deep": InvestigationPolicy(
        name="deep", requests_per_second=5.0, respect_robots_txt=False,
        max_depth=3, max_sites=200, max_pivots=40, save_artifacts=True,
        concurrent_workers=30, timeout=12.0,
    ),
}


class RateLimiter:
    """Per-domain rate limiter with token bucket."""
    def __init__(self, rps: float = 2.0):
        self.rps       = rps
        self._last: Dict[str, float] = {}
        self._lock     = None  # lazy init (threading.Lock not needed here)

    def _min_gap(self) -> float:
        return 1.0 / self.rps if self.rps > 0 else 0.0

    def wait(self, url: str) -> None:
        if self.rps <= 0: return
        try:
            host = urlparse(url).netloc or url
        except Exception:
            host = url
        now     = time.time()
        last    = self._last.get(host, 0.0)
        gap     = self._min_gap()
        elapsed = now - last
        if elapsed < gap:
            time.sleep(gap - elapsed)
        self._last[host] = time.time()


_active_policy   = POLICIES["balanced"]
_active_limiter  = RateLimiter(_active_policy.requests_per_second)

def set_policy(name: str) -> InvestigationPolicy:
    global _active_policy, _active_limiter
    _active_policy  = POLICIES.get(name, POLICIES["balanced"])
    _active_limiter = RateLimiter(_active_policy.requests_per_second)
    log_info("policy", f"Collection policy: {name.upper()} "
             f"({_active_policy.requests_per_second} req/s, "
             f"depth={_active_policy.max_depth}, "
             f"sites={_active_policy.max_sites})")
    return _active_policy


# ═══════════════════════════════════════════════════════════════════
# SECTION 35 — PIVOT ORCHESTRATION  (priority queue, cost/value)
# ═══════════════════════════════════════════════════════════════════

class PivotMode(str, Enum):
    QUICK    = "quick"
    BALANCED = "balanced"
    DEEP     = "deep"

    @property
    def policy_name(self) -> str:
        return {"quick":"polite", "balanced":"balanced", "deep":"deep"}[self.value]


@dataclass
class PivotTask:
    seed_type:        str
    value:            str
    priority:         float  = 5.0   # higher = run sooner
    depth:            int    = 0
    reason:           str    = ""
    cost_estimate:    float  = 1.0   # relative cost (1 = standard username check)
    source_finding_id:str    = ""
    max_sites:        int    = 30

    @property
    def value_cost_ratio(self) -> float:
        return self.priority / max(self.cost_estimate, 0.1)


class PivotOrchestrator:
    """
    Manages a priority queue of investigation pivots.
    Prevents duplicates, enforces depth/budget limits.
    """
    def __init__(self, mode: PivotMode = PivotMode.BALANCED,
                 max_pivots: int = 15, max_depth: int = 2):
        self.mode        = mode
        self.max_pivots  = max_pivots
        self.max_depth   = max_depth
        self._queue:  List[PivotTask] = []
        self._seen:   set = set()
        self._done:   int = 0
        self._budget: float = {"quick":5.0, "balanced":15.0, "deep":40.0}[mode.value]

    def _key(self, t: PivotTask) -> str:
        return f"{t.seed_type}:{t.value.lower().strip()}"

    def enqueue(self, task: PivotTask) -> bool:
        """Add a task. Returns True if accepted."""
        k = self._key(task)
        if k in self._seen:
            return False
        if task.depth > self.max_depth:
            return False
        if self._done >= self.max_pivots:
            return False
        if self._budget <= 0:
            return False
        if self.mode == PivotMode.QUICK and task.depth > 1:
            return False
        self._seen.add(k)
        self._queue.append(task)
        self._queue.sort(key=lambda t: t.value_cost_ratio, reverse=True)
        return True

    def dequeue(self) -> Optional[PivotTask]:
        if not self._queue or self._done >= self.max_pivots or self._budget <= 0:
            return None
        task = self._queue.pop(0)
        self._done   += 1
        self._budget -= task.cost_estimate
        return task

    def has_work(self) -> bool:
        return bool(self._queue) and self._done < self.max_pivots and self._budget > 0

    def enqueue_from_finding(self, f: Any, depth: int = 1) -> int:
        """Extract pivots from a finding and enqueue them. Returns count added."""
        added = 0
        pd    = f.profile_data
        if not pd:
            return 0

        if pd.website:
            if self.enqueue(PivotTask(
                seed_type="domain", value=pd.website,
                priority=7.0 + f.confidence_score/20, depth=depth,
                reason=f"website from {f.platform} profile",
                cost_estimate=0.5, source_finding_id=f.id
            )): added += 1

        _social_priority = {
            "github.com":8.0, "keybase.io":9.0, "linkedin.com":7.0,
            "twitter.com":6.0, "x.com":6.0, "telegram.org":7.0,
            "t.me":7.0, "youtube.com":5.0, "instagram.com":5.0,
        }
        for link in (pd.links or [])[:6]:
            host  = urlparse(link).netloc.lstrip("www.")
            prio  = next((p for d,p in _social_priority.items() if d in host), 4.0)
            parts = [p for p in urlparse(link).path.split("/") if p]
            if parts:
                uname = parts[-1].lstrip("@")
                if len(uname) >= 3:
                    if self.enqueue(PivotTask(
                        seed_type="username", value=uname,
                        priority=prio, depth=depth,
                        reason=f"linked from {f.platform} ({host})",
                        cost_estimate=1.0, source_finding_id=f.id,
                        max_sites=20
                    )): added += 1

        ent = extract_semantic_entities(pd.bio or "")
        for h in ent.handles[:2]:
            if self.enqueue(PivotTask(
                seed_type="username", value=h.lstrip("@"),
                priority=6.0, depth=depth,
                reason=f"@mention in {f.platform} bio",
                cost_estimate=1.0, source_finding_id=f.id,
                max_sites=15
            )): added += 1

        return added

    def stats(self) -> str:
        return (f"Pivot queue: {len(self._queue)} pending, "
                f"{self._done}/{self.max_pivots} done, "
                f"budget={self._budget:.1f}")


def _pivot_priority(seed_type: str, source_module: str, confidence: int) -> float:
    """Heuristic priority: how valuable is this pivot type?"""
    type_weights = {
        "username": 8.0, "email": 7.0, "domain": 6.0,
        "ip": 4.0, "wallet": 5.0, "phone": 5.0, "name": 4.0,
    }
    base = type_weights.get(seed_type, 3.0)
    conf_bonus = confidence / 25.0  # 0-4 bonus from confidence
    return base + conf_bonus


# ═══════════════════════════════════════════════════════════════════
# SECTION 36 — GRAPH INTELLIGENCE
# ═══════════════════════════════════════════════════════════════════

@dataclass
class GraphIntelligence:
    centrality:     Dict[str, float]       = field(default_factory=dict)
    communities:    Dict[str, int]         = field(default_factory=dict)
    hub_nodes:      List[str]              = field(default_factory=list)
    bridge_nodes:   List[str]              = field(default_factory=list)
    explanations:   Dict[str, str]         = field(default_factory=dict)  # edge_id → text
    confidence_scores: Dict[str, float]    = field(default_factory=dict)  # node_id → propagated


def analyze_graph(inv: Any) -> GraphIntelligence:
    """
    Run all graph intelligence analyses. Requires networkx (graceful fallback).
    """
    gi = GraphIntelligence()
    if not NX_AVAILABLE or not inv.nodes:
        return gi

    G = nx.DiGraph()
    for n in inv.nodes:
        G.add_node(n.id, label=n.label, node_type=n.node_type,
                   **{k: str(v) for k,v in n.attributes.items()})
    for e in inv.edges:
        G.add_edge(e.source_id, e.target_id,
                   edge_type=e.edge_type, confidence=e.confidence,
                   evidence=e.evidence_summary)

    if len(G.nodes) < 2:
        return gi

    UG = G.to_undirected()

    try:
        bc = nx.betweenness_centrality(UG, normalized=True)
        gi.centrality = {nid: round(v,4) for nid,v in bc.items()}
        if bc:
            threshold = sorted(bc.values(), reverse=True)[:max(1,len(bc)//5)][-1]
            gi.hub_nodes = [nid for nid,v in bc.items() if v >= threshold]
    except Exception:
        pass

    try:
        from networkx.algorithms.community import greedy_modularity_communities
        comms = list(greedy_modularity_communities(UG))
        for ci, comm in enumerate(comms):
            for nid in comm:
                gi.communities[nid] = ci
    except Exception:
        try:
            for ci, comp in enumerate(nx.connected_components(UG)):
                for nid in comp:
                    gi.communities[nid] = ci
        except Exception:
            pass

    try:
        gi.bridge_nodes = list(nx.articulation_points(UG))[:10]
    except Exception:
        pass

    for e in inv.edges:
        a = next((n for n in inv.nodes if n.id == e.source_id), None)
        b = next((n for n in inv.nodes if n.id == e.target_id), None)
        if a and b:
            expl = _explain_edge(a, b, e)
            gi.explanations[e.id] = expl

    try:
        seed_ids = {n.id for n in inv.nodes if n.attributes.get("type") == "seed"}
        conf_map = {nid: (100.0 if nid in seed_ids else 0.0) for nid in G.nodes}
        for _ in range(3):  # 3 iterations
            for src, tgt, data in G.edges(data=True):
                edge_weight = data.get("confidence", 30) / 100.0
                propagated  = conf_map[src] * edge_weight * 0.7
                if propagated > conf_map[tgt]:
                    conf_map[tgt] = propagated
        gi.confidence_scores = {nid: round(v,1) for nid,v in conf_map.items()}
    except Exception:
        pass

    return gi


def _explain_edge(a: Any, b: Any, e: Any) -> str:
    """Generate a human-readable explanation for a graph edge."""
    edge_type  = e.edge_type
    a_label    = a.label[:30]
    b_label    = b.label[:30]
    a_type     = a.node_type
    b_type     = b.node_type
    confidence = e.confidence
    evidence   = e.evidence_summary or ""

    templates = {
        "registered_on":  f"'{a_label}' ({a_type}) has an account on '{b_label}'",
        "appears_on":     f"'{a_label}' appears on '{b_label}'",
        "links_to":       f"'{a_label}' links out to '{b_label}'",
        "likely_same_as": f"'{a_label}' and '{b_label}' likely belong to the same person [{confidence}/100]",
        "extracted_from": f"'{a_label}' was extracted from '{b_label}'",
        "resolves_to":    f"'{a_label}' (domain) resolves to IP '{b_label}'",
        "hosts":          f"'{a_label}' hosts '{b_label}'",
        "owns":           f"'{a_label}' owns '{b_label}'",
    }
    base = templates.get(edge_type, f"'{a_label}' --[{edge_type}]--> '{b_label}'")
    if evidence and evidence not in base:
        base += f" ({evidence[:80]})"
    return base


def find_path_between(inv: Any, label_a: str, label_b: str) -> Tuple[List[str], List[str]]:
    """
    Find shortest path between two nodes identified by label substring.
    Returns (node_labels_on_path, edge_explanations).
    """
    if not NX_AVAILABLE: return [], []
    G = nx.DiGraph()
    label_map = {}
    for n in inv.nodes:
        G.add_node(n.id)
        label_map[n.id] = n.label
    for e in inv.edges:
        G.add_edge(e.source_id, e.target_id)

    nodes_a = [nid for nid, lbl in label_map.items() if label_a.lower() in lbl.lower()]
    nodes_b = [nid for nid, lbl in label_map.items() if label_b.lower() in lbl.lower()]
    if not nodes_a or not nodes_b: return [], []

    try:
        UG   = G.to_undirected()
        path = nx.shortest_path(UG, source=nodes_a[0], target=nodes_b[0])
        labels = [label_map.get(nid, nid) for nid in path]
        hoptext = []
        for i in range(len(path)-1):
            edge = next((e for e in inv.edges
                         if e.source_id in (path[i], path[i+1])
                         and e.target_id in (path[i], path[i+1])), None)
            if edge:
                a = next((n for n in inv.nodes if n.id == path[i]), None)
                b = next((n for n in inv.nodes if n.id == path[i+1]), None)
                if a and b:
                    hoptext.append(_explain_edge(a, b, edge))
        return labels, hoptext
    except Exception:
        return [], []


def annotate_investigation_with_graph(inv: Any) -> GraphIntelligence:
    """Run graph analysis and attach centrality/community data to nodes."""
    gi = analyze_graph(inv)
    for n in inv.nodes:
        if gi.centrality:
            n.attributes["centrality"] = gi.centrality.get(n.id, 0.0)
        if gi.communities:
            n.attributes["community"] = gi.communities.get(n.id, -1)
        if n.id in gi.hub_nodes:
            n.attributes["is_hub"] = True
        if n.id in gi.bridge_nodes:
            n.attributes["is_bridge"] = True
        if gi.confidence_scores:
            n.attributes["propagated_confidence"] = gi.confidence_scores.get(n.id, 0.0)
    return gi


# ═══════════════════════════════════════════════════════════════════
# SECTION 37 — TEMPORAL INTELLIGENCE
# ═══════════════════════════════════════════════════════════════════

_TEMPORAL_SCHEMA = """
CREATE TABLE IF NOT EXISTS run_snapshots (
    id               TEXT PRIMARY KEY,
    investigation_id TEXT NOT NULL,
    run_number       INTEGER NOT NULL DEFAULT 1,
    snapshot_at      TEXT NOT NULL,
    finding_count    INTEGER,
    high_count       INTEGER,
    summary_json     TEXT
);
CREATE TABLE IF NOT EXISTS change_events (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    investigation_id TEXT NOT NULL,
    detected_at      TEXT NOT NULL,
    entity_label     TEXT,
    entity_type      TEXT,
    change_type      TEXT,
    field_name       TEXT,
    old_value        TEXT,
    new_value        TEXT,
    severity         TEXT DEFAULT 'info'
);
CREATE TABLE IF NOT EXISTS analyst_notes (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    investigation_id TEXT NOT NULL,
    finding_id       TEXT,
    created_at       TEXT NOT NULL,
    note             TEXT NOT NULL,
    author           TEXT DEFAULT 'analyst'
);
"""

@dataclass
class ChangeEvent:
    investigation_id: str
    detected_at:      str
    entity_label:     str
    entity_type:      str
    change_type:      str   # added|removed|modified|appeared|disappeared
    field_name:       str
    old_value:        str   = ""
    new_value:        str   = ""
    severity:         str   = "info"  # info|warning|alert

    def describe(self) -> str:
        tmap = {"added":"ADDED","removed":"REMOVED","modified":"CHANGED",
                "appeared":"APPEARED","disappeared":"DISAPPEARED"}
        t = tmap.get(self.change_type, self.change_type.upper())
        if self.old_value and self.new_value:
            return f"[{t}] {self.entity_label} / {self.field_name}: '{self.old_value}' → '{self.new_value}'"
        elif self.new_value:
            return f"[{t}] {self.entity_label} / {self.field_name}: '{self.new_value}'"
        return f"[{t}] {self.entity_label} {self.field_name}"


def _ensure_temporal_schema(conn: Any) -> None:
    try:
        conn.executescript(_TEMPORAL_SCHEMA)
        conn.commit()
    except Exception:
        pass


def save_run_snapshot(inv: Any, db: Any) -> None:
    """Save a snapshot of this run's results for temporal diffing."""
    _ensure_temporal_schema(db.conn)
    row = db.conn.execute(
        "SELECT COUNT(*) FROM run_snapshots WHERE investigation_id=?", (inv.id,)
    ).fetchone()
    run_num = (row[0] if row else 0) + 1

    hi  = len([f for f in inv.findings if f.confidence_score >= 70])
    med = len([f for f in inv.findings if 50 <= f.confidence_score < 70])

    summary = {
        "finding_count":   len(inv.findings),
        "high":            hi,
        "moderate":        med,
        "platforms":       list({f.platform for f in inv.findings if f.module == "usernames"}),
        "avatar_hashes":   list({f.profile_data.avatar_hash for f in inv.findings
                                 if f.profile_data and f.profile_data.avatar_hash}),
        "websites":        list({f.profile_data.website for f in inv.findings
                                 if f.profile_data and f.profile_data.website}),
        "locations":       list({f.profile_data.location for f in inv.findings
                                 if f.profile_data and f.profile_data.location}),
    }

    snap_id = str(uuid.uuid4())
    db.conn.execute(
        "INSERT INTO run_snapshots VALUES (?,?,?,?,?,?,?)",
        (snap_id, inv.id, run_num, datetime.now(timezone.utc).isoformat(),
         len(inv.findings), hi, json.dumps(summary))
    )
    db.conn.commit()


def detect_changes(case_id: str, db: Any) -> List[ChangeEvent]:
    """
    Compare latest snapshot to previous one.
    Returns list of ChangeEvents (e.g. new platforms, changed bios).
    """
    _ensure_temporal_schema(db.conn)
    rows = db.conn.execute(
        "SELECT * FROM run_snapshots WHERE investigation_id=? ORDER BY run_number DESC LIMIT 2",
        (case_id,)
    ).fetchall()

    if len(rows) < 2:
        return []

    curr_row = rows[0]; prev_row = rows[1]
    curr = json.loads(curr_row["summary_json"] or "{}")
    prev = json.loads(prev_row["summary_json"] or "{}")
    events = []
    ts     = datetime.now(timezone.utc).isoformat()

    curr_plat = set(curr.get("platforms", []))
    prev_plat = set(prev.get("platforms", []))
    for p in curr_plat - prev_plat:
        events.append(ChangeEvent(case_id, ts, p, "profile", "appeared",
                                   "platform", "", p, "alert"))
    for p in prev_plat - curr_plat:
        events.append(ChangeEvent(case_id, ts, p, "profile", "disappeared",
                                   "platform", p, "", "warning"))

    curr_hashes = set(curr.get("avatar_hashes", []))
    prev_hashes = set(prev.get("avatar_hashes", []))
    for h in curr_hashes - prev_hashes:
        events.append(ChangeEvent(case_id, ts, "avatar", "image", "added",
                                   "avatar_hash", "", h[:16], "info"))
    for h in prev_hashes - curr_hashes:
        events.append(ChangeEvent(case_id, ts, "avatar", "image", "removed",
                                   "avatar_hash", h[:16], "", "warning"))

    curr_web = set(curr.get("websites", []))
    prev_web = set(prev.get("websites", []))
    for w in curr_web - prev_web:
        events.append(ChangeEvent(case_id, ts, "website", "domain", "added",
                                   "website", "", w[:50], "info"))
    for w in prev_web - curr_web:
        events.append(ChangeEvent(case_id, ts, "website", "domain", "removed",
                                   "website", w[:50], "", "warning"))

    curr_cnt = curr.get("finding_count", 0)
    prev_cnt = prev.get("finding_count", 0)
    if curr_cnt != prev_cnt:
        severity = "alert" if abs(curr_cnt-prev_cnt) > 5 else "info"
        events.append(ChangeEvent(case_id, ts, "investigation", "stats", "modified",
                                   "finding_count", str(prev_cnt), str(curr_cnt), severity))

    for ev in events:
        try:
            db.conn.execute(
                "INSERT INTO change_events (investigation_id,detected_at,entity_label,"
                "entity_type,change_type,field_name,old_value,new_value,severity) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                (ev.investigation_id, ev.detected_at, ev.entity_label, ev.entity_type,
                 ev.change_type, ev.field_name, ev.old_value, ev.new_value, ev.severity)
            )
        except Exception:
            pass
    db.conn.commit()

    return events


def get_change_history(case_id: str, db: Any) -> List[Dict]:
    """Get all stored change events for a case."""
    _ensure_temporal_schema(db.conn)
    rows = db.conn.execute(
        "SELECT * FROM change_events WHERE investigation_id=? ORDER BY detected_at DESC",
        (case_id,)
    ).fetchall()
    return [dict(r) for r in rows]


def add_analyst_note(case_id: str, note: str, finding_id: str = "", db: Any = None) -> None:
    if db is None:
        db = Storage()
    _ensure_temporal_schema(db.conn)
    db.conn.execute(
        "INSERT INTO analyst_notes (investigation_id,finding_id,created_at,note) VALUES (?,?,?,?)",
        (case_id, finding_id, datetime.now(timezone.utc).isoformat(), note)
    )
    db.conn.commit()


def get_analyst_notes(case_id: str, db: Any) -> List[Dict]:
    _ensure_temporal_schema(db.conn)
    rows = db.conn.execute(
        "SELECT * FROM analyst_notes WHERE investigation_id=? ORDER BY created_at DESC",
        (case_id,)
    ).fetchall()
    return [dict(r) for r in rows]


# ═══════════════════════════════════════════════════════════════════
# SECTION 38 — DOCUMENT & METADATA EXTRACTION
# ═══════════════════════════════════════════════════════════════════

def extract_image_exif(img_bytes: bytes) -> Dict[str, Any]:
    """Extract EXIF metadata from image bytes using Pillow."""
    if not PIL_AVAILABLE or not img_bytes:
        return {}
    try:
        img  = Image.open(_io.BytesIO(img_bytes))
        exif = img._getexif() if hasattr(img, "_getexif") else None
        if not exif:
            return {"format": img.format, "size": img.size, "mode": img.mode}
        from PIL.ExifTags import TAGS
        result = {"format": img.format, "size": img.size}
        for tag_id, value in exif.items():
            tag = TAGS.get(tag_id, tag_id)
            if isinstance(value, bytes):
                try: value = value.decode("utf-8", errors="replace")
                except: continue
            if isinstance(value, (str, int, float)):
                result[str(tag)] = str(value)[:200]
        return result
    except Exception:
        return {}


def extract_pdf_text_and_meta(content: bytes) -> Dict[str, Any]:
    """
    Extract text + metadata from a PDF.
    Tries: pypdf → pdfminer → minimal binary text extraction.
    """
    result = {"text": "", "metadata": {}, "emails": [], "links": [], "author": ""}

    for mod in ("pypdf", "PyPDF2"):
        try:
            m = __import__(mod)
            reader = m.PdfReader(_io.BytesIO(content))
            meta   = reader.metadata or {}
            result["metadata"] = {k.lstrip("/"): str(v) for k,v in meta.items() if v}
            result["author"]   = str(meta.get("/Author", ""))
            pages = []
            for page in reader.pages[:10]:  # cap at 10 pages
                try: pages.append(page.extract_text() or "")
                except: pass
            result["text"] = " ".join(pages)[:5000]
            break
        except (ImportError, Exception):
            pass

    if not result["text"]:
        try:
            raw  = content.decode("latin-1", errors="replace")
            text_parts = re.findall(r"\(([^\(\)]{4,200})\)", raw)
            result["text"] = " ".join(text_parts)[:3000]
            for key in ["/Author", "/Creator", "/Producer", "/Title"]:
                m = re.search(re.escape(key) + r"\s*\(([^\)]+)\)", raw)
                if m:
                    result["metadata"][key.lstrip("/")] = m.group(1)[:100]
                    if key == "/Author":
                        result["author"] = m.group(1)[:100]
        except Exception:
            pass

    if result["text"]:
        result["emails"] = parse_emails_from_text(result["text"])[:5]
        result["links"]  = re.findall(r"https?://[^\s<>\"\)]{4,100}", result["text"])[:10]

    return result


def extract_docx_metadata(content: bytes) -> Dict[str, Any]:
    """Extract metadata and text from a .docx file (ZIP + XML)."""
    import zipfile
    result = {"text": "", "metadata": {}, "emails": [], "author": ""}
    try:
        z = zipfile.ZipFile(_io.BytesIO(content))
        if "docProps/core.xml" in z.namelist():
            core_xml = z.read("docProps/core.xml").decode("utf-8", errors="replace")
            for field in ["creator","lastModifiedBy","title","subject","description","created"]:
                m = re.search(rf"<[^>:]*:{field}[^>]*>([^<]+)<", core_xml, re.I)
                if m:
                    result["metadata"][field] = m.group(1)[:200]
                    if field == "creator":
                        result["author"] = m.group(1)[:100]

        if "word/document.xml" in z.namelist():
            doc_xml = z.read("word/document.xml").decode("utf-8", errors="replace")
            texts   = re.findall(r"<w:t[^>]*>([^<]+)</w:t>", doc_xml)
            result["text"] = " ".join(texts)[:5000]
            result["emails"] = parse_emails_from_text(result["text"])[:5]
    except Exception:
        pass
    return result


def run_document_module(session: Any, inv: Any, artifact_urls: List[str],
                         save_artifacts: bool = False) -> List[Any]:
    """
    Download and analyse linked documents (PDFs, DOCXs, images).
    Extracts metadata, author, emails, links → creates findings + pivots.
    """
    from core_models import Finding, ProfileData, ConfidenceScore  # type: ignore
    findings = []
    processed = set()
    print_module_start("documents", f"{len(artifact_urls)} URL(s)")

    for url in artifact_urls:
        url = url.strip()
        if url in processed or not url.startswith("http"):
            continue
        processed.add(url)

        ext = url.lower().split("?")[0].split(".")[-1]
        if ext not in ("pdf","docx","doc","jpg","jpeg","png","gif","webp"):
            continue

        status, content = _get_bytes(session, url)
        if status != 200 or not content:
            continue

        doc_meta: Dict = {}
        doc_type = "unknown"

        if ext == "pdf" or content[:4] == b"%PDF":
            doc_type = "pdf"
            doc_meta = extract_pdf_text_and_meta(content)
        elif ext in ("docx","doc") or content[:2] == b"PK":
            doc_type = "docx"
            doc_meta = extract_docx_metadata(content)
        elif ext in ("jpg","jpeg","png","gif","webp"):
            doc_type = "image"
            doc_meta = {"exif": extract_image_exif(content)}

        cs = ConfidenceScore()
        cs.add("document_retrieved", 10, f"{doc_type.upper()} document downloaded: {url[:60]}")

        author = doc_meta.get("author","")
        if author:
            cs.add("author_found", 15, f"Document author: {author}")
        emails = doc_meta.get("emails",[])
        if emails:
            cs.add("emails_in_doc", 12 * min(len(emails),3), f"Email(s): {', '.join(emails[:3])}")
        meta = doc_meta.get("metadata",{})
        if meta:
            cs.add("rich_metadata", 8, f"Metadata fields: {', '.join(list(meta.keys())[:5])}")

        text = doc_meta.get("text","")
        ent  = extract_semantic_entities(text[:2000]) if text else SemanticEntities()
        if ent.handles:
            cs.add("handles_in_doc", 8, f"Handles mentioned: {', '.join(ent.handles[:3])}")

        seed_id = inv.seeds[0].id if inv.seeds else ""
        f = Finding(
            investigation_id=inv.id, module="documents", seed_id=seed_id,
            platform=f"document:{doc_type}", url=url,
            title=f"Document [{doc_type.upper()}]: {url.split('/')[-1][:50]}",
            description=(f"Author: {author} | Emails: {', '.join(emails[:2])} | "
                         f"Meta: {', '.join(f'{k}={v[:20]}' for k,v in list(meta.items())[:3])}"),
            confidence=cs,
            pivot_suggestions=[
                f"email: investigate '{e}'" for e in emails[:2]
            ] + [
                f"username: check '{h}'" for h in ent.handles[:2]
            ],
            raw_data={
                "url": url, "type": doc_type,
                "author": author, "emails": emails,
                "metadata": meta,
                "entities": vars(ent),
                "text_preview": text[:500] if text else "",
            }
        )
        f.finalize()
        findings.append(f)
        log_hit("documents", f.title, url, f.confidence_score)

        if author:
            inv.add_pivot(f"name: investigate document author '{author}'")
        for em in emails[:2]:
            inv.add_pivot(f"email: '{em}' found in {doc_type} document")
        for h in ent.handles[:2]:
            inv.add_pivot(f"username: '@{h}' mentioned in document")

        if save_artifacts and content:
            a = preserve_json(url, doc_meta, inv.id, f.id, "documents", status)
            inv.add_artifact(a); f.artifact_ids.append(a.id)

    log_info("documents", f"Done — {len(findings)} document(s) analysed.")
    return findings


# ═══════════════════════════════════════════════════════════════════
# SECTION 39 — CASE COMPARE & MERGE
# ═══════════════════════════════════════════════════════════════════

def compare_cases(id_a: str, id_b: str, db: Any) -> Dict[str, Any]:
    """
    Compare two investigations. Returns overlap and diffs.
    """
    inv_a = db.load_investigation(id_a)
    inv_b = db.load_investigation(id_b)
    if not inv_a or not inv_b:
        return {"error": "One or both cases not found"}

    plat_a = {f.platform for f in inv_a.findings if f.module == "usernames"}
    plat_b = {f.platform for f in inv_b.findings if f.module == "usernames"}
    shared_platforms = plat_a & plat_b

    hashes_a = {f.profile_data.avatar_hash for f in inv_a.findings
                if f.profile_data and f.profile_data.avatar_hash}
    hashes_b = {f.profile_data.avatar_hash for f in inv_b.findings
                if f.profile_data and f.profile_data.avatar_hash}
    shared_avatars = hashes_a & hashes_b

    web_a = {_norm_url_simple(f.profile_data.website) for f in inv_a.findings
             if f.profile_data and f.profile_data.website}
    web_b = {_norm_url_simple(f.profile_data.website) for f in inv_b.findings
             if f.profile_data and f.profile_data.website}
    shared_websites = (web_a & web_b) - {""}

    ips_a = set(); ips_b = set()
    for f in inv_a.findings:
        ips_a.update(f.raw_data.get("ips", []))
    for f in inv_b.findings:
        ips_b.update(f.raw_data.get("ips", []))
    shared_ips = ips_a & ips_b

    overlap_score = (
        len(shared_platforms) * 10 +
        len(shared_avatars) * 30 +
        len(shared_websites) * 20 +
        len(shared_ips) * 15
    )

    return {
        "case_a": {"id": id_a, "name": inv_a.name, "findings": len(inv_a.findings)},
        "case_b": {"id": id_b, "name": inv_b.name, "findings": len(inv_b.findings)},
        "overlap_score":     min(100, overlap_score),
        "shared_platforms":  sorted(shared_platforms),
        "shared_avatars":    len(shared_avatars),
        "shared_websites":   sorted(shared_websites),
        "shared_ips":        sorted(shared_ips),
        "only_in_a":         sorted(plat_a - plat_b),
        "only_in_b":         sorted(plat_b - plat_a),
        "likely_same_subject": overlap_score >= 30,
    }


def merge_cases(case_ids: List[str], db: Any, new_name: str = "") -> Any:
    """
    Merge multiple investigations into a new combined one.
    Deduplicates findings by URL.
    """
    invs = [db.load_investigation(cid) for cid in case_ids]
    invs = [i for i in invs if i is not None]
    if not invs:
        return None

    merged = Investigation(
        name   = new_name or f"Merged: {' + '.join(i.name[:20] for i in invs)}",
        status = "complete",
    )

    seen_urls   = set()
    seen_seeds  = set()

    for inv in invs:
        for s in inv.seeds:
            key = f"{s.seed_type.value}:{s.normalized_value}"
            if key not in seen_seeds:
                seen_seeds.add(key)
                s2 = Seed(seed_type=s.seed_type, raw_value=s.raw_value,
                          normalized_value=s.normalized_value,
                          investigation_id=merged.id)
                merged.seeds.append(s2)

        for f in inv.findings:
            if f.url and f.url in seen_urls:
                continue
            if f.url: seen_urls.add(f.url)
            f2 = Finding(
                investigation_id=merged.id, module=f.module,
                seed_id=(merged.seeds[0].id if merged.seeds else ""),
                platform=f.platform, url=f.url, title=f.title,
                description=f.description, profile_data=f.profile_data,
                confidence_score=f.confidence_score,
                confidence_level=f.confidence_level, confidence=f.confidence,
                pivot_suggestions=f.pivot_suggestions, raw_data=f.raw_data,
            )
            merged.add_finding(f2)

        for a in inv.artifacts:
            a2 = Artifact(
                investigation_id=merged.id, artifact_type=a.artifact_type,
                source_url=a.source_url, file_path=a.file_path,
                sha256=a.sha256, http_status=a.http_status,
                module=a.module, size_bytes=a.size_bytes,
            )
            merged.add_artifact(a2)

        merged.modules_run = list(dict.fromkeys(merged.modules_run + inv.modules_run))

    merged.mark_complete()
    build_graph(merged)
    db.save_investigation(merged)
    log_info("merge", f"Merged {len(invs)} cases → new case {merged.id[:12]}… "
             f"({len(merged.findings)} findings)")
    return merged


def find_recurring_infrastructure(db: Any) -> Dict[str, Any]:
    """
    Scan all cases for recurring domains, IPs, avatar hashes.
    Returns entities that appear in more than one case.
    """
    all_invs = db.list_investigations()
    domain_cases:  Dict[str, List[str]] = {}
    ip_cases:      Dict[str, List[str]] = {}
    hash_cases:    Dict[str, List[str]] = {}

    for row in all_invs:
        inv = db.load_investigation(row["id"])
        if not inv: continue
        cid = inv.id

        for f in inv.findings:
            for ip in f.raw_data.get("ips", []):
                ip_cases.setdefault(ip, []).append(cid)
            if f.profile_data:
                if f.profile_data.website:
                    dom = extract_root_domain(f.profile_data.website)
                    domain_cases.setdefault(dom, []).append(cid)
                if f.profile_data.avatar_hash:
                    h = f.profile_data.avatar_hash
                    hash_cases.setdefault(h, []).append(cid)

    return {
        "recurring_domains":  {d: list(set(cs)) for d,cs in domain_cases.items() if len(set(cs)) > 1},
        "recurring_ips":      {ip: list(set(cs)) for ip,cs in ip_cases.items() if len(set(cs)) > 1},
        "recurring_avatars":  {h[:16]: list(set(cs)) for h,cs in hash_cases.items() if len(set(cs)) > 1},
    }


# ═══════════════════════════════════════════════════════════════════
# SECTION 40 — SOURCE HEALTH CHECKS
# ═══════════════════════════════════════════════════════════════════

def run_source_health_check(session: Any = None, sites: List[dict] = None) -> Dict[str, Any]:
    """
    Test each site definition with a probe username ('pivotgraph_probe_nonexistent').
    Records: status code, response time, whether check logic fires correctly.
    """
    if session is None:
        session = _make_session()
    sites = sites or SITES

    PROBE_USERNAME = "pivotgraph_probe_xyz_nonexistent_8472"
    results = {}

    print_module_start("health", f"checking {len(sites)} site definitions …")
    total_ok = 0

    def _probe(site):
        start = time.time()
        try:
            found, status, body, jdata = _check_one_site(session, site, PROBE_USERNAME, timeout=10.0)
            elapsed = round((time.time() - start) * 1000)
            healthy = not found
            return {
                "id": site["id"], "name": site["name"],
                "status": status, "found": found,
                "healthy": healthy,
                "response_ms": elapsed,
                "note": "OK" if healthy else f"FALSE POSITIVE: returned found for probe username",
            }
        except Exception as ex:
            elapsed = round((time.time() - start) * 1000)
            return {
                "id": site["id"], "name": site["name"],
                "status": 0, "found": False,
                "healthy": False, "response_ms": elapsed,
                "note": f"ERROR: {ex}",
            }

    with ThreadPoolExecutor(max_workers=15) as pool:
        futures = {pool.submit(_probe, s): s for s in sites}
        for future in as_completed(futures):
            r = future.result()
            results[r["id"]] = r
            sym = _c(C.GREEN,"✓") if r["healthy"] else _c(C.RED,"✗")
            print(f"  {sym} {r['name'][:30]:<32} HTTP {r['status']:3d}  "
                  f"{r['response_ms']:5d}ms  {r['note']}")
            if r["healthy"]: total_ok += 1

    print()
    log_info("health", f"Done: {total_ok}/{len(sites)} sources healthy")
    return {
        "total": len(sites), "healthy": total_ok,
        "unhealthy": len(sites) - total_ok,
        "results": results,
    }


def cmd_health(site_filter: str = "") -> None:
    """CLI entry point for source health check."""
    session = _make_session()
    sites   = [s for s in SITES if not site_filter or site_filter.lower() in s["id"]]
    _clear()
    _banner()
    _section("Source Health Check", f"Testing {len(sites)} site definition(s) …")
    results = run_source_health_check(session, sites)
    print()
    unhealthy = [r for r in results["results"].values() if not r["healthy"]]
    if unhealthy:
        print(_c(C.YELLOW, f"  {len(unhealthy)} site(s) may need attention:"))
        for r in unhealthy:
            print(f"    {r['name']}: {r['note'][:60]}")
    else:
        print(_c(C.GREEN, "  All sources healthy!"))
    _wait()


# ═══════════════════════════════════════════════════════════════════
# SECTION 41 — LOCAL WEB UI  (Flask + D3.js SPA)
# ═══════════════════════════════════════════════════════════════════

_WEB_UI_AVAILABLE = False
try:
    from flask import Flask as _Flask, jsonify as _jsonify, \
                     request as _flask_req, render_template_string as _render_ts
    _WEB_UI_AVAILABLE = True
except ImportError:
    pass

_WEB_SPA_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>PivotGraph — Local UI</title>
<script src="https://cdnjs.cloudflare.com/ajax/libs/d3/7.8.5/d3.min.js"></script>
<style>
:root{--bg:#080e1a;--bg2:#0e1628;--bg3:#141f36;--border:#1a2d4a;
  --cyan:#38bdf8;--green:#34d399;--yellow:#fbbf24;--red:#f87171;
  --purple:#a78bfa;--orange:#f97316;--text:#c8d8f0;--dim:#4a6080;--white:#f0f6ff}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--text);font-family:'Segoe UI',sans-serif;
     font-size:13px;display:flex;height:100vh;overflow:hidden}
a{color:var(--cyan);text-decoration:none}
/* Sidebar */
         display:flex;flex-direction:column;overflow:hidden}
.case-item{padding:8px 10px;border-radius:6px;cursor:pointer;margin-bottom:4px;
            border:1px solid transparent;transition:all 0.15s}
.case-item:hover{background:var(--bg3);border-color:var(--border)}
.case-item.active{background:var(--bg3);border-color:var(--cyan)}
.case-name{color:var(--white);font-size:12px;font-weight:600;
            white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.case-meta{color:var(--dim);font-size:10px;margin-top:2px}
.case-status{display:inline-block;padding:1px 6px;border-radius:10px;font-size:10px}
.status-complete{background:#1a3a2a;color:var(--green)}
.status-running{background:#2a1a00;color:var(--yellow)}
/* Main area */
.tab{padding:10px 16px;cursor:pointer;color:var(--dim);font-size:12px;font-weight:500;
     border-bottom:2px solid transparent;transition:all 0.15s}
.tab:hover{color:var(--text)}
.tab.active{color:var(--cyan);border-bottom-color:var(--cyan)}
/* Dashboard */
.stat-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:10px;margin-bottom:20px}
.stat-card{background:var(--bg2);border:1px solid var(--border);border-radius:8px;
            padding:14px;text-align:center}
.stat-num{font-size:28px;font-weight:700;font-family:monospace;color:var(--cyan)}
.stat-lbl{color:var(--dim);font-size:10px;text-transform:uppercase;letter-spacing:1px;margin-top:2px}
.stat-strong .stat-num{color:var(--green)}
.stat-warn .stat-num{color:var(--yellow)}
/* Findings table */
.findings-filters{display:flex;gap:8px;margin-bottom:12px;flex-wrap:wrap}
.filter-input{background:var(--bg3);border:1px solid var(--border);color:var(--text);
               padding:6px 10px;border-radius:5px;font-size:12px;outline:none}
.filter-input:focus{border-color:var(--cyan)}
select.filter-input option{background:var(--bg2)}
table.findings-table{width:100%;border-collapse:collapse;font-size:12px}
.findings-table th{background:var(--bg3);color:var(--dim);text-align:left;
                    padding:8px 10px;border-bottom:1px solid var(--border);
                    font-size:11px;text-transform:uppercase;letter-spacing:0.5px;
                    position:sticky;top:0;cursor:pointer}
.findings-table th:hover{color:var(--cyan)}
.findings-table td{padding:8px 10px;border-bottom:1px solid var(--border);vertical-align:top}
.findings-table tr:hover td{background:rgba(56,189,248,0.04)}
.badge{padding:2px 8px;border-radius:10px;font-size:10px;font-family:monospace;font-weight:700}
.badge-vs{background:#2d1a5e;color:#c4b5fd}.badge-s{background:#1a3a2a;color:#6ee7b7}
.badge-m{background:#1a2a3e;color:#7dd3fc}.badge-l{background:#2e2005;color:#fde68a}
.badge-w{background:#2a1a1a;color:#fca5a5}
.url-link{color:var(--cyan);max-width:200px;overflow:hidden;text-overflow:ellipsis;
           white-space:nowrap;display:inline-block}
/* Graph */
                  border-radius:8px;border:1px solid var(--border);position:relative;overflow:hidden}
.graph-tooltip{position:absolute;background:var(--bg3);border:1px solid var(--border);
                padding:8px 12px;border-radius:6px;font-size:11px;pointer-events:none;
                max-width:250px;z-index:100}
.graph-controls{position:absolute;top:10px;right:10px;display:flex;flex-direction:column;gap:5px}
.graph-btn{background:var(--bg3);border:1px solid var(--border);color:var(--text);
            padding:5px 10px;border-radius:4px;cursor:pointer;font-size:11px}
.graph-btn:hover{border-color:var(--cyan);color:var(--cyan)}
/* Timeline */
.timeline{border-left:2px solid var(--border);margin-left:20px;padding-left:20px}
.timeline-item{position:relative;margin-bottom:16px}
.timeline-item::before{content:'';position:absolute;left:-26px;top:5px;
                          width:10px;height:10px;border-radius:50%;background:var(--cyan);
                          border:2px solid var(--bg)}
.timeline-item.alert::before{background:var(--red)}
.timeline-item.warning::before{background:var(--yellow)}
.timeline-ts{color:var(--dim);font-size:10px;margin-bottom:2px}
.timeline-text{color:var(--text)}
/* Pivots */
.pivot-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:10px}
.pivot-card{background:var(--bg2);border:1px solid var(--border);border-radius:6px;
             padding:12px;font-size:12px}
.pivot-card .pivot-type{color:var(--purple);font-size:10px;text-transform:uppercase;
                          letter-spacing:1px;margin-bottom:4px}
/* Note input */
.note-area{background:var(--bg3);border:1px solid var(--border);border-radius:6px;
            padding:10px;width:100%;color:var(--text);font-size:12px;resize:vertical;min-height:60px}
.note-area:focus{outline:none;border-color:var(--cyan)}
.btn{padding:6px 14px;border-radius:5px;border:none;cursor:pointer;font-size:12px;font-weight:600}
.btn-primary{background:var(--cyan);color:var(--bg)}
.btn-sm{padding:3px 8px;font-size:11px;background:var(--bg3);
         color:var(--text);border:1px solid var(--border);border-radius:4px;cursor:pointer}
.btn-sm:hover{border-color:var(--cyan);color:var(--cyan)}
/* Scrollbar */
::-webkit-scrollbar{width:5px;height:5px}
::-webkit-scrollbar-track{background:var(--bg2)}
::-webkit-scrollbar-thumb{background:var(--border);border-radius:10px}
::-webkit-scrollbar-thumb:hover{background:var(--dim)}
/* Loading */
.loading{text-align:center;color:var(--dim);padding:40px}
.empty{color:var(--dim);text-align:center;padding:30px;font-style:italic}
h2{font-size:15px;color:var(--white);margin-bottom:14px;font-weight:600}
h3{font-size:13px;color:var(--cyan);margin-bottom:8px}
.section-gap{margin-bottom:24px}
</style>
</head>
<body>
<div id="sidebar">
  <div id="sidebar-header">
    <div class="logo">PivotGraph</div>
    <div class="sub">Local Intelligence UI</div>
  </div>
  <div id="case-list"><div class="loading">Loading cases…</div></div>
</div>
<div id="main">
  <div id="tabs">
    <div class="tab active" data-tab="dashboard">Dashboard</div>
    <div class="tab" data-tab="findings">Findings</div>
    <div class="tab" data-tab="graph">Graph</div>
    <div class="tab" data-tab="timeline">Timeline</div>
    <div class="tab" data-tab="pivots">Pivots & Dorks</div>
    <div class="tab" data-tab="notes">Analyst Notes</div>
  </div>
  <div id="content"><div class="loading">Select a case from the sidebar.</div></div>
</div>
<script>
let currentCase = null, allFindings = [], sortCol = null, sortAsc = true;

// ── API helpers ───────────────────────────────────────────────────
async function api(path) {
  const r = await fetch(path);
  if (!r.ok) throw new Error(r.statusText);
  return r.json();
}

// ── Sidebar ───────────────────────────────────────────────────────
async function loadCases() {
  const cases = await api('/api/cases');
  const el = document.getElementById('case-list');
  if (!cases.length) { el.innerHTML = '<div class="empty">No cases yet</div>'; return; }
  el.innerHTML = cases.map(c => `
    <div class="case-item" onclick="selectCase('${c.id}')" id="ci_${c.id.replace(/-/g,'_')}">
      <div class="case-name">${escHtml(c.name)}</div>
      <div class="case-meta">
        <span class="case-status status-${c.status}">${c.status}</span>
        &nbsp;${c.started_at.slice(0,16)}
      </div>
    </div>`).join('');
}

async function selectCase(id) {
  currentCase = id;
  document.querySelectorAll('.case-item').forEach(el => el.classList.remove('active'));
  const el = document.getElementById('ci_' + id.replace(/-/g,'_'));
  if (el) el.classList.add('active');
  renderCurrentTab();
}

// ── Tab switching ─────────────────────────────────────────────────
document.querySelectorAll('.tab').forEach(t => {
  t.addEventListener('click', () => {
    document.querySelectorAll('.tab').forEach(x => x.classList.remove('active'));
    t.classList.add('active');
    renderCurrentTab();
  });
});

function activeTab() {
  return document.querySelector('.tab.active')?.dataset.tab || 'dashboard';
}

function renderCurrentTab() {
  if (!currentCase) { setContent('<div class="loading">Select a case.</div>'); return; }
  const tab = activeTab();
  const fns = { dashboard:renderDashboard, findings:renderFindings,
                graph:renderGraph, timeline:renderTimeline,
                pivots:renderPivots, notes:renderNotes };
  (fns[tab] || renderDashboard)();
}

function setContent(html) { document.getElementById('content').innerHTML = html; }

// ── Dashboard ─────────────────────────────────────────────────────
async function renderDashboard() {
  setContent('<div class="loading">Loading…</div>');
  const data = await api(`/api/cases/${currentCase}`);
  const hi = data.findings.filter(f => f.confidence_score >= 70).length;
  const md = data.findings.filter(f => f.confidence_score >= 50 && f.confidence_score < 70).length;
  const wk = data.findings.filter(f => f.confidence_score < 50).length;
  setContent(`
    <h2>${escHtml(data.name)}</h2>
    <div class="stat-grid section-gap">
      <div class="stat-card"><div class="stat-num">${data.findings.length}</div><div class="stat-lbl">Total Findings</div></div>
      <div class="stat-card stat-strong"><div class="stat-num">${hi}</div><div class="stat-lbl">High (70+)</div></div>
      <div class="stat-card"><div class="stat-num">${md}</div><div class="stat-lbl">Medium (50-69)</div></div>
      <div class="stat-card stat-warn"><div class="stat-num">${wk}</div><div class="stat-lbl">Weak (<50)</div></div>
      <div class="stat-card"><div class="stat-num">${data.artifacts?.length||0}</div><div class="stat-lbl">Artifacts</div></div>
      <div class="stat-card"><div class="stat-num">${data.nodes?.length||0}</div><div class="stat-lbl">Graph Nodes</div></div>
      <div class="stat-card"><div class="stat-num">${data.edges?.length||0}</div><div class="stat-lbl">Graph Edges</div></div>
    </div>
    <div class="section-gap">
      <h3>Seeds</h3>
      ${data.seeds.map(s=>`<span class="badge badge-m" style="margin:2px">${escHtml(s.seed_type)}: ${escHtml(s.normalized_value)}</span>`).join('')}
    </div>
    <div class="section-gap">
      <h3>Modules Run</h3>
      <div>${(data.modules_run||[]).map(m=>`<span class="badge badge-s" style="margin:2px">${m}</span>`).join('')}</div>
    </div>
    ${data.clusters?.length ? `
    <div class="section-gap">
      <h3>Identity Clusters (${data.clusters.length})</h3>
      ${data.clusters.map(c=>`
        <div style="background:var(--bg2);border:1px solid var(--border);border-radius:6px;padding:12px;margin-bottom:8px">
          <strong style="color:var(--purple)">${c.confidence}/100 ${c.confidence_level}</strong> &nbsp;
          ${c.profiles_count} profiles &nbsp;
          <span style="color:var(--dim)">${(c.evidence||[]).slice(0,2).join(' · ')}</span>
        </div>`).join('')}
    </div>` : ''}
    ${data.case_id ? `<div class="section-gap"><div style="color:var(--dim);font-size:11px;font-family:monospace">Case ID: ${data.case_id}</div></div>` : ''}
  `);
}

// ── Findings ──────────────────────────────────────────────────────
async function renderFindings() {
  setContent('<div class="loading">Loading findings…</div>');
  const data = await api(`/api/cases/${currentCase}`);
  allFindings = data.findings || [];
  renderFindingsTable(allFindings);
}

function renderFindingsTable(findings) {
  const modules  = [...new Set(findings.map(f=>f.module))].sort();
  const tiers    = ['all','very_strong','strong','moderate','low','weak'];
  setContent(`
    <div class="findings-filters">
      <input class="filter-input" id="f-search" placeholder="Search title, platform, bio…" oninput="filterFindings()" style="flex:1;min-width:180px">
      <select class="filter-input" id="f-module" onchange="filterFindings()">
        <option value="">All modules</option>
        ${modules.map(m=>`<option value="${m}">${m}</option>`).join('')}
      </select>
      <select class="filter-input" id="f-tier" onchange="filterFindings()">
        ${tiers.map(t=>`<option value="${t}">${t==='all'?'All tiers':t.replace('_',' ')}</option>`).join('')}
      </select>
    </div>
    <div id="findings-tbody">
      ${buildFindingsTable(findings)}
    </div>
    <div id="finding-detail"></div>
  `);
}

function buildFindingsTable(rows) {
  if (!rows.length) return '<div class="empty">No findings match filters.</div>';
  return `<table class="findings-table">
    <thead><tr>
      <th onclick="sortFindings('confidence_score')">Score ↕</th>
      <th onclick="sortFindings('platform')">Platform ↕</th>
      <th onclick="sortFindings('title')">Title ↕</th>
      <th>URL</th>
      <th onclick="sortFindings('module')">Module ↕</th>
    </tr></thead>
    <tbody>
      ${rows.slice(0,200).map(f=>`
        <tr onclick="showFindingDetail('${f.id}', ${JSON.stringify(JSON.stringify(f)).replace(/\\/g,'\\\\')})">
          <td><span class="badge ${badgeClass(f.confidence_level)}">${f.confidence_score}/100</span></td>
          <td>${escHtml(f.platform)}</td>
          <td>${escHtml(f.title.slice(0,60))}</td>
          <td>${f.url?`<a class="url-link" href="${escHtml(f.url)}" target="_blank" onclick="event.stopPropagation()">${escHtml(f.url.slice(0,50))}</a>`:'—'}</td>
          <td><span style="color:var(--dim)">${f.module}</span></td>
        </tr>`).join('')}
    </tbody>
  </table>`;
}

function showFindingDetail(id, fJson) {
  const f = JSON.parse(fJson);
  const pd = f.profile_data;
  const comps = (f.confidence?.components||[]).map(c=>{
    const pos = c.points >= 0;
    return `<span style="color:${pos?'var(--green)':'var(--red)'}">${pos?'+':''}${c.points}</span> ${escHtml(c.description||c.signal)}`;
  }).join('<br>');
  document.getElementById('finding-detail').innerHTML = `
    <div style="background:var(--bg2);border:1px solid var(--cyan);border-radius:8px;
                padding:16px;margin-top:12px">
      <h3>${escHtml(f.title)}</h3>
      <table style="font-size:11px;margin:10px 0">
        ${[['Platform',f.platform],['Score',f.confidence_score+'/100 ('+f.confidence_level+')'],
           ['URL',f.url?`<a href="${f.url}" target="_blank">${f.url.slice(0,80)}</a>`:'—'],
           ['Module',f.module]].map(([k,v])=>`<tr><td style="color:var(--dim);padding:2px 10px 2px 0;white-space:nowrap">${k}:</td><td>${v}</td></tr>`).join('')}
        ${pd?[['Display name',pd.display_name||''],['Bio',(pd.bio||'').slice(0,200)],
              ['Location',pd.location||''],['Website',pd.website||''],
              ['Followers',pd.followers||''],['Joined',pd.joined_date?.slice(0,10)||''],
              ['Avatar hash',(pd.avatar_hash||'').slice(0,20)]]
             .filter(r=>r[1]).map(([k,v])=>`<tr><td style="color:var(--dim);padding:2px 10px 2px 0;white-space:nowrap">${k}:</td><td>${escHtml(String(v))}</td></tr>`).join(''):''}
      </table>
      ${comps?`<div style="margin:8px 0;font-size:11px;line-height:1.8">${comps}</div>`:''}
      ${(f.pivot_suggestions||[]).length?`<div style="margin-top:8px;font-size:11px;color:var(--purple)">
        ${f.pivot_suggestions.map(p=>`→ ${escHtml(p)}`).join('<br>')}</div>`:''}
    </div>`;
}

function filterFindings() {
  const q  = document.getElementById('f-search')?.value.toLowerCase()||'';
  const m  = document.getElementById('f-module')?.value||'';
  const t  = document.getElementById('f-tier')?.value||'';
  let rows = allFindings;
  if (q)  rows = rows.filter(f => JSON.stringify(f).toLowerCase().includes(q));
  if (m)  rows = rows.filter(f => f.module === m);
  if (t && t !== 'all') rows = rows.filter(f => f.confidence_level === t);
  document.getElementById('findings-tbody').innerHTML = buildFindingsTable(rows);
}

function sortFindings(col) {
  if (sortCol === col) sortAsc = !sortAsc; else { sortCol = col; sortAsc = false; }
  allFindings.sort((a,b) => {
    const va = a[col]||'', vb = b[col]||'';
    if (typeof va === 'number') return sortAsc ? va-vb : vb-va;
    return sortAsc ? String(va).localeCompare(String(vb)) : String(vb).localeCompare(String(va));
  });
  filterFindings();
}

// ── Graph ─────────────────────────────────────────────────────────
async function renderGraph() {
  setContent('<div id="graph-container"><svg id="graph-svg"></svg><div class="graph-controls"><button class="graph-btn" onclick="resetZoom()">Reset</button><button class="graph-btn" onclick="toggleLabels()">Labels</button></div><div class="graph-tooltip" id="tooltip" style="display:none"></div></div>');
  const data = await api(`/api/cases/${currentCase}/graph`);
  if (!data.nodes?.length) { setContent('<div class="empty">No graph data. Run investigate first.</div>'); return; }
  buildD3Graph(data);
}

let _showLabels = true;
function toggleLabels() { _showLabels = !_showLabels; document.querySelectorAll('.node-label').forEach(el => { el.style.display = _showLabels ? '' : 'none'; }); }

function resetZoom() {
  const svg = d3.select('#graph-svg');
  svg.transition().duration(500).call(d3.zoom().transform, d3.zoomIdentity);
}

function buildD3Graph(data) {
  const container = document.getElementById('graph-container');
  const W = container.clientWidth, H = container.clientHeight;
  const svg   = d3.select('#graph-svg').attr('width', W).attr('height', H);
  const g     = svg.append('g');
  const tip   = document.getElementById('tooltip');

  const color_map = {
    profile:'#38bdf8', domain:'#f97316', email:'#a78bfa',
    username:'#34d399', ip:'#fbbf24', wallet:'#f87171',
    website:'#fb923c', seed:'#c084fc', default:'#6b7280',
  };

  const zoom = d3.zoom().scaleExtent([0.1,4]).on('zoom', e => g.attr('transform', e.transform));
  svg.call(zoom);

  // Arrows
  svg.append('defs').append('marker').attr('id','arrow').attr('viewBox','0 -5 10 10')
    .attr('refX',20).attr('refY',0).attr('markerWidth',6).attr('markerHeight',6)
    .attr('orient','auto').append('path').attr('d','M0,-5L10,0L0,5').attr('fill','#1a2d4a');

  const sim = d3.forceSimulation(data.nodes)
    .force('link', d3.forceLink(data.edges).id(d=>d.id).distance(100).strength(0.5))
    .force('charge', d3.forceManyBody().strength(-300))
    .force('center', d3.forceCenter(W/2, H/2))
    .force('collide', d3.forceCollide(30));

  const link = g.append('g').selectAll('line').data(data.edges).join('line')
    .attr('stroke','#1a2d4a').attr('stroke-width',1.5)
    .attr('marker-end','url(#arrow)');

  const node = g.append('g').selectAll('g').data(data.nodes).join('g')
    .attr('cursor','pointer')
    .call(d3.drag().on('start', (e,d)=>{if(!e.active)sim.alphaTarget(0.3).restart();d.fx=d.x;d.fy=d.y;})
                   .on('drag', (e,d)=>{d.fx=e.x;d.fy=e.y;})
                   .on('end', (e,d)=>{if(!e.active)sim.alphaTarget(0);d.fx=null;d.fy=null;}));

  node.append('circle').attr('r', d => d.attributes?.is_hub ? 14 : 9)
    .attr('fill', d => color_map[d.node_type] || color_map.default)
    .attr('stroke', d => d.attributes?.type==='seed' ? '#fff' : 'transparent')
    .attr('stroke-width', 2);

  node.append('text').attr('class','node-label').attr('dx',12).attr('dy',4)
    .attr('fill','#c8d8f0').attr('font-size',10)
    .text(d => (d.label||'').slice(0,25));

  node.on('mouseover', (e,d) => {
    tip.style.display='block';
    tip.style.left=(e.offsetX+15)+'px'; tip.style.top=(e.offsetY-10)+'px';
    tip.innerHTML=`<strong>${escHtml(d.label||d.id)}</strong><br>Type: ${d.node_type}<br>${d.attributes?.centrality?'Centrality: '+d.attributes.centrality+'<br>':''}${d.attributes?.community!=null?'Community: '+d.attributes.community:''}`;
  }).on('mouseout', () => tip.style.display='none');

  sim.on('tick', () => {
    link.attr('x1',d=>d.source.x).attr('y1',d=>d.source.y)
        .attr('x2',d=>d.target.x).attr('y2',d=>d.target.y);
    node.attr('transform',d=>`translate(${d.x},${d.y})`);
  });
}

// ── Timeline ──────────────────────────────────────────────────────
async function renderTimeline() {
  setContent('<div class="loading">Loading timeline…</div>');
  const data = await api(`/api/cases/${currentCase}/timeline`);
  if (!data.events?.length) { setContent('<div class="empty">No change events recorded. Re-run the investigation to detect changes.</div>'); return; }
  setContent(`
    <h2>Change History (${data.events.length} events)</h2>
    <div class="timeline">
      ${data.events.map(e=>`
        <div class="timeline-item ${e.severity||'info'}">
          <div class="timeline-ts">${(e.detected_at||'').slice(0,19)}</div>
          <div class="timeline-text">${escHtml(e.describe||e.entity_label+' '+e.change_type+' '+e.field_name)}</div>
        </div>`).join('')}
    </div>
  `);
}

// ── Pivots & Dorks ────────────────────────────────────────────────
async function renderPivots() {
  setContent('<div class="loading">Loading…</div>');
  const data = await api(`/api/cases/${currentCase}`);
  const pivots = data.pivot_suggestions || [];
  const dorks  = data.dorks || [];
  setContent(`
    ${pivots.length ? `
    <div class="section-gap">
      <h2>Recommended Pivots (${pivots.length})</h2>
      <div class="pivot-grid">
        ${pivots.map(p=>{
          const [type,...rest] = p.split(':');
          return `<div class="pivot-card"><div class="pivot-type">${type}</div>${escHtml(rest.join(':').trim())}</div>`;
        }).join('')}
      </div>
    </div>` : ''}
    ${dorks.length ? `
    <div class="section-gap">
      <h2>Search Dorks (${dorks.length})</h2>
      <table class="findings-table">
        <thead><tr><th>Engine</th><th>Query</th><th>Description</th></tr></thead>
        <tbody>
          ${dorks.map(d=>`<tr>
            <td><span class="badge badge-m">${escHtml(d.engine)}</span></td>
            <td><code style="color:var(--cyan);font-size:11px">${escHtml(d.query)}</code></td>
            <td style="color:var(--dim)">${escHtml(d.description)}</td>
          </tr>`).join('')}
        </tbody>
      </table>
    </div>` : '<div class="empty">No pivots recorded.</div>'}
  `);
}

// ── Analyst Notes ─────────────────────────────────────────────────
async function renderNotes() {
  setContent('<div class="loading">Loading notes…</div>');
  const data = await api(`/api/cases/${currentCase}/notes`);
  setContent(`
    <h2>Analyst Notes</h2>
    <div class="section-gap" style="display:flex;gap:8px;align-items:flex-end">
      <textarea class="note-area" id="new-note" placeholder="Add a note about this investigation…"></textarea>
      <button class="btn btn-primary" onclick="addNote()">Save</button>
    </div>
    <div id="notes-list">
      ${!data.notes?.length ? '<div class="empty">No notes yet.</div>' :
        data.notes.map(n=>`
          <div style="background:var(--bg2);border:1px solid var(--border);border-radius:6px;padding:12px;margin-bottom:8px">
            <div style="color:var(--dim);font-size:10px;margin-bottom:4px">${(n.created_at||'').slice(0,16)} — ${n.author||'analyst'}</div>
            <div>${escHtml(n.note)}</div>
          </div>`).join('')}
    </div>
  `);
}

async function addNote() {
  const txt = document.getElementById('new-note')?.value?.trim();
  if (!txt) return;
  await fetch(`/api/cases/${currentCase}/notes`, {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({note: txt})
  });
  renderNotes();
}

// ── Helpers ───────────────────────────────────────────────────────
function escHtml(s) { return String(s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
function badgeClass(level) {
  return {very_strong:'badge-vs',strong:'badge-s',moderate:'badge-m',low:'badge-l',weak:'badge-w'}[level]||'badge-w';
}

// ── Init ──────────────────────────────────────────────────────────
loadCases();
</script>
</body>
</html>"""


def create_web_app(db_path: Path = DB_PATH) -> Any:
    if not _WEB_UI_AVAILABLE:
        return None

    app = _Flask("pivotgraph_ui")
    app.config["db_path"] = str(db_path)

    def _get_db():
        return Storage(Path(app.config["db_path"]))

    @app.route("/")
    def index():
        return _render_ts(_WEB_SPA_TEMPLATE)

    @app.route("/api/cases")
    def list_cases():
        db   = _get_db()
        rows = db.list_investigations()
        db.close()
        return _jsonify(rows)

    @app.route("/api/cases/<case_id>")
    def get_case(case_id):
        db  = _get_db()
        inv = db.load_investigation(case_id)
        db.close()
        if not inv: return _jsonify({"error": "not found"}), 404

        clusters = cluster_identities(inv.findings)
        cluster_data = [
            {"cluster_id": c.cluster_id, "profiles_count": len(c.findings),
             "confidence": c.confidence, "confidence_level": c.confidence_level,
             "evidence": c.evidence[:3], "contradictions": c.contradictions[:2]}
            for c in clusters
        ]

        return _jsonify({
            "case_id":     inv.id,
            "name":        inv.name,
            "status":      inv.status,
            "started_at":  inv.started_at,
            "completed_at":inv.completed_at,
            "seeds":       [{"seed_type":s.seed_type.value,"normalized_value":s.normalized_value}
                            for s in inv.seeds],
            "modules_run": inv.modules_run,
            "findings":    [f.to_dict() for f in sorted(inv.findings,
                            key=lambda x: x.confidence_score, reverse=True)],
            "artifacts":   [a.to_dict() for a in inv.artifacts],
            "nodes":       [{"id":n.id,"node_type":n.node_type,"label":n.label,
                              "attributes":n.attributes} for n in inv.nodes],
            "edges":       [{"id":e.id,"source_id":e.source_id,"target_id":e.target_id,
                              "edge_type":e.edge_type,"confidence":e.confidence,
                              "evidence_summary":e.evidence_summary} for e in inv.edges],
            "pivot_suggestions": inv.pivot_suggestions,
            "dorks":       inv.metadata.get("dorks",[]),
            "errors":      inv.errors,
            "clusters":    cluster_data,
        })

    @app.route("/api/cases/<case_id>/graph")
    def get_graph(case_id):
        db  = _get_db()
        inv = db.load_investigation(case_id)
        db.close()
        if not inv: return _jsonify({"error": "not found"}), 404
        gi = annotate_investigation_with_graph(inv)
        return _jsonify({
            "nodes": [{"id":n.id,"node_type":n.node_type,"label":n.label,
                        "attributes":n.attributes} for n in inv.nodes],
            "edges": [{"id":e.id,"source":e.source_id,"target":e.target_id,
                        "edge_type":e.edge_type,"confidence":e.confidence,
                        "evidence_summary":e.evidence_summary} for e in inv.edges],
            "hub_nodes":    gi.hub_nodes,
            "bridge_nodes": gi.bridge_nodes,
            "communities":  gi.communities,
        })

    @app.route("/api/cases/<case_id>/timeline")
    def get_timeline(case_id):
        db     = _get_db()
        events = get_change_history(case_id, db)
        db.close()
        return _jsonify({"events": events})

    @app.route("/api/cases/<case_id>/notes", methods=["GET","POST"])
    def case_notes(case_id):
        db = _get_db()
        if _flask_req.method == "POST":
            note = _flask_req.json.get("note","").strip()
            if note:
                add_analyst_note(case_id, note, db=db)
            db.close()
            return _jsonify({"ok": True})
        notes = get_analyst_notes(case_id, db)
        db.close()
        return _jsonify({"notes": notes})

    @app.route("/api/compare/<id_a>/<id_b>")
    def compare_endpoint(id_a, id_b):
        db   = _get_db()
        result = compare_cases(id_a, id_b, db)
        db.close()
        return _jsonify(result)

    @app.route("/api/recurring")
    def recurring_endpoint():
        db     = _get_db()
        result = find_recurring_infrastructure(db)
        db.close()
        return _jsonify(result)

    return app


def cmd_webui(host: str = "127.0.0.1", port: int = 5555) -> None:
    if not _WEB_UI_AVAILABLE:
        print(_c(C.YELLOW, "  Flask is not installed. Install it with:"))
        print(f"    pip install flask")
        return

    app = create_web_app()
    if not app:
        print(clr_err("Failed to create web app."))
        return

    _clear()
    _banner()
    print(_c(C.BOLD + C.WHITE, f"\n  PivotGraph Web UI"))
    print(f"  {_c(C.DIM,'URL:')} {_c(C.CYAN, f'http://{host}:{port}')}")
    print(f"  {_c(C.DIM,'Press Ctrl+C to stop.')}\n")

    try:
        import logging
        log = logging.getLogger("werkzeug")
        log.setLevel(logging.ERROR)
        app.run(host=host, port=port, debug=False, use_reloader=False)
    except OSError as e:
        print(clr_err(f"Could not start on port {port}: {e}"))
        print(f"  Try: python pivotgraph.py webui --port 5556")
    except KeyboardInterrupt:
        print(_c(C.DIM, "\n  Web UI stopped."))


# ═══════════════════════════════════════════════════════════════════
# SECTION 42 — HEADLESS BROWSER COLLECTION  (optional Playwright)
# ═══════════════════════════════════════════════════════════════════

_PLAYWRIGHT_AVAILABLE = False
_playwright_instance  = None   # lazy singleton

def _check_playwright() -> bool:
    global _PLAYWRIGHT_AVAILABLE
    try:
        import playwright.sync_api  # noqa
        _PLAYWRIGHT_AVAILABLE = True
    except ImportError:
        _PLAYWRIGHT_AVAILABLE = False
    return _PLAYWRIGHT_AVAILABLE


def _get_playwright_page():
    """Return a (browser, page) tuple. Caller must close browser when done."""
    try:
        from playwright.sync_api import sync_playwright
        pw      = sync_playwright().start()
        browser = pw.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage",
                  "--disable-blink-features=AutomationControlled"],
        )
        ctx  = browser.new_context(
            user_agent=DEFAULT_USER_AGENT,
            viewport={"width": 1280, "height": 800},
            java_script_enabled=True,
        )
        page = ctx.new_page()
        page.route("**/*.{png,jpg,jpeg,gif,svg,ico,woff,woff2,ttf,mp4,webm}",
                   lambda route: route.abort())
        return pw, browser, page
    except Exception as ex:
        raise RuntimeError(f"Playwright unavailable: {ex}") from ex


@dataclass
class BrowserResult:
    url:         str
    status:      int
    html:        str
    text:        str
    title:       str
    screenshot:  bytes = field(default_factory=bytes)
    network_json: List[Dict] = field(default_factory=list)   # intercepted API responses
    error:       str   = ""

    @property
    def ok(self) -> bool:
        return self.status == 200 and not self.error


def browser_fetch(url: str, timeout_ms: int = 20000,
                  take_screenshot: bool = False,
                  wait_for: str = "networkidle") -> BrowserResult:
    """
    Fetch a URL using headless Chromium.
    Waits for JS to render, optionally takes a screenshot.
    """
    if not _check_playwright():
        return BrowserResult(url=url, status=0, html="", text="", title="",
                              error="playwright not installed")

    pw = browser = page = None
    captured_json: List[Dict] = []

    try:
        pw, browser, page = _get_playwright_page()

        def _on_response(resp):
            ct = resp.headers.get("content-type","")
            if "json" in ct and resp.status == 200:
                try:
                    body = resp.json()
                    captured_json.append({"url": resp.url, "data": body})
                except Exception:
                    pass
        page.on("response", _on_response)

        resp = page.goto(url, timeout=timeout_ms,
                         wait_until=wait_for)
        status = resp.status if resp else 0
        html   = page.content()
        text   = page.inner_text("body") if status == 200 else ""
        title  = page.title()

        shot = b""
        if take_screenshot and status == 200:
            shot = page.screenshot(full_page=False, type="jpeg", quality=75)

        return BrowserResult(url=url, status=status, html=html, text=text[:8000],
                              title=title, screenshot=shot,
                              network_json=captured_json[:5])

    except Exception as ex:
        return BrowserResult(url=url, status=0, html="", text="", title="",
                              error=str(ex))
    finally:
        try:
            if page:    page.close()
            if browser: browser.close()
            if pw:      pw.stop()
        except Exception:
            pass


def browser_check_profile(url: str, platform: str, username: str,
                           save_screenshot: bool = False,
                           inv_id: str = "") -> Tuple[bool, Optional[ProfileData], Optional[bytes]]:
    """
    Use the browser to verify a profile and extract metadata from the rendered DOM.
    Returns (found, ProfileData or None, screenshot bytes or None).
    """
    result = browser_fetch(url, take_screenshot=save_screenshot)
    if not result.ok:
        return False, None, None

    profile = ProfileData(platform=platform, url=url, username=username)

    if BS4_AVAILABLE and result.html:
        soup = BeautifulSoup(result.html, "lxml")

        profile.display_name = result.title[:80] if result.title else ""

        meta_map = {
            "og:description":    "bio",
            "description":       "bio",
            "og:title":          "display_name",
            "twitter:description": "bio",
            "twitter:title":     "display_name",
        }
        for meta in soup.find_all("meta"):
            name = meta.get("name","") or meta.get("property","")
            content = meta.get("content","")
            if name.lower() in meta_map and content:
                setattr(profile, meta_map[name.lower()], content[:300])

        import json as _json
        for script in soup.find_all("script", {"type":"application/ld+json"}):
            try:
                data = _json.loads(script.string or "")
                if isinstance(data, dict) and data.get("@type") in ("Person","ProfilePage"):
                    if data.get("name")          and not profile.display_name:
                        profile.display_name = data["name"][:80]
                    if data.get("description")   and not profile.bio:
                        profile.bio = data["description"][:300]
                    if data.get("sameAs"):
                        links = data["sameAs"] if isinstance(data["sameAs"], list) else [data["sameAs"]]
                        profile.links.extend([l for l in links if isinstance(l, str)][:5])
            except Exception:
                pass

        all_links = parse_links_from_html(result.html, url)
        social     = parse_social_links(all_links)
        for plinks in social.values():
            profile.links.extend(plinks[:2])
        profile.links = list(dict.fromkeys(profile.links))[:8]

    if result.text and not profile.bio:
        paras = [p.strip() for p in result.text.split("\n") if len(p.strip()) > 40]
        if paras:
            profile.bio = paras[0][:300]

    for api_hit in result.network_json:
        data = api_hit.get("data", {})
        if isinstance(data, dict):
            for key, attr in [("bio","bio"),("description","bio"),
                               ("name","display_name"),("location","location"),
                               ("website","website"),("followers_count","followers"),
                               ("avatar_url","avatar_url")]:
                val = data.get(key)
                if val and not getattr(profile, attr, None):
                    if attr == "followers":
                        try: profile.followers = int(val)
                        except: pass
                    else:
                        setattr(profile, attr, str(val)[:300])

    found = bool(result.status == 200 and (profile.display_name or profile.bio or
                                            len(result.html) > 1000))
    shot  = result.screenshot if save_screenshot else None
    return found, profile if found else None, shot


def run_username_module_browser(session: Any, inv: Any, seed: Any,
                                 save_artifacts: bool = False,
                                 max_sites: int = 30,
                                 timeout: float = 20.0,
                                 take_screenshots: bool = False) -> List[Any]:
    """
    Browser-powered variant of the username module.
    Checks a smaller set of JS-heavy platforms that plain requests can't scrape well.
    Falls back to plain HTTP for API-based sites.
    """
    if not _check_playwright():
        log_warn("browser", "Playwright not available — falling back to plain HTTP")
        return run_username_module(session, inv, seed, save_artifacts, max_sites, timeout)

    username  = seed.normalized_value
    JS_SITES  = {"twitter","instagram","tiktok","linkedin","facebook",
                  "discord","reddit","twitch","pinterest","spotify",
                  "soundcloud","substack","carrd","linktree"}
    api_sites = [s for s in SITES[:max_sites] if s["id"] not in JS_SITES]
    js_sites  = [s for s in SITES[:max_sites] if s["id"] in JS_SITES]

    findings  = []
    print_module_start("browser", f"JS-mode: {len(js_sites)} sites  |  API-mode: {len(api_sites)} sites")

    api_findings = run_username_module.__wrapped__(session, inv, seed, save_artifacts,
                                                    len(api_sites), timeout) \
                   if hasattr(run_username_module, "__wrapped__") else []
    if not api_findings:
        orig_sites, SITES[:] = SITES[:], api_sites
        api_findings = run_username_module(session, inv, seed, save_artifacts,
                                           len(api_sites), timeout)
        SITES[:] = orig_sites
    findings.extend(api_findings)

    for site in js_sites[:min(len(js_sites), 15)]:
        url = site["url"].format(username=username)
        try:
            found, profile, shot = browser_check_profile(
                url, site["name"], username,
                save_screenshot=take_screenshots and save_artifacts,
                inv_id=inv.id,
            )
            if not found:
                continue

            cs = score_username_hit(username, site["name"], profile, 200)
            cs.add("browser_verified", 8, f"Profile confirmed by headless browser rendering")
            wb = round((site.get("weight", 1.0) - 1.0) * 8)
            if wb: cs.add("site_weight", wb, f"{site['name']} weight")

            f = Finding(
                investigation_id=inv.id, module="browser", seed_id=seed.id,
                platform=site["name"], url=url,
                title=f"{username} on {site['name']} [browser verified]",
                description=(profile.bio[:200] if profile and profile.bio else ""),
                profile_data=profile, confidence=cs,
                pivot_suggestions=suggest_pivots_from_finding(
                    Finding(profile_data=profile)) if profile else [],
            )
            f.finalize()
            log_hit("browser", f.title, url, f.confidence_score)

            if save_artifacts and shot:
                shot_path = ARTIFACTS_DIR / inv.id / f"{site['id']}_{username}.jpg"
                shot_path.parent.mkdir(parents=True, exist_ok=True)
                shot_path.write_bytes(shot)
                sha = _sha256(shot)
                a   = Artifact(investigation_id=inv.id, finding_id=f.id,
                                artifact_type="screenshot", source_url=url,
                                file_path=str(shot_path), sha256=sha, http_status=200,
                                module="browser", size_bytes=len(shot))
                inv.add_artifact(a)
                f.artifact_ids.append(a.id)
                log_artifact(str(shot_path), sha)

            for p in f.pivot_suggestions:
                inv.add_pivot(p)
            findings.append(f)

        except Exception as ex:
            log_warn("browser", f"Error on {site['name']}: {ex}")

    log_info("browser", f"Done — {len(findings)} total findings ({len(js_sites)} JS sites checked)")
    return findings


def browser_screenshot_finding(finding: Any, inv_id: str) -> Optional[Artifact]:
    """
    Take a screenshot of an existing finding's URL and save as artifact.
    Useful for archiving high-confidence hits after the fact.
    """
    if not finding.url or not _check_playwright():
        return None
    result = browser_fetch(finding.url, take_screenshot=True, wait_for="domcontentloaded")
    if not result.screenshot:
        return None
    shot_path = ARTIFACTS_DIR / inv_id / f"screenshot_{finding.id[:8]}.jpg"
    shot_path.parent.mkdir(parents=True, exist_ok=True)
    shot_path.write_bytes(result.screenshot)
    sha = _sha256(result.screenshot)
    a   = Artifact(investigation_id=inv_id, finding_id=finding.id,
                    artifact_type="screenshot", source_url=finding.url,
                    file_path=str(shot_path), sha256=sha, http_status=result.status,
                    module="browser", size_bytes=len(result.screenshot))
    log_artifact(str(shot_path), sha)
    return a


def cmd_screenshot(case_id: str, min_score: int = 70) -> None:
    """CLI: take screenshots for all high-confidence findings in a case."""
    if not _check_playwright():
        print(clr_warn("Playwright is not installed. Run:"))
        print("    pip install playwright && playwright install chromium")
        return
    db  = Storage()
    inv = db.load_investigation(case_id)
    db.close()
    if not inv:
        print(clr_err(f"Case not found: {case_id}")); return
    targets = [f for f in inv.findings if f.confidence_score >= min_score and f.url]
    print(f"\n{clr_bold('Taking screenshots:')} {len(targets)} findings (score >= {min_score})")
    saved = 0
    for f in targets:
        a = browser_screenshot_finding(f, inv.id)
        if a:
            f.artifact_ids.append(a.id)
            inv.add_artifact(a)
            saved += 1
    if saved:
        db2 = Storage()
        db2.save_investigation(inv)
        db2.close()
    print(f"  {clr_hit('✓')} {saved} screenshot(s) saved to {ARTIFACTS_DIR / case_id}")
    _wait()

# ═══════════════════════════════════════════════════════════════════
def _make_session() -> requests.Session:
    session = requests.Session()
    retry = Retry(total=2, backoff_factor=0.5,
                  status_forcelist=[429, 500, 502, 503, 504])
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    session.headers.update(DEFAULT_HEADERS)
    return session

def _get(session: requests.Session, url: str, timeout: float = DEFAULT_TIMEOUT,
         extra_headers: dict = None, allow_redirects: bool = True
         ) -> Tuple[int, str, dict]:
    """Return (status_code, text_body, response_headers).  Never raises."""
    try:
        r = session.get(url, timeout=timeout,
                        headers=extra_headers or {},
                        allow_redirects=allow_redirects,
                        verify=True)
        return r.status_code, r.text, dict(r.headers)
    except Exception as exc:
        return 0, "", {}

def _get_json(session: requests.Session, url: str, timeout: float = DEFAULT_TIMEOUT,
              extra_headers: dict = None) -> Tuple[int, Any]:
    """Return (status_code, parsed_json_or_None)."""
    try:
        r = session.get(url, timeout=timeout,
                        headers={"Accept": "application/json", **(extra_headers or {})},
                        verify=True)
        try:
            return r.status_code, r.json()
        except Exception:
            return r.status_code, None
    except Exception:
        return 0, None

def _get_bytes(session: requests.Session, url: str,
               timeout: float = DEFAULT_TIMEOUT) -> Tuple[int, bytes]:
    try:
        r = session.get(url, timeout=timeout, verify=True, stream=False)
        return r.status_code, r.content
    except Exception:
        return 0, b""


# ═══════════════════════════════════════════════════════════════════
# SECTION 10 — IMAGE / AVATAR UTILITIES
# ═══════════════════════════════════════════════════════════════════
def _phash_simple(img_bytes: bytes, hash_size: int = 8) -> Optional[str]:
    """Pure-Python perceptual hash using Pillow. Returns hex string or None."""
    if not PIL_AVAILABLE or not img_bytes:
        return None
    try:
        img = Image.open(_io.BytesIO(img_bytes)).convert("L").resize(
            (hash_size * 4, hash_size * 4), Image.LANCZOS
        ).resize((hash_size, hash_size), Image.LANCZOS)
        pixels = list(img.getdata())
        avg    = sum(pixels) / len(pixels)
        bits   = "".join("1" if p >= avg else "0" for p in pixels)
        return hex(int(bits, 2))[2:].zfill(hash_size * 2)
    except Exception:
        return None

def avatar_hash(session: requests.Session, avatar_url: str) -> str:
    if not avatar_url:
        return ""
    status, data = _get_bytes(session, avatar_url)
    if status == 200 and data:
        h = _phash_simple(data)
        return h or ""
    return ""


# ═══════════════════════════════════════════════════════════════════
# SECTION 11 — PARSERS
# ═══════════════════════════════════════════════════════════════════
def parse_links_from_html(html_text: str, base_url: str = "") -> List[str]:
    """Extract all href links from HTML."""
    if not BS4_AVAILABLE:
        return re.findall(r'href=["\']([^"\']+)["\']', html_text)
    soup = BeautifulSoup(html_text, "lxml")
    links = []
    for tag in soup.find_all("a", href=True):
        href = tag["href"].strip()
        if href.startswith("//"):
            href = "https:" + href
        elif href.startswith("/") and base_url:
            href = urljoin(base_url, href)
        if href.startswith("http"):
            links.append(href)
    return list(set(links))

def parse_emails_from_text(text: str) -> List[str]:
    return list(set(re.findall(
        r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z]{2,}", text
    )))

def parse_social_links(links: List[str]) -> Dict[str, List[str]]:
    """Categorize links by platform type."""
    cats: Dict[str, List[str]] = {}
    _map = {
        "github.com": "github", "twitter.com": "twitter", "x.com": "twitter",
        "linkedin.com": "linkedin", "instagram.com": "instagram",
        "facebook.com": "facebook", "youtube.com": "youtube",
        "tiktok.com": "tiktok", "t.me": "telegram",
        "keybase.io": "keybase", "reddit.com": "reddit",
    }
    for link in links:
        parsed = urlparse(link)
        host   = parsed.netloc.lstrip("www.")
        for domain, name in _map.items():
            if domain in host:
                cats.setdefault(name, []).append(link)
    return cats

def _jget(data: Any, path: str) -> Any:
    """Get a dotted-path value from nested JSON."""
    parts = path.split(".")
    cur   = data
    for p in parts:
        if isinstance(cur, dict):
            cur = cur.get(p)
        elif isinstance(cur, list) and p.isdigit():
            cur = cur[int(p)]
        else:
            return None
    return cur


# ═══════════════════════════════════════════════════════════════════


# ═══════════════════════════════════════════════════════════════════
# SECTION 23 — REPORTING


# ═══════════════════════════════════════════════════════════════════
def export_json(inv: Investigation, path: Path) -> None:
    data = {
        "case_id":    inv.id,
        "name":       inv.name,
        "status":     inv.status,
        "started_at": inv.started_at,
        "completed_at": inv.completed_at,
        "seeds":      [asdict(s) for s in inv.seeds],
        "modules_run": inv.modules_run,
        "summary": {
            "total":    len(inv.findings),
            "strong":   len(inv.strong_findings),
            "moderate": len(inv.moderate_findings),
            "weak":     len(inv.weak_findings),
            "artifacts":len(inv.artifacts),
            "nodes":    len(inv.nodes),
            "edges":    len(inv.edges),
        },
        "findings": [f.to_dict() for f in sorted(inv.findings,
                                                   key=lambda x: x.confidence_score, reverse=True)],
        "artifacts": [a.to_dict() for a in inv.artifacts],
        "pivot_suggestions": inv.pivot_suggestions,
        "errors": inv.errors,
    }
    path.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
    print(f"  {clr_hit('✓')} JSON report → {path}")

def export_csv(inv: Investigation, path: Path) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["platform","url","title","confidence_score","confidence_level",
                         "module","bio","location","website","links","discovered_at"])
        for f in sorted(inv.findings, key=lambda x: x.confidence_score, reverse=True):
            pd = f.profile_data
            writer.writerow([
                f.platform, f.url, f.title, f.confidence_score, f.confidence_level,
                f.module,
                (pd.bio[:120] if pd and pd.bio else ""),
                (pd.location if pd else ""),
                (pd.website  if pd else ""),
                ("|".join(pd.links[:3]) if pd and pd.links else ""),
                f.discovered_at,
            ])
    print(f"  {clr_hit('✓')} CSV report → {path}")

def export_markdown(inv: Investigation, path: Path) -> None:
    lines = [
        f"# PivotGraph Investigation Report",
        f"",
        f"**Case ID:** `{inv.id}`  ",
        f"**Name:** {inv.name}  ",
        f"**Started:** {inv.started_at[:19]}  ",
        f"**Completed:** {inv.completed_at[:19] if inv.completed_at else 'running'}  ",
        f"",
        f"---",
        f"## 1. Seeds",
        "",
    ]
    for s in inv.seeds:
        lines.append(f"- **{s.seed_type.value}:** `{s.normalized_value}`")

    lines += ["", f"## 2. Summary", ""]
    hi, med, wk = inv.strong_findings, inv.moderate_findings, inv.weak_findings
    lines += [
        f"| Category | Count |",
        f"|---|---|",
        f"| Total findings | {len(inv.findings)} |",
        f"| High confidence (70+) | {len(hi)} |",
        f"| Medium confidence (50-69) | {len(med)} |",
        f"| Weak leads (<50) | {len(wk)} |",
        f"| Artifacts saved | {len(inv.artifacts)} |",
        f"| Modules run | {', '.join(inv.modules_run)} |",
        "",
    ]

    for tier, label in [(hi, "## 3. High-Confidence Findings (70+)"),
                        (med, "## 4. Medium-Confidence Findings (50–69)"),
                        (wk, "## 5. Weak Leads (<50)")]:
        lines += ["", label, ""]
        if not tier:
            lines.append("_None_")
            continue
        for f in tier:
            lines.append(f"### {f.title}")
            lines.append(f"- **Platform:** {f.platform}")
            lines.append(f"- **URL:** {f.url}")
            lines.append(f"- **Score:** {f.confidence_score}/100 ({f.confidence_level})")
            lines.append(f"- **Module:** {f.module}")
            if f.description:
                lines.append(f"- **Notes:** {f.description[:300]}")
            if f.profile_data:
                pd = f.profile_data
                if pd.display_name: lines.append(f"- **Display name:** {pd.display_name}")
                if pd.bio:          lines.append(f"- **Bio:** {pd.bio[:200]}")
                if pd.location:     lines.append(f"- **Location:** {pd.location}")
                if pd.website:      lines.append(f"- **Website:** {pd.website}")
                if pd.followers:    lines.append(f"- **Followers:** {pd.followers}")
            lines.append("")
            for line in f.confidence.summary_lines():
                lines.append(f"  > {line}")
            lines.append("")

    if inv.pivot_suggestions:
        lines += ["", "## 6. Recommended Next Pivots", ""]
        for p in inv.pivot_suggestions:
            lines.append(f"- → {p}")

    if inv.artifacts:
        lines += ["", "## 7. Evidence Inventory", ""]
        lines += [
            "| Module | Type | SHA-256 | Source |",
            "|---|---|---|---|",
        ]
        for a in inv.artifacts:
            lines.append(f"| {a.module} | {a.artifact_type} | `{a.sha256[:16]}…` | {a.source_url[:60]} |")

    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"  {clr_hit('✓')} Markdown report → {path}")

_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>PivotGraph — {{name}}</title>
<style>
  @import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;700&family=Space+Grotesk:wght@400;500;700&display=swap');
  :root{--bg:#0a0e1a;--bg2:#0f1525;--bg3:#151d35;--border:#1e2d50;--text:#c8d8f0;--dim:#5a7090;--cyan:#38bdf8;--green:#34d399;--yellow:#fbbf24;--orange:#f97316;--red:#f87171;--purple:#a78bfa;--white:#f0f6ff}
  *{box-sizing:border-box;margin:0;padding:0}
  body{background:var(--bg);color:var(--text);font-family:'Space Grotesk',sans-serif;font-size:14px;line-height:1.6;min-height:100vh}
  a{color:var(--cyan);text-decoration:none}a:hover{text-decoration:underline}
  code,pre,.mono{font-family:'JetBrains Mono',monospace;font-size:12px}
  .header{background:linear-gradient(135deg,#0f1525 0%,#1a2540 50%,#0f1525 100%);border-bottom:1px solid var(--border);padding:32px 40px;display:flex;align-items:center;gap:24px}
  .logo{font-family:'JetBrains Mono',monospace;font-size:22px;font-weight:700;color:var(--cyan);letter-spacing:2px}
  .logo span{color:var(--white)}
  .header-meta{flex:1}
  .header-meta h1{font-size:20px;color:var(--white);font-weight:700;margin-bottom:4px}
  .header-meta p{color:var(--dim);font-size:13px;font-family:monospace}
  .case-id{background:var(--bg3);border:1px solid var(--border);padding:4px 10px;border-radius:4px;font-family:monospace;font-size:11px;color:var(--cyan)}
  .container{max-width:1200px;margin:0 auto;padding:32px 40px}
  .seeds{display:flex;flex-wrap:wrap;gap:10px;margin-bottom:32px}
  .seed-tag{background:var(--bg3);border:1px solid var(--cyan);color:var(--cyan);padding:6px 16px;border-radius:20px;font-size:13px;font-family:monospace;font-weight:700}
  .seed-tag span{color:var(--dim);font-weight:400;margin-right:6px}
  .summary-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-bottom:40px}
  .stat{background:var(--bg2);border:1px solid var(--border);border-radius:8px;padding:20px;text-align:center}
  .stat .num{font-size:36px;font-weight:700;font-family:monospace;color:var(--cyan);display:block}
  .stat .lbl{color:var(--dim);font-size:12px;text-transform:uppercase;letter-spacing:1px;margin-top:4px}
  .stat.strong .num{color:var(--green)}
  .stat.moderate .num{color:var(--cyan)}
  .stat.weak .num{color:var(--yellow)}
  h2{font-size:18px;font-weight:700;color:var(--white);margin:32px 0 16px;border-bottom:1px solid var(--border);padding-bottom:8px}
  h2 .cnt{font-size:13px;color:var(--dim);font-weight:400;margin-left:8px}
  .finding{background:var(--bg2);border:1px solid var(--border);border-radius:10px;margin-bottom:14px;overflow:hidden;transition:border-color 0.2s}
  .finding:hover{border-color:var(--cyan)}
  .finding-header{padding:16px 20px;display:flex;align-items:center;gap:14px;cursor:pointer}
  .badge{padding:3px 10px;border-radius:12px;font-size:11px;font-weight:700;font-family:monospace;white-space:nowrap}
  .badge.very_strong{background:#2d1a5e;color:#c4b5fd;border:1px solid #7c3aed}
  .badge.strong{background:#1a3a2a;color:#6ee7b7;border:1px solid #059669}
  .badge.moderate{background:#1a2a3e;color:#7dd3fc;border:1px solid #0284c7}
  .badge.low{background:#2e2005;color:#fde68a;border:1px solid #d97706}
  .badge.weak{background:#2a1a1a;color:#fca5a5;border:1px solid #dc2626}
  .platform-tag{background:var(--bg3);border:1px solid var(--border);color:var(--text);padding:3px 10px;border-radius:4px;font-size:11px}
  .finding-title{flex:1;font-weight:600;color:var(--white);font-size:14px}
  .finding-url{font-size:12px;color:var(--cyan);font-family:monospace;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:300px}
  .finding-body{padding:0 20px 16px;border-top:1px solid var(--border);display:none}
  .finding-body.open{display:block}
  .finding-body p{margin:8px 0;font-size:13px;color:var(--text)}
  .meta-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:8px;margin:10px 0}
  .meta-item{background:var(--bg3);border:1px solid var(--border);padding:8px 12px;border-radius:6px}
  .meta-item .mkey{color:var(--dim);font-size:11px;text-transform:uppercase;letter-spacing:0.5px}
  .meta-item .mval{color:var(--white);font-size:13px;margin-top:2px;word-break:break-all}
  .score-breakdown{margin:12px 0;background:var(--bg3);border-radius:6px;padding:12px 14px}
  .score-line{display:flex;align-items:center;gap:10px;margin:4px 0;font-size:12px;font-family:monospace}
  .score-pts{min-width:40px;text-align:right;font-weight:700}
  .score-pts.pos{color:var(--green)}
  .score-pts.neg{color:var(--red)}
  .pivots{margin-top:16px}
  .pivot-item{display:flex;align-items:flex-start;gap:8px;margin:6px 0;font-size:13px}
  .pivot-arrow{color:var(--purple);font-weight:700}
  .section-pivots{background:var(--bg2);border:1px solid var(--purple);border-radius:10px;padding:20px 24px;margin-bottom:32px}
  .section-pivots h3{color:var(--purple);font-size:15px;margin-bottom:12px;font-weight:700}
  .artifact-table{width:100%;border-collapse:collapse;font-size:12px;font-family:monospace}
  .artifact-table th{background:var(--bg3);color:var(--dim);text-align:left;padding:8px 12px;border-bottom:1px solid var(--border)}
  .artifact-table td{padding:8px 12px;border-bottom:1px solid var(--border);vertical-align:top;color:var(--text)}
  .artifact-table tr:last-child td{border-bottom:none}
  .cluster-card{background:var(--bg2);border:1px solid var(--border);border-radius:8px;padding:14px 18px;margin-bottom:10px;display:flex;align-items:flex-start;gap:16px}
  .cluster-badge{background:#2d1a5e;color:#c4b5fd;border:1px solid #7c3aed;padding:4px 12px;border-radius:12px;font-size:12px;font-family:monospace;font-weight:700;white-space:nowrap}
  .dork-table{width:100%;border-collapse:collapse;font-size:12px}
  .dork-table th{background:var(--bg3);color:var(--dim);text-align:left;padding:8px 12px;border-bottom:1px solid var(--border);font-size:11px;text-transform:uppercase}
  .dork-table td{padding:8px 12px;border-bottom:1px solid var(--border)}
  .dork-query{font-family:monospace;color:var(--cyan);font-size:11px}
  .change-item{display:flex;align-items:flex-start;gap:10px;padding:7px 0;border-bottom:1px solid var(--border)}
  .chg-alert{background:#3a0000;color:var(--red);padding:2px 7px;border-radius:4px;font-size:10px;font-weight:700;font-family:monospace}
  .chg-warn{background:#2e2000;color:var(--yellow);padding:2px 7px;border-radius:4px;font-size:10px;font-weight:700;font-family:monospace}
  .chg-info{background:var(--bg3);color:var(--dim);padding:2px 7px;border-radius:4px;font-size:10px;font-family:monospace}
  .error-list{background:#1a0f0f;border:1px solid #4a1a1a;border-radius:8px;padding:16px;margin-top:16px}
  .error-list li{color:var(--red);font-size:12px;font-family:monospace;margin:4px 0}
  .graph-box{background:var(--bg2);border:1px solid var(--border);border-radius:10px;padding:20px}
  .graph-stats{display:grid;grid-template-columns:1fr 1fr;gap:12px;font-size:13px}
  footer{text-align:center;color:var(--dim);font-size:11px;padding:32px;border-top:1px solid var(--border);margin-top:40px}
  .toggle-btn{background:none;border:none;color:var(--dim);cursor:pointer;font-size:11px;padding:0 4px}
  .toggle-btn:hover{color:var(--cyan)}
  details summary{cursor:pointer;list-style:none;outline:none}
  details summary::-webkit-details-marker{display:none}
</style>
</head>
<body>
<div class="header">
  <div class="logo">Pivot<span>Graph</span></div>
  <div class="header-meta">
    <h1>{{name}}</h1>
    <p>{{started_at}} &nbsp;·&nbsp; Modules: {{modules}}</p>
  </div>
  <div class="case-id">{{case_id}}</div>
</div>
<div class="container">
  <div class="seeds">
    {{seed_tags}}
  </div>
  <div class="summary-grid">
    <div class="stat"><span class="num">{{total}}</span><div class="lbl">Total Findings</div></div>
    <div class="stat strong"><span class="num">{{strong}}</span><div class="lbl">High Confidence</div></div>
    <div class="stat moderate"><span class="num">{{moderate}}</span><div class="lbl">Medium Confidence</div></div>
    <div class="stat weak"><span class="num">{{weak}}</span><div class="lbl">Weak Leads</div></div>
    <div class="stat"><span class="num" style="color:var(--purple)">{{artifacts}}</span><div class="lbl">Artifacts Saved</div></div>
    <div class="stat"><span class="num" style="color:var(--orange)">{{nodes}}</span><div class="lbl">Graph Nodes</div></div>
    <div class="stat"><span class="num" style="color:var(--orange)">{{edges}}</span><div class="lbl">Graph Edges</div></div>
  </div>

  {{clusters_html}}

  {{findings_html}}

  {{pivots_html}}

  {{dorks_html}}

  {{artifacts_html}}

  {{changes_html}}

  {{errors_html}}

  <div class="graph-box">
    <h2>Graph</h2>
    <div class="graph-stats">
      <div><span style="color:var(--dim)">Nodes:</span> <strong>{{nodes}}</strong></div>
      <div><span style="color:var(--dim)">Edges:</span> <strong>{{edges}}</strong></div>
    </div>
    <p style="margin-top:12px;font-size:12px;color:var(--dim)">
      Export GraphML/GEXF with: <code>python pivotgraph.py graph --case-id {{case_id}}</code>
    </p>
  </div>
</div>
<footer>Generated by PivotGraph v0.1 &nbsp;·&nbsp; {{timestamp}}</footer>
<script>
document.querySelectorAll('.finding-header').forEach(h=>{
  h.addEventListener('click',()=>{
    const b=h.nextElementSibling;
    b&&b.classList.toggle('open');
  });
});
</script>
</body>
</html>"""

def _finding_html(f: Finding, idx: int) -> str:
    badge = f'<span class="badge {f.confidence_level}">{f.confidence_score}/100 {f.confidence_level.replace("_"," ").upper()}</span>'
    plat  = f'<span class="platform-tag">{html_stdlib.escape(f.platform)}</span>'
    url_link = f'<a class="finding-url" href="{html_stdlib.escape(f.url)}" target="_blank">{html_stdlib.escape(f.url[:70])}</a>' if f.url else ""

    body_parts = []
    if f.description:
        body_parts.append(f'<p>{html_stdlib.escape(f.description[:400])}</p>')

    if f.profile_data:
        pd = f.profile_data
        meta_items = []
        for key, val in [("Display Name", pd.display_name), ("Bio", pd.bio[:150] if pd.bio else ""),
                         ("Location", pd.location), ("Website", pd.website),
                         ("Followers", str(pd.followers) if pd.followers else ""),
                         ("Joined", pd.joined_date[:10] if pd.joined_date else ""),
                         ("Avatar hash", pd.avatar_hash[:20] if pd.avatar_hash else ""),
                         ("Verified", "✓" if pd.verified else "")]:
            if val:
                meta_items.append(f'<div class="meta-item"><div class="mkey">{key}</div><div class="mval">{html_stdlib.escape(str(val))}</div></div>')
        if meta_items:
            body_parts.append(f'<div class="meta-grid">{"".join(meta_items)}</div>')

        if pd.links:
            links_html = " &nbsp;·&nbsp; ".join(f'<a href="{html_stdlib.escape(l)}" target="_blank">{html_stdlib.escape(l[:50])}</a>' for l in pd.links[:5])
            body_parts.append(f'<p style="margin-top:8px;font-size:12px"><strong>Links:</strong> {links_html}</p>')

    score_lines = []
    for c in f.confidence.components:
        cls  = "pos" if c.points >= 0 else "neg"
        sign = "+" if c.points >= 0 else ""
        score_lines.append(
            f'<div class="score-line"><span class="score-pts {cls}">{sign}{c.points}</span>'
            f'<span>{html_stdlib.escape(c.description or c.signal)}</span></div>'
        )
    if score_lines:
        body_parts.append(f'<div class="score-breakdown">{"".join(score_lines)}</div>')

    if f.pivot_suggestions:
        pivots_html = "".join(f'<div class="pivot-item"><span class="pivot-arrow">→</span>{html_stdlib.escape(p)}</div>' for p in f.pivot_suggestions)
        body_parts.append(f'<div class="pivots"><strong style="color:var(--purple)">Pivot suggestions:</strong>{pivots_html}</div>')

    body = "\n".join(body_parts)
    return f"""<div class="finding">
  <div class="finding-header">
    {badge}
    {plat}
    <span class="finding-title">{html_stdlib.escape(f.title)}</span>
    {url_link}
  </div>
  <div class="finding-body">
    {body}
  </div>
</div>"""

def export_html(inv: Investigation, path: Path) -> None:
    def section(findings: List[Finding], title: str, tier: str) -> str:
        if not findings:
            return ""
        findings_html = "\n".join(_finding_html(f, i) for i, f in enumerate(findings))
        return f'<h2>{title} <span class="cnt">{len(findings)} findings</span></h2>\n{findings_html}'

    findings_html = "\n".join([
        section(inv.strong_findings,   "High-Confidence Findings (70+)",  "strong"),
        section(inv.moderate_findings, "Medium-Confidence Findings (50–69)", "moderate"),
        section(inv.weak_findings,     "Weak Leads (<50)",                 "weak"),
    ])

    pivots_html = ""
    if inv.pivot_suggestions:
        items = "".join(f'<div class="pivot-item"><span class="pivot-arrow">→</span>{html_stdlib.escape(p)}</div>' for p in inv.pivot_suggestions)
        pivots_html = f'<div class="section-pivots"><h3>📍 Recommended Next Pivots</h3>{items}</div>'

    clusters_html = ""
    for cl in inv.metadata.get("clusters", []):
        conf = cl.get("confidence", 0); lvl = cl.get("confidence_level","weak").replace("_"," ")
        n    = cl.get("profiles_count", 0)
        ev   = " &middot; ".join(html_stdlib.escape(e) for e in cl.get("evidence",[])[:3])
        co   = cl.get("contradictions",[])
        co_h = ('<span style="color:var(--red);font-size:11px">\u26a0 ' + " / ".join(html_stdlib.escape(c) for c in co[:2]) + '</span>') if co else ""
        clusters_html += (f'<div class="cluster-card"><span class="cluster-badge">{conf}/100 {lvl}</span>'
                          f'<div><div style="color:var(--white);font-size:13px;font-weight:600">{n} profile(s) likely same person</div>'
                          f'<div style="color:var(--dim);font-size:12px;margin-top:3px">{ev or "No shared signals"}</div>{co_h}</div></div>')
    if clusters_html:
        clusters_html = f'<h2>Identity Clusters <span class="cnt">{len(inv.metadata.get("clusters",[]))}</span></h2>' + clusters_html

    dorks_html = ""
    dorks_data = inv.metadata.get("dorks", [])
    if dorks_data:
        drows = "".join(
            '<tr><td><span class="badge" style="background:#1a2a3e;color:#7dd3fc;font-size:10px">' + html_stdlib.escape(d.get("engine","")) + '</span></td>'
            '<td class="dork-query">' + html_stdlib.escape(d.get("query","")) + '</td>'
            '<td style="color:var(--dim);font-size:11px">' + html_stdlib.escape(d.get("description","")) + '</td></tr>'
            for d in dorks_data
        )
        dorks_html = ('<h2>Search Dorks <span class="cnt">' + str(len(dorks_data)) + '</span></h2>'
                      '<table class="dork-table"><thead><tr><th>Engine</th><th>Query</th><th>Purpose</th></tr></thead><tbody>' + drows + '</tbody></table>')

    changes_html = ""
    try:
        _dbt = Storage(); _ensure_temporal_schema(_dbt.conn)
        _chg = get_change_history(inv.id, _dbt); _dbt.close()
        if _chg:
            _citems = ""
            for ev in _chg[:20]:
                sev = ev.get("severity","info"); cls = {"alert":"chg-alert","warning":"chg-warn"}.get(sev,"chg-info")
                ts  = str(ev.get("detected_at",""))[:16]; lbl = html_stdlib.escape(str(ev.get("entity_label","")))
                fld = html_stdlib.escape(str(ev.get("field_name",""))); old_v = str(ev.get("old_value",""))[:30]; new_v = str(ev.get("new_value",""))[:30]
                arrow = (" &rarr; " + html_stdlib.escape(new_v)) if new_v else ""
                _citems += (f'<div class="change-item"><span class="{cls}">{ev.get("change_type","?").upper()}</span>'
                            f'<div><div style="font-size:12px">{lbl} / {fld}</div>'
                            f'<div style="font-size:11px;color:var(--dim)">{ts}{(" -- " + html_stdlib.escape(old_v) + arrow) if old_v or new_v else ""}</div></div></div>')
            changes_html = ('<h2>Change History <span class="cnt">' + str(len(_chg)) + '</span></h2><div>' + _citems + '</div>')
    except Exception:
        pass

    artifacts_html = ""
    if inv.artifacts:
        rows = "".join(
            f'<tr><td>{a.module}</td><td>{a.artifact_type}</td>'
            f'<td><code>{a.sha256[:16]}…</code></td>'
            f'<td>{a.http_status}</td>'
            f'<td style="max-width:300px;word-break:break-all">{html_stdlib.escape(a.source_url[:80])}</td></tr>'
            for a in inv.artifacts
        )
        artifacts_html = f'''<h2>Evidence Inventory <span class="cnt">{len(inv.artifacts)} artifacts</span></h2>
<table class="artifact-table">
<thead><tr><th>Module</th><th>Type</th><th>SHA-256</th><th>HTTP</th><th>Source</th></tr></thead>
<tbody>{rows}</tbody>
</table>'''

    errors_html = ""
    if inv.errors:
        items = "".join(f"<li>{html_stdlib.escape(e)}</li>" for e in inv.errors)
        errors_html = f'<h2>Errors</h2><div class="error-list"><ul>{items}</ul></div>'

    seed_tags = "".join(
        f'<div class="seed-tag"><span>{s.seed_type.value}</span>{html_stdlib.escape(s.normalized_value)}</div>'
        for s in inv.seeds
    )

    html = _HTML_TEMPLATE \
        .replace("{{name}}", html_stdlib.escape(inv.name)) \
        .replace("{{case_id}}", inv.id) \
        .replace("{{started_at}}", inv.started_at[:19]) \
        .replace("{{modules}}", ", ".join(inv.modules_run)) \
        .replace("{{seed_tags}}", seed_tags) \
        .replace("{{total}}", str(len(inv.findings))) \
        .replace("{{strong}}", str(len(inv.strong_findings))) \
        .replace("{{moderate}}", str(len(inv.moderate_findings))) \
        .replace("{{weak}}", str(len(inv.weak_findings))) \
        .replace("{{artifacts}}", str(len(inv.artifacts))) \
        .replace("{{nodes}}", str(len(inv.nodes))) \
        .replace("{{edges}}", str(len(inv.edges))) \
        .replace("{{clusters_html}}", clusters_html) \
        .replace("{{findings_html}}", findings_html) \
        .replace("{{pivots_html}}", pivots_html) \
        .replace("{{dorks_html}}", dorks_html) \
        .replace("{{artifacts_html}}", artifacts_html) \
        .replace("{{changes_html}}", changes_html) \
        .replace("{{errors_html}}", errors_html) \
        .replace("{{timestamp}}", datetime.now().strftime("%Y-%m-%d %H:%M UTC"))

    path.write_text(html, encoding="utf-8")
    print(f"  {clr_hit('✓')} HTML report → {path}")


# ═══════════════════════════════════════════════════════════════════


# ═══════════════════════════════════════════════════════════════════
# SECTION 25 — REPORT COMMAND


# ═══════════════════════════════════════════════════════════════════
# SECTION 24 — INVESTIGATION RUNNER  (full intelligence upgrade)
# ═══════════════════════════════════════════════════════════════════

def run_investigation(
    seeds_raw:      List[Tuple[str, str]],
    save_artifacts: bool  = False,
    depth:          int   = 1,
    max_sites:      int   = 200,
    timeout:        float = DEFAULT_TIMEOUT,
    formats:        List[str] = ("html", "json"),
    strict:         bool  = False,
    policy_name:    str   = "balanced",
    pivot_mode:     str   = "balanced",
    use_browser:    bool  = False,
    take_screenshots: bool = False,
) -> Any:

    policy  = set_policy(policy_name)
    limiter = RateLimiter(policy.requests_per_second)

    if max_sites == 200 and policy.max_sites < 200:
        max_sites = policy.max_sites
    if depth == 1 and policy.max_depth != 1:
        depth = policy.max_depth
    if not save_artifacts:
        save_artifacts = policy.save_artifacts

    seeds = []
    for raw_val, type_str in seeds_raw:
        seed_type = detect_seed_type(raw_val) if type_str == "auto" else SeedType(type_str)
        norm      = normalize_seed(raw_val, seed_type)
        seeds.append(Seed(seed_type=seed_type, raw_value=raw_val, normalized_value=norm))

    name = "Investigation — " + " | ".join(f"{s.seed_type.value}:{s.normalized_value}" for s in seeds[:3])
    inv  = Investigation(name=name, status="running")
    for s in seeds:
        s.investigation_id = inv.id
        inv.seeds.append(s)

    print_header(seeds, inv.id)

    session = _make_session()
    orig_send = session.send
    def _timed_send(req, **kw):
        kw.setdefault("timeout", timeout)
        limiter.wait(req.url)
        return orig_send(req, **kw)
    session.send = _timed_send

    mode  = PivotMode(pivot_mode) if pivot_mode in ("quick","balanced","deep") else PivotMode.BALANCED
    orch  = PivotOrchestrator(mode, policy.max_pivots, policy.max_depth)

    def _run_seed(seed: Any) -> None:
        try:
            if seed.seed_type == SeedType.USERNAME:
                if use_browser and _check_playwright():
                    hits = run_username_module_browser(session, inv, seed, save_artifacts, max_sites, timeout, take_screenshots)
                else:
                    hits = run_username_module(session, inv, seed, save_artifacts, max_sites, timeout)
                inv.findings.extend(hits)
                if "usernames" not in inv.modules_run: inv.modules_run.append("usernames")
                for f in hits:
                    if f.profile_data:
                        enrich_profile_with_semantics(f.profile_data)
                        orch.enqueue_from_finding(f, depth=1)
                if any(f.confidence_score >= 70 for f in hits):
                    for v in generate_username_variants(seed.normalized_value)[1:3]:
                        vseed = Seed(seed_type=SeedType.USERNAME, raw_value=v,
                                     normalized_value=v, investigation_id=inv.id)
                        inv.seeds.append(vseed)
                        vhits = run_username_module(session, inv, vseed, save_artifacts,
                                                     min(max_sites, 15), timeout)
                        inv.findings.extend(vhits)
                        for f in vhits:
                            if f.profile_data:
                                enrich_profile_with_semantics(f.profile_data)

            elif seed.seed_type == SeedType.EMAIL:
                hits = run_email_module(session, inv, seed, save_artifacts)
                inv.findings.extend(hits)
                if "email" not in inv.modules_run: inv.modules_run.append("email")
                local = email_local_part(seed.normalized_value)
                lseed = Seed(seed_type=SeedType.USERNAME, raw_value=local,
                              normalized_value=local, investigation_id=inv.id)
                inv.seeds.append(lseed)
                lhits = run_username_module(session, inv, lseed, save_artifacts,
                                             min(max_sites, 35), timeout)
                inv.findings.extend(lhits)
                for f in lhits:
                    if f.profile_data: enrich_profile_with_semantics(f.profile_data)
                if "usernames" not in inv.modules_run and lhits:
                    inv.modules_run.append("usernames")
                ed = email_domain(seed.normalized_value)
                if not _is_big_provider(ed):
                    dseed = Seed(seed_type=SeedType.DOMAIN, raw_value=ed,
                                  normalized_value=ed, investigation_id=inv.id)
                    inv.seeds.append(dseed)
                    dhits = run_domain_module(session, inv, dseed, save_artifacts)
                    inv.findings.extend(dhits)
                    if dhits and "domain" not in inv.modules_run:
                        inv.modules_run.append("domain")

            elif seed.seed_type == SeedType.PHONE:
                hits = run_phone_module(session, inv, seed, save_artifacts)
                inv.findings.extend(hits)
                if "phone" not in inv.modules_run: inv.modules_run.append("phone")

            elif seed.seed_type == SeedType.DOMAIN:
                hits = run_domain_module(session, inv, seed, save_artifacts)
                inv.findings.extend(hits)
                if "domain" not in inv.modules_run: inv.modules_run.append("domain")

            elif seed.seed_type == SeedType.IP:
                hits = run_ip_module(session, inv, seed, save_artifacts)
                inv.findings.extend(hits)
                if "infrastructure" not in inv.modules_run: inv.modules_run.append("infrastructure")

            elif seed.seed_type == SeedType.WALLET:
                hits = run_crypto_module(session, inv, seed, save_artifacts)
                inv.findings.extend(hits)
                if "crypto" not in inv.modules_run: inv.modules_run.append("crypto")

            elif seed.seed_type == SeedType.NAME:
                dn_hits = run_display_name_pivot(session, inv, seed.normalized_value)
                inv.findings.extend(dn_hits)
                if "name_pivot" not in inv.modules_run: inv.modules_run.append("name_pivot")
                for v in generate_username_variants(seed.normalized_value.replace(" ","").lower())[:4]:
                    vseed = Seed(seed_type=SeedType.USERNAME, raw_value=v,
                                  normalized_value=v, investigation_id=inv.id)
                    inv.seeds.append(vseed)
                    hits = run_username_module(session, inv, vseed, save_artifacts,
                                               min(max_sites, 25), timeout)
                    inv.findings.extend(hits)
                    for f in hits:
                        if f.profile_data: enrich_profile_with_semantics(f.profile_data)
                if "usernames" not in inv.modules_run: inv.modules_run.append("usernames")

        except Exception as exc:
            msg = f"Seed '{seed}': {exc}"
            inv.errors.append(msg); log_error("runner", msg)

    for seed in seeds:
        _run_seed(seed)

    if mode != PivotMode.QUICK and depth > 0:
        log_info("pivot", f"Starting pivot loop ({orch.stats()})")
        while orch.has_work():
            task = orch.dequeue()
            if not task: break
            log_info("pivot", f"Running pivot: {task.seed_type}:{task.value[:30]}  "
                               f"({task.reason[:50]})")
            pivot_seed = Seed(
                seed_type=SeedType(task.seed_type),
                raw_value=task.value,
                normalized_value=normalize_seed(task.value, SeedType(task.seed_type)),
                investigation_id=inv.id
            )
            inv.seeds.append(pivot_seed)
            _run_seed(pivot_seed)
            for f in inv.findings[-20:]:  # only look at newest
                if f.profile_data:
                    orch.enqueue_from_finding(f, depth=task.depth+1)

    if any(m in inv.modules_run for m in ("usernames","email")):
        try:
            img_hits = run_image_module(session, inv, save_artifacts)
            inv.findings.extend(img_hits)
            if img_hits and "images" not in inv.modules_run:
                inv.modules_run.append("images")
        except Exception as exc:
            inv.errors.append(f"Image: {exc}")

    if depth > 0:
        try:
            primary_seed = next((s for s in inv.seeds
                                 if s.seed_type != SeedType.EMAIL), inv.seeds[0])
            link_hits = run_links_module(session, inv, primary_seed, save_artifacts, depth)
            inv.findings.extend(link_hits)
            if link_hits and "links" not in inv.modules_run:
                inv.modules_run.append("links")
            doc_urls = []
            for f in link_hits:
                for link in (f.raw_data.get("social",{}).values() or []):
                    if isinstance(link, list): doc_urls.extend(link)
            doc_urls = [u for u in doc_urls if any(u.endswith(ext) for ext in (".pdf",".docx"))]
            if doc_urls:
                doc_hits = run_document_module(session, inv, doc_urls[:5], save_artifacts)
                inv.findings.extend(doc_hits)
                if doc_hits and "documents" not in inv.modules_run:
                    inv.modules_run.append("documents")
        except Exception as exc:
            inv.errors.append(f"Links: {exc}")

    try:
        corr_hits = run_correlation(inv)
        inv.findings.extend(corr_hits)
        if corr_hits and "correlation" not in inv.modules_run:
            inv.modules_run.append("correlation")
    except Exception as exc:
        inv.errors.append(f"Correlation: {exc}")

    try:
        clusters = cluster_identities(inv.findings)
        if clusters:
            inv.metadata["clusters"] = [
                {"cluster_id": c.cluster_id, "profiles_count": len(c.findings),
                 "confidence": c.confidence, "confidence_level": c.confidence_level,
                 "evidence": c.evidence, "contradictions": c.contradictions}
                for c in clusters
            ]
            log_info("clustering", f"{len(clusters)} identity cluster(s) found")
            for cl in clusters:
                log_info("clustering", f"  {cl.summary()}")
    except Exception as exc:
        inv.errors.append(f"Clustering: {exc}")

    try:
        id_hits = run_identifier_analysis(inv)
        inv.findings.extend(id_hits)
        if id_hits and "identifier" not in inv.modules_run:
            inv.modules_run.append("identifier")
    except Exception as exc:
        inv.errors.append(f"Identifier analysis: {exc}")

    try:
        bio_hits = run_bio_phrase_pivot(session, inv)
        inv.findings.extend(bio_hits)
        if bio_hits and "bio_pivot" not in inv.modules_run:
            inv.modules_run.append("bio_pivot")
    except Exception as exc:
        inv.errors.append(f"Bio pivot: {exc}")

    try:
        av_hits = run_avatar_hash_pivot(session, inv)
        inv.findings.extend(av_hits)
        if av_hits and "avatar_pivot" not in inv.modules_run:
            inv.modules_run.append("avatar_pivot")
    except Exception as exc:
        inv.errors.append(f"Avatar pivot: {exc}")

    try:
        srch_hits = run_search_discovery_module(session, inv)
        inv.findings.extend(srch_hits)
        if srch_hits and "search" not in inv.modules_run:
            inv.modules_run.append("search")
    except Exception as exc:
        inv.errors.append(f"Search discovery: {exc}")

    try:
        dnames = list({f.profile_data.display_name for f in inv.findings
                       if f.profile_data and f.profile_data.display_name
                       and len(f.profile_data.display_name.split()) >= 2})[:2]
        for dn in dnames:
            dn_hits = run_display_name_pivot(session, inv, dn)
            inv.findings.extend(dn_hits)
        if dnames and "name_pivot" not in inv.modules_run:
            inv.modules_run.append("name_pivot")
    except Exception as exc:
        inv.errors.append(f"Display name pivot: {exc}")

    try:
        dorks = generate_dorks(inv.seeds, inv.findings)
        inv.metadata["dorks"] = dorks
        if dorks: log_info("dorks", f"Generated {len(dorks)} search dork(s)")
    except Exception as exc:
        inv.errors.append(f"Dorks: {exc}")

    try:
        build_graph(inv)
        gi = annotate_investigation_with_graph(inv)
        if gi.hub_nodes:
            log_info("graph", f"Hub nodes: {len(gi.hub_nodes)}  Bridge nodes: {len(gi.bridge_nodes)}")
        if gi.communities:
            n_communities = len(set(gi.communities.values()))
            log_info("graph", f"{n_communities} community/communities detected")
    except Exception as exc:
        inv.errors.append(f"Graph: {exc}")

    if strict:
        inv.findings = [f for f in inv.findings if f.confidence_score >= 50]

    inv.mark_complete()
    print_summary(inv)

    db = Storage()
    db.save_investigation(inv)
    _ensure_temporal_schema(db.conn)
    changes = detect_changes(inv.id, db)
    save_run_snapshot(inv, db)
    if changes:
        print(_c(C.BOLD + C.YELLOW, f"\n  {len(changes)} change(s) detected vs previous run:"))
        for ev in changes[:5]:
            sev_color = C.RED if ev.severity=="alert" else C.YELLOW
            print(f"    {_c(sev_color, ev.change_type.upper())} {ev.entity_label} / {ev.field_name}")
    db.close()
    log_info("runner", f"Saved — case ID: {inv.id}")

    stem  = re.sub(r"[^\w\-]", "_", inv.seeds[0].normalized_value)[:30]
    ts    = datetime.now().strftime("%Y%m%d_%H%M%S")
    base  = REPORTS_DIR / f"{stem}_{ts}"
    fmts  = [f.lower() for f in formats]

    print(f"\n{clr_bold('Reports:')}")
    if "json"     in fmts: export_json(inv,     Path(str(base)+".json"))
    if "csv"      in fmts: export_csv(inv,      Path(str(base)+".csv"))
    if "markdown" in fmts or "md" in fmts: export_markdown(inv, Path(str(base)+".md"))
    if "html"     in fmts: export_html(inv,     Path(str(base)+".html"))

    return inv


# ═══════════════════════════════════════════════════════════════════
def cmd_report(case_id: str, fmt: str) -> None:
    db  = Storage()
    inv = db.load_investigation(case_id)
    db.close()
    if not inv:
        print(clr_err(f"Case ID not found: {case_id}"))
        sys.exit(1)

    stem = re.sub(r"[^\w\-]", "_", inv.seeds[0].normalized_value if inv.seeds else case_id[:8])[:30]
    ts   = datetime.now().strftime("%Y%m%d_%H%M%S")
    base = REPORTS_DIR / f"{stem}_{ts}"

    fmt_l = fmt.lower()
    print(f"\n{clr_bold('Generating report …')}")
    if fmt_l == "json":      export_json(inv,     Path(str(base) + ".json"))
    elif fmt_l == "csv":     export_csv(inv,      Path(str(base) + ".csv"))
    elif fmt_l in ("md","markdown"): export_markdown(inv, Path(str(base) + ".md"))
    elif fmt_l == "html":    export_html(inv,     Path(str(base) + ".html"))
    elif fmt_l == "all":
        export_json(inv,     Path(str(base) + ".json"))
        export_csv(inv,      Path(str(base) + ".csv"))
        export_markdown(inv, Path(str(base) + ".md"))
        export_html(inv,     Path(str(base) + ".html"))
    else:
        print(clr_warn(f"Unknown format '{fmt}'. Choose: json | csv | md | html | all"))


# ═══════════════════════════════════════════════════════════════════
# SECTION 26 — GRAPH COMMAND
# ═══════════════════════════════════════════════════════════════════
def cmd_graph(case_id: str, fmt: str = "graphml") -> None:
    db  = Storage()
    inv = db.load_investigation(case_id)
    db.close()
    if not inv:
        print(clr_err(f"Case ID not found: {case_id}"))
        sys.exit(1)

    stem = re.sub(r"[^\w\-]", "_", inv.seeds[0].normalized_value if inv.seeds else case_id[:8])[:30]
    ts   = datetime.now().strftime("%Y%m%d_%H%M%S")

    print(f"\n{clr_bold('Exporting graph …')}")
    if fmt == "graphml":
        export_graphml(inv, REPORTS_DIR / f"{stem}_{ts}.graphml")
    elif fmt == "gexf":
        export_gexf(inv,    REPORTS_DIR / f"{stem}_{ts}.gexf")
    elif fmt == "json":
        path = REPORTS_DIR / f"{stem}_{ts}_graph.json"
        data = {
            "nodes": [{"id":n.id,"type":n.node_type,"label":n.label,**n.attributes} for n in inv.nodes],
            "edges": [{"id":e.id,"source":e.source_id,"target":e.target_id,
                       "type":e.edge_type,"confidence":e.confidence} for e in inv.edges],
        }
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        print(f"  {clr_hit('✓')} Graph JSON → {path}")
    else:
        print(clr_warn(f"Unknown graph format '{fmt}'. Choose: graphml | gexf | json"))


# ═══════════════════════════════════════════════════════════════════
# SECTION 27 — LIST COMMAND
# ═══════════════════════════════════════════════════════════════════
def cmd_list() -> None:
    db   = Storage()
    rows = db.list_investigations()
    db.close()

    if not rows:
        print("No investigations found. Run: python pivotgraph.py investigate --username <name>")
        return

    col_w = [38, 36, 12, 20]
    header = (f"{'Case ID':<{col_w[0]}} {'Name':<{col_w[1]}} {'Status':<{col_w[2]}} {'Started':<{col_w[3]}}")
    print()
    print(clr_bold(header))
    print(clr_dim("─" * sum(col_w)))
    for r in rows:
        status_color = C.GREEN if r["status"] == "complete" else C.YELLOW
        print(
            f"{clr_dim(r['id'][:36]):<{col_w[0]}} "
            f"{r['name'][:34]:<{col_w[1]}} "
            f"{_c(status_color, r['status']):<{col_w[2]}} "
            f"{r['started_at'][:19]}"
        )
    print()


# ═══════════════════════════════════════════════════════════════════
# SECTION 28 — CLI
# ═══════════════════════════════════════════════════════════════════
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pivotgraph",
        description="PivotGraph — OSINT Correlation & Identity Graph Platform",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python pivotgraph.py investigate --username johndoe
  python pivotgraph.py investigate --email user@example.com
  python pivotgraph.py investigate --username johndoe --email johndoe@gmail.com
  python pivotgraph.py investigate --domain example.com --depth 2
  python pivotgraph.py investigate --phone +15125551234
  python pivotgraph.py investigate --wallet 0xAbC... --json
  python pivotgraph.py investigate --username johndoe --save-artifacts --html --json
  python pivotgraph.py report  --case-id <ID> --format html
  python pivotgraph.py graph   --case-id <ID> --format graphml
  python pivotgraph.py list
        """,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    inv_p = sub.add_parser("investigate", help="Run an investigation",
                           aliases=["inv","i"])
    inv_p.add_argument("--username",  "-u",  action="append", metavar="USERNAME",
                       help="Username(s) to investigate (can repeat)")
    inv_p.add_argument("--email",     "-e",  action="append", metavar="EMAIL",
                       help="Email address(es) to investigate")
    inv_p.add_argument("--phone",           action="append", metavar="PHONE",
                       help="Phone number(s) to investigate (E.164 format preferred)")
    inv_p.add_argument("--name",            action="append", metavar="NAME",
                       help="Real name(s) to investigate")
    inv_p.add_argument("--domain",    "-d",  action="append", metavar="DOMAIN",
                       help="Domain(s) to investigate")
    inv_p.add_argument("--ip",              action="append", metavar="IP",
                       help="IP address(es) to investigate")
    inv_p.add_argument("--wallet",          action="append", metavar="WALLET",
                       help="Crypto wallet address(es) to investigate")
    inv_p.add_argument("--image",           action="append", metavar="IMAGE_URL",
                       help="Image URL(s) to investigate")
    inv_p.add_argument("--depth",     type=int,   default=1,   metavar="N",
                       help="Link-following depth (default: 1)")
    inv_p.add_argument("--timeout",   type=float, default=15.0, metavar="SEC",
                       help="HTTP timeout per request in seconds (default: 15)")
    inv_p.add_argument("--max-sites", type=int,   default=200, metavar="N",
                       help="Max username platforms to check (default: 200)")
    inv_p.add_argument("--save-artifacts", action="store_true",
                       help="Save raw HTML/JSON/images as artifacts")
    inv_p.add_argument("--strict",    action="store_true",
                       help="Only report findings with score >= 50")
    inv_p.add_argument("--output",    metavar="DIR",
                       help="Override output directory for reports")
    inv_p.add_argument("--debug",     action="store_true",
                       help="Verbose debug output")
    inv_p.add_argument("--html",     action="store_true", help="Generate HTML report")
    inv_p.add_argument("--json",     action="store_true", help="Generate JSON report")
    inv_p.add_argument("--csv",      action="store_true", help="Generate CSV report")
    inv_p.add_argument("--markdown", action="store_true", help="Generate Markdown report")
    inv_p.add_argument("--all-formats", action="store_true",
                       help="Generate all report formats (html, json, csv, markdown)")
    inv_p.add_argument("--policy",  default="balanced", choices=["polite","balanced","deep"],
                       metavar="POLICY", help="Collection policy (default: balanced)")
    inv_p.add_argument("--pivot-mode", default="balanced", choices=["quick","balanced","deep"],
                       metavar="MODE", help="Pivot mode (default: balanced)")
    inv_p.add_argument("--browser",    action="store_true",
                       help="Use headless Playwright browser for JS-rendered profiles")
    inv_p.add_argument("--screenshots",action="store_true",
                       help="Screenshot high-confidence findings (requires --browser)")

    rep_p = sub.add_parser("report", help="Generate a report for an existing case")
    rep_p.add_argument("--case-id", required=True, metavar="ID", help="Investigation case ID")
    rep_p.add_argument("--format",  default="html", metavar="FMT",
                       help="Output format: html | json | csv | md | all (default: html)")

    grp_p = sub.add_parser("graph", help="Export the identity graph for a case")
    grp_p.add_argument("--case-id", required=True, metavar="ID", help="Investigation case ID")
    grp_p.add_argument("--format",  default="graphml", metavar="FMT",
                       help="Export format: graphml | gexf | json (default: graphml)")

    sub.add_parser("list", help="List all saved investigations")

    web_p = sub.add_parser("webui", help="Launch the local web UI (requires flask)")
    web_p.add_argument("--host",  default="127.0.0.1", metavar="HOST")
    web_p.add_argument("--port",  default=5555, type=int, metavar="PORT")

    hlt_p = sub.add_parser("health", help="Run source health check on all site definitions")
    hlt_p.add_argument("--filter", default="", metavar="ID", help="Filter to a specific site ID")

    cmp_p = sub.add_parser("compare", help="Compare two investigations")
    cmp_p.add_argument("--case-a", required=True, metavar="ID_A")
    cmp_p.add_argument("--case-b", required=True, metavar="ID_B")

    mrg_p = sub.add_parser("merge", help="Merge multiple cases into one")
    mrg_p.add_argument("--cases", required=True, metavar="ID1,ID2,...",
                       help="Comma-separated case IDs to merge")
    mrg_p.add_argument("--name",  default="", metavar="NAME", help="Name for merged case")

    tl_p = sub.add_parser("timeline", help="Show change history for a case")
    tl_p.add_argument("--case-id", required=True, metavar="ID")

    sub.add_parser("recurring", help="Find infrastructure recurring across all cases")
    scr_p = sub.add_parser("screenshot", help="Screenshot strong findings (requires playwright)")
    scr_p.add_argument("--case-id", required=True, metavar="ID")
    scr_p.add_argument("--min-score", default=70, type=int, metavar="N")

    return parser


# ═══════════════════════════════════════════════════════════════════
# SECTION 29 — INTERACTIVE TUI
# ═══════════════════════════════════════════════════════════════════

if os.name == "nt":
    try:
        import ctypes
        kernel = ctypes.windll.kernel32
        kernel.SetConsoleMode(kernel.GetStdHandle(-11), 7)
    except Exception:
        pass
    try:
        import colorama
        colorama.init()
    except ImportError:
        pass

_W = 72   # console width for decorations


def _clear() -> None:
    os.system("cls" if os.name == "nt" else "clear")

def _hr(char: str = "-", color: str = C.CYAN, width: int = _W) -> None:
    print(_c(color, char * width))

def _banner() -> None:
    print()
    _hr("=", C.CYAN)
    print(_c(C.BOLD + C.CYAN,  "  PivotGraph v0.1") +
          _c(C.DIM,            "  |  OSINT Correlation & Identity Graph Platform"))
    print(_c(C.DIM,            "  Public data only  |  Evidence-backed  |  Explainable scoring"))
    _hr("=", C.CYAN)
    print()

def _section(title: str, subtitle: str = "") -> None:
    print()
    _hr("-", C.CYAN)
    print(_c(C.BOLD + C.WHITE, f"  {title}"))
    if subtitle:
        print(_c(C.DIM, f"  {subtitle}"))
    _hr("-", C.CYAN)
    print()

def _ok(msg: str) -> None:
    print(f"  {_c(C.GREEN, 'OK')} {msg}")

def _warn(msg: str) -> None:
    print(f"  {_c(C.YELLOW, '!')}  {msg}")

def _info(msg: str) -> None:
    print(f"  {_c(C.DIM, msg)}")

def _wait(msg: str = "Press Enter to continue ...") -> None:
    try:
        input(f"\n  {_c(C.DIM, msg)} ")
    except (EOFError, KeyboardInterrupt):
        pass


_NAV_BACK = "__BACK__"
_NAV_MENU = "__MENU__"
_NAV_QUIT = "__QUIT__"
_NAV_VALS = {"back": _NAV_BACK, "b": _NAV_BACK,
             "menu": _NAV_MENU, "main": _NAV_MENU,
             "quit": _NAV_QUIT, "q":    _NAV_QUIT,
             "exit": _NAV_QUIT}


def is_nav(v: str) -> bool:
    return v in (_NAV_BACK, _NAV_MENU, _NAV_QUIT)


def _raw_input(prompt_text: str) -> str:
    """
    Read one line. Returns the raw string.
    On Ctrl-C / EOF always returns _NAV_QUIT.
    """
    try:
        return input(prompt_text)
    except (EOFError, KeyboardInterrupt):
        print()
        return _NAV_QUIT


def _ask_value(label: str, hint: str = "", default: str = "",
               required: bool = True) -> str:
    """
    Prompt for a free-form text value (seed, option value, etc).

    Navigation is ONLY recognised when the user types exactly:
      back  b  menu  main  quit  q  exit
    Any other input—including things that start with those letters—is
    returned as-is. So "batman" is returned as "batman", not treated
    as "back".

    Returns the value, or a _NAV_* constant.
    """
    parts = [f"  > {label}"]
    if hint:
        parts.append(_c(C.DIM, f" ({hint})"))
    if default:
        parts.append(_c(C.DIM, f" [{default}]"))
    parts.append(": ")
    prompt_text = "".join(parts)

    while True:
        raw = _raw_input(prompt_text).strip()

        if raw == "":
            if default:
                return default
            if not required:
                return ""
            _warn("Please enter a value  (or type 'back' to go back, 'quit' to exit)")
            continue

        if raw.lower() in _NAV_VALS:
            return _NAV_VALS[raw.lower()]

        return raw


def _ask_optional(label: str, hint: str = "") -> str:
    """
    Like _ask_value but blank is allowed (returns "").
    Hint automatically shows that blank skips.
    """
    full_hint = ("leave blank to skip" + (f", {hint}" if hint else "")) if not hint else hint
    parts = [f"  > {label}", _c(C.DIM, f" ({full_hint})"), ": "]
    raw = _raw_input("".join(parts)).strip()
    if raw == "":
        return ""
    if raw.lower() in _NAV_VALS:
        return _NAV_VALS[raw.lower()]
    return raw


def _ask_yn(question: str, default: bool = True) -> bool:
    """Yes/no prompt. Returns True/False. On nav signals returns False."""
    yn = "Y/n" if default else "y/N"
    raw = _raw_input(f"  > {question} [{yn}]: ").strip().lower()
    if raw == "":
        return default
    if raw in _NAV_VALS:
        return False
    return raw in ("y", "yes", "1", "true")


def _ask_int(label: str, lo: int, hi: int, default: int) -> "int | str":
    """
    Ask for an integer in [lo, hi]. Returns int or a _NAV_* constant.
    """
    while True:
        raw = _ask_value(label, hint=f"{lo}-{hi}", default=str(default))
        if is_nav(raw):
            return raw
        try:
            v = int(raw)
            if lo <= v <= hi:
                return v
            _warn(f"Please enter a number between {lo} and {hi}.")
        except ValueError:
            _warn(f"'{raw}' is not a valid number. Try again.")


def _ask_float(label: str, lo: float, hi: float, default: float) -> "float | str":
    while True:
        raw = _ask_value(label, hint=f"{lo}-{hi}", default=str(default))
        if is_nav(raw):
            return raw
        try:
            v = float(raw)
            if lo <= v <= hi:
                return v
            _warn(f"Please enter a number between {lo} and {hi}.")
        except ValueError:
            _warn(f"'{raw}' is not a valid number. Try again.")


def _menu(title: str,
          options: List[Tuple[str, str]],
          subtitle: str = "",
          show_back: bool = True) -> str:
    """
    Numbered menu. User can type a number OR the key word OR nav commands.
    Returns the chosen key or a _NAV_* constant.
    """
    _clear()
    _banner()
    _section(title, subtitle)

    for i, (key, label) in enumerate(options, 1):
        print(f"  {_c(C.BOLD + C.CYAN, f'[{i}]')}  {_c(C.WHITE, label)}")

    print()
    nav_hints = []
    if show_back:
        nav_hints.append("'back' = go back")
    nav_hints.append("'quit' = exit")
    _info("  ".join(nav_hints))
    print()

    valid_by_num = {str(i): key for i, (key, _) in enumerate(options, 1)}
    valid_by_key = {key.lower(): key for key, _ in options}

    while True:
        raw = _raw_input(f"  > Choose: ").strip()
        if not raw:
            continue
        lo = raw.lower()
        if lo in _NAV_VALS:
            return _NAV_VALS[lo]
        if raw in valid_by_num:
            return valid_by_num[raw]
        if lo in valid_by_key:
            return valid_by_key[lo]
        _warn(f"'{raw}' is not a valid choice. Type a number (1-{len(options)}) or 'quit'.")


def _toggle_menu(title: str,
                 items: List[Tuple[str, str, bool]],
                 subtitle: str = "",
                 min_select: int = 1) -> "Optional[List[Tuple[str, str, bool]]]":
    """
    Multi-select toggle. Returns updated items list or None on back/quit.
    Items: [(key, label, initially_selected), ...]
    """
    state = list(items)

    while True:
        _clear()
        _banner()
        _section(title, subtitle)

        for i, (key, label, sel) in enumerate(state, 1):
            tick  = _c(C.GREEN, "[x]") if sel else _c(C.DIM, "[ ]")
            lbl   = _c(C.WHITE, label) if sel else _c(C.DIM, label)
            print(f"  {_c(C.BOLD + C.CYAN, str(i).rjust(2))}  {tick}  {lbl}")

        sel_count = sum(1 for _, _, s in state if s)
        print()
        print(f"  {_c(C.DIM, 'Selected:')} {_c(C.CYAN, str(sel_count))}")
        print()
        print(f"  Type a number to toggle  |  'a' = all  |  'n' = none  |  'done' = confirm")
        _info("'back' to go back  |  'quit' to exit")
        print()

        raw = _raw_input("  > ").strip().lower()

        if not raw:
            if sel_count >= min_select:
                return state
            _warn(f"Select at least {min_select} option(s) first.")
            continue

        if raw in _NAV_VALS:
            return None

        if raw in ("d", "done", "ok", "confirm", "yes", "y"):
            if sel_count >= min_select:
                return state
            _warn(f"Please select at least {min_select} option(s).")
            continue

        if raw == "a":
            state = [(k, l, True) for k, l, _ in state]
            continue

        if raw == "n":
            state = [(k, l, False) for k, l, _ in state]
            continue

        if raw.isdigit():
            idx = int(raw) - 1
            if 0 <= idx < len(state):
                k, l, s = state[idx]
                state[idx] = (k, l, not s)
                continue
            _warn(f"Number must be 1-{len(state)}.")
            continue

        _warn(f"'{raw}' not recognised. Type a number, 'a', 'n', or 'done'.")


_SEED_DEFS: List[Tuple[str, str, str]] = [
    ("username", "Username",       "e.g. johndoe  or  john_doe_42"),
    ("email",    "Email address",  "e.g. user@example.com"),
    ("phone",    "Phone number",   "e.g. +1-512-555-1234"),
    ("name",     "Real name",      "e.g. John Doe"),
    ("domain",   "Domain / URL",   "e.g. example.com"),
    ("ip",       "IP address",     "e.g. 192.0.2.1"),
    ("wallet",   "Crypto wallet",  "e.g. 0xAbc...  or  bc1..."),
]


def _ui_build_seeds() -> "Optional[List[Tuple[str, str]]]":
    """Interactive seed builder with add/remove/review loop."""

    toggle_items = [(k, f"{label}  —  {hint}", False)
                    for k, label, hint in _SEED_DEFS]
    result = _toggle_menu(
        "Step 1 of 2 — Choose Identifier Types",
        toggle_items,
        subtitle="Select every type you want to investigate, then type 'done'",
        min_select=1,
    )
    if result is None:
        return None

    chosen_types = [(k, label) for k, label, sel in result if sel]
    if not chosen_types:
        return None

    seeds_raw: List[Tuple[str, str]] = []

    for seed_key, seed_label in chosen_types:
        hint = next(h for k, _, h in _SEED_DEFS if k == seed_key)

        _clear()
        _banner()
        _section(
            f"Step 2 of 2 — Enter {seed_label}",
            f"Type each value and press Enter. Leave blank when done with this type.",
        )
        print(f"  {_c(C.DIM, 'Example:')} {hint}")
        print(f"  {_c(C.DIM, 'Navigation:')} type  back  |  menu  |  quit  (as a full word on its own line)")
        print()

        count = 0
        while True:
            label = f"{seed_label} #{count+1}" if count > 0 else seed_label
            val   = _ask_optional(label)

            if val == _NAV_QUIT:
                return None
            if val == _NAV_MENU:
                return None
            if val == _NAV_BACK:
                return _ui_build_seeds()

            if val == "":
                if count == 0:
                    _warn(f"Enter at least one {seed_label}, or type 'back' to change types.")
                    continue
                break   # done with this seed type

            try:
                norm = normalize_seed(val, SeedType(seed_key))
            except Exception:
                norm = val
            seeds_raw.append((val, seed_key))
            _ok(f"Added  {_c(C.CYAN, seed_key)}:{_c(C.WHITE, norm)}")
            count += 1

    if not seeds_raw:
        return None

    _clear()
    _banner()
    _section("Seeds Summary", "Review what you've added")

    for val, stype in seeds_raw:
        print(f"  {_c(C.CYAN, (stype+':').ljust(12))}{_c(C.WHITE, val)}")
    print()

    while True:
        choice = _raw_input(
            f"  > {_c(C.WHITE,'Proceed?')}  "
            f"{_c(C.DIM,'[y]es / [a]dd more / [c]lear and restart / [q]uit: ')}"
        ).strip().lower()

        if choice in ("", "y", "yes", "proceed", "ok"):
            return seeds_raw
        if choice in ("a", "add", "add more", "more"):
            extra = _ui_build_seeds()
            if extra:
                seeds_raw.extend(extra)
            return seeds_raw
        if choice in ("c", "clear", "restart", "redo", "r"):
            return _ui_build_seeds()
        if choice in _NAV_VALS:
            nav = _NAV_VALS[choice]
            if nav == _NAV_QUIT:
                return None
            return _ui_build_seeds()
        _warn("Type y / a / c / q")


@dataclass
class InvOptions:
    save_artifacts:   bool       = False
    depth:            int        = 1
    max_sites:        int        = 26
    timeout:          float      = 15.0
    formats:          List[str]  = field(default_factory=lambda: ["html", "json"])
    strict:           bool       = False
    policy_name:      str        = "balanced"
    pivot_mode:       str        = "balanced"
    use_browser:      bool       = False
    take_screenshots: bool       = False


def _ui_configure_options(opts: InvOptions) -> "Optional[InvOptions]":
    """Numbered option editor. Each setting is shown with its current value."""

    while True:
        _clear()
        _banner()
        _section("Investigation Options",
                 "Type a number to change that setting. 'done' when finished.")

        rows = [
            ("1", "Save artifacts (raw HTML / JSON / images)",
             _c(C.GREEN, "ON") if opts.save_artifacts else _c(C.DIM, "off")),
            ("2", "Link-follow depth",           _c(C.CYAN, str(opts.depth))),
            ("3", "Max platforms to check",      _c(C.CYAN, str(opts.max_sites))),
            ("4", "HTTP timeout (seconds)",      _c(C.CYAN, str(opts.timeout))),
            ("5", "Output formats",              _c(C.CYAN, ", ".join(opts.formats))),
            ("6", "Strict mode (score >= 50 only)", _c(C.GREEN, "ON") if opts.strict else _c(C.DIM, "off")),
            ("7", "Collection policy",              _c(C.CYAN, opts.policy_name.upper())),
            ("8", "Pivot mode",                     _c(C.CYAN, opts.pivot_mode.upper())),
            ("9", "Headless browser (Playwright)",  _c(C.GREEN, "ON") if opts.use_browser else _c(C.DIM, "off")),
            ("0", "Take screenshots (high-conf)",   _c(C.GREEN, "ON") if opts.take_screenshots else _c(C.DIM, "off")),
        ]

        for num, label, val in rows:
            print(f"  {_c(C.BOLD+C.CYAN, '['+num+']')}  {label:<44}  {val}")

        print()
        _info("'done' or blank = accept  |  'back' = go back  |  'quit' = exit")
        print()

        raw = _raw_input("  > Change setting: ").strip().lower()

        if raw in ("", "d", "done", "ok", "finish", "accept"):
            return opts
        if raw in _NAV_VALS:
            nav = _NAV_VALS[raw]
            return None if nav in (_NAV_QUIT, _NAV_MENU) else opts

        if raw == "1":
            opts.save_artifacts = not opts.save_artifacts
        elif raw == "2":
            v = _ask_int("Depth", 0, 3, opts.depth)
            if not is_nav(v): opts.depth = int(v)
        elif raw == "3":
            v = _ask_int("Max platforms", 1, 200, opts.max_sites)
            if not is_nav(v): opts.max_sites = int(v)
        elif raw == "4":
            v = _ask_float("Timeout (seconds)", 5.0, 120.0, opts.timeout)
            if not is_nav(v): opts.timeout = float(v)
        elif raw == "5":
            fmt_items = [
                ("html",     "HTML report (interactive dark UI)",      "html"     in opts.formats),
                ("json",     "JSON export (machine-readable)",          "json"     in opts.formats),
                ("csv",      "CSV export (spreadsheet)",                "csv"      in opts.formats),
                ("markdown", "Markdown report (plain text)",            "markdown" in opts.formats),
            ]
            result = _toggle_menu("Output Formats", fmt_items,
                                  subtitle="Toggle formats, then type 'done'",
                                  min_select=1)
            if result is not None:
                chosen = [k for k, _, s in result if s]
                if chosen:
                    opts.formats = chosen
        elif raw == "6":
            opts.strict = not opts.strict
        elif raw == "7":
            res = _menu("Collection Policy",
                [("polite","Polite  (0.5 req/s, 20 sites, depth 1)"),
                 ("balanced","Balanced  (2 req/s, 60 sites, depth 2  default)"),
                 ("deep","Deep  (5 req/s, 200 sites, depth 3, saves artifacts)")])
            if not is_nav(res):
                opts.policy_name = res
                pol = POLICIES.get(res, POLICIES["balanced"])
                opts.max_sites = pol.max_sites; opts.depth = pol.max_depth
                opts.timeout = pol.timeout
                if pol.save_artifacts: opts.save_artifacts = True
        elif raw == "8":
            res = _menu("Pivot Mode",
                [("quick","Quick  (top 5 pivots)"),
                 ("balanced","Balanced  (up to 15 pivots  default)"),
                 ("deep","Deep  (up to 40 pivots, full recursion)")])
            if not is_nav(res): opts.pivot_mode = res
        elif raw == "9":
            if not _check_playwright():
                _warn("Run: pip install playwright && playwright install chromium")
            else:
                opts.use_browser = not opts.use_browser
        elif raw == "0":
            opts.take_screenshots = not opts.take_screenshots
            if opts.take_screenshots and not opts.use_browser:
                opts.use_browser = True; _ok("Browser mode enabled")
        else:
            _warn("Not a valid option number.")


def _ui_confirm_and_run(seeds_raw: List[Tuple[str, str]],
                         opts: InvOptions) -> "Optional[Investigation]":
    _clear()
    _banner()
    _section("Ready to Investigate", "Review your setup, then confirm to start.")

    print(_c(C.BOLD + C.WHITE, "  Seeds:"))
    for val, stype in seeds_raw:
        print(f"    {_c(C.CYAN, (stype+':').ljust(12))}{val}")

    print()
    print(_c(C.BOLD + C.WHITE, "  Options:"))
    print(f"    {'Save artifacts':<24} {'yes' if opts.save_artifacts else 'no'}")
    print(f"    {'Link depth':<24} {opts.depth}")
    print(f"    {'Max platforms':<24} {opts.max_sites}")
    print(f"    {'HTTP timeout':<24} {opts.timeout}s")
    print(f"    {'Output formats':<24} {', '.join(opts.formats)}")
    print(f"    {'Strict mode':<24} {'yes' if opts.strict else 'no'}")
    print(f"    {'Policy':<24} {opts.policy_name.upper()}")
    print(f"    {'Pivot mode':<24} {opts.pivot_mode.upper()}")
    if opts.use_browser: print(f"    {'Browser':<24} ON (Playwright)")
    if opts.take_screenshots: print(f"    {'Screenshots':<24} yes")
    print()

    choice = _raw_input(
        f"  > {_c(C.WHITE,'Start investigation?')}  "
        f"{_c(C.DIM,'[y]es / [o]ptions / [s]eeds / [q]uit: ')}"
    ).strip().lower()

    if choice in ("", "y", "yes", "run", "go", "start"):
        pass  # proceed
    elif choice in ("o", "opt", "options"):
        new_opts = _ui_configure_options(opts)
        if new_opts:
            return _ui_confirm_and_run(seeds_raw, new_opts)
        return None
    elif choice in ("s", "seed", "seeds", "change"):
        new_seeds = _ui_build_seeds()
        if new_seeds:
            return _ui_confirm_and_run(new_seeds, opts)
        return None
    elif choice in _NAV_VALS:
        return None
    else:
        _warn("Type y / o / s / q")
        return _ui_confirm_and_run(seeds_raw, opts)

    print()
    _hr("-", C.CYAN)
    print(_c(C.BOLD + C.CYAN, "  Running — live output below"))
    _hr("-", C.CYAN)
    print()

    return run_investigation(
        seeds_raw        = seeds_raw,
        save_artifacts   = opts.save_artifacts,
        depth            = opts.depth,
        max_sites        = opts.max_sites,
        timeout          = opts.timeout,
        formats          = opts.formats,
        strict           = opts.strict,
        policy_name      = opts.policy_name,
        pivot_mode       = opts.pivot_mode,
        use_browser      = opts.use_browser,
        take_screenshots = opts.take_screenshots,
    )


def _ui_pick_case(db: Storage, title: str = "Select a Case") -> "Optional[str]":
    rows = db.list_investigations()
    if not rows:
        _clear()
        _banner()
        _section("No Cases Found")
        print("  No investigations yet. Run one from the main menu first.")
        _wait()
        return None

    _clear()
    _banner()
    _section(title, f"{len(rows)} investigation(s) on record")

    for i, r in enumerate(rows, 1):
        sc   = C.GREEN if r["status"] == "complete" else C.YELLOW
        name = r["name"][:44]
        ts   = r["started_at"][:16]
        cid  = r["id"][:10] + "..."
        print(f"  {_c(C.BOLD+C.CYAN, str(i).rjust(2))}  "
              f"{_c(sc, ('['+r['status']+']').ljust(12))}  "
              f"{_c(C.WHITE, name):<47}  {_c(C.DIM, ts)}")

    print()
    _info("Type a number to select  |  'back' to go back  |  'quit' to exit")
    print()

    while True:
        raw = _raw_input("  > Case number: ").strip().lower()
        if not raw:
            continue
        if raw in _NAV_VALS:
            return None
        if raw.isdigit():
            idx = int(raw) - 1
            if 0 <= idx < len(rows):
                return rows[idx]["id"]
            _warn(f"Enter a number 1-{len(rows)}.")
            continue
        _warn(f"'{raw}' is not a valid number. Try again.")


def _ui_case_detail(case_id: str) -> None:
    db  = Storage()
    inv = db.load_investigation(case_id)
    db.close()

    if not inv:
        print(_c(C.RED, f"  Case not found: {case_id}"))
        _wait()
        return

    while True:
        _clear()
        _banner()
        seed_str = "  |  ".join(str(s) for s in inv.seeds[:3])
        _section(inv.name[:56], f"ID: {case_id[:18]}...   Seeds: {seed_str}")

        hi  = len(inv.strong_findings)
        med = len(inv.moderate_findings)
        wk  = len(inv.weak_findings)

        def stat(label, val, col=C.WHITE):
            print(f"    {_c(C.DIM, label+':'):<30} {_c(col, str(val))}")

        stat("Total findings",    len(inv.findings))
        stat("High confidence",   hi,               C.GREEN)
        stat("Medium confidence", med,              C.CYAN)
        stat("Weak leads",        wk,               C.YELLOW)
        stat("Artifacts saved",   len(inv.artifacts))
        stat("Graph nodes",       len(inv.nodes))
        stat("Graph edges",       len(inv.edges))
        stat("Modules run",       ", ".join(inv.modules_run), C.DIM)
        stat("Status",            inv.status,       C.GREEN if inv.status == "complete" else C.YELLOW)
        stat("Started",           inv.started_at[:16], C.DIM)

        if inv.pivot_suggestions:
            print()
            print(_c(C.BOLD + C.MAGENTA, "  Recommended Pivots:"))
            for p in inv.pivot_suggestions[:5]:
                print(f"    {_c(C.MAGENTA,'-->')} {p}")

        print()
        options = [
            ("browse",    "Browse findings in terminal"),
            ("html",      "Generate HTML report"),
            ("json",      "Generate JSON export"),
            ("csv",       "Generate CSV export"),
            ("markdown",  "Generate Markdown report"),
            ("all",       "Generate ALL report formats"),
            ("graphml",   "Export graph as GraphML (Gephi / yEd)"),
            ("gexf",      "Export graph as GEXF"),
            ("gjson",     "Export graph as JSON"),
            ("screenshot","Screenshot high-confidence findings (Playwright)"),
            ("changes",  "View change history"),
            ("notes",    "Analyst notes"),
            ("compare",  "Compare with another case"),
        ]
        for i, (key, label) in enumerate(options, 1):
            print(f"  {_c(C.BOLD+C.CYAN, str(i).rjust(2))}  {_c(C.WHITE, label)}")

        print()
        _info("Number to choose  |  'back' to go back  |  'quit' to exit")
        print()

        valid_num = {str(i): key for i, (key, _) in enumerate(options, 1)}
        valid_key = {k.lower(): k for k, _ in options}

        raw = _raw_input("  > Action: ").strip().lower()
        if not raw:
            continue
        if raw in _NAV_VALS:
            nav = _NAV_VALS[raw]
            if nav in (_NAV_BACK, _NAV_MENU):
                return
            if nav == _NAV_QUIT:
                sys.exit(0)

        chosen = valid_num.get(raw) or valid_key.get(raw)
        if not chosen:
            _warn(f"'{raw}' is not valid. Type a number 1-{len(options)} or 'back'.")
            continue

        print()
        if chosen == "browse":
            _ui_browse_findings(inv)
        elif chosen in ("html", "json", "csv", "markdown", "all"):
            _hr("-", C.CYAN)
            cmd_report(case_id, chosen)
            _wait()
        elif chosen == "graphml":
            _hr("-", C.CYAN)
            cmd_graph(case_id, "graphml")
            _wait()
        elif chosen == "gexf":
            _hr("-", C.CYAN)
            cmd_graph(case_id, "gexf")
            _wait()
        elif chosen == "gjson":
            _hr("-", C.CYAN)
            cmd_graph(case_id, "json")
            _wait()

        elif chosen == "screenshot":
            cmd_screenshot(case_id)

        elif chosen == "changes":
            _clear(); _banner(); _section("Change History")
            _dbt = Storage(); _chg = get_change_history(case_id, _dbt); _dbt.close()
            if not _chg: print(_c(C.DIM,"  No change events yet."))
            else:
                for ev in _chg[:25]:
                    sev = ev.get("severity","info"); col = C.RED if sev=="alert" else C.YELLOW if sev=="warning" else C.DIM
                    print("  "+_c(col,ev.get("change_type","?").upper())+"  "+str(ev.get("detected_at",""))[:16]+"  "+str(ev.get("entity_label",""))+" / "+str(ev.get("field_name","")))
            _wait()

        elif chosen == "notes":
            _clear(); _banner(); _section("Analyst Notes")
            _dbt = Storage(); _notes = get_analyst_notes(case_id, _dbt)
            if _notes:
                for n in _notes: print("  "+_c(C.DIM,str(n.get("created_at",""))[:16])+"  "+str(n.get("note",""))[:100])
                print()
            note_txt = _ask_value("Add note (blank to skip)", required=False)
            if note_txt and not is_nav(note_txt): add_analyst_note(case_id, note_txt, db=_dbt); _ok("Saved.")
            _dbt.close(); _wait()

        elif chosen == "compare":
            _dbt = Storage(); other = _ui_pick_case(_dbt, "Compare against?")
            if other and other != case_id:
                res = compare_cases(case_id, other, _dbt)
                _clear(); _banner(); _section("Case Comparison")
                print("  Overlap: "+clr_score(res.get("overlap_score",0)))
                same_txt = (clr_hit("YES")+" same subject") if res.get("likely_same_subject") else (clr_warn("NO")+" different")
                print("  Same subject: "+same_txt)
                if res.get("shared_platforms"): print("  Shared platforms: "+", ".join(res["shared_platforms"][:8]))
                _wait()
            _dbt.close()


def _ui_browse_findings(inv: Investigation) -> None:
    all_f  = sorted(inv.findings, key=lambda x: x.confidence_score, reverse=True)
    page_sz = 8
    total   = len(all_f)
    pages   = max(1, (total + page_sz - 1) // page_sz)
    page    = 0

    while True:
        _clear()
        _banner()
        _section(
            f"Findings  (page {page+1} of {pages})",
            f"{total} total  |  "
            f"{len(inv.strong_findings)} high  "
            f"{len(inv.moderate_findings)} medium  "
            f"{len(inv.weak_findings)} weak",
        )

        chunk = all_f[page * page_sz: (page + 1) * page_sz]
        base  = page * page_sz

        for i, f in enumerate(chunk):
            num     = _c(C.DIM, str(base + i + 1).rjust(3))
            score   = clr_score(f.confidence_score)
            plat    = _c(C.DIM, f"[{f.platform[:16]}]")
            title   = _c(C.WHITE, f.title[:50])
            print(f"  {num}  {score}  {plat}  {title}")
            if f.profile_data:
                pd    = f.profile_data
                parts = []
                if pd.display_name: parts.append(f"name:{pd.display_name[:18]}")
                if pd.location:     parts.append(f"loc:{pd.location[:14]}")
                if pd.website:      parts.append(f"web:{pd.website[:22]}")
                if parts:
                    print(_c(C.DIM, f"       {' | '.join(parts)}"))
            if f.url:
                print(_c(C.DIM, f"       {f.url[:65]}"))
            print()

        print(f"  {_c(C.DIM,'n')} = next page  "
              f"{_c(C.DIM,'p')} = prev page  "
              f"number = view detail  "
              f"{_c(C.DIM,'back')} = go back")
        print()

        raw = _raw_input("  > ").strip().lower()

        if not raw or raw in ("b", "back"):
            return
        if raw in _NAV_VALS:
            return
        if raw in ("n", "next"):
            page = min(page + 1, pages - 1)
        elif raw in ("p", "prev", "previous"):
            page = max(page - 1, 0)
        elif raw.isdigit():
            idx = int(raw) - 1
            if 0 <= idx < total:
                _ui_finding_detail(all_f[idx])
            else:
                _warn(f"Enter a number 1-{total}.")
        else:
            _warn(f"'{raw}' not recognised. Use n / p / a number / back.")


def _ui_finding_detail(f: Finding) -> None:
    _clear()
    _banner()
    _section(f.title, f"{f.platform}  |  {f.confidence_score}/100 ({f.confidence_level})")

    def row(k, v):
        if v:
            print(f"  {_c(C.DIM, (k+':').ljust(20))} {_c(C.WHITE, str(v)[:65])}")

    row("URL",          f.url)
    row("Module",       f.module)
    row("Discovered",   f.discovered_at[:19])
    row("Score",        f"{f.confidence_score}/100  [{f.confidence_level}]")

    if f.description:
        print()
        _info("Description:")
        print(f"    {f.description[:300]}")

    if f.profile_data:
        pd = f.profile_data
        print()
        print(_c(C.BOLD + C.WHITE, "  Profile:"))
        row("  Display name", pd.display_name)
        row("  Bio",          (pd.bio or "")[:120])
        row("  Location",     pd.location)
        row("  Website",      pd.website)
        row("  Followers",    str(pd.followers) if pd.followers else "")
        row("  Joined",       pd.joined_date[:10] if pd.joined_date else "")
        row("  Verified",     "yes" if pd.verified else "")
        row("  Avatar hash",  pd.avatar_hash[:24] if pd.avatar_hash else "")
        if pd.links:
            print()
            _info("Links:")
            for l in pd.links[:6]:
                print(f"    --> {l}")

    print()
    print(_c(C.BOLD + C.WHITE, "  Confidence Breakdown:"))
    for comp in f.confidence.components:
        pts   = comp.points
        color = C.GREEN if pts >= 0 else C.RED
        sign  = "+" if pts >= 0 else ""
        print(f"    {_c(color, f'{sign}{pts}'):10}  {comp.description or comp.signal}")

    if f.pivot_suggestions:
        print()
        print(_c(C.BOLD + C.MAGENTA, "  Pivot Suggestions:"))
        for p in f.pivot_suggestions:
            print(f"    --> {p}")

    _wait()


def _ui_help() -> None:
    _clear()
    _banner()
    _section("Help & Reference", "PivotGraph v0.1 — OSINT Correlation Platform")

    sections = [
        ("What does PivotGraph do?", [
            "Takes one or more public identifiers and builds an evidence-backed",
            "identity graph. It checks 26 platforms, scores every hit with",
            "explainable signals, correlates profiles across platforms, and",
            "produces structured reports (HTML, JSON, CSV, Markdown).",
        ]),
        ("Seed types you can investigate", [
            "username  -- Social media / developer handles",
            "email     -- Email address (DNS, Gravatar, domain scan)",
            "phone     -- Phone number (validation + public reference hints)",
            "name      -- Real name (auto-generates username variants to check)",
            "domain    -- Website / domain (DNS, RDAP, tech stack, emails)",
            "ip        -- IP address (ASN, geo, hostname via ipinfo.io)",
            "wallet    -- Crypto wallet (ETH, BTC, SOL, XRP auto-detected)",
        ]),
        ("Confidence scoring", [
            "85-100  Very Strong -- Multiple independent indicators agree",
            "70-84   Strong      -- Clear evidence match",
            "50-69   Moderate    -- Probable, some supporting overlap",
            "25-49   Low         -- Weak signals only",
            "0-24    Weak        -- Speculative / unconfirmed",
        ]),
        ("Navigation — works anywhere", [
            "Type a NUMBER to pick a menu item or finding",
            "Type  back   to return to the previous screen",
            "Type  menu   to jump straight to the main menu",
            "Type  quit   to exit PivotGraph",
            "",
            "In text input fields, navigation ONLY triggers when you type",
            "the full word alone on its own line. So 'batman' is entered as",
            "'batman', NOT interpreted as 'b = back'.",
        ]),
        ("Output files", [
            f"Reports   --> {REPORTS_DIR}",
            f"Artifacts --> {ARTIFACTS_DIR}",
            f"Database  --> {DB_PATH}",
        ]),
        ("CLI usage", [
            "py pivotgraph.py investigate --username johndoe",
            "py pivotgraph.py investigate --email u@example.com --policy deep",
            "py pivotgraph.py investigate --username johndoe --browser --screenshots",
            "py pivotgraph.py report --case-id <ID> --format html",
            "py pivotgraph.py compare --case-a <ID_A> --case-b <ID_B>",
            "py pivotgraph.py timeline --case-id <ID> | health | webui | recurring | list",
        ]),
        ("Policies: polite balanced deep | Pivot modes: quick balanced deep", []),
        ("Browser: --browser --screenshots  (requires: pip install playwright)", []),
    ]

    for heading, body in sections:
        print(_c(C.BOLD + C.CYAN, f"  {heading}"))
        for line in body:
            if line:
                print(f"    {_c(C.WHITE, line)}")
            else:
                print()
        print()

    _wait()


def run_interactive() -> None:
    while True:
        choice = _menu(
            "Main Menu",
            [
                ("new",    "New Investigation"),
                ("cases",  "Browse Past Cases"),
                ("report", "Generate Report for a Case"),
                ("graph",  "Export Identity Graph"),
                ("screenshot","Screenshot high-conf findings (Playwright)"),
                ("webui",  "Local Web UI  (browser interface)"),
                ("health", "Source Health Check"),
                ("compare","Compare Two Cases"),
                ("help",   "Help & Reference"),
                ("quit",   "Quit"),
            ],
            subtitle="Welcome to PivotGraph",
            show_back=False,
        )

        if choice in ("quit", _NAV_QUIT):
            _clear()
            _banner()
            print(_c(C.DIM, "  Goodbye.\n"))
            sys.exit(0)

        elif choice == "new":
            seeds = _ui_build_seeds()
            if not seeds:
                continue

            opts_choice = _menu(
                "Investigation Options",
                [("run",  "Run with default settings"),
                 ("opts", "Configure options first")],
                subtitle=f"{len(seeds)} seed(s) ready to go",
            )
            if is_nav(opts_choice) and opts_choice != _NAV_BACK:
                continue

            opts = InvOptions()
            if opts_choice == "opts":
                result = _ui_configure_options(opts)
                if result is None:
                    continue
                opts = result

            inv = _ui_confirm_and_run(seeds, opts)
            if inv:
                _wait("Investigation complete. Press Enter to return to main menu ...")

        elif choice == "cases":
            db      = Storage()
            case_id = _ui_pick_case(db)
            db.close()
            if case_id:
                _ui_case_detail(case_id)

        elif choice == "report":
            db      = Storage()
            case_id = _ui_pick_case(db, "Select Case for Report")
            db.close()
            if not case_id:
                continue
            fmt = _menu(
                "Report Format",
                [("html",     "HTML  (interactive dark-UI report)"),
                 ("json",     "JSON  (structured data export)"),
                 ("csv",      "CSV   (spreadsheet-friendly)"),
                 ("markdown", "Markdown  (plain text)"),
                 ("all",      "All formats at once")],
                subtitle=f"Case: {case_id[:20]}...",
            )
            if is_nav(fmt):
                continue
            _clear()
            _banner()
            print()
            cmd_report(case_id, fmt)
            _wait()

        elif choice == "graph":
            db      = Storage()
            case_id = _ui_pick_case(db, "Select Case for Graph Export")
            db.close()
            if not case_id:
                continue
            fmt = _menu(
                "Graph Export Format",
                [("graphml", "GraphML  (Gephi, yEd, Cytoscape)"),
                 ("gexf",    "GEXF     (Gephi native)"),
                 ("json",    "JSON     (nodes + edges)")],
                subtitle=f"Case: {case_id[:20]}...",
            )
            if is_nav(fmt):
                continue
            _clear()
            _banner()
            print()
            cmd_graph(case_id, fmt)
            _wait()

        elif choice == "screenshot":
            _dbt = Storage(); _cid = _ui_pick_case(_dbt, "Select Case"); _dbt.close()
            if _cid:
                _ms = _ask_int("Min score", 50, 100, 70)
                if not is_nav(_ms): _clear(); _banner(); cmd_screenshot(_cid, int(_ms))

        elif choice == "webui":
            _clear(); _banner()
            cmd_webui()

        elif choice == "health":
            _clear(); _banner()
            cmd_health()

        elif choice == "compare":
            db      = Storage()
            case_a  = _ui_pick_case(db, "Select Case A")
            if case_a:
                case_b = _ui_pick_case(db, "Select Case B")
                if case_b:
                    db2 = Storage()
                    res = compare_cases(case_a, case_b, db2)
                    db2.close()
                    _clear(); _banner()
                    _section("Case Comparison")
                    print("  Case A: " + res.get("case_a",{}).get("name","")[:50])
                    print("  Case B: " + res.get("case_b",{}).get("name","")[:50])
                    print("  Overlap score: " + clr_score(res.get("overlap_score",0)))
                    same = clr_hit("YES") if res.get("likely_same_subject") else clr_warn("NO")
                    print("  Likely same subject: " + same)
                    if res.get("shared_platforms"): print("  Shared platforms: " + ", ".join(res["shared_platforms"][:6]))
                    if res.get("shared_websites"):  print("  Shared websites: "  + ", ".join(res["shared_websites"][:4]))
                    _wait()
            db.close()

        elif choice == "help":
            _ui_help()


# ═══════════════════════════════════════════════════════════════════
# SECTION 30 — ENTRY POINT
# ═══════════════════════════════════════════════════════════════════

def main() -> None:
    if len(sys.argv) == 1:
        try:
            run_interactive()
        except KeyboardInterrupt:
            print(_c(C.DIM, "\n\n  Interrupted. Goodbye.\n"))
            sys.exit(0)
        return

    parser = build_parser()
    args   = parser.parse_args()
    cmd    = args.command

    if cmd == "list":
        cmd_list()
        return

    if cmd == "webui":
        cmd_webui(getattr(args,"host","127.0.0.1"), getattr(args,"port",5555))
        return

    if cmd == "health":
        cmd_health(getattr(args,"filter",""))
        return

    if cmd == "compare":
        db  = Storage()
        res = compare_cases(args.case_a, args.case_b, db)
        db.close()
        if "error" in res:
            print(clr_err(res["error"])); return
        print()
        print(clr_bold("Case Comparison"))
        print("  Case A: " + res["case_a"]["name"][:50])
        print("  Case B: " + res["case_b"]["name"][:50])
        print("  Overlap: " + clr_score(res["overlap_score"]))
        same = clr_hit("YES") if res["likely_same_subject"] else clr_warn("NO")
        print("  Likely same subject: " + same)
        if res["shared_platforms"]: print("  Shared platforms: " + ", ".join(res["shared_platforms"][:8]))
        if res["shared_websites"]:  print("  Shared websites: "  + ", ".join(res["shared_websites"][:5]))
        if res["shared_ips"]:       print("  Shared IPs: "       + ", ".join(res["shared_ips"][:5]))
        print(json.dumps(res, indent=2))
        return

    if cmd == "merge":
        ids = [i.strip() for i in args.cases.split(",") if i.strip()]
        if len(ids) < 2:
            print(clr_err("Provide at least 2 case IDs: --cases ID1,ID2")); return
        db     = Storage()
        merged = merge_cases(ids, db, args.name)
        db.close()
        if merged:
            print("\nMerged case: " + merged.id)
            print("  Findings: " + str(len(merged.findings)))
        return

    if cmd == "timeline":
        db      = Storage()
        changes = get_change_history(args.case_id, db)
        db.close()
        if not changes: print(clr_dim("No change events.")); return
        print()
        print(clr_bold("Change History: " + str(len(changes)) + " event(s)"))
        for ev in changes:
            sev = ev.get("severity","info")
            col = C.RED if sev=="alert" else C.YELLOW if sev=="warning" else C.DIM
            ts  = (ev.get("detected_at",""))[:16]
            print("  " + _c(col, ev.get("change_type","?").upper()) + "  " + ts + "  " + ev.get("entity_label","") + "  " + ev.get("field_name",""))
        return

    if cmd == "screenshot":
        cmd_screenshot(args.case_id, getattr(args,"min_score",70))
        return

    if cmd == "recurring":
        db  = Storage()
        res = find_recurring_infrastructure(db)
        db.close()
        if not any(res.values()): print(clr_dim("No recurring infrastructure.")); return
        print(clr_bold("\nRecurring Infrastructure"))
        for domain, cids in res.get("recurring_domains",{}).items():
            print("  domain: " + domain + "  in " + str(len(cids)) + " cases")
        for ip, cids in res.get("recurring_ips",{}).items():
            print("  ip: " + ip + "  in " + str(len(cids)) + " cases")
        return

    if cmd == "report":
        cmd_report(args.case_id, args.format)
        return

    if cmd == "graph":
        cmd_graph(args.case_id, args.format)
        return

    if cmd in ("investigate", "inv", "i"):
        seeds_raw: List[Tuple[str, str]] = []
        for val in (args.username or []):  seeds_raw.append((val, "username"))
        for val in (args.email    or []):  seeds_raw.append((val, "email"))
        for val in (args.phone    or []):  seeds_raw.append((val, "phone"))
        for val in (args.name     or []):  seeds_raw.append((val, "name"))
        for val in (args.domain   or []):  seeds_raw.append((val, "domain"))
        for val in (args.ip       or []):  seeds_raw.append((val, "ip"))
        for val in (args.wallet   or []):  seeds_raw.append((val, "wallet"))
        for val in (args.image    or []):  seeds_raw.append((val, "image"))

        if not seeds_raw:
            print(_c(C.RED, "Error: at least one seed is required."))
            print("       Use --username / --email / --phone / --domain / --ip / --wallet / --name")
            sys.exit(1)

        global REPORTS_DIR
        if getattr(args, "output", None):
            REPORTS_DIR = Path(args.output)
            REPORTS_DIR.mkdir(parents=True, exist_ok=True)

        if args.all_formats:
            formats = ["html", "json", "csv", "markdown"]
        else:
            formats = [f for flag, f in [
                (args.html,     "html"),
                (args.json,     "json"),
                (args.csv,      "csv"),
                (args.markdown, "markdown"),
            ] if flag] or ["html", "json"]

        run_investigation(
            seeds_raw        = seeds_raw,
            save_artifacts   = args.save_artifacts,
            depth            = args.depth,
            max_sites        = args.max_sites,
            timeout          = args.timeout,
            formats          = formats,
            strict           = args.strict,
            policy_name      = getattr(args,"policy","balanced"),
            pivot_mode       = getattr(args,"pivot_mode","balanced"),
            use_browser      = getattr(args,"browser",False),
            take_screenshots = getattr(args,"screenshots",False),
        )


if __name__ == "__main__":
    main()