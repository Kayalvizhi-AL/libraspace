"""Settings model for reading LibraSpace configuration from MySQL."""

from database import query_all


DEFAULT_SETTINGS = {
    "library_name": "LibraSpace",
    "library_tagline": "Every Book Opens a New World. Find Yours Here.",
    "max_borrow_limit": "5",
    "loan_days": "14",
    "max_renewals": "2",
    "fine_per_day": "5.00",
    "currency_symbol": "₹",
    "contact_email": "support@libraspace.local",
    "contact_phone": "+91 98765 43210",
    "library_address": "Knowledge Avenue, Central Campus, Block B",
}


def get_all_settings() -> dict[str, str]:
    """Return all library settings as a dictionary merged with safe defaults."""
    merged = dict(DEFAULT_SETTINGS)
    try:
        rows = query_all("SELECT setting_key, setting_value FROM library_settings")
        for row in rows:
            merged[row["setting_key"]] = row["setting_value"]
    except Exception:
        pass
    return merged
