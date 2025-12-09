#!/usr/bin/env python3
"""
PDF Extraction Analysis Dashboard

A Streamlit web app to compare extracted compensated absences against ground truth,
analyze errors by tier, and view PDFs.

Usage:
    streamlit run pdf_analysis_app.py
"""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from pathlib import Path
import boto3
import tempfile
import os
import base64
import json

# Page config
st.set_page_config(
    page_title="PDF Extraction Analysis",
    page_icon="📊",
    layout="wide"
)

# AWS S3 Configuration
REGION = "us-east-1"

# Load configuration from JSON file
CONFIG_FILE = "app_config.json"

@st.cache_data(ttl=60)  # Cache for 60 seconds, then reload
def load_config():
    """Load configuration from JSON file."""
    try:
        with open(CONFIG_FILE, 'r') as f:
            config = json.load(f)
        return config
    except FileNotFoundError:
        st.error(f"Configuration file not found: {CONFIG_FILE}")
        st.stop()
    except json.JSONDecodeError as e:
        st.error(f"Error parsing configuration file: {e}")
        st.stop()

# Load configuration
APP_CONFIG = load_config()
BUCKET_CONFIG = APP_CONFIG.get("bucket_config", {})
ALGORITHMS_CONFIG = APP_CONFIG.get("algorithms", {})


def load_ground_truth(ground_truth_path):
    """Load ground truth CSV file."""
    try:
        df = pd.read_csv(ground_truth_path)
        # Ensure numeric type for Compensated Absences
        df['Compensated Absences'] = pd.to_numeric(df['Compensated Absences'], errors='coerce')
        return df
    except FileNotFoundError:
        st.error(f"Ground truth file not found: {ground_truth_path}")
        return None


def load_results(results_path):
    """Load results CSV from file path."""
    try:
        df = pd.read_csv(results_path)
        # Ensure numeric type for Compensated Absences
        df['Compensated Absences'] = pd.to_numeric(df['Compensated Absences'], errors='coerce')
        return df
    except FileNotFoundError:
        st.error(f"Results file not found: {results_path}")
        return None


def load_algorithm_results(results_path):
    """Load algorithm results CSV with multiple algorithms per PDF."""
    try:
        df = pd.read_csv(results_path)

        # Handle different column name variations
        # Check if 'Extracted Value' exists, if not try 'Compensated Absences'
        if 'Extracted Value' not in df.columns and 'Compensated Absences' in df.columns:
            # This might be a single-algorithm results file
            # We need to ensure it has an 'Algorithm' column
            if 'Algorithm' not in df.columns:
                st.error("CSV file must have either 'Extracted Value' column or both 'Compensated Absences' and 'Algorithm' columns")
                return None
            df['Extracted Value'] = df['Compensated Absences']

        # Ensure required columns exist
        required_cols = ['PDF File', 'Algorithm', 'Extracted Value']
        missing_cols = [col for col in required_cols if col not in df.columns]
        if missing_cols:
            st.error(f"CSV file is missing required columns: {', '.join(missing_cols)}")
            st.info(f"Available columns: {', '.join(df.columns.tolist())}")
            return None

        # Ensure numeric types for columns that exist
        if 'Extracted Value' in df.columns:
            df['Extracted Value'] = pd.to_numeric(df['Extracted Value'], errors='coerce')
        if 'Processing Time (s)' in df.columns:
            df['Processing Time (s)'] = pd.to_numeric(df['Processing Time (s)'], errors='coerce')
        if 'API Cost ($)' in df.columns:
            df['API Cost ($)'] = pd.to_numeric(df['API Cost ($)'], errors='coerce')

        return df
    except FileNotFoundError:
        st.error(f"Algorithm results file not found: {results_path}")
        return None
    except Exception as e:
        st.error(f"Error loading algorithm results: {str(e)}")
        return None


def compare_algorithm_results(ground_truth, algorithm_results, algo1_name, algo2_name):
    """Compare results from two algorithms against ground truth."""
    # Filter results for each algorithm
    algo1_results = algorithm_results[algorithm_results['Algorithm'] == algo1_name].copy()
    algo2_results = algorithm_results[algorithm_results['Algorithm'] == algo2_name].copy()

    # Rename columns for algo1
    algo1_results = algo1_results.rename(columns={
        'Extracted Value': f'{algo1_name}_value',
        'Tier': f'{algo1_name}_tier',
        'Page': f'{algo1_name}_page',
        'Notes': f'{algo1_name}_notes',
        'Processing Time (s)': f'{algo1_name}_time',
        'API Cost ($)': f'{algo1_name}_cost'
    })

    # Rename columns for algo2
    algo2_results = algo2_results.rename(columns={
        'Extracted Value': f'{algo2_name}_value',
        'Tier': f'{algo2_name}_tier',
        'Page': f'{algo2_name}_page',
        'Notes': f'{algo2_name}_notes',
        'Processing Time (s)': f'{algo2_name}_time',
        'API Cost ($)': f'{algo2_name}_cost'
    })

    # Merge ground truth with both algorithm results
    comparison = ground_truth.merge(
        algo1_results[['PDF File', f'{algo1_name}_value', f'{algo1_name}_tier',
                       f'{algo1_name}_page', f'{algo1_name}_time', f'{algo1_name}_cost']],
        on='PDF File',
        how='left'
    )

    comparison = comparison.merge(
        algo2_results[['PDF File', f'{algo2_name}_value', f'{algo2_name}_tier',
                       f'{algo2_name}_page', f'{algo2_name}_time', f'{algo2_name}_cost']],
        on='PDF File',
        how='left'
    )

    # Calculate errors for each algorithm
    comparison[f'{algo1_name}_error'] = abs(comparison[f'{algo1_name}_value'] - comparison['Compensated Absences'])
    comparison[f'{algo2_name}_error'] = abs(comparison[f'{algo2_name}_value'] - comparison['Compensated Absences'])

    # Determine winner for each PDF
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

    comparison['Winner'] = comparison.apply(determine_winner, axis=1)

    return comparison


