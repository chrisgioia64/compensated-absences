# Multi-Bucket Configuration Guide

## Overview

The PDF Analysis Dashboard now supports multiple S3 buckets, each with its own ground truth file. This allows you to analyze different entity types separately.

## Configured Buckets

The app is configured for 8 different entity types:

| Entity Type | S3 Bucket | Ground Truth File |
|-------------|-----------|-------------------|
| Water Districts | `revenue-project-water` | `ground_water.csv` |
| Community Service Districts | `revenue-project-csd` | `ground_csd.csv` |
| Health Districts | `revenue-project-health` | `ground_health.csv` |
| Fire Districts | `revenue-project-fire` | `ground_fire.csv` |
| College Districts | `revenue-project-college` | `ground_college.csv` |
| Housing Districts | `revenue-project-housing` | `ground_housing.csv` |
| Transit Districts | `revenue-project-transit` | `ground_transit.csv` |
| Other Districts | `revenue-project-other` | `ground_other.csv` |

## How to Use

### 1. Select Entity Type
In the sidebar, use the "Entity Type" dropdown to select which district type you want to analyze.

### 2. Upload Results
Upload the corresponding results CSV file:
- For Water Districts: Upload results from `camelot_1_parallel.py revenue-project-water`
- For CSD: Upload results from `camelot_1_parallel.py revenue-project-csd`
- And so on...

### 3. Automatic Configuration
When you select an entity type, the app automatically:
- Loads the correct ground truth file
- Configures S3 bucket for PDF downloads
- Updates the dashboard with entity-specific data

## Workflow Example

```bash
# 1. Run extraction for Water Districts
python camelot_1_parallel.py revenue-project-water --workers 8 --output results_water.csv

# 2. Open the web app
streamlit run pdf_analysis_app.py

# 3. In the app:
#    - Select "Water Districts" from dropdown
#    - Upload results_water.csv
#    - Analyze results!
```

## Adding New Entity Types

To add a new entity type, edit `pdf_analysis_app.py`:

```python
BUCKET_CONFIG = {
    # ... existing config ...
    "your-new-bucket": {
        "ground_truth": "ground_your_entity.csv",
        "display_name": "Your Entity Type"
    }
}
```

Then create the corresponding ground truth CSV file.

## File Structure

```
textract/
├── pdf_analysis_app.py          # Main app
├── ground_water.csv             # Water districts ground truth
├── ground_csd.csv               # CSD ground truth
├── ground_health.csv            # Health districts ground truth
├── ground_fire.csv              # Fire districts ground truth
├── ground_college.csv           # College districts ground truth
├── ground_housing.csv           # Housing districts ground truth
├── ground_transit.csv           # Transit districts ground truth
├── ground_other.csv             # Other districts ground truth
└── results_*.csv                # Results files to upload
```

## Benefits

1. **Organized Analysis**: Keep different entity types separate
2. **Easy Comparison**: Switch between entity types with one click
3. **Accurate Metrics**: Each entity type has its own ground truth
4. **Flexible**: Easy to add new entity types as needed

## Notes

- Each ground truth file should have the same format: `PDF File, Compensated Absences`
- PDFs will be downloaded from the selected bucket when viewing
- Annotations are saved per-session and can be exported
