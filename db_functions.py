"""
Database functions for PDF extraction tracking system

This module provides functions to:
1. Load data from the SQLite database
2. Save algorithm results to the database
3. Query and compare algorithm results
4. Update accuracy flags based on reference data

Usage:
    from db_functions import load_algorithm_results_from_db, save_results_to_db
"""

import sqlite3
import pandas as pd
from pathlib import Path

DB_FILE = "pdf_extractions.db"


def get_db_connection(db_path=DB_FILE):
    """Get a connection to the database."""
    return sqlite3.connect(db_path)


def load_pdfs_from_db(db_path=DB_FILE, s3_bucket=None):
    """
    Load PDFs from database.

    Args:
        db_path: Path to database file
        s3_bucket: Optional filter by S3 bucket

    Returns:
        DataFrame with PDF information
    """
    conn = get_db_connection(db_path)

    if s3_bucket:
        query = """
            SELECT id, pdf_filename, s3_bucket, entity_type, ground_truth_value, created_at
            FROM pdfs
            WHERE s3_bucket = ?
            ORDER BY pdf_filename
        """
        df = pd.read_sql_query(query, conn, params=[s3_bucket])
    else:
        query = """
            SELECT id, pdf_filename, s3_bucket, entity_type, ground_truth_value, created_at
            FROM pdfs
            ORDER BY pdf_filename
        """
        df = pd.read_sql_query(query, conn)

    conn.close()
    return df


def load_algorithm_results_from_db(db_path=DB_FILE, algorithm_name=None, s3_bucket=None):
    """
    Load algorithm results from database.

    Args:
        db_path: Path to database file
        algorithm_name: Optional filter by algorithm (e.g., 'chatgpt', 'deepseek')
        s3_bucket: Optional filter by S3 bucket

    Returns:
        DataFrame with algorithm results including PDF information
    """
    conn = get_db_connection(db_path)

    # Base query joining pdfs and algorithm_results
    query = """
        SELECT
            p.pdf_filename as 'PDF File',
            p.s3_bucket,
            p.entity_type,
            p.ground_truth_value as 'Compensated Absences',
            ar.algorithm_name as 'Algorithm',
            ar.extracted_value as 'Extracted Value',
            ar.tier as 'Tier',
            ar.page as 'Page',
            ar.notes as 'Notes',
            ar.processing_time_seconds as 'Processing Time (s)',
            ar.api_cost_dollars as 'API Cost ($)',
            ar.is_accurate as 'Is Accurate',
            ar.created_at
        FROM pdfs p
        INNER JOIN algorithm_results ar ON p.id = ar.pdf_id
    """

    # Add filters
    conditions = []
    params = []

    if algorithm_name:
        conditions.append("ar.algorithm_name = ?")
        params.append(algorithm_name)

    if s3_bucket:
        conditions.append("p.s3_bucket = ?")
        params.append(s3_bucket)

    if conditions:
        query += " WHERE " + " AND ".join(conditions)

    query += " ORDER BY p.pdf_filename, ar.algorithm_name"

    df = pd.read_sql_query(query, conn, params=params if params else None)
    conn.close()

    return df


