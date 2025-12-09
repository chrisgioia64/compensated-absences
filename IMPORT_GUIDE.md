# 📥 Guide: Importing CSV Results to Database

## Quick Start

### Option 1: Import All Results (from app_config.json)

```bash
python import_existing_results.py
# Choose option 1
```

This will:
- Read all buckets from `app_config.json`
- Import CSVs specified in `results_csv` field
- Auto-detect algorithm from filename
- Import ground truth from `ground_truth` field

---

### Option 2: Import Specific Algorithm

```bash
python import_existing_results.py
# Choose option 2 for ChatGPT or 3 for Deepseek
```

This looks for files like:
- `chatgpt_results.csv`
- `chatgpt_parallel_results.csv`
- `deepseek_results.csv`
- `deepseek_parallel_results.csv`

---

## 📋 CSV Format Requirements

Your CSV files should have these columns:

### Minimum Required:
- `PDF File` - Name of the PDF
- `Compensated Absences` - The extracted value

### Optional (recommended):
- `TIER` or `Tier` - Extraction tier (e.g., "ChatGPT-Tier1")
- `PAGE` or `Page` - Page number where found
- `NOTES` or `Notes` - Analysis notes

### Example CSV:

```csv
PDF File,Compensated Absences,TIER,PAGE,NOTES
CA McFarland 2024.pdf,49084000,ChatGPT-Tier1,15,Found in Statement of Net Position
CA Firebaugh 2024.pdf,232137,ChatGPT-Tier1,11,Found in Statement of Net Position
```

---

## 🗂️ Current File Structure

Based on your `app_config.json`:

```
revenue-project-college/
  ├── ground_college.csv         (ground truth)
  └── results_college.csv         (results to import)

revenue-project-health/
  ├── ground_health.csv           (ground truth)
  └── results_health.csv          (results to import)

... (and 6 more entity types)
```

---

## 🔄 Step-by-Step Import Process

### Step 1: Verify Your CSV Files Exist

```bash
# Check if files exist
ls results_*.csv
ls ground_*.csv
```

### Step 2: Run Import Script

```bash
python import_existing_results.py
```

**What it does:**
1. Checks if database exists (asks for confirmation if it does)
2. Creates database schema if needed
3. Reads each bucket from `app_config.json`
4. For each bucket:
   - Loads `results_csv` file
   - Loads `ground_truth` CSV
   - Imports PDFs to `pdfs` table
   - Imports results to `algorithm_results` table
   - Links ground truth values

### Step 3: Verify Import

```python
from db_functions import get_database_stats

stats = get_database_stats()
print(f"Total PDFs: {stats['total_pdfs']}")
print(f"Total Results: {stats['total_results']}")
print(f"By Algorithm: {stats['results_by_algorithm']}")
```

---

## 🎯 Example: Manual Import for One Bucket

If you want to import just one entity type:

```python
from db_functions import save_pdf_to_db, save_algorithm_result_to_db
import pandas as pd

# Load CSV
df = pd.read_csv('results_health.csv')
ground_truth = pd.read_csv('ground_health.csv')
gt_dict = dict(zip(ground_truth['PDF File'], ground_truth['Compensated Absences']))

# Import each row
for _, row in df.iterrows():
    # Save PDF
    pdf_id = save_pdf_to_db(
        pdf_filename=row['PDF File'],
        s3_bucket='revenue-project-health',
        entity_type='Health Districts',
        ground_truth_value=gt_dict.get(row['PDF File'])
    )

    # Save algorithm result
    save_algorithm_result_to_db(
        pdf_id=pdf_id,
        algorithm_name='chatgpt',  # or 'deepseek', 'camelot', etc.
        extracted_value=row['Compensated Absences'],
        tier=row.get('TIER'),
        page=row.get('PAGE'),
        notes=row.get('NOTES')
    )

print(f"Imported {len(df)} records!")
```

---

