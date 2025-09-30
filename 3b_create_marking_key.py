import os
import json
from xhtml2pdf import pisa

# --- Configuration ---
# Read from the cleaned output of the review script
INPUT_DIR = "generated_questions_clean" 
# Create a new directory for the marking key files
OUTPUT_DIR_KEYS = "marking_keys" 

# --- HTML & CSS for the PDF (CORRECTED) ---
HTML_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <style>
        @page {{
            size: a4 portrait;
            /* Double the curly braces to "escape" them for Python's .format() method */
            @frame header_frame {{ -pdf-frame-content: header_content; left: 50pt; width: 512pt; top: 50pt; height: 40pt; }}
            @frame content_frame {{ left: 50pt; width: 512pt; top: 90pt; height: 632pt; }}
            @frame footer_frame {{ -pdf-frame-content: footer_content; left: 50pt; width: 512pt; top: 772pt; height: 20pt; }}
        }}
        body {{ font-family: "Helvetica", sans-serif; font-size: 11pt; line-height: 1.4; }}
        h1 {{ font-size: 24pt; text-align: center; margin-bottom: 20px; }}
        .question-block {{ margin-bottom: 20px; page-break-inside: avoid; }}
        .question-title {{ font-size: 12pt; font-weight: bold; }}
        .options-list {{ list-style-type: none; padding-left: 20px; }}
        .answer-block {{
            margin-top: 8px;
            padding: 5px 8px;
            background-color: #e0f2f1; /* Light teal background */
            border-left: 3px solid #00796b; /* Darker teal border */
            font-weight: bold;
        }}
    </style>
</head>
<body>
    <div id="header_content"><h1>{topic_name} - Marking Key</h1></div>
    <div id="footer_content" style="text-align: right;">Page <pdf:pagenumber> of <pdf:pagecount></div>
    {content}
</body>
</html>
"""

# --- Helper Functions (Modified to exclude explanations) ---

def generate_markdown_for_key(questions_data, topic_name):
    """Generates the content for a Markdown file with answers but NO explanations."""
    lines = [f"# {topic_name} - Marking Key\n"]
    for i, q in enumerate(questions_data, 1):
        lines.append(f"## {i}. {q.get('question', 'Error: Question text missing')}\n")
        if 'options' in q and q.get('options'):
            for key, value in sorted(q['options'].items()):
                lines.append(f"- **{key})** {value}")
        
        # --- MODIFICATION: The explanation line is removed ---
        lines.append(f"\n**Correct Answer:** {q.get('correct_answer', 'N/A')}\n")
        lines.append("---\n")
    return "\n".join(lines)

def generate_html_for_key(questions_data, topic_name):
    """Generates the HTML content for a PDF with answers but NO explanations."""
    content_html = ""
    for i, q in enumerate(questions_data, 1):
        question_html = f'<div class="question-block">'
        question_html += f'<p class="question-title">{i}. {q.get("question", "")}</p>'
        if 'options' in q and q.get('options'):
            question_html += '<ul class="options-list">'
            for key, value in sorted(q['options'].items()):
                question_html += f'<li><b>{key})</b> {value}</li>'
            question_html += '</ul>'
            
        # --- MODIFICATION: The explanation line is removed ---
        question_html += '<div class="answer-block">'
        question_html += f'<b>Correct Answer:</b> {q.get("correct_answer", "N/A")}'
        question_html += '</div></div>'
        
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
    print(f"Starting creation of Marking Keys from '{INPUT_DIR}'...")
    os.makedirs(OUTPUT_DIR_KEYS, exist_ok=True)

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
            
            base_name_key = f"{filename.replace('.json', '')}_MarkingKey"

            # --- 1. Generate and Save Markdown Marking Key ---
            md_content = generate_markdown_for_key(questions, topic_name)
            md_filename = os.path.join(OUTPUT_DIR_KEYS, f"{base_name_key}.md")
            with open(md_filename, "w", encoding="utf-8") as f:
                f.write(md_content)
            print(f"  -> Successfully created Markdown Marking Key: {md_filename}")

            # --- 2. Generate and Save PDF Marking Key ---
            html_content = generate_html_for_key(questions, topic_name)
            pdf_filename = os.path.join(OUTPUT_DIR_KEYS, f"{base_name_key}.pdf")
            if convert_html_to_pdf(html_content, pdf_filename):
                print(f"  -> Successfully created PDF Marking Key: {pdf_filename}")
            else:
                print(f"  !! Failed to create PDF for {topic_name}.")

    print("\nMarking key generation process completed.")