def load_comparison_from_db(db_path=DB_FILE, algo1_name='chatgpt', algo2_name='deepseek', s3_bucket=None):
    """
    Load side-by-side comparison of two algorithms from database.

    Args:
        db_path: Path to database file
        algo1_name: First algorithm name
        algo2_name: Second algorithm name
        s3_bucket: Optional filter by S3 bucket

    Returns:
        DataFrame with side-by-side comparison
    """
    conn = get_db_connection(db_path)

    # Query that pivots algorithm results side-by-side
    query = f"""
        SELECT
            p.pdf_filename as 'PDF File',
            p.ground_truth_value as 'Compensated Absences',
            ar1.extracted_value as '{algo1_name}_value',
            ar1.tier as '{algo1_name}_tier',
            ar1.page as '{algo1_name}_page',
            ar1.notes as '{algo1_name}_notes',
            ar1.processing_time_seconds as '{algo1_name}_time',
            ar1.api_cost_dollars as '{algo1_name}_cost',
            ar2.extracted_value as '{algo2_name}_value',
            ar2.tier as '{algo2_name}_tier',
            ar2.page as '{algo2_name}_page',
            ar2.notes as '{algo2_name}_notes',
            ar2.processing_time_seconds as '{algo2_name}_time',
            ar2.api_cost_dollars as '{algo2_name}_cost'
        FROM pdfs p
        LEFT JOIN algorithm_results ar1 ON p.id = ar1.pdf_id AND ar1.algorithm_name = ?
        LEFT JOIN algorithm_results ar2 ON p.id = ar2.pdf_id AND ar2.algorithm_name = ?
    """

    params = [algo1_name, algo2_name]

    if s3_bucket:
        query += " WHERE p.s3_bucket = ?"
        params.append(s3_bucket)

    query += " ORDER BY p.pdf_filename"

    df = pd.read_sql_query(query, conn, params=params)
    conn.close()

    # Calculate errors and winner
    df[f'{algo1_name}_error'] = abs(df[f'{algo1_name}_value'] - df['Compensated Absences'])
    df[f'{algo2_name}_error'] = abs(df[f'{algo2_name}_value'] - df['Compensated Absences'])

    def determine_winner(row):
        if pd.isna(row[f'{algo1_name}_value']) and pd.isna(row[f'{algo2_name}_value']):
            return 'Neither'
        elif pd.isna(row[f'{algo2_name}_value']):
            return algo1_name
        elif pd.isna(row[f'{algo1_name}_value']):
            return algo2_name
        elif row[f'{algo1_name}_error'] < row[f'{algo2_name}_error']:
            return algo1_name
        elif row[f'{algo2_name}_error'] < row[f'{algo1_name}_error']:
            return algo2_name
        else:
            return 'Tie'

    df['Winner'] = df.apply(determine_winner, axis=1)

    return df


def save_pdf_to_db(pdf_filename, s3_bucket, entity_type=None, ground_truth_value=None, db_path=DB_FILE):
    """
    Save PDF information to database.

    Args:
        pdf_filename: Name of PDF file
        s3_bucket: S3 bucket name
        entity_type: Type of entity (e.g., 'Health Districts')
        ground_truth_value: Ground truth value if known
        db_path: Path to database file

    Returns:
        PDF ID
    """
    conn = get_db_connection(db_path)
    cursor = conn.cursor()

    cursor.execute("""
        INSERT OR IGNORE INTO pdfs (pdf_filename, s3_bucket, entity_type, ground_truth_value)
        VALUES (?, ?, ?, ?)
    """, (pdf_filename, s3_bucket, entity_type, ground_truth_value))

    # Get the PDF ID
    cursor.execute("SELECT id FROM pdfs WHERE pdf_filename = ?", (pdf_filename,))
    pdf_id = cursor.fetchone()[0]

    conn.commit()
    conn.close()

    return pdf_id