def calculate_algorithm_metrics(comparison, algo1_name, algo2_name):
    """Calculate performance metrics for both algorithms."""
    metrics = {}

    for algo_name in [algo1_name, algo2_name]:
        # Filter to PDFs where this algorithm extracted a value
        algo_data = comparison[comparison[f'{algo_name}_value'].notna()].copy()

        if len(algo_data) == 0:
            metrics[algo_name] = {
                'total_pdfs': 0,
                'accuracy': 0,
                'exact_matches': 0,
                'avg_error': 0,
                'avg_time': 0,
                'avg_cost': 0,
                'total_cost': 0,
                'wins': 0
            }
            continue

        # Calculate accuracy metrics
        exact_matches = len(algo_data[algo_data[f'{algo_name}_error'] == 0])
        close_matches = len(algo_data[(algo_data[f'{algo_name}_error'] > 0) &
                                       (algo_data[f'{algo_name}_error'] / algo_data['Compensated Absences'] < 0.05)])
        accuracy = ((exact_matches + close_matches) / len(algo_data) * 100) if len(algo_data) > 0 else 0

        # Calculate average error (excluding exact matches for better insight)
        errors_only = algo_data[algo_data[f'{algo_name}_error'] > 0][f'{algo_name}_error']
        avg_error = errors_only.mean() if len(errors_only) > 0 else 0

        # Calculate time and cost metrics
        avg_time = algo_data[f'{algo_name}_time'].mean()
        avg_cost = algo_data[f'{algo_name}_cost'].mean()
        total_cost = algo_data[f'{algo_name}_cost'].sum()

        # Count wins
        wins = len(comparison[comparison['Winner'] == algo_name])

        metrics[algo_name] = {
            'total_pdfs': len(algo_data),
            'accuracy': accuracy,
            'exact_matches': exact_matches,
            'avg_error': avg_error,
            'avg_time': avg_time,
            'avg_cost': avg_cost,
            'total_cost': total_cost,
            'wins': wins
        }

    # Count ties
    ties = len(comparison[comparison['Winner'] == 'Tie'])
    metrics['ties'] = ties

    return metrics


def compare_results(ground_truth, results):
    """Compare results against ground truth and calculate metrics."""
    # Merge on PDF File - use INNER join to only include PDFs that exist in ground truth
    # This excludes PDFs that are in results but not in ground truth
    comparison = ground_truth.merge(
        results,
        on='PDF File',
        how='inner',  # Changed from 'outer' to 'inner'
        suffixes=('_GT', '_Extracted')
    )

    # Fill NaN values (shouldn't have any with inner join, but keep for safety)
    comparison['Compensated Absences_GT'] = comparison['Compensated Absences_GT'].fillna(0)
    comparison['Compensated Absences_Extracted'] = comparison['Compensated Absences_Extracted'].fillna(0)

    # Calculate differences and errors
    comparison['Difference'] = comparison['Compensated Absences_Extracted'] - comparison['Compensated Absences_GT']
    comparison['Absolute Error'] = abs(comparison['Difference'])
    comparison['Percentage Error'] = (comparison['Absolute Error'] / comparison['Compensated Absences_GT'].replace(0, 1)) * 100

    # Determine match status
    comparison['Status'] = comparison.apply(
        lambda row: 'Exact Match' if row['Difference'] == 0
        else ('Close Match' if abs(row['Percentage Error']) < 5
        else 'Mismatch'), axis=1
    )

    return comparison


def validate_against_reference(algorithm_results, reference_csv):
    """
    Validate algorithm results against a reference CSV (gold standard).

    Args:
        algorithm_results: DataFrame with algorithm extraction results
        reference_csv: DataFrame with reference values (PDF File, Compensated Absences)

    Returns:
        DataFrame with validation results including accuracy flags
    """
    # Merge algorithm results with reference
    validation = algorithm_results.merge(
        reference_csv,
        on='PDF File',
        how='inner',
        suffixes=('', '_reference')
    )

    # Calculate error
    validation['Error'] = abs(validation['Extracted Value'] - validation['Compensated Absences'])
    validation['Percentage Error'] = (validation['Error'] / validation['Compensated Absences'].replace(0, 1)) * 100

    # Determine accuracy (exact match or within 5%)
    validation['Is Accurate'] = validation['Percentage Error'] < 5

    # Add status labels
    validation['Status'] = validation.apply(
        lambda row: 'Exact Match' if row['Error'] == 0
        else ('Close Match' if row['Percentage Error'] < 5 else 'Mismatch'),
        axis=1
    )

    return validation


def calculate_metrics(comparison_df, use_algorithm_comparison=False):
    """Calculate summary metrics."""
    total = len(comparison_df)

    # All PDFs in comparison_df are comparable (they exist in both files due to inner join)
    # Don't exclude PDFs with 0 values - they should still count as comparable
    comparable_pdfs = len(comparison_df)
    comparable_df = comparison_df.copy()

    if use_algorithm_comparison:
        # For algorithm comparison mode, we don't have exact/close/mismatch
        # Just return basic metrics
        return {
            'total': total,
            'comparable_pdfs': comparable_pdfs,
            'exact_matches': 0,
            'close_matches': 0,
            'mismatches': 0,
            'accuracy': 0,
            'mae': 0,
            'tier_breakdown': None
        }
    else:
        # Single-algorithm mode (requires 'Status' column)
        exact_matches = len(comparable_df[comparable_df['Status'] == 'Exact Match'])
        close_matches = len(comparable_df[comparable_df['Status'] == 'Close Match'])
        mismatches = len(comparable_df[comparable_df['Status'] == 'Mismatch'])

        # Calculate accuracy (count both exact and close matches as correct)
        correct_matches = exact_matches + close_matches
        accuracy = (correct_matches / comparable_pdfs * 100) if comparable_pdfs > 0 else 0

        # Mean absolute error (excluding exact matches for better insight)
        mae = comparable_df[comparable_df['Status'] != 'Exact Match']['Absolute Error'].mean()

        # Tier breakdown (if TIER column exists)
        tier_breakdown = None
        if 'TIER' in comparable_df.columns:
            tier_breakdown = comparable_df.groupby(['TIER', 'Status']).size().unstack(fill_value=0)

        return {
            'total': total,
            'comparable_pdfs': comparable_pdfs,
            'exact_matches': exact_matches,
            'close_matches': close_matches,
            'mismatches': mismatches,
            'accuracy': accuracy,
            'mae': mae,
            'tier_breakdown': tier_breakdown
        }