## 🔧 What If I Have Multiple Algorithms?

If you have results from different algorithms for the same PDFs:

```
chatgpt_parallel_results.csv    (ChatGPT results for all PDFs)
deepseek_parallel_results.csv   (Deepseek results for all PDFs)
ground_truth.csv                (Gold standard values)
```

### Option A: Import Each Separately

```bash
# Import ChatGPT results
python import_existing_results.py
# Choose option 2

# Import Deepseek results
python import_existing_results.py
# Choose option 3
```

### Option B: Create Combined CSV

Create a file like `sample_algorithm_results.csv`:

```csv
PDF File,Algorithm,Extracted Value,Tier,Page,Notes,Processing Time (s),API Cost ($)
CA McFarland 2024.pdf,chatgpt,49084000,ChatGPT-Tier1,15,Found in Statement,12.5,0.15
CA McFarland 2024.pdf,deepseek,49000000,Deepseek-Tier1,15,Found in Statement,8.3,0.02
```

Then use `import_csv_to_db()`:

```python
from db_functions import import_csv_to_db

count = import_csv_to_db(
    csv_path='sample_algorithm_results.csv',
    algorithm_name='algorithm',  # Will use the Algorithm column from CSV
    s3_bucket='revenue-project-health',
    entity_type='Health Districts'
)
```

---

## ⚠️ Important Notes

### Algorithm Names Must Match

The `algorithm_name` you use when importing **must match** the keys in `app_config.json`:

```json
{
  "algorithms": {
    "chatgpt": { ... },   // Use "chatgpt" when importing
    "deepseek": { ... }   // Use "deepseek" when importing
  }
}
```

### Duplicate Handling

The database has a **UNIQUE constraint** on `(pdf_id, algorithm_name)`:
- First import: Creates new record
- Second import: **Updates** existing record (REPLACE)
- You can safely re-run imports to update data

### Ground Truth Updates

If you import with ground truth values, they will **update** the `pdfs` table:

```python
# First import: Sets ground truth to 50000
save_pdf_to_db('test.pdf', 'bucket', ground_truth_value=50000)

# Second import: Updates ground truth to 55000
save_pdf_to_db('test.pdf', 'bucket', ground_truth_value=55000)
```

---

## 🚀 After Import

Once imported, you can:

1. **Query Results:**
   ```python
   from db_functions import load_algorithm_results_from_db

   results = load_algorithm_results_from_db(algorithm_name='chatgpt')
   print(results)
   ```

2. **Compare Algorithms:**
   ```python
   from db_functions import load_comparison_from_db

   comparison = load_comparison_from_db(algo1_name='chatgpt', algo2_name='deepseek')
   print(comparison)
   ```

3. **Update Accuracy:**
   ```python
   from db_functions import update_accuracy_flags

   updated = update_accuracy_flags('ground_truth.csv')
   print(f"Updated {updated} results")
   ```

4. **View in Streamlit App:**
   ```bash
   streamlit run pdf_analysis_app.py
   ```

---

## 📊 Troubleshooting

### "No files found"
- Check that CSV files exist in the current directory
- Verify filenames match those in `app_config.json`

### "Algorithm not found"
- Add algorithm to `app_config.json` → `algorithms` section
- Use exact algorithm name when importing

### "Duplicate PDFs"
- This is normal - database handles it automatically
- Second import updates the existing record

### "Ground truth not importing"
- Check that `ground_truth` field is set in `app_config.json`
- Verify CSV has columns: `PDF File`, `Compensated Absences`

---

## ✅ Success Checklist

After import, verify:
- [ ] Database file created (`pdf_extractions.db`)
- [ ] PDFs imported (check with `get_database_stats()`)
- [ ] Algorithm results imported
- [ ] Ground truth values populated
- [ ] Can query results successfully
- [ ] Streamlit app loads data

---

Need help? The import script provides detailed output showing what's happening at each step!