def save_algorithm_result_to_db(pdf_id, algorithm_name, extracted_value, tier=None, page=None,
                                  notes=None, processing_time=None, api_cost=None,
                                  is_accurate=None, db_path=DB_FILE):
    """
    Save algorithm result to database.

    Args:
        pdf_id: ID of the PDF
        algorithm_name: Name of algorithm (e.g., 'chatgpt', 'deepseek')
        extracted_value: Extracted value
        tier: Extraction tier
        page: Page number
        notes: Analysis notes
        processing_time: Processing time in seconds
        api_cost: API cost in dollars
        is_accurate: Accuracy flag (1=correct, 0=incorrect, None=not validated)
        db_path: Path to database file

    Returns:
        Result ID
    """
    conn = get_db_connection(db_path)
    cursor = conn.cursor()

    cursor.execute("""
        INSERT OR REPLACE INTO algorithm_results
        (pdf_id, algorithm_name, extracted_value, tier, page, notes,
         processing_time_seconds, api_cost_dollars, is_accurate)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (pdf_id, algorithm_name, extracted_value, tier, page, notes,
          processing_time, api_cost, is_accurate))

    result_id = cursor.lastrowid

    conn.commit()
    conn.close()

    return result_id


def import_csv_to_db(csv_path, algorithm_name, s3_bucket, entity_type, db_path=DB_FILE):
    """
    Import algorithm results from CSV to database.

    Args:
        csv_path: Path to CSV file with results
        algorithm_name: Algorithm name
        s3_bucket: S3 bucket name
        entity_type: Entity type
        db_path: Path to database file

    Returns:
        Number of records imported
    """
    # Read CSV
    df = pd.read_csv(csv_path)

    imported_count = 0

    for _, row in df.iterrows():
        # Save PDF
        pdf_id = save_pdf_to_db(
            pdf_filename=row['PDF File'],
            s3_bucket=s3_bucket,
            entity_type=entity_type,
            ground_truth_value=row.get('Compensated Absences', None),
            db_path=db_path
        )

        # Save algorithm result
        save_algorithm_result_to_db(
            pdf_id=pdf_id,
            algorithm_name=algorithm_name,
            extracted_value=row.get('Extracted Value', row.get('Compensated Absences')),
            tier=row.get('Tier', row.get('TIER')),
            page=row.get('Page', row.get('PAGE')),
            notes=row.get('Notes', row.get('NOTES')),
            processing_time=row.get('Processing Time (s)'),
            api_cost=row.get('API Cost ($)'),
            db_path=db_path
        )

        imported_count += 1

    return imported_count


def update_accuracy_flags(reference_csv_path, db_path=DB_FILE):
    """
    Update accuracy flags for all algorithm results based on reference CSV.

    Args:
        reference_csv_path: Path to reference CSV with ground truth
        db_path: Path to database file

    Returns:
        Number of records updated
    """
    # Load reference data
    reference = pd.read_csv(reference_csv_path)

    conn = get_db_connection(db_path)
    cursor = conn.cursor()

    updated_count = 0

    for _, ref_row in reference.iterrows():
        pdf_filename = ref_row['PDF File']
        ground_truth = ref_row['Compensated Absences']

        # Update ground truth in pdfs table
        cursor.execute("""
            UPDATE pdfs
            SET ground_truth_value = ?
            WHERE pdf_filename = ?
        """, (ground_truth, pdf_filename))

        # Get pdf_id
        cursor.execute("SELECT id FROM pdfs WHERE pdf_filename = ?", (pdf_filename,))
        result = cursor.fetchone()

        if not result:
            continue

        pdf_id = result[0]

        # Update accuracy for all algorithm results for this PDF
        cursor.execute("""
            UPDATE algorithm_results
            SET is_accurate = CASE
                WHEN ABS(extracted_value - ?) / ? < 0.05 THEN 1
                ELSE 0
            END
            WHERE pdf_id = ?
        """, (ground_truth, ground_truth if ground_truth != 0 else 1, pdf_id))

        updated_count += cursor.rowcount

    conn.commit()
    conn.close()

    return updated_count


def get_database_stats(db_path=DB_FILE):
    """Get statistics about the database."""
    conn = get_db_connection(db_path)
    cursor = conn.cursor()

    stats = {}

    # Count PDFs
    cursor.execute("SELECT COUNT(*) FROM pdfs")
    stats['total_pdfs'] = cursor.fetchone()[0]

    # Count results
    cursor.execute("SELECT COUNT(*) FROM algorithm_results")
    stats['total_results'] = cursor.fetchone()[0]

    # Count by algorithm
    cursor.execute("""
        SELECT algorithm_name, COUNT(*) as count
        FROM algorithm_results
        GROUP BY algorithm_name
    """)
    stats['results_by_algorithm'] = dict(cursor.fetchall())

    # Count accurate results
    cursor.execute("""
        SELECT algorithm_name, SUM(CASE WHEN is_accurate = 1 THEN 1 ELSE 0 END) as accurate_count
        FROM algorithm_results
        WHERE is_accurate IS NOT NULL
        GROUP BY algorithm_name
    """)
    stats['accurate_by_algorithm'] = dict(cursor.fetchall())

    conn.close()

    return stats
