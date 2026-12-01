"""Shared configuration for the Groww milestone prototype."""

import hashlib, json
from pathlib import Path

# All paths stay relative to the project root so commands work from anywhere.
ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
OUTPUT_DIR = ROOT / "outputs"
SOURCE_TEXT_DIR = DATA_DIR / "source_text"

REVIEWS_MANIFEST_JSON = OUTPUT_DIR / "reviews_manifest.json"
def csv_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
def active_reviews_csv() -> Path:
    manifest = json.loads(REVIEWS_MANIFEST_JSON.read_text(encoding="utf-8"))
    return ROOT / manifest["csv_path"]
SOURCE_PROBE_JSON = OUTPUT_DIR / "source_probe.json"
SOURCES_JSON = OUTPUT_DIR / "sources.json"
SOURCES_LIST_MD = OUTPUT_DIR / "sources_list.md"
PULSE_MD = OUTPUT_DIR / "weekly_pulse.md"
FEE_EXPLAINER_MD = OUTPUT_DIR / "fee_explainer.md"
COMMS_JSON = OUTPUT_DIR / "comms.json"
APPROVAL_JSON = OUTPUT_DIR / "approval.json"
MCP_RESULT_JSON = OUTPUT_DIR / "mcp_result.json"
VALIDATION_REPORT_JSON = OUTPUT_DIR / "validation_report.json"
GOOGLE_CREDENTIALS_FILE = "credentials.json"
GOOGLE_TOKEN_FILE = "token.json"
GOOGLE_SCOPES = (
    "https://www.googleapis.com/auth/documents",
    "https://www.googleapis.com/auth/gmail.compose",
)
GMAIL_DRAFT_SUBJECT_PREFIX = "Weekly Product Pulse + Customer Clarification - "

# Groww Play Store app identity confirmed from the public Play Store listing.
APP = {
    "name": "Groww",
    "package": "com.nextbillion.groww",
    "language": "en",
    "country": "in",
}

WINDOW_DAYS = 70
REVIEW_WINDOW_WEEKS = 10
REVIEW_WINDOW_DAYS = WINDOW_DAYS
MAX_REVIEW_ROWS = 4000
MAX_FETCH_ROWS = 6000
REVIEW_PAGE_SIZE = 200
REQUEST_TIMEOUT = 20
SOURCE_MIN_TEXT_CHARS = 200
USER_AGENT = "Mozilla/5.0 Milestone5Prototype/1.0"

# Finalized from Stage 1 fee issue: brokerage. Only these URLs may be fetched.
SOURCE_URLS_BY_FEE_CODE = {
    "brokerage": [
        "https://groww.in/help/payments-&-withdrawals/payments-charges/what-fees-does-groww-charge--58",
        "https://groww.in/help/stocks,-f&o,-ipo-&-mtf/searchable/how-much-is-the-brokerage",
        "https://groww.in/help/payments-&-withdrawals/payments-charges/why-is-my-brokerage-more-than-20-rupees--71",
        "https://groww.in/help/stocks,-f&o,-ipo-&-mtf/order/what-amount-was-charged-for-my-order--86",
        "https://www.sebi.gov.in/sebi_data/commondocs/98203a_h.html",
        "https://www.sebi.gov.in/legal/circulars/feb-1991/contract-notes-and-brokerage_19281.html",
    ]
}
OFFICIAL_SOURCE_URLS = SOURCE_URLS_BY_FEE_CODE["brokerage"]
FEE_CODES_WITH_SOURCES = tuple(SOURCE_URLS_BY_FEE_CODE)
ALLOWED_SOURCE_DOMAINS = ("groww.in", "sebi.gov.in")

# Map a JS-rendered URL to a saved UTF-8 text file when HTTP text is unusable.
LOCAL_SOURCE_FILES = {}

# Fixed catalog is limited to fee terms; theme labels are proposed by Gemini.
FEE_TERM_CATALOG = {
    "brokerage": "Brokerage",
    "dp_charges": "DP charges",
    "intraday_charges": "Intraday charges",
    "auto_square_off": "Auto square-off charge",
    "gst": "GST on charges",
    "stamp_duty": "Stamp duty",
    "platform_fee": "Platform fee",
}

# Stage 1 Gemini settings: deterministic output, no model-written quote text.
INSIGHTS_JSON = OUTPUT_DIR / "insights.json"
STAGE1_MODELS_JSON = OUTPUT_DIR / "stage1_models.json"
GEMINI_MODEL = "gemini-3.1-flash-lite"
GEMINI_TEMPERATURE = 0.0
GEMINI_MAX_OUTPUT_TOKENS = 8000
STAGE1_REVIEW_LIMIT = 900
STAGE1_CHUNK_SIZE = 450
MAX_THEMES = 5
TOP_THEME_COUNT = 3
QUOTE_COUNT = 3
MIN_FEE_EVIDENCE_IDS = 2
MAX_FEE_EVIDENCE_IDS = 3
MAX_PULSE_WORDS = 250
MAX_EXPLAINER_BULLETS = 6
MAX_PROMPT_REVIEWS = 100
MAX_FEE_PROMPT_REVIEWS = 30
MAX_REVIEW_IDS_PER_THEME = 8
MAX_THEME_KEYWORDS = 8
QUOTE_MIN_WORDS = 8
QUOTE_MAX_WORDS = 40
REVIEW_PROMPT_TEXT_CHARS = 180

# PII matches are excluded before prompting so they cannot become quotes.
PII_PATTERNS = [
    r"[\w.+-]+@[\w-]+\.[\w.-]+",
    r"(?:\+?91[\s-]?)?[6-9]\d{9}",
    r"\b\d{10,}\b",
    r"https?://\S+",
]
QUOTE_EXCLUDE_PATTERNS = [
    r"\b(?:ranjana(?:\s+priya)?|priya|john\s+doe|jane\s+doe)\b",
    r"\b(?:legal\s+action|lawsuit|police|court|cases?|harassment)\b",
]
FEE_SIGNAL_PATTERN = (
    r"fee|charge|brokerage|commission|deduct|gst|tax|stamp duty|"
    r"dp charge|rs\.?\s*\d|₹|platform"
)
