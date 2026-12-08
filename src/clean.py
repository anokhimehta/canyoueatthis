"""Turn the raw inspection file into one clean row per restaurant.

The raw file has one row per violation per inspection, so a restaurant appears many times.
This step collapses it to one row per restaurant (keyed by CAMIS) and writes two files:

  data/cleaned/restaurants_<snapshot date>.csv          the table
  data/cleaned/restaurants_<snapshot date>_report.json  restaurant-level counts for this run

Nothing is deleted. A restaurant that should be left out of the study gets a reason in the
`exclude_reason` column (blank means included):

  not_yet_inspected   only the 1900-01-01 placeholder date, so no real inspection
  inspection_too_old  latest real inspection is older than config.INSPECTION_CUTOFF_MONTHS
  school, cafeteria, caterer, cinema, stadium_arena
                      not an ordinary restaurant, matched on the name (config.VENUE_RULES).
                      Only restaurants that pass the two checks above get one of these.

It also adds `brand_key`, the name tidied so that spellings of the same brand match ("DUNKIN'",
"DUNKIN DONUTS #1234" and so on). It is a label only: it never removes a restaurant. Which cuisines
count comes later and will read this table.

Run it with: python src/cli.py clean
"""
import json
import re
from datetime import datetime
from pathlib import Path

import pandas as pd

import config

# Columns we read from the raw file. A missing one means NYC changed the format.
REQUIRED_COLUMNS = [
    "CAMIS", "DBA", "BORO", "BUILDING", "STREET", "ZIPCODE", "PHONE",
    "CUISINE DESCRIPTION", "INSPECTION DATE", "Latitude", "Longitude",
]
TEXT_COLUMNS = ["DBA", "BORO", "BUILDING", "STREET", "ZIPCODE", "PHONE", "CUISINE DESCRIPTION"]
STRING_COLUMNS = {"CAMIS": str, "BUILDING": str, "ZIPCODE": str, "PHONE": str}

OUTPUT_COLUMNS = [
    "camis", "name", "brand_key", "borough", "building", "street", "zipcode", "phone", "cuisine",
    "latitude", "longitude", "has_valid_coords",
    "last_inspection", "has_real_inspection_date", "n_inspection_dates", "exclude_reason",
    "source_file", "snapshot_date",
]


# Legal endings that say nothing about the brand. Dropped from brand_key.
LEGAL_SUFFIXES = {"inc", "incorporated", "llc", "llp", "corp", "corporation", "ltd", "limited", "co"}


def brand_key(name) -> str:
    """The name tidied so that spellings of the same brand match.

    Lowercase, apostrophes removed (DOMINO'S -> dominos), "&" -> "and", store numbers such as
    "#3685" or "(#3321)" removed, other punctuation -> spaces, legal endings such as INC and
    CORP removed. Missing names give "".
    """
    if name is None or (isinstance(name, float) and pd.isna(name)):
        return ""
    text = str(name).lower().replace("&", " and ")
    text = re.sub(r"['\u2019`]", "", text)               # apostrophes: remove, do not split
    text = re.sub(r"\(\s*#?\s*\d+\s*\)", " ", text)       # (#3321) or (123)
    text = re.sub(r"#\s*[a-z0-9-]*\d[a-z0-9-]*", " ", text)  # #3685 or # 18093
    text = re.sub(r"[^a-z0-9]+", " ", text).strip()
    words = text.split()
    kept = [word for word in words if word not in LEGAL_SUFFIXES]
    return " ".join(kept or words)                          # never reduce a name to nothing


def find_raw_file(raw_dir: Path = config.RAW_DATA_DIR) -> Path:
    """The newest inspection file in data/raw (the filename ends with its date)."""
    files = sorted(Path(raw_dir).glob(config.RAW_INSPECTION_GLOB))
    if not files:
        raise FileNotFoundError(
            f"No file matching {config.RAW_INSPECTION_GLOB} in {raw_dir}. "
            "See 'Getting the raw data' in the README."
        )
    return files[-1]


def snapshot_date_from_name(path) -> str | None:
    """'..._20261110.csv' -> '2026-11-10'. None if the name has no date."""
    match = re.search(r"(20\d{6})", Path(path).stem)
    if not match:
        return None
    try:
        return datetime.strptime(match.group(1), "%Y%m%d").date().isoformat()
    except ValueError:
        return None


