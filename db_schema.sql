-- Database schema for PDF extraction tracking system
-- This supports multiple algorithms extracting from the same PDFs

-- Main PDFs table (one row per PDF)
CREATE TABLE IF NOT EXISTS pdfs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pdf_filename TEXT NOT NULL UNIQUE,
    s3_bucket TEXT NOT NULL,
    entity_type TEXT,
    ground_truth_value REAL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Algorithm results table (multiple rows per PDF, one per algorithm)
CREATE TABLE IF NOT EXISTS algorithm_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pdf_id INTEGER NOT NULL,
    algorithm_name TEXT NOT NULL,
    extracted_value REAL,
    tier TEXT,
    page INTEGER,
    notes TEXT,
    processing_time_seconds REAL,
    api_cost_dollars REAL,
    is_accurate INTEGER,  -- NULL = not validated, 1 = correct, 0 = incorrect
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (pdf_id) REFERENCES pdfs(id) ON DELETE CASCADE,
    UNIQUE(pdf_id, algorithm_name)  -- One result per algorithm per PDF
);

-- Index for faster lookups
CREATE INDEX IF NOT EXISTS idx_algorithm_results_pdf_id ON algorithm_results(pdf_id);
CREATE INDEX IF NOT EXISTS idx_algorithm_results_algorithm ON algorithm_results(algorithm_name);
CREATE INDEX IF NOT EXISTS idx_pdfs_filename ON pdfs(pdf_filename);
CREATE INDEX IF NOT EXISTS idx_pdfs_bucket ON pdfs(s3_bucket);
