# PDF Extraction Analysis Dashboard

A Streamlit web application for comparing extracted compensated absences from PDF financial statements against ground truth data. The application supports multiple entity types and provides algorithm comparison capabilities.

## Main Application File

**Main Entry Point:** `pdf_analysis_app.py`

This is a Streamlit application, which means:
- The UI is generated dynamically by Streamlit (no separate HTML/JavaScript files)
- All frontend code is embedded within the Python application
- The application runs as a web server when executed with `streamlit run pdf_analysis_app.py`
- Streamlit handles all HTML/CSS/JavaScript rendering automatically

### Running the Application

```bash
streamlit run pdf_analysis_app.py
```

The application will be available at `http://localhost:8501` in your browser.

## Data Sources

### Configuration File

The application is configured via `app_config.json`, which defines:
- Entity types (buckets) and their associated data files
- Algorithm configurations for comparison

### Ground Truth Files

Ground truth files contain the verified correct values for compensated absences. These files are located in the project root directory:

| Entity Type | Ground Truth File | Description |
|------------|-------------------|-------------|
| **College Districts** | `ground_college.csv` | Verified compensated absences for college district PDFs |
| **Community Service Districts** | `ground_csd.csv` | Verified compensated absences for CSD PDFs |
| **Fire Districts** | `ground_fire.csv` | Verified compensated absences for fire district PDFs |
| **Health Districts** | `ground_health.csv` | Verified compensated absences for health district PDFs |
| **Housing Districts** | `ground_housing.csv` | Verified compensated absences for housing district PDFs |
| **Other Districts** | `ground_other.csv` | Verified compensated absences for other district types |
| **Transit Districts** | `ground_transit.csv` | Verified compensated absences for transit district PDFs |
| **Water Districts** | `ground_water.csv` | Verified compensated absences for water district PDFs |

**Ground Truth File Format:**
- Required column: `PDF File` (filename of the PDF document)
- Required column: `Compensated Absences` (numeric value in dollars)
- Optional columns: `TIER`, `PAGE`, `NOTES` (for additional metadata)

### Results Files (Entity Extraction Results)

Results files contain the extracted values from PDF processing algorithms. Each entity type has corresponding results files:

| Entity Type | Results File | Description |
|------------|--------------|-------------|
| **College Districts** | `results_college.csv` | Extracted compensated absences for college districts |
| **Community Service Districts** | `results_csd.csv` | Extracted compensated absences for CSDs |
| **Fire Districts** | `results_fire.csv` | Extracted compensated absences for fire districts |
| **Health Districts** | `results_health.csv` | Extracted compensated absences for health districts |
| **Housing Districts** | `results_housing.csv` | Extracted compensated absences for housing districts |
| **Other Districts** | `results_other.csv` | Extracted compensated absences for other districts |
| **Transit Districts** | `results_transit.csv` | Extracted compensated absences for transit districts |
| **Water Districts** | `results_water.csv` | Extracted compensated absences for water districts |

**Results File Format (Single Algorithm):**
- Required column: `PDF File` (must match ground truth)
- Required column: `Compensated Absences` (extracted numeric value)
- Optional columns: `TIER`, `PAGE`, `NOTES`, `Processing Time (s)`, `API Cost ($)`

**Results File Format (Multi-Algorithm Comparison):**
- Required column: `PDF File`
- Required column: `Algorithm` (algorithm identifier: `chatgpt`, `deepseek`, `Qwen`, etc.)
- Required column: `Extracted Value` (numeric extracted value)
- Optional columns: `Tier`, `Page`, `Notes`, `Processing Time (s)`, `API Cost ($)`

### Entity Type Mapping

The application maps S3 bucket names to entity types as follows:

| S3 Bucket Name | Entity Type | Display Name |
|----------------|-------------|--------------|
| `revenue-project-college` | College Districts | College Districts |
| `revenue-project-csd` | Community Service Districts | Community Service Districts |
| `revenue-project-fire` | Fire Districts | Fire Districts |
| `revenue-project-health` | Health Districts | Health Districts |
| `revenue-project-housing` | Housing Districts | Housing Districts |
| `revenue-project-other` | Other Districts | Other Districts |
| `revenue-project-transit` | Transit Districts | Transit Districts |
| `revenue-project-water` | Water Districts | Water Districts |

## File Structure

```
textract/
├── pdf_analysis_app.py          # Main Streamlit application (entry point)
├── app_config.json              # Configuration file (entity types, algorithms)
├── db_functions.py              # Database helper functions
├── db_schema.sql                # Database schema definition
├── import_existing_results.py   # Script to import results into database
│
├── Ground Truth Files:
│   ├── ground_college.csv
│   ├── ground_csd.csv
│   ├── ground_fire.csv
│   ├── ground_health.csv
│   ├── ground_housing.csv
│   ├── ground_other.csv
│   ├── ground_transit.csv
│   └── ground_water.csv
│
├── Results Files:
│   ├── results_college.csv
│   ├── results_csd.csv
│   ├── results_fire.csv
│   ├── results_health.csv
│   ├── results_housing.csv
│   ├── results_other.csv
│   ├── results_transit.csv
│   └── results_water.csv
│
├── requirements_webapp.txt      # Python dependencies
├── pdf_extractions.db           # SQLite database (created at runtime)
└── [various extraction scripts]  # PDF processing scripts
```

## Frontend Architecture

Since this is a **Streamlit application**, there are no separate HTML or JavaScript files:

- **No `index.html`**: Streamlit generates the HTML dynamically
- **No separate `.js` files**: All JavaScript is handled by Streamlit's framework
- **No CSS files**: Styling is handled by Streamlit's built-in components
- **UI Components**: Created using Streamlit's Python API (`st.title()`, `st.dataframe()`, `st.plotly_chart()`, etc.)

The application uses:
- **Streamlit** for the web framework and UI components
- **Plotly** for interactive charts (rendered via Streamlit)
- **Pandas** for data manipulation
- **Boto3** for AWS S3 integration (PDF retrieval)

## Features

- **Multi-Entity Support**: Analyze results across 8 different entity types
- **Algorithm Comparison**: Compare performance between multiple extraction algorithms (ChatGPT, Deepseek, Qwen)
- **Summary Dashboard**: View accuracy metrics, cost analysis, and performance statistics
- **Detailed Comparison**: Filter and sort extraction results with error analysis
- **PDF Viewer**: Download and view PDFs directly from S3 with page navigation
- **Database Integration**: Optional SQLite database for storing and querying results

## Requirements

Install dependencies:

```bash
pip install -r requirements_webapp.txt
```

Required packages:
- `streamlit>=1.28.0`
- `pandas>=2.0.0`
- `plotly>=5.17.0`
- `boto3>=1.28.0`

## Configuration

Edit `app_config.json` to:
- Add or modify entity types
- Configure algorithm settings
- Update file paths for ground truth and results files

See `APP_README.md` for detailed configuration instructions.

## Additional Documentation

- `APP_README.md` - Application usage and configuration guide
- `README_WEBAPP.md` - Original webapp documentation
- `IMPORT_GUIDE.md` - Guide for importing results into the database
- `BUCKET_SETUP_GUIDE.md` - AWS S3 bucket setup instructions