def _tidy_text(series: pd.Series) -> pd.Series:
    """Trim spaces, collapse repeated spaces, and turn empty text into missing."""
    text = series.astype("string").str.strip().str.replace(r"\s+", " ", regex=True)
    return text.mask(text == "")


def _reference_date(restaurants: pd.DataFrame):
    """The date the cutoff counts back from: the raw file's date, else its latest inspection."""
    snapshot = restaurants["snapshot_date"].iloc[0] if len(restaurants) else None
    if snapshot:
        return pd.Timestamp(snapshot)
    latest = restaurants["last_inspection"].max()
    return None if pd.isna(latest) else latest


def _exclude_reasons(restaurants: pd.DataFrame, reference, cutoff_months) -> tuple:
    """Why each restaurant is left out of the study (missing = included), and the cutoff date used."""
    reasons = pd.Series(pd.NA, index=restaurants.index, dtype="string")
    last = restaurants["last_inspection"]

    reasons[last.isna()] = "not_yet_inspected"

    cutoff = None
    if cutoff_months is not None and reference is not None:
        cutoff = reference - pd.DateOffset(months=cutoff_months)
        reasons[last < cutoff] = "inspection_too_old"   # a missing date is never < cutoff
    return reasons, cutoff


def _venue_reasons(restaurants: pd.DataFrame) -> pd.Series:
    """The kind of non-restaurant venue each restaurant looks like, from its name (missing = none)."""
    names = restaurants["name"].fillna("").astype(str).str.lower()
    reasons = pd.Series(pd.NA, index=restaurants.index, dtype="string")
    for rule in config.VENUE_RULES:
        hit = names.str.contains(rule["pattern"], regex=True)
        if rule.get("unless"):
            hit &= ~names.str.contains(rule["unless"], regex=True)
        if rule.get("cuisines"):
            hit &= restaurants["cuisine"].isin(rule["cuisines"])
        reasons[hit & reasons.isna()] = rule["reason"]
    return reasons