def download_pdf_from_s3(s3_client, bucket, pdf_filename):
    """Download PDF from S3 to temporary file and return path."""
    try:
        # Create temporary file
        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix='.pdf')
        temp_path = temp_file.name
        temp_file.close()

        # Download from S3
        s3_client.download_file(bucket, pdf_filename, temp_path)
        return temp_path
    except Exception as e:
        st.error(f"Error downloading PDF: {e}")
        return None


def display_pdf(pdf_path, page_num=None):
    """Display PDF in iframe."""
    try:
        with open(pdf_path, "rb") as f:
            base64_pdf = base64.b64encode(f.read()).decode('utf-8')

        # Construct PDF viewer with page navigation
        page_param = f"#page={page_num}" if page_num else ""
        pdf_display = f'<iframe src="data:application/pdf;base64,{base64_pdf}{page_param}" width="100%" height="800" type="application/pdf"></iframe>'

        st.markdown(pdf_display, unsafe_allow_html=True)
    except Exception as e:
        st.error(f"Error displaying PDF: {e}")


def calculate_all_entity_stats():
    """Calculate summary statistics for all entity types with algorithm comparison."""
    all_stats = []

    try:
        from db_functions import load_comparison_from_db, get_db_connection
        import sqlite3

        # Check if database exists and has data
        if not Path("pdf_extractions.db").exists():
            return pd.DataFrame()

        # Get list of entity types from database
        conn = get_db_connection("pdf_extractions.db")
        cursor = conn.cursor()
        cursor.execute("""
            SELECT DISTINCT p.s3_bucket, p.entity_type
            FROM pdfs p
            ORDER BY p.entity_type
        """)
        entity_types = cursor.fetchall()
        conn.close()

        for bucket, entity_type in entity_types:
            # Load comparison data from database
            comparison = load_comparison_from_db(
                db_path="pdf_extractions.db",
                algo1_name='chatgpt',
                algo2_name='deepseek',
                s3_bucket=bucket
            )

            if comparison is None or len(comparison) == 0:
                continue

            # Calculate metrics for both algorithms
            algo_metrics = calculate_algorithm_metrics(comparison, 'chatgpt', 'deepseek')

            # Add to stats list
            all_stats.append({
                'Entity Type': entity_type,
                'Total PDFs': len(comparison),
                'ChatGPT Accuracy': f"{algo_metrics['chatgpt']['accuracy']:.1f}%",
                'ChatGPT Exact': algo_metrics['chatgpt']['exact_matches'],
                'Deepseek Accuracy': f"{algo_metrics['deepseek']['accuracy']:.1f}%",
                'Deepseek Exact': algo_metrics['deepseek']['exact_matches'],
                'ChatGPT Wins': algo_metrics['chatgpt']['wins'],
                'Deepseek Wins': algo_metrics['deepseek']['wins'],
                'Ties': algo_metrics['ties']
            })

    except Exception as e:
        # Fallback to old method if database doesn't exist
        for bucket, config in BUCKET_CONFIG.items():
            display_name = config["display_name"]
            ground_truth_file = config["ground_truth"]
            results_csv_file = config.get("results_csv", "camelot_parallel_results.csv")

            # Load data
            gt = load_ground_truth(ground_truth_file)
            results = load_results(results_csv_file)

            if gt is None or results is None:
                continue

            # Compare results
            comparison = compare_results(gt, results)
            metrics = calculate_metrics(comparison)

            # Add to stats list (old format)
            all_stats.append({
                'Entity Type': display_name,
                'Total PDFs (GT)': len(gt),
                'Comparable PDFs': metrics['comparable_pdfs'],
                'Exact Matches': metrics['exact_matches'],
                'Accuracy %': f"{metrics['accuracy']:.1f}%",
                'Close Matches': metrics['close_matches'],
                'Mismatches': metrics['mismatches'],
                'Mean Abs Error': f"${metrics['mae']:,.0f}" if pd.notna(metrics['mae']) else "N/A"
            })

    return pd.DataFrame(all_stats)


