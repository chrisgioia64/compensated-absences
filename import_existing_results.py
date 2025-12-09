"""
Import existing CSV results to database

This script imports all existing results from the CSV files
configured in app_config.json into the SQLite database.

Usage:
    python import_existing_results.py
"""

import json
import pandas as pd
from pathlib import Path
from db_functions import import_csv_to_db, save_pdf_to_db, save_algorithm_result_to_db, get_database_stats

CONFIG_FILE = "app_config.json"
DB_FILE = "pdf_extractions.db"


def load_config():
    """Load configuration from JSON file."""
    with open(CONFIG_FILE, 'r') as f:
        return json.load(f)


def detect_algorithm_from_csv(csv_path):
    """
    Detect which algorithm generated this CSV based on filename or content.

    Returns: algorithm_name (e.g., 'chatgpt', 'deepseek', or 'camelot')
    """
    csv_name = Path(csv_path).stem.lower()

    # Check filename patterns
    if 'chatgpt' in csv_name:
        return 'chatgpt'
    elif 'deepseek' in csv_name:
        return 'deepseek'
    elif 'camelot' in csv_name:
        return 'camelot'
    elif 'vision' in csv_name:
        return 'vision'

    # Default to 'unknown' if can't detect
    return 'unknown'


def import_single_bucket_csv(bucket_name, bucket_config, algorithm_name=None):
    """
    Import a single bucket's CSV results to database.

    Args:
        bucket_name: S3 bucket name
        bucket_config: Configuration for this bucket
        algorithm_name: Algorithm name (auto-detected if None)

    Returns:
        Number of records imported
    """
    results_csv = bucket_config.get('results_csv')
    ground_truth_csv = bucket_config.get('ground_truth')
    entity_type = bucket_config.get('display_name')

    if not results_csv:
        print(f"  [SKIP] No results_csv configured for {bucket_name}")
        return 0

    if not Path(results_csv).exists():
        print(f"  [SKIP] File not found: {results_csv}")
        return 0

    # Auto-detect algorithm if not specified
    if algorithm_name is None:
        algorithm_name = detect_algorithm_from_csv(results_csv)
        print(f"  [INFO] Auto-detected algorithm: {algorithm_name}")

    # Load CSV
    df = pd.read_csv(results_csv)
    print(f"  [INFO] Loaded {len(df)} records from {results_csv}")

    # Load ground truth if available
    ground_truth = {}
    if ground_truth_csv and Path(ground_truth_csv).exists():
        gt_df = pd.read_csv(ground_truth_csv)
        ground_truth = dict(zip(gt_df['PDF File'], gt_df['Compensated Absences']))
        print(f"  [INFO] Loaded ground truth for {len(ground_truth)} PDFs")

    # Import each record
    imported_count = 0

    for _, row in df.iterrows():
        pdf_filename = row['PDF File']

        # Save PDF with ground truth if available
        gt_value = ground_truth.get(pdf_filename)
        pdf_id = save_pdf_to_db(
            pdf_filename=pdf_filename,
            s3_bucket=bucket_name,
            entity_type=entity_type,
            ground_truth_value=gt_value,
            db_path=DB_FILE
        )

        # Extract algorithm result data
        extracted_value = row.get('Compensated Absences')
        tier = row.get('TIER')
        page = row.get('PAGE')
        notes = row.get('NOTES')

        # Save algorithm result
        save_algorithm_result_to_db(
            pdf_id=pdf_id,
            algorithm_name=algorithm_name,
            extracted_value=extracted_value,
            tier=tier,
            page=page,
            notes=notes,
            processing_time=None,  # Not available in old CSVs
            api_cost=None,  # Not available in old CSVs
            is_accurate=None,  # Will be calculated later
            db_path=DB_FILE
        )

        imported_count += 1

    print(f"  [OK] Imported {imported_count} records for {bucket_name}")
    return imported_count


