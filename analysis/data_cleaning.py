
import pandas as pd
from pathlib import Path

# ==========================================
# 1. PROJECT DIRECTORIES
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

RAW_DIR = BASE_DIR / "data" / "raw"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
QUARANTINE_DIR = BASE_DIR / "data" / "quarantine"

PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
QUARANTINE_DIR.mkdir(parents=True, exist_ok=True)


# ==========================================
# 2. DATE CONFIGURATION
# ==========================================

SALES_END_DATE = pd.Timestamp("2024-09-26")
REVIEW_END_DATE = pd.Timestamp("2025-12-31")


# ==========================================
# 3. CLEAN DISCOUNTS HISTORY
# ==========================================

def clean_discounts():

    source = RAW_DIR / "discounts_history.csv"

    valid_chunks = []
    review_chunks = []
    quarantine_chunks = []

    print("Starting discount data cleaning...")

    # Process large CSV in chunks
    for chunk in pd.read_csv(source, chunksize=100000):

        # Convert date column
        chunk["date"] = pd.to_datetime(
            chunk["date"], errors="coerce"
        )

        # Valid records: dates within sales period
        valid = (
            chunk["date"].notna()
            & (chunk["date"] <= SALES_END_DATE)
        )

        # Review records: dates after sales period
        # but before the provisional review boundary
        review = (
            chunk["date"].notna()
            & (chunk["date"] > SALES_END_DATE)
            & (chunk["date"] <= REVIEW_END_DATE)
        )

        # Quarantine: missing or extremely future dates
        quarantine = (
            chunk["date"].isna()
            | (chunk["date"] > REVIEW_END_DATE)
        )

        valid_chunks.append(chunk[valid])
        review_chunks.append(chunk[review])
        quarantine_chunks.append(chunk[quarantine])

    # Combine chunks
    valid_df = pd.concat(valid_chunks, ignore_index=True)
    review_df = pd.concat(review_chunks, ignore_index=True)
    quarantine_df = pd.concat(
        quarantine_chunks, ignore_index=True
    )

    # ==========================================
    # 4. SAVE OUTPUT FILES
    # ==========================================

    valid_df.to_csv(
        PROCESSED_DIR / "discounts_history_clean.csv",
        index=False
    )

    review_df.to_csv(
        QUARANTINE_DIR / "discounts_review.csv",
        index=False
    )

    quarantine_df.to_csv(
        QUARANTINE_DIR / "discounts_invalid.csv",
        index=False
    )

    # ==========================================
    # 5. DISPLAY CLEANING SUMMARY
    # ==========================================

    total = len(valid_df) + len(review_df) + len(quarantine_df)

    print("\n================================")
    print("DISCOUNT CLEANING COMPLETED")
    print("================================")

    print("Total records:", total)
    print("Valid records:", len(valid_df))
    print("Review records:", len(review_df))
    print("Quarantined records:", len(quarantine_df))

    print("\nOutput files:")
    print("1. data/processed/discounts_history_clean.csv")
    print("2. data/quarantine/discounts_review.csv")
    print("3. data/quarantine/discounts_invalid.csv")

    print("================================")


# ==========================================
# 6. RUN SCRIPT
# ==========================================

if __name__ == "__main__":
    clean_discounts()