def create_summary_dashboard(metrics, comparison_df, use_algorithm_comparison=False, algo1_name=None, algo2_name=None):
    """Create summary dashboard with metrics and charts."""
    st.header("📊 Summary Dashboard")

    if use_algorithm_comparison and algo1_name and algo2_name:
        # Multi-algorithm comparison dashboard
        algo1_display = ALGORITHMS_CONFIG[algo1_name]['display_name']
        algo2_display = ALGORITHMS_CONFIG[algo2_name]['display_name']

        # Calculate algorithm-specific metrics
        algo_metrics = calculate_algorithm_metrics(comparison_df, algo1_name, algo2_name)

        # First row: Overall metrics
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Total PDFs", metrics['comparable_pdfs'],
                     help="PDFs compared between algorithms")
        with col2:
            algo1_wins = algo_metrics[algo1_name]['wins']
            st.metric(f"{algo1_display} Wins", algo1_wins,
                     help=f"PDFs where {algo1_display} was more accurate",
                     delta=None if algo1_wins == algo_metrics[algo2_name]['wins'] else f"+{algo1_wins - algo_metrics[algo2_name]['wins']}")
        with col3:
            algo2_wins = algo_metrics[algo2_name]['wins']
            st.metric(f"{algo2_display} Wins", algo2_wins,
                     help=f"PDFs where {algo2_display} was more accurate")
        with col4:
            ties = algo_metrics['ties']
            st.metric("Ties", ties,
                     help="PDFs where both algorithms had equal accuracy")

        # Second row: Performance metrics
        st.markdown("---")
        col5, col6, col7, col8 = st.columns(4)

        with col5:
            st.metric(f"{algo1_display} Accuracy", f"{algo_metrics[algo1_name]['accuracy']:.1f}%",
                     help=f"Percentage of accurate results (within 5% error)")
        with col6:
            st.metric(f"{algo2_display} Accuracy", f"{algo_metrics[algo2_name]['accuracy']:.1f}%",
                     help=f"Percentage of accurate results (within 5% error)")
        with col7:
            if algo_metrics[algo1_name]['avg_time'] and not pd.isna(algo_metrics[algo1_name]['avg_time']):
                st.metric(f"{algo1_display} Avg Time", f"{algo_metrics[algo1_name]['avg_time']:.2f}s",
                         help="Average processing time per PDF")
            else:
                st.metric(f"{algo1_display} Avg Time", "N/A")
        with col8:
            if algo_metrics[algo2_name]['avg_time'] and not pd.isna(algo_metrics[algo2_name]['avg_time']):
                st.metric(f"{algo2_display} Avg Time", f"{algo_metrics[algo2_name]['avg_time']:.2f}s",
                         help="Average processing time per PDF")
            else:
                st.metric(f"{algo2_display} Avg Time", "N/A")

        # Third row: Detailed accuracy breakdown
        st.markdown("---")
        st.subheader("📊 Accuracy Breakdown")
        col9, col10, col11, col12 = st.columns(4)

        with col9:
            st.metric(f"{algo1_display} Exact Matches",
                     algo_metrics[algo1_name]['exact_matches'],
                     help="PDFs where extraction was 100% accurate")
        with col10:
            close_matches_1 = algo_metrics[algo1_name]['total_pdfs'] - algo_metrics[algo1_name]['exact_matches']
            accurate_1 = int(algo_metrics[algo1_name]['total_pdfs'] * algo_metrics[algo1_name]['accuracy'] / 100)
            close_matches_1 = accurate_1 - algo_metrics[algo1_name]['exact_matches']
            st.metric(f"{algo1_display} Close Matches",
                     close_matches_1,
                     help="PDFs within 5% error (not exact)")
        with col11:
            st.metric(f"{algo2_display} Exact Matches",
                     algo_metrics[algo2_name]['exact_matches'],
                     help="PDFs where extraction was 100% accurate")
        with col12:
            accurate_2 = int(algo_metrics[algo2_name]['total_pdfs'] * algo_metrics[algo2_name]['accuracy'] / 100)
            close_matches_2 = accurate_2 - algo_metrics[algo2_name]['exact_matches']
            st.metric(f"{algo2_display} Close Matches",
                     close_matches_2,
                     help="PDFs within 5% error (not exact)")

        # Fourth row: Cost metrics
        st.markdown("---")
        st.subheader("💰 Cost Analysis")
        col13, col14, col15 = st.columns(3)

        with col13:
            if algo_metrics[algo1_name]['total_cost'] and not pd.isna(algo_metrics[algo1_name]['total_cost']):
                st.metric(f"{algo1_display} Total Cost", f"${algo_metrics[algo1_name]['total_cost']:.4f}",
                         help="Total API cost across all PDFs")
            else:
                st.metric(f"{algo1_display} Total Cost", "N/A")
        with col14:
            if algo_metrics[algo2_name]['total_cost'] and not pd.isna(algo_metrics[algo2_name]['total_cost']):
                st.metric(f"{algo2_display} Total Cost", f"${algo_metrics[algo2_name]['total_cost']:.4f}",
                         help="Total API cost across all PDFs")
            else:
                st.metric(f"{algo2_display} Total Cost", "N/A")
        with col15:
            if (algo_metrics[algo1_name]['total_cost'] and not pd.isna(algo_metrics[algo1_name]['total_cost']) and
                algo_metrics[algo2_name]['total_cost'] and not pd.isna(algo_metrics[algo2_name]['total_cost'])):
                cost_diff = algo_metrics[algo1_name]['total_cost'] - algo_metrics[algo2_name]['total_cost']
                cost_diff_pct = (cost_diff / algo_metrics[algo2_name]['total_cost']) * 100
                st.metric("Cost Difference", f"${abs(cost_diff):.4f}",
                         delta=f"{cost_diff_pct:.1f}%" if cost_diff > 0 else f"{abs(cost_diff_pct):.1f}%",
                         help=f"{'More expensive' if cost_diff > 0 else 'Cheaper'} than {algo2_display}")
            else:
                st.metric("Cost Difference", "N/A")

    else:
        # Single-algorithm dashboard (existing logic)
        col1, col2, col3, col4, col5 = st.columns(5)

        with col1:
            st.metric("Comparable PDFs", metrics['comparable_pdfs'],
                      help="PDFs that exist in both ground truth and results")
        with col2:
            correct_matches = metrics['exact_matches'] + metrics['close_matches']
            st.metric("Correct Matches", f"{correct_matches} ({metrics['accuracy']:.1f}%)",
                      help="Exact matches + close matches (within 5% error)")
        with col3:
            st.metric("Exact Matches", metrics['exact_matches'],
                      help="Perfect matches with 0% error")
        with col4:
            st.metric("Close Matches", metrics['close_matches'],
                      help="Within 5% of ground truth")
        with col5:
            st.metric("Mismatches", metrics['mismatches'],
                      help="Error > 5%")