def clean_inspections(df: pd.DataFrame, source_file=None,
                      cutoff_months=config.INSPECTION_CUTOFF_MONTHS) -> tuple:
    """Raw inspection rows -> (one row per restaurant, report of restaurant-level counts)."""
    if cutoff_months is not None and cutoff_months <= 0:
        raise ValueError("cutoff_months must be a positive number of months, or None for no cutoff")
    missing = [column for column in REQUIRED_COLUMNS if column not in df.columns]
    if missing:
        raise ValueError(f"The raw file is missing column(s): {', '.join(missing)}")

    rows_in = len(df)
    df = df.drop_duplicates().copy()
    duplicate_rows = rows_in - len(df)

    for column in TEXT_COLUMNS:
        df[column] = _tidy_text(df[column])

    # Dates: 1900-01-01 means "not inspected yet". It is not a real date, so make it missing.
    df["INSPECTION DATE"] = pd.to_datetime(df["INSPECTION DATE"], format=config.RAW_DATE_FORMAT, errors="coerce")
    unreadable_rows = int(df["INSPECTION DATE"].isna().sum())
    if len(df) and unreadable_rows / len(df) > config.MAX_UNREADABLE_DATE_SHARE:
        raise ValueError(
            f"{unreadable_rows} of {len(df)} inspection dates could not be read. "
            "Did the date format in the raw file change?"
        )
    placeholder = df["INSPECTION DATE"].dt.year == config.NOT_INSPECTED_YEAR
    df.loc[placeholder, "INSPECTION DATE"] = pd.NaT

    # Borough "0" and coordinates of 0 (or blank) mean unknown.
    df["BORO"] = df["BORO"].mask(df["BORO"] == "0")
    for column in ["Latitude", "Longitude"]:
        values = pd.to_numeric(df[column], errors="coerce")
        df[column] = values.mask(values == 0)

    restaurants = (
        df.groupby("CAMIS")
        .agg(
            name=("DBA", "first"),
            borough=("BORO", "first"),
            building=("BUILDING", "first"),
            street=("STREET", "first"),
            zipcode=("ZIPCODE", "first"),
            phone=("PHONE", "first"),
            cuisine=("CUISINE DESCRIPTION", "first"),
            latitude=("Latitude", "first"),
            longitude=("Longitude", "first"),
            last_inspection=("INSPECTION DATE", "max"),
            n_inspection_dates=("INSPECTION DATE", "nunique"),
        )
        .reset_index()
        .rename(columns={"CAMIS": "camis"})
    )

    if not restaurants["camis"].is_unique:
        raise ValueError("More than one row for the same CAMIS after grouping")

    restaurants["brand_key"] = restaurants["name"].map(brand_key)
    restaurants["has_valid_coords"] = restaurants["latitude"].notna() & restaurants["longitude"].notna()
    restaurants["has_real_inspection_date"] = restaurants["last_inspection"].notna()
    restaurants["source_file"] = Path(source_file).name if source_file else None
    restaurants["snapshot_date"] = snapshot_date_from_name(source_file) if source_file else None

    reference = _reference_date(restaurants)
    reasons, cutoff_date = _exclude_reasons(restaurants, reference, cutoff_months)
    # A restaurant that already fails an inspection check keeps that reason.
    restaurants["exclude_reason"] = reasons.fillna(_venue_reasons(restaurants))
    restaurants = restaurants[OUTPUT_COLUMNS]
    reasons = restaurants["exclude_reason"]

    report = {
        "source_file": restaurants["source_file"].iloc[0] if len(restaurants) else None,
        "snapshot_date": restaurants["snapshot_date"].iloc[0] if len(restaurants) else None,
        "raw_rows": rows_in,
        "duplicate_rows_dropped": duplicate_rows,
        "unreadable_date_rows": unreadable_rows,
        "restaurants": len(restaurants),
        "restaurants_missing_borough": int(restaurants["borough"].isna().sum()),
        "restaurants_missing_zipcode": int(restaurants["zipcode"].isna().sum()),
        "restaurants_missing_phone": int(restaurants["phone"].isna().sum()),
        "restaurants_without_valid_coords": int((~restaurants["has_valid_coords"]).sum()),
        "restaurants_without_real_inspection_date": int((~restaurants["has_real_inspection_date"]).sum()),
        "inspection_cutoff_months": cutoff_months,
        "inspection_cutoff_date": cutoff_date.date().isoformat() if cutoff_date is not None else None,
        "restaurants_in_study": int(reasons.isna().sum()),
        "excluded_not_yet_inspected": int((reasons == "not_yet_inspected").sum()),
        "excluded_inspection_too_old": int((reasons == "inspection_too_old").sum()),
    }
    for reason in config.VENUE_REASONS:
        report[f"excluded_{reason}"] = int((reasons == reason).sum())
    return restaurants, report


def clean_file(input_path=None, output_dir=None, cutoff_months=config.INSPECTION_CUTOFF_MONTHS) -> tuple:
    """Read the raw file, clean it, write the table and report. Returns (table, report, paths)."""
    input_path = Path(input_path) if input_path else find_raw_file()
    output_dir = Path(output_dir) if output_dir else config.CLEANED_DIR

    raw = pd.read_csv(input_path, dtype=STRING_COLUMNS, low_memory=False)
    restaurants, report = clean_inspections(raw, source_file=input_path, cutoff_months=cutoff_months)

    output_dir.mkdir(parents=True, exist_ok=True)
    stem = f"restaurants_{report['snapshot_date'] or 'unknown'}"
    table_path = output_dir / f"{stem}.csv"
    report_path = output_dir / f"{stem}_report.json"

    restaurants.to_csv(table_path, index=False, date_format="%Y-%m-%d")
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    # Every restaurant left out because of its name, so the rules can be checked by eye.
    # Not named restaurants_*.csv: the sampler and the map pick the newest file with that name as the table.
    venues_path = output_dir / f"excluded_venues_{report['snapshot_date'] or 'unknown'}.csv"
    venues = restaurants[restaurants["exclude_reason"].isin(config.VENUE_REASONS)]
    venues = venues[["camis", "name", "cuisine", "borough", "street", "exclude_reason"]]
    venues.sort_values(["exclude_reason", "name"]).to_csv(venues_path, index=False)
    return restaurants, report, {"table": table_path, "report": report_path, "venues": venues_path}