def import_all_results():
    """Import all results from all buckets configured in app_config.json."""
    print("="*80)
    print("IMPORTING ALL CSV RESULTS TO DATABASE")
    print("="*80)

    # Load configuration
    config = load_config()
    bucket_config = config.get('bucket_config', {})

    if not bucket_config:
        print("[ERROR] No bucket_config found in app_config.json")
        return

    print(f"\nFound {len(bucket_config)} bucket(s) configured\n")

    total_imported = 0

    # Import each bucket
    for bucket_name, config in bucket_config.items():
        print(f"\n[BUCKET] {bucket_name} - {config.get('display_name', 'Unknown')}")
        print("-" * 80)

        count = import_single_bucket_csv(bucket_name, config)
        total_imported += count

    # Display summary
    print("\n" + "="*80)
    print("IMPORT SUMMARY")
    print("="*80)

    stats = get_database_stats(db_path=DB_FILE)

    print(f"\nDatabase Statistics:")
    print(f"  Total PDFs: {stats['total_pdfs']}")
    print(f"  Total Results: {stats['total_results']}")

    if stats['results_by_algorithm']:
        print(f"\nResults by Algorithm:")
        for algo, count in stats['results_by_algorithm'].items():
            print(f"  - {algo}: {count}")

    print(f"\n[SUCCESS] Imported {total_imported} total records!")
    print("="*80)


def import_specific_algorithm_results(algorithm_name):
    """
    Import results for a specific algorithm from all buckets.

    This is useful when you have algorithm-specific CSV files like:
    - chatgpt_parallel_results.csv
    - deepseek_parallel_results.csv

    Args:
        algorithm_name: Algorithm name (e.g., 'chatgpt', 'deepseek')
    """
    print("="*80)
    print(f"IMPORTING {algorithm_name.upper()} RESULTS TO DATABASE")
    print("="*80)

    config = load_config()
    bucket_config = config.get('bucket_config', {})

    total_imported = 0

    # Look for algorithm-specific CSV files
    # Pattern: {algorithm}_results_{entity}.csv or {algorithm}_parallel_results.csv
    for bucket_name, bconfig in bucket_config.items():
        entity_type = bconfig.get('display_name', 'Unknown')

        # Try different filename patterns
        possible_files = [
            f"{algorithm_name}_results.csv",
            f"{algorithm_name}_parallel_results.csv",
            f"{algorithm_name}_results_{bucket_name.split('-')[-1]}.csv",
        ]

        csv_file = None
        for filename in possible_files:
            if Path(filename).exists():
                csv_file = filename
                break

        if not csv_file:
            continue

        print(f"\n[BUCKET] {bucket_name} - {entity_type}")
        print(f"  [INFO] Using file: {csv_file}")

        # Create temporary config with this file
        temp_config = bconfig.copy()
        temp_config['results_csv'] = csv_file

        count = import_single_bucket_csv(bucket_name, temp_config, algorithm_name)
        total_imported += count

    print(f"\n[SUCCESS] Imported {total_imported} {algorithm_name} results!")


def main():
    """Main entry point."""
    import sys

    print("\n" + "="*80)
    print("CSV TO DATABASE IMPORT UTILITY")
    print("="*80)

    # Check if database exists
    if Path(DB_FILE).exists():
        print(f"\n[WARNING] Database {DB_FILE} already exists!")
        print("This will add/update records in the existing database.")
        response = input("\nContinue? (yes/no): ")
        if response.lower() != 'yes':
            print("Import cancelled.")
            return
    else:
        print(f"\n[INFO] Will create new database: {DB_FILE}")
        # Apply schema first
        print("[INFO] Creating database schema...")
        import sqlite3
        with open('db_schema.sql', 'r') as f:
            schema = f.read()
        conn = sqlite3.connect(DB_FILE)
        conn.executescript(schema)
        conn.commit()
        conn.close()
        print("[OK] Database schema created")

    # Check if user wants to import specific algorithm or all
    print("\nImport options:")
    print("  1. Import all results from app_config.json (uses results_csv field)")
    print("  2. Import ChatGPT results only")
    print("  3. Import Deepseek results only")

    if len(sys.argv) > 1:
        choice = sys.argv[1]
    else:
        choice = input("\nSelect option (1/2/3): ")

    if choice == '1':
        import_all_results()
    elif choice == '2':
        import_specific_algorithm_results('chatgpt')
    elif choice == '3':
        import_specific_algorithm_results('deepseek')
    else:
        print(f"Invalid choice: {choice}")
        return

    print(f"\nDatabase saved to: {DB_FILE}")
    print("You can now use the Streamlit app to view results!")


if __name__ == "__main__":
    main()
