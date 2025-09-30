import os
import json
from xhtml2pdf import pisa

# --- Configuration --- #
# These should match the directories from your generation script
INPUT_DIR = "generated_questions"
OUTPUT_DIR = "generated_questions" # We'll save the new files in the same place

# --- HTML & CSS for the PDF --- #
# We'll use a simple template to make the PDF look nice
HTML_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <style>
        @page {{
            size: a4 portrait;
            @frame header_frame {{ -pdf-frame-content: header_content; left: 50pt; width: 512pt; top: 50pt; height: 40pt; }}
            @frame content_frame {{ left: 50pt; width: 512pt; top: 90pt; height: 632pt; }}
            @frame footer_frame {{ -pdf-frame-content: footer_content; left: 50pt; width: 512pt; top: 772pt; height: 20pt; }}
        }}
        body {{
            font-family: "Helvetica", sans-serif;
            font-size: 11pt;
            line-height: 1.4;
        }}
        h1 {{
            font-size: 24pt;
            text-align: center;
            margin-bottom: 20px;
        }}
        .question-block {{
            margin-bottom: 20px;
            page-break-inside: avoid;
        }}
        .question-title {{
            font-size: 12pt;
            font-weight: bold;
        }}
        .options-list {{
            list-style-type: none;
            padding-left: 20px;
        }}
        .answer-block {{
            margin-top: 10px;
            padding: 8px;
            background-color: #f0f0f0;
            border-left: 3px solid #4CAF50;
        }}
    </style>
</head>
<body>
    <div id="header_content"><h1>{topic_name} - Exam Questions</h1></div>
    <div id="footer_content" style="text-align: right;">Page <pdf:pagenumber> of <pdf:pagecount></div>

    {content}
    
</body>
</html>
"""

# --- Helper Functions --- #

def generate_markdown_content(questions_data, topic_name):
    """Generates the full text content for a Markdown file."""
    lines = [f"# {topic_name} - Exam Questions\n"]
    for i, q in enumerate(questions_data, 1):
        lines.append(f"## {i}. {q['question']}\n")
        # Ensure options dictionary exists and is not empty
        if 'options' in q and q['options']:
            for key, value in sorted(q['options'].items()):
                lines.append(f"- **{key})** {value}")
        lines.append(f"\n**Correct Answer:** {q['correct_answer']}")
        lines.append(f"**Explanation:** {q['explanation']}\n")
        lines.append("---\n")
    return "\n".join(lines)

def generate_html_for_pdf(questions_data, topic_name):
    """Generates the HTML content body from the question data."""
    content_html = ""
    for i, q in enumerate(questions_data, 1):
        question_html = f'<div class="question-block">'
        question_html += f'<p class="question-title">{i}. {q["question"]}</p>'
        
        if 'options' in q and q['options']:
            question_html += '<ul class="options-list">'
            for key, value in sorted(q['options'].items()):
                question_html += f'<li><b>{key})</b> {value}</li>'
            question_html += '</ul>'

        question_html += '<div class="answer-block">'
        question_html += f'<b>Correct Answer:</b> {q["correct_answer"]}<br/>'
        question_html += f'<b>Explanation:</b> {q["explanation"]}'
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

# --- Main Logic --- #
if __name__ == "__main__":
    print("Starting conversion of JSON question files...")

    # Ensure output directory exists
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    # Find all JSON files in the input directory
    for filename in os.listdir(INPUT_DIR):
        if filename.endswith(".json"):
            json_path = os.path.join(INPUT_DIR, filename)
            
            # Derive the topic name and base output filename from the JSON filename
            base_name = filename.replace("_questions.json", "")
            topic_name = base_name.replace("_", " ").title()
            
            print(f"\nProcessing: {filename} for topic '{topic_name}'")

            try:
                with open(json_path, "r", encoding="utf-8") as f:
                    questions = json.load(f)
            except (json.JSONDecodeError, FileNotFoundError) as e:
                print(f"  !! Could not read or parse {filename}: {e}")
                continue

            if not questions:
                print("  -- No questions found in file. Skipping.")
                continue

            # --- 1. Generate and Save Markdown File ---
            md_content = generate_markdown_content(questions, topic_name)
            md_filename = os.path.join(OUTPUT_DIR, f"{base_name}_questions.md")
            with open(md_filename, "w", encoding="utf-8") as f:
                f.write(md_content)
            print(f"  -> Successfully created Markdown file: {md_filename}")

            # --- 2. Generate and Save PDF File ---
            html_content = generate_html_for_pdf(questions, topic_name)
            pdf_filename = os.path.join(OUTPUT_DIR, f"{base_name}_questions.pdf")
            if convert_html_to_pdf(html_content, pdf_filename):
                print(f"  -> Successfully created PDF file: {pdf_filename}")
            else:
                print(f"  !! Failed to create PDF for {topic_name}.")

    print("\nConversion process completed.")