def main():
    st.title("📄 PDF Extraction Analysis Dashboard")
    st.markdown("Compare extracted compensated absences against ground truth and analyze extraction performance.")

    # Display summary statistics for all entity types
    st.header("📊 All Entity Types - Summary Statistics")

    with st.spinner("Loading statistics for all entity types..."):
        all_entity_stats = calculate_all_entity_stats()

    if not all_entity_stats.empty:
        # Display the dataframe in a spreadsheet-like view
        st.dataframe(
            all_entity_stats,
            use_container_width=True,
            hide_index=True,
            height=None  # Auto-size based on content
        )

        # Add download button for the summary stats
        csv_stats = all_entity_stats.to_csv(index=False)
        st.download_button(
            label="📥 Download Summary Statistics CSV",
            data=csv_stats,
            file_name="all_entity_summary_stats.csv",
            mime="text/csv"
        )
    else:
        st.warning("No entity statistics available. Please check your configuration and data files.")

    st.divider()

    # Sidebar for file upload and filters
    with st.sidebar:
        st.header("⚙️ Configuration")

        # Bucket selection
        st.subheader("📁 Select Entity Type")
        bucket_options = {config["display_name"]: bucket
                         for bucket, config in BUCKET_CONFIG.items()}

        selected_display_name = st.selectbox(
            "Entity Type",
            options=sorted(bucket_options.keys()),  # Sort alphabetically
            help="Select the type of entity to analyze"
        )

        selected_bucket = bucket_options[selected_display_name]
        bucket_config = BUCKET_CONFIG[selected_bucket]
        ground_truth_file = bucket_config["ground_truth"]
        results_csv_file = bucket_config.get("results_csv", "camelot_parallel_results.csv")

        st.info(f"**Bucket:** `{selected_bucket}`\n\n**Ground Truth:** `{ground_truth_file}`\n\n**Results CSV:** `{results_csv_file}`")

        st.divider()

        # Algorithm selection
        st.subheader("🤖 Algorithm Comparison")

        if not ALGORITHMS_CONFIG:
            st.warning("No algorithms configured in app_config.json")
            algorithm1 = None
            algorithm2 = None
        else:
            algorithm_options = {config["display_name"]: algo_name
                                for algo_name, config in ALGORITHMS_CONFIG.items()}

            if len(algorithm_options) < 2:
                st.warning("Need at least 2 algorithms configured for comparison")
                algorithm1 = list(algorithm_options.values())[0] if algorithm_options else None
                algorithm2 = None
            else:
                # Select two algorithms to compare
                col1, col2 = st.columns(2)

                with col1:
                    selected_algo1_display = st.selectbox(
                        "Algorithm 1",
                        options=sorted(algorithm_options.keys()),
                        index=0,
                        key="algo1"
                    )
                    algorithm1 = algorithm_options[selected_algo1_display]

                with col2:
                    selected_algo2_display = st.selectbox(
                        "Algorithm 2",
                        options=sorted(algorithm_options.keys()),
                        index=1 if len(algorithm_options) > 1 else 0,
                        key="algo2"
                    )
                    algorithm2 = algorithm_options[selected_algo2_display]

                # Show algorithm details
                if algorithm1 and algorithm2:
                    algo1_config = ALGORITHMS_CONFIG[algorithm1]
                    algo2_config = ALGORITHMS_CONFIG[algorithm2]

                    st.markdown(f"""
                    **Comparing:**
                    - 🟢 **{algo1_config['display_name']}** ({algo1_config['model']})
                    - 🔵 **{algo2_config['display_name']}** ({algo2_config['model']})
                    """)

        st.divider()

        # Filters (will be populated after data loads)
        st.subheader("🔍 Filters")

    # Load ground truth for selected bucket
    ground_truth = load_ground_truth(ground_truth_file)

    if ground_truth is None:
        st.error(f"Cannot proceed without ground truth data for {selected_display_name}.")
        st.warning(f"Make sure `{ground_truth_file}` exists in the current directory.")
        return

    st.success(f"✅ Ground truth loaded for **{selected_display_name}**: {len(ground_truth)} PDFs")

    # Check if we should use algorithm comparison mode
    use_algorithm_comparison = algorithm1 and algorithm2 and algorithm1 != algorithm2

    if use_algorithm_comparison:
        # NEW: Multi-algorithm comparison mode
        st.info(f"🤖 Algorithm Comparison Mode: Comparing **{ALGORITHMS_CONFIG[algorithm1]['display_name']}** vs **{ALGORITHMS_CONFIG[algorithm2]['display_name']}**")

        # Try loading from database first for algorithm comparison
        try:
            from db_functions import load_comparison_from_db
            comparison = load_comparison_from_db(
                db_path="pdf_extractions.db",
                algo1_name=algorithm1,
                algo2_name=algorithm2,
                s3_bucket=selected_bucket
            )

            if comparison is not None and len(comparison) > 0:
                st.success(f"✅ Algorithm comparison loaded from database: {len(comparison)} PDFs")
            else:
                raise ValueError("No data in database")

        except Exception as db_error:
            # Fallback to CSV if database doesn't work
            st.warning(f"⚠️ Could not load from database: {str(db_error)}")
            st.info("Attempting to load from CSV file...")

            algorithm_results = load_algorithm_results(results_csv_file)

            if algorithm_results is None:
                st.error(f"❌ Cannot proceed without algorithm results data.")
                st.warning(f"""
                **To use algorithm comparison mode, you need to:**
                1. Import your results to the database using `import_existing_results.py`, OR
                2. Use a CSV file with columns: `PDF File`, `Algorithm`, `Extracted Value`

                Your current CSV file (`{results_csv_file}`) does not have the required format for multi-algorithm comparison.
                """)
                with st.expander("💡 How to Import to Database"):
                    st.code("""
# Import all results from app_config.json
python import_existing_results.py

# Or see IMPORT_GUIDE.md for detailed instructions
                    """, language="bash")
                with st.expander("Preview Ground Truth Data"):
                    st.dataframe(ground_truth.head(20), use_container_width=True)
                return

            st.success(f"✅ Algorithm results loaded from CSV: {len(algorithm_results)} results from {len(algorithm_results['Algorithm'].unique())} algorithm(s)")

            # Compare algorithms
            comparison = compare_algorithm_results(ground_truth, algorithm_results, algorithm1, algorithm2)

    else:
        # OLD: Single-algorithm mode (backward compatibility)
        st.info(f"📊 Single Algorithm Mode: Viewing results from `{results_csv_file}`")

        results = load_results(results_csv_file)

        if results is None:
            st.error(f"Cannot proceed without results data.")
            st.warning(f"Make sure `{results_csv_file}` exists in the current directory or update the path in `{CONFIG_FILE}`.")
            with st.expander("Preview Ground Truth Data"):
                st.dataframe(ground_truth.head(20), use_container_width=True)
            return

        st.success(f"✅ Results loaded from `{results_csv_file}`: {len(results)} PDFs")

        # Compare results (old single-algorithm method)
        comparison = compare_results(ground_truth, results)

    st.divider()

    # Filters in sidebar
    with st.sidebar:
        if use_algorithm_comparison:
            # Filters for algorithm comparison mode
            winner_filter = st.multiselect(
                "Winner",
                options=['chatgpt', 'deepseek', 'Tie', 'Neither'],
                default=['chatgpt', 'deepseek', 'Tie', 'Neither']
            )
        else:
            # Filters for single-algorithm mode
            status_filter = st.multiselect(
                "Status",
                options=['Exact Match', 'Close Match', 'Mismatch'],
                default=['Exact Match', 'Close Match', 'Mismatch']
            )

        # Tier filter (if available)
        tier_filter = None
        if use_algorithm_comparison:
            # Check for algorithm-specific tier columns
            tier1_col = f'{algorithm1}_tier'
            tier2_col = f'{algorithm2}_tier'
            if tier1_col in comparison.columns or tier2_col in comparison.columns:
                tier_options = []
                if tier1_col in comparison.columns:
                    tier_options.extend(comparison[tier1_col].dropna().unique().tolist())
                if tier2_col in comparison.columns:
                    tier_options.extend(comparison[tier2_col].dropna().unique().tolist())
                tier_options = sorted(list(set(tier_options)))
                if tier_options:
                    tier_filter = st.multiselect(
                        "Tier",
                        options=tier_options,
                        default=tier_options
                    )
        else:
            # Single algorithm tier filter
            if 'TIER' in comparison.columns:
                tier_options = comparison['TIER'].dropna().unique().tolist()
                tier_filter = st.multiselect(
                    "Tier",
                    options=tier_options,
                    default=tier_options
                )

        # Search by filename
        search_query = st.text_input("Search PDF Name", "")

        # Sort by
        if use_algorithm_comparison:
            sort_by = st.selectbox(
                "Sort By",
                options=['PDF File', f'{algorithm1}_error', f'{algorithm2}_error', 'Winner'],
                index=0  # Default to PDF File
            )
        else:
            sort_by = st.selectbox(
                "Sort By",
                options=['PDF File', 'Absolute Error', 'Percentage Error', 'Status'],
                index=1  # Default to Absolute Error
            )
        sort_order = st.radio("Order", options=['Descending', 'Ascending'], horizontal=True)

    # Apply filters
    filtered_df = comparison.copy()

    if use_algorithm_comparison:
        # Filter by winner
        filtered_df = filtered_df[filtered_df['Winner'].isin(winner_filter)]

        # Filter by tier (if applicable)
        if tier_filter:
            tier1_col = f'{algorithm1}_tier'
            tier2_col = f'{algorithm2}_tier'
            tier_mask = pd.Series([False] * len(filtered_df), index=filtered_df.index)
            if tier1_col in filtered_df.columns:
                tier_mask = tier_mask | filtered_df[tier1_col].isin(tier_filter)
            if tier2_col in filtered_df.columns:
                tier_mask = tier_mask | filtered_df[tier2_col].isin(tier_filter)
            filtered_df = filtered_df[tier_mask]
    else:
        # Filter by status
        filtered_df = filtered_df[filtered_df['Status'].isin(status_filter)]

        # Filter by tier
        if tier_filter and 'TIER' in filtered_df.columns:
            filtered_df = filtered_df[filtered_df['TIER'].isin(tier_filter)]

    # Search filter (applies to both modes)
    if search_query:
        filtered_df = filtered_df[filtered_df['PDF File'].str.contains(search_query, case=False, na=False)]

    # Sort
    if sort_by in filtered_df.columns:
        filtered_df = filtered_df.sort_values(
            by=sort_by,
            ascending=(sort_order == 'Ascending')
        )

    # Calculate metrics based on FULL comparison data (not filtered)
    # This ensures comparable PDFs count matches the total PDFs in both files
    metrics = calculate_metrics(comparison, use_algorithm_comparison=use_algorithm_comparison)

    # Display summary dashboard with full metrics
    if use_algorithm_comparison:
        create_summary_dashboard(metrics, comparison, use_algorithm_comparison=True,
                                algo1_name=algorithm1, algo2_name=algorithm2)

        # Add cost and time comparison visualizations for multi-algorithm mode
        st.divider()
        st.header("📊 Performance Comparison Charts")

        # Check if we have cost/time data
        has_cost_data = (f'{algorithm1}_cost' in comparison.columns and
                        not comparison[f'{algorithm1}_cost'].isna().all())
        has_time_data = (f'{algorithm1}_time' in comparison.columns and
                        not comparison[f'{algorithm1}_time'].isna().all())

        if has_cost_data or has_time_data:
            chart_col1, chart_col2 = st.columns(2)

            # Cost comparison chart
            if has_cost_data:
                with chart_col1:
                    st.subheader("💰 Cost Comparison")

                    # Calculate total costs
                    algo1_total_cost = comparison[f'{algorithm1}_cost'].sum()
                    algo2_total_cost = comparison[f'{algorithm2}_cost'].sum()

                    # Create bar chart data
                    cost_data = pd.DataFrame({
                        'Algorithm': [ALGORITHMS_CONFIG[algorithm1]['display_name'],
                                     ALGORITHMS_CONFIG[algorithm2]['display_name']],
                        'Total Cost ($)': [algo1_total_cost, algo2_total_cost]
                    })

                    st.bar_chart(cost_data.set_index('Algorithm'), use_container_width=True)

                    # Show cost savings
                    cost_diff = abs(algo1_total_cost - algo2_total_cost)
                    cheaper = algorithm1 if algo1_total_cost < algo2_total_cost else algorithm2
                    cheaper_display = ALGORITHMS_CONFIG[cheaper]['display_name']
                    savings_pct = (cost_diff / max(algo1_total_cost, algo2_total_cost)) * 100

                    st.info(f"💡 **{cheaper_display}** is **{savings_pct:.1f}%** cheaper (saves **${cost_diff:.4f}**)")

            # Time comparison chart
            if has_time_data:
                with chart_col2:
                    st.subheader("⚡ Processing Time Comparison")

                    # Calculate average times
                    algo1_avg_time = comparison[f'{algorithm1}_time'].mean()
                    algo2_avg_time = comparison[f'{algorithm2}_time'].mean()

                    # Create bar chart data
                    time_data = pd.DataFrame({
                        'Algorithm': [ALGORITHMS_CONFIG[algorithm1]['display_name'],
                                     ALGORITHMS_CONFIG[algorithm2]['display_name']],
                        'Avg Time (seconds)': [algo1_avg_time, algo2_avg_time]
                    })

                    st.bar_chart(time_data.set_index('Algorithm'), use_container_width=True)

                    # Show time savings
                    time_diff = abs(algo1_avg_time - algo2_avg_time)
                    faster = algorithm1 if algo1_avg_time < algo2_avg_time else algorithm2
                    faster_display = ALGORITHMS_CONFIG[faster]['display_name']
                    speed_pct = (time_diff / max(algo1_avg_time, algo2_avg_time)) * 100

                    st.info(f"💡 **{faster_display}** is **{speed_pct:.1f}%** faster (saves **{time_diff:.2f}s** per PDF)")

            # Winner distribution pie chart
            st.subheader("🏆 Winner Distribution")
            winner_counts = comparison['Winner'].value_counts()

            # Create pie chart using plotly
            import plotly.express as px

            # Map algorithm names to display names
            winner_display = winner_counts.index.map(
                lambda x: ALGORITHMS_CONFIG[x]['display_name'] if x in ALGORITHMS_CONFIG else x
            )

            fig = px.pie(
                values=winner_counts.values,
                names=winner_display,
                title="Algorithm Performance Distribution",
                color_discrete_sequence=[
                    ALGORITHMS_CONFIG.get(algorithm1, {}).get('color', '#10a37f'),
                    ALGORITHMS_CONFIG.get(algorithm2, {}).get('color', '#5b6ee8'),
                    '#ffc107'  # Yellow for ties
                ][:len(winner_counts)]
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("💡 Cost and time data not available. Import data with processing_time_seconds and api_cost_dollars to see performance charts.")
    else:
        create_summary_dashboard(metrics, comparison)

    st.divider()

    # Display comparison table
    st.header("📋 Detailed Comparison")
    st.markdown(f"Showing {len(filtered_df)} of {len(comparison)} PDFs")

    if use_algorithm_comparison:
        # Multi-algorithm comparison view
        algo1_display = ALGORITHMS_CONFIG[algorithm1]['display_name']
        algo2_display = ALGORITHMS_CONFIG[algorithm2]['display_name']

        # Format columns for display
        display_columns = ['PDF File', 'Compensated Absences']

        # Add algorithm-specific columns
        display_columns.extend([
            f'{algorithm1}_value',
            f'{algorithm1}_error',
            f'{algorithm2}_value',
            f'{algorithm2}_error',
            'Winner'
        ])

        # Add tier and page if available
        if f'{algorithm1}_tier' in filtered_df.columns:
            display_columns.insert(-1, f'{algorithm1}_tier')
        if f'{algorithm2}_tier' in filtered_df.columns:
            display_columns.insert(-1, f'{algorithm2}_tier')
        if f'{algorithm1}_page' in filtered_df.columns:
            display_columns.insert(-1, f'{algorithm1}_page')
        if f'{algorithm2}_page' in filtered_df.columns:
            display_columns.insert(-1, f'{algorithm2}_page')

        # Create display dataframe
        display_df = filtered_df[display_columns].copy()

        # Rename columns for better display
        column_renames = {
            'Compensated Absences': 'Ground Truth',
            f'{algorithm1}_value': f'{algo1_display} Value',
            f'{algorithm1}_error': f'{algo1_display} Error',
            f'{algorithm2}_value': f'{algo2_display} Value',
            f'{algorithm2}_error': f'{algo2_display} Error',
        }
        if f'{algorithm1}_tier' in display_df.columns:
            column_renames[f'{algorithm1}_tier'] = f'{algo1_display} Tier'
        if f'{algorithm2}_tier' in display_df.columns:
            column_renames[f'{algorithm2}_tier'] = f'{algo2_display} Tier'
        if f'{algorithm1}_page' in display_df.columns:
            column_renames[f'{algorithm1}_page'] = f'{algo1_display} Page'
        if f'{algorithm2}_page' in display_df.columns:
            column_renames[f'{algorithm2}_page'] = f'{algo2_display} Page'

        display_df = display_df.rename(columns=column_renames)

        # Color code winner
        def color_winner(row):
            colors = [''] * len(row)
            winner_idx = list(row.index).index('Winner')
            if row['Winner'] == algorithm1:
                colors[winner_idx] = f'background-color: {ALGORITHMS_CONFIG[algorithm1]["color"]}33'
            elif row['Winner'] == algorithm2:
                colors[winner_idx] = f'background-color: {ALGORITHMS_CONFIG[algorithm2]["color"]}33'
            elif row['Winner'] == 'Tie':
                colors[winner_idx] = 'background-color: #ffc107'
            return colors

        styled_df = display_df.style.apply(color_winner, axis=1)

    else:
        # Single-algorithm view (existing logic)
        display_columns = ['PDF File', 'Compensated Absences_GT', 'Compensated Absences_Extracted',
                           'Difference', 'Absolute Error', 'Percentage Error', 'Status']

        # Add TIER, PAGE, NOTES if they exist
        if 'TIER' in filtered_df.columns:
            display_columns.insert(-1, 'TIER')
        if 'PAGE' in filtered_df.columns:
            display_columns.insert(-1, 'PAGE')
        if 'NOTES' in filtered_df.columns:
            display_columns.insert(-1, 'NOTES')

        # Rename columns for better display
        display_df = filtered_df[display_columns].copy()
        display_df.columns = [col.replace('_GT', ' (Ground Truth)').replace('_Extracted', ' (Extracted)')
                              for col in display_df.columns]

        # Color code status
        def color_status(val):
            if val == 'Exact Match':
                return 'background-color: #d4edda'
            elif val == 'Close Match':
                return 'background-color: #fff3cd'
            else:
                return 'background-color: #f8d7da'

        styled_df = display_df.style.map(color_status, subset=['Status'])

    # Display table with selection
    st.dataframe(styled_df, use_container_width=True, height=400)

    st.divider()

    # PDF Viewer Section
    st.header("📖 PDF Viewer")

    # Show ALL PDFs with any difference from ground truth
    # Use the full comparison dataframe, not the filtered one
    if use_algorithm_comparison:
        # For multi-algorithm view, show PDFs where at least one algorithm doesn't match exactly
        mismatch_df = comparison[comparison['Winner'] != 'Tie'].copy()
    else:
        # For single-algorithm view, use existing logic
        mismatch_df = comparison[comparison['Status'] != 'Exact Match'].copy()

    if len(mismatch_df) == 0:
        st.info("🎉 No mismatches found! All extractions are exact matches.")
    else:
        if use_algorithm_comparison:
            st.info(f"Showing {len(mismatch_df)} PDF(s) where algorithms differ in accuracy")
        else:
            st.info(f"Showing {len(mismatch_df)} PDF(s) with extraction differences (includes Close Matches and Mismatches from all data, not just filtered view)")

        # Select PDF to view (sorted alphabetically)
        pdf_options = sorted(mismatch_df['PDF File'].tolist())
        selected_pdf = st.selectbox("Select PDF to View", options=pdf_options, index=0 if pdf_options else None)

    if len(mismatch_df) > 0 and selected_pdf:
        # Get details for selected PDF
        pdf_row = mismatch_df[mismatch_df['PDF File'] == selected_pdf].iloc[0]

        # Display PDF details
        if use_algorithm_comparison:
            # Multi-algorithm comparison view
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.metric("Ground Truth", f"${pdf_row['Compensated Absences']:,.0f}")
            with col2:
                algo1_value = pdf_row[f'{algorithm1}_value']
                st.metric(f"{ALGORITHMS_CONFIG[algorithm1]['display_name']}",
                         f"${algo1_value:,.0f}" if not pd.isna(algo1_value) else "N/A")
            with col3:
                algo2_value = pdf_row[f'{algorithm2}_value']
                st.metric(f"{ALGORITHMS_CONFIG[algorithm2]['display_name']}",
                         f"${algo2_value:,.0f}" if not pd.isna(algo2_value) else "N/A")
            with col4:
                winner = pdf_row['Winner']
                winner_display = ALGORITHMS_CONFIG[winner]['display_name'] if winner in ALGORITHMS_CONFIG else winner
                st.metric("Winner", winner_display)
        else:
            # Single-algorithm view
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("Ground Truth", f"${pdf_row['Compensated Absences_GT']:,.0f}")
            with col2:
                st.metric("Extracted", f"${pdf_row['Compensated Absences_Extracted']:,.0f}")
            with col3:
                st.metric("Error", f"${pdf_row['Absolute Error']:,.0f}")

        # Show extraction details
        if use_algorithm_comparison:
            # Show details for both algorithms
            details_col1, details_col2 = st.columns(2)
            with details_col1:
                st.markdown(f"**{ALGORITHMS_CONFIG[algorithm1]['display_name']} Details:**")
                tier1 = pdf_row.get(f'{algorithm1}_tier', 'N/A')
                page1 = pdf_row.get(f'{algorithm1}_page', 'N/A')
                notes1 = pdf_row.get(f'{algorithm1}_notes', 'N/A')

                # Display tier and page
                if tier1 != 'N/A' or page1 != 'N/A':
                    st.info(f"**Tier:** {tier1} | **Page:** {page1}")

                # Display notes if available
                if notes1 and notes1 != 'N/A' and pd.notna(notes1):
                    with st.expander("📝 View Notes"):
                        st.text(notes1)

            with details_col2:
                st.markdown(f"**{ALGORITHMS_CONFIG[algorithm2]['display_name']} Details:**")
                tier2 = pdf_row.get(f'{algorithm2}_tier', 'N/A')
                page2 = pdf_row.get(f'{algorithm2}_page', 'N/A')
                notes2 = pdf_row.get(f'{algorithm2}_notes', 'N/A')

                # Display tier and page
                if tier2 != 'N/A' or page2 != 'N/A':
                    st.info(f"**Tier:** {tier2} | **Page:** {page2}")

                # Display notes if available
                if notes2 and notes2 != 'N/A' and pd.notna(notes2):
                    with st.expander("📝 View Notes"):
                        st.text(notes2)
        else:
            # Single algorithm details
            if 'TIER' in pdf_row and pd.notna(pdf_row['TIER']):
                st.info(f"**Tier:** {pdf_row['TIER']} | **Page:** {pdf_row.get('PAGE', 'N/A')} | **Notes:** {pdf_row.get('NOTES', 'N/A')}")

        # Download PDF button
        st.subheader("📥 Download & View PDF")

        if st.button("Download PDF from S3 and View"):
            with st.spinner("Downloading PDF from S3..."):
                try:
                    s3_client = boto3.client('s3', region_name=REGION)
                    pdf_path = download_pdf_from_s3(s3_client, selected_bucket, selected_pdf)

                    if pdf_path:
                        st.success(f"PDF downloaded successfully!")

                        # Get page number if available
                        page_num = pdf_row.get('PAGE', None)
                        if pd.notna(page_num) and page_num != 'N/A':
                            try:
                                page_num = int(page_num)
                                st.info(f"Opening to page {page_num}")
                            except:
                                page_num = None

                        # Display PDF
                        display_pdf(pdf_path, page_num)

                        # Clean up temp file
                        os.unlink(pdf_path)
                except Exception as e:
                    st.error(f"Error: {e}")


if __name__ == "__main__":
    main()
