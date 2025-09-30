# Agent Zero-Cavity: The Dental Examination Generation Suite

**Agent Zero-Cavity** is an automated, AI-powered pipeline designed to generate, validate, and format professional examination questions for dental practitioners in Nigeria. This project transforms raw curriculum documents (PDFs) into polished, multi-format exam papers suitable for different seniority levels.

## Overview

The primary goal of this project is to automate the laborious task of creating high-quality, relevant, and consistent multiple-choice questions for promotion examinations. The suite of scripts ingests syllabus documents and leverages the Google Gemini API to produce and refine questions through a robust, multi-stage, and resumable process.

## Key Features

-   **Automated Question Generation:** Parses text from multiple PDFs to generate hundreds of questions.
-   **Multi-Level Difficulty:** Creates distinct question sets for different professional levels (Junior, Senior, Consultant) by using AI personas.
-   **Multi-Discipline Support:** Generates targeted questions for General Dentistry, Dental Technology, and Dental Therapy.
-   **AI-Powered Quality Assurance:** A two-step review process first validates questions for professional relevance and then polishes them for clarity, format, and accuracy.
-   **Robust and Resumable:** All long-running scripts are stateful. They can be stopped and restarted without losing progress, saving time and API costs.
-   **Intelligent Rate Limiting:** Automatically rotates through multiple API keys to handle "per minute" rate limits and stops gracefully on "daily" quota limits.
-   **Modular and Flexible:** The review script can be run in different modes (`full`, `validate`, `polish`) and can target all files or a single file for focused processing.
-   **Multiple Output Formats:** Generates three distinct sets of final documents in both PDF and Markdown formats:
    1.  **Full Answer Key** (with explanations)
    2.  **Marking Key** (answers only, no explanations)
    3.  **Clean Exam Paper** (questions only)

## Folder Structure

```
.
├── curriculum_documents/       # Place all source PDF files here.
├── generated_questions/        # Raw, unprocessed JSON output from the first script.
├── generated_questions_clean/  # Validated and polished JSON output from the review script.
├── marking_keys/               # Final PDF/MD files with answers but no explanations.
├── exam_papers/                # Final PDF/MD files with questions only.
├── venv/                       # Python virtual environment.
├── .env                        # Stores API keys.
├── 1_generate_questions.py     # STEP 1: Generate questions from PDFs.
├── 2_review_questions.py       # STEP 2: Validate and polish the raw questions.
├── 3a_create_answer_key.py     # STEP 3a: Create full answer key documents.
├── 3b_create_marking_key.py    # STEP 3b: Create marking key documents.
└── 3c_create_exam_paper.py     # STEP 3c: Create clean exam paper documents.
```

## Setup and Installation

1.  **Create Virtual Environment:**
    ```bash
    python3 -m venv venv
    source venv/bin/activate  # On Windows: venv\Scripts\activate
    ```

2.  **Install Dependencies:**
    Create a `requirements.txt` file with the following content:
    ```
    google-generativeai
    pypdf
    python-dotenv
    xhtml2pdf
    ```
    Then, install them:
    ```bash
    pip install -r requirements.txt
    ```

3.  **Configure API Keys:**
    Create a file named `.env` in the root directory and add your Gemini API keys as a comma-separated list:
    ```env
    GEMINI_API_KEYS="your_first_api_key_here,your_second_api_key_here,your_third_api_key_here"
    ```

## Workflow and Usage

Follow these steps in order to run the full pipeline.

### Step 1: Place Source Documents
Place all your curriculum PDF files inside the `curriculum_documents/` folder.

### Step 2: Generate Raw Questions
This script reads the PDFs, chunks the text, and calls the AI to generate the initial set of questions. It is fully resumable.
```bash
python 1_generate_questions.py
```
This will populate the `generated_questions/` directory with stateful JSON files.

### Step 3: Review and Polish Questions
This script performs the two-stage AI quality check. It reads the raw JSON files and outputs clean, corrected JSON files. It is also fully resumable.

**To run the full review on all files:**
```bash
python 2_review_questions.py
```
**To run on a single file for testing:**
```bash
python 2_review_questions.py --file Dentistry_Level_12-13_Foundational_questions.json
```
**To run only the validation step:**
```bash
python 2_review_questions.py --mode validate
```
This will populate the `generated_questions_clean/` directory.

### Step 4: Create Final Documents
Run the final formatting scripts. They will read from the `generated_questions_clean/` directory.

**A. To create the full answer key (with explanations):**
```bash
python 3a_create_answer_key.py
```
Output will be in the `generated_questions_clean/` directory (as it's the master document).

**B. To create the marking key (answers only):**
```bash
python 3b_create_marking_key.py
```
Output will be in the `marking_keys/` directory.

**C. To create the clean exam paper (questions only):**
```bash
python 3c_create_exam_paper.py
```
Output will be in the `exam_papers/` directory.
