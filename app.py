"""
app.py — Main Streamlit application
Run with: streamlit run app.py
"""

import os
import re
from datetime import datetime
from io import BytesIO
from xml.sax.saxutils import escape

import streamlit as st
from docx import Document
from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, ListFlowable, ListItem

from workflow import run_study_pack_workflow, WorkflowError, DEFAULT_MODEL


st.set_page_config(
    page_title="AI Study Pack Generator",
    page_icon="📚",
    layout="wide",
)

st.markdown(
    """
    <style>
    .hero {
        padding: 1.4rem 1.5rem;
        border-radius: 16px;
        background: linear-gradient(115deg, #eaf4ff, #f2edff);
        border: 1px solid #dbeafe;
        margin-bottom: 1rem;
    }
    .hero h1 { color: #17365d; margin: 0; }
    .hero p { color: #475569; margin: .4rem 0 0 0; }
    div[data-testid="stMetric"] {
        background: #f8fafc;
        border: 1px solid #e2e8f0;
        padding: .7rem;
        border-radius: 12px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    """
    <div class="hero">
      <h1>📚 AI Study Pack Generator</h1>
      <p>Plan → Generate → Assess → Review → Refine. Build a personalized study pack with a multi-stage AI workflow.</p>
    </div>
    """,
    unsafe_allow_html=True,
)


def get_secret_key():
    """Read the API key from Streamlit Secrets, if configured."""
    try:
        return str(st.secrets.get("GROQ_API_KEY", "")).strip()
    except Exception:
        return os.getenv("GROQ_API_KEY", "").strip()


def extract_text(uploaded_file):
    """Extract text from PDF, DOCX, TXT, or Markdown files."""
    if uploaded_file is None:
        return ""

    filename = uploaded_file.name.lower()
    content = uploaded_file.getvalue()

    if filename.endswith(".pdf"):
        reader = PdfReader(BytesIO(content))
        return "\n".join(page.extract_text() or "" for page in reader.pages)

    if filename.endswith(".docx"):
        document = Document(BytesIO(content))
        return "\n".join(paragraph.text for paragraph in document.paragraphs)

    if filename.endswith((".txt", ".md")):
        return content.decode("utf-8", errors="replace")

    raise ValueError("Unsupported file. Upload PDF, DOCX, TXT, or MD.")


def make_pdf(markdown_text):
    """Create a simple PDF from Markdown headings, bullets, and paragraphs."""
    buffer = BytesIO()
    styles = getSampleStyleSheet()

    styles.add(ParagraphStyle(
        name="PackTitle",
        parent=styles["Title"],
        fontSize=19,
        leading=24,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#17365D"),
        spaceAfter=16,
    ))
    styles.add(ParagraphStyle(
        name="SectionCustom",
        parent=styles["Heading2"],
        fontSize=13,
        leading=17,
        textColor=colors.HexColor("#174A7E"),
        spaceBefore=10,
        spaceAfter=5,
    ))
    styles.add(ParagraphStyle(
        name="SubCustom",
        parent=styles["Heading3"],
        fontSize=11,
        leading=14,
        textColor=colors.HexColor("#245B85"),
        spaceBefore=7,
        spaceAfter=4,
    ))
    styles.add(ParagraphStyle(
        name="BodyCustom",
        parent=styles["BodyText"],
        fontSize=9,
        leading=12.5,
        spaceAfter=4,
    ))

    def inline_format(text):
        safe = escape(text)
        safe = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", safe)
        safe = re.sub(r"`(.+?)`", r"<font name='Courier'>\1</font>", safe)
        safe = re.sub(r"\*(.+?)\*", r"<i>\1</i>", safe)
        return safe

    story = [Paragraph("AI Study Pack", styles["PackTitle"])]
    bullets = []

    def flush_bullets():
        nonlocal bullets
        if bullets:
            items = [
                ListItem(Paragraph(inline_format(item), styles["BodyCustom"]))
                for item in bullets
            ]
            story.append(ListFlowable(items, bulletType="bullet", leftIndent=18))
            story.append(Spacer(1, 4))
            bullets = []

    for raw in markdown_text.splitlines():
        line = raw.strip()
        if not line:
            flush_bullets()
        elif line.startswith("# "):
            flush_bullets()
            story.append(Paragraph(inline_format(line[2:]), styles["SectionCustom"]))
        elif line.startswith("## "):
            flush_bullets()
            story.append(Paragraph(inline_format(line[3:]), styles["SectionCustom"]))
        elif line.startswith("### "):
            flush_bullets()
            story.append(Paragraph(inline_format(line[4:]), styles["SubCustom"]))
        elif line.startswith(("- ", "* ")):
            bullets.append(line[2:])
        else:
            flush_bullets()
            story.append(Paragraph(inline_format(line), styles["BodyCustom"]))

    flush_bullets()

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.grey)
        canvas.drawString(0.6 * inch, 0.4 * inch, "AI Study Pack Generator")
        canvas.drawRightString(7.9 * inch, 0.4 * inch, f"Page {doc.page}")
        canvas.restoreState()

    pdf = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=0.6 * inch,
        leftMargin=0.6 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.65 * inch,
    )
    pdf.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()


def safe_name(value):
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", value or "study_pack").strip("_")
    return cleaned[:45] or "study_pack"


# ---------------- Sidebar ----------------

with st.sidebar:
    st.header("⚙️ Settings")
    secret_key = get_secret_key()
    api_key_input = st.text_input(
        "Groq API key",
        value="",
        type="password",
        help="Optional if GROQ_API_KEY is saved in Streamlit Secrets.",
    )
    st.caption(f"Model: {DEFAULT_MODEL}")
    st.divider()
    st.markdown("### AI workflow")
    workflow_stages = [
        ("1. Planning", "Objectives and topic outline"),
        ("2. Content generation", "Study notes and explanations"),
        ("3. Assessment", "MCQs, questions and flashcards"),
        ("4. Review", "Quality and consistency checks"),
        ("5. Refinement", "Final improved study pack"),
    ]
    for title, description in workflow_stages:
        st.markdown(f"**{title}**")
        st.caption(description)
    st.divider()
    st.caption("Keep API keys private. Never commit secrets to GitHub.")


# ---------------- Input form ----------------

left, right = st.columns([1.1, 0.9], gap="large")

with left:
    st.subheader("1. Personalize your study pack")

    with st.form("study_pack_form"):
        subject = st.text_input("Subject", placeholder="e.g. Computer Science")
        topic = st.text_input("Topic", placeholder="e.g. Process Scheduling in Operating Systems")
        level = st.selectbox(
            "Current knowledge level",
            ["Beginner", "Intermediate", "Advanced"],
        )
        duration = st.text_input(
            "Available study time / target duration",
            value="3 days",
            placeholder="e.g. 2 hours, 3 days, 1 week",
        )
        mcq_count = st.slider("Number of MCQs", 5, 20, 10)
        learning_goal = st.text_area(
            "Learning goal (optional)",
            placeholder="e.g. Prepare for my university exam and understand the concepts.",
            height=85,
        )

        st.markdown("#### Add your learning material")
        uploaded_file = st.file_uploader(
            "Upload PDF, DOCX, TXT, or MD",
            type=["pdf", "docx", "txt", "md"],
        )
        pasted_text = st.text_area(
            "Or paste your notes here",
            placeholder="Paste lecture notes or textbook content...",
            height=145,
        )

        submitted = st.form_submit_button(
            "✨ Generate my study pack",
            type="primary",
            use_container_width=True,
        )

with right:
    st.subheader("2. How the workflow works")
    st.markdown(
        """
        **Planning**
        - Understands the learner profile.
        - Creates objectives and a topic outline.

        **Content generation**
        - Uses the plan and learning material.
        - Produces explanations and examples.

        **Assessment**
        - Creates MCQs and exam questions.
        - Builds flashcards and self-checks.

        **Review**
        - Checks clarity, coverage, and consistency.
        - Produces a structured review report.

        **Refinement**
        - Applies review feedback.
        - Produces the final study pack.
        """
    )
    st.info("Best results: use a focused topic and readable study material.")
    st.warning("AI-generated content can contain errors. Verify important facts with your course material.")


# ---------------- Run workflow ----------------

if submitted:
    if not topic.strip() and not pasted_text.strip() and uploaded_file is None:
        st.error("Enter a topic, paste notes, or upload a file.")
    else:
        try:
            source_text = extract_text(uploaded_file) if uploaded_file else ""
            if pasted_text.strip():
                source_text = pasted_text.strip() + "\n\n" + source_text

            if not source_text.strip() and not topic.strip():
                st.error("No readable study text was found. Please enter a topic or paste text.")
                st.stop()

            learner = {
                "subject": subject.strip() or "Not specified",
                "topic": topic.strip() or "Infer from supplied study material",
                "level": level,
                "duration": duration.strip() or "Not specified",
                "mcq_count": int(mcq_count),
                "learning_goal": learning_goal.strip() or "General understanding and exam preparation",
            }

            progress = st.progress(0)
            status = st.empty()
            stage_log = st.empty()

            def on_progress(index, stage_name, message):
                progress.progress((index + 1) / 5)
                status.info(f"**Stage {index + 1}/5 — {stage_name}:** {message}")
                stage_log.caption("Workflow stage started: " + stage_name)

            with st.spinner("Running the multi-stage AI workflow..."):
                result = run_study_pack_workflow(
                    learner=learner,
                    source_text=source_text,
                    api_key=api_key_input or secret_key,
                    progress_callback=on_progress,
                )

            st.session_state["study_pack_result"] = result
            progress.progress(1.0)
            status.success("All five workflow stages completed successfully.")

        except (WorkflowError, ValueError) as exc:
            st.error(f"Could not complete the workflow: {exc}")
        except Exception as exc:
            st.error(f"Unexpected application error: {exc}")
            st.caption("Please check the uploaded file, API key, Groq model, and application logs.")


# ---------------- Display results ----------------

result = st.session_state.get("study_pack_result")

if result:
    st.divider()
    st.header("🎓 Your generated study pack")

    review = result.get("review", {})
    score = review.get("score_out_of_10", "—")
    review_status = str(review.get("status", "Completed")).replace("_", " ").title()

    col1, col2, col3 = st.columns(3)
    col1.metric("Workflow stages", "5 / 5")
    col2.metric("Review score", f"{score}/10")
    col3.metric("Review status", review_status)

    tab_pack, tab_plan, tab_review = st.tabs(
        ["📘 Final study pack", "🗺️ Planning output", "🔍 Review report"]
    )

    with tab_pack:
        st.markdown(result["final_pack"])

    with tab_plan:
        st.json(result["plan"])

    with tab_review:
        st.json(review)

    markdown_text = result["final_pack"]
    pdf_bytes = make_pdf(markdown_text)
    file_base = safe_name(
        result["learner"].get("topic") or result["learner"].get("subject")
    )
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    st.subheader("Download your study pack")
    download_col1, download_col2 = st.columns(2)

    with download_col1:
        st.download_button(
            "⬇️ Download Markdown",
            data=markdown_text.encode("utf-8"),
            file_name=f"{file_base}_{timestamp}.md",
            mime="text/markdown",
            use_container_width=True,
        )

    with download_col2:
        st.download_button(
            "⬇️ Download PDF",
            data=pdf_bytes,
            file_name=f"{file_base}_{timestamp}.pdf",
            mime="application/pdf",
            use_container_width=True,
        )

    st.caption(
        f"AI model: {result.get('model')} · "
        f"Source characters: {result.get('source_characters', 0):,}"
    )

st.divider()
st.caption(
    "AI Study Pack Generator · Python + Streamlit + Groq · "
    "Multi-stage workflow with context passing and error handling."
)

