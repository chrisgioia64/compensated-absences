# PDF Extraction Analysis Dashboard

A Streamlit web app to compare extracted compensated absences against ground truth, analyze errors by tier, and view PDFs with annotations.

## Configuration

The app is configured via `app_config.json`. This file specifies bucket configurations, where each bucket has:

- **ground_truth**: Path to the ground truth CSV file for this bucket
- **results_csv**: Path to the results CSV file for this bucket
- **display_name**: Human-readable name for this entity type

### Example Configuration

```json
{
  "bucket_config": {
    "revenue-project-csd": {
      "ground_truth": "ground_csd.csv",
      "results_csv": "results_csd.csv",
      "display_name": "Community Service Districts"
    },
    "revenue-project-water": {
      "ground_truth": "ground_water.csv",
      "results_csv": "results_water.csv",
      "display_name": "Water Districts"
    }
  }
}
```

## Usage

1. Make sure you have the required files in the same directory:
   - `app_config.json` - Configuration file
   - `results_*.csv` - Results files for each entity type (e.g., `results_csd.csv`, `results_water.csv`)
   - `ground_*.csv` - Ground truth files for each entity type

2. Run the app:
   ```bash
   streamlit run pdf_analysis_app.py
   ```

3. Select an entity type from the sidebar

4. The app will automatically load:
   - Ground truth data for the selected entity type
   - Results from the bucket-specific CSV file

## Updating the Results Files

To analyze different results for a specific entity type:

1. Edit `app_config.json`
2. Update the `results_csv` value for the desired bucket
3. Refresh the app in your browser

For example, to change the CSD results file:
```json
{
  "bucket_config": {
    "revenue-project-csd": {
      "ground_truth": "ground_csd.csv",
      "results_csv": "new_results_csd.csv",  // Changed from results_csd.csv
      "display_name": "Community Service Districts"
    }
  }
}
```

## Features

- **Summary Dashboard**: View key metrics (accuracy, matches, errors)
- **Detailed Comparison**: Browse all PDFs with filtering and sorting
- **PDF Viewer**: View PDFs with extraction errors directly in the app
- **Annotations**: Add notes about specific extractions
- **Export**: Download annotations as CSV

## Requirements

- Python 3.8+
- streamlit
- pandas
- plotly
- boto3
