import os
import json
from xhtml2pdf import pisa

# --- Configuration ---
# Read from the output of the generator script
INPUT_DIR = "/root/workspace/generated_questions" 
# Create a new, clean directory for the exam paper files to avoid overwriting the answer keys
OUTPUT_DIR_EXAM = "/root/workspace/exam_papers" 

# --- HTML & CSS for the PDF ---
HTML_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <style>
        @page {
            size: a4 portrait;
            @frame header_frame { -pdf-frame-content: header_content; left: 50pt; width: 512pt; top: 50pt; height: 40pt; }
            @frame content_frame { left: 50pt; width: 512pt; top: 90pt; height: 632pt; }
            @frame footer_frame { -pdf-frame-content: footer_content; left: 50pt; width: 512pt; top: 772pt; height: 20pt; }
        }
        body {
            font-family: "Helvetica", sans-serif;
            font-size: 11pt;
            line-height: 1.5;
        }
        h1 {
            font-size: 24pt;
            text-align: center;
            margin-bottom: 20px;
        }
        .question-block {
            margin-bottom: 25px; /* Added more space between questions */
            page-break-inside: avoid;
        }
        .question-title {
            font-size: 12pt;
            font-weight: bold;
        }
        .options-list {
            list-style-type: none;
            padding-left: 20px;
        }
        /* The .answer-block CSS has been removed as it's not used */
    </style>
</head>
<body>
    <div id="header_content"><h1>{topic_name} - Examination Paper</h1></div>
    <div id="footer_content" style="text-align: right;">Page <pdf:pagenumber> of <pdf:pagecount></div>
    {content}
</body>
</html>
"""

# --- Helper Functions (Modified to exclude answers) ---

def generate_markdown_for_exam(questions_data, topic_name):
    """Generates the content for a Markdown file WITHOUT answers/explanations."""
    lines = [f"# {topic_name} - Examination Paper\n"]
    for i, q in enumerate(questions_data, 1):
        lines.append(f"## {i}. {q.get('question', 'Error: Question text missing')}\n")
        if 'options' in q and q.get('options'):
            for key, value in sorted(q['options'].items()):
                lines.append(f"- **{key})** {value}")
        lines.append("\n") # Add a blank line for spacing
    return "\n".join(lines)

def generate_html_for_exam(questions_data, topic_name):
    """Generates the HTML content for a PDF WITHOUT answers/explanations."""
    content_html = ""
    for i, q in enumerate(questions_data, 1):
        question_html = f'<div class="question-block">'
        question_html += f'<p class="question-title">{i}. {q.get("question", "")}</p>'
        if 'options' in q and q.get('options'):
            question_html += '<ul class="options-list">'
            for key, value in sorted(q['options'].items()):
                question_html += f'<li><b>{key})</b> {value}</li>'
            question_html += '</ul>'
        question_html += '</div>' # The answer-block div is completely removed
        content_html += question_html
    return HTML_TEMPLATE.format(topic_name=topic_name, content=content_html)

def convert_html_to_pdf(source_html, output_filename):
    """Converts a string of HTML to a PDF file."""
    try:
        with open(output_filename, "w+b") as result_file:
            pisa_status = pisa.CreatePDF(source_html, dest=result_file, encoding='UTF-8')
        if pisa_status.err:
            print(f"  !! PDF conversion error: {pisa_status.err}")
            return False
        return True
    except Exception as e:
        print(f"  !! An unexpected error occurred during PDF creation: {e}")
        return False

# --- Main Logic ---
if __name__ == "__main__":
    print(f"Starting creation of exam papers from '{INPUT_DIR}'...")
    os.makedirs(OUTPUT_DIR_EXAM, exist_ok=True)

    for filename in os.listdir(INPUT_DIR):
        if filename.endswith(".json"):
            json_path = os.path.join(INPUT_DIR, filename)
            
            print(f"\nProcessing: {filename}")

            try:
                with open(json_path, "r", encoding="utf-8") as f:
                    full_state_data = json.load(f)
                questions = full_state_data.get("questions")
                metadata = full_state_data.get("metadata", {})
                topic = metadata.get("topic", "Unknown Topic")
                level = metadata.get("level", "Unknown Level")
                topic_name = f"{topic} - {level.replace('_', ' ')}"
            except (json.JSONDecodeError, KeyError, AttributeError) as e:
                print(f"  !! Could not parse stateful JSON {filename}: {e}. Skipping.")
                continue

            if not questions or not isinstance(questions, list):
                print("  -- No questions found in file. Skipping.")
                continue
            
            # Create a new base name for the exam paper files
            base_name_exam = f"{filename.replace('.json', '')}_ExamPaper"

            # --- 1. Generate and Save Markdown Exam Paper ---
            md_content = generate_markdown_for_exam(questions, topic_name)
            md_filename = os.path.join(OUTPUT_DIR_EXAM, f"{base_name_exam}.md")
            with open(md_filename, "w", encoding="utf-8") as f:
                f.write(md_content)
            print(f"  -> Successfully created Markdown Exam Paper: {md_filename}")

            # --- 2. Generate and Save PDF Exam Paper ---
            html_content = generate_html_for_exam(questions, topic_name)
            pdf_filename = os.path.join(OUTPUT_DIR_EXAM, f"{base_name_exam}.pdf")
            if convert_html_to_pdf(html_content, pdf_filename):
                print(f"  -> Successfully created PDF Exam Paper: {pdf_filename}")
            else:
                print(f"  !! Failed to create PDF for {topic_name}.")

    print("\nExam paper generation process completed.")