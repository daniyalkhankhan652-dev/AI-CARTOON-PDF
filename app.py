import os
import re
import tempfile
import textwrap
from pathlib import Path

import pdfplumber
import streamlit as st
from groq import Groq
from gtts import gTTS
from PIL import Image, ImageDraw, ImageFont

# MoviePy 1.x is pinned in requirements.txt
from moviepy.editor import ImageClip, AudioFileClip, concatenate_videoclips

st.set_page_config(page_title="PDF to Cartoon Learning Studio", page_icon="🎬", layout="wide")

st.title("🎬 PDF to Cartoon Learning Studio")
st.write("Upload a PDF to create an easy summary, study notes, questions, and a narrated cartoon-style lesson video.")

with st.sidebar:
    st.header("Settings")
    api_key = st.text_input(
        "Groq API key",
        type="password",
        help="Your key is used only for this session. Do not paste it into your code or GitHub."
    )
    model = st.text_input(
        "Groq model ID",
        value=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
        help="If this model is unavailable for your account, enter a currently supported model ID from Groq."
    )
    narration_language = st.selectbox("Video narration language", ["English", "Urdu"])
    st.caption("The cartoon video uses illustrated slides with voice narration. It is not full 3D character animation.")

def extract_pdf_text(uploaded_file):
    pages = []
    with pdfplumber.open(uploaded_file) as pdf:
        for page_number, page in enumerate(pdf.pages, start=1):
            page_text = page.extract_text() or ""
            if page_text.strip():
                pages.append(f"[Page {page_number}]\n{page_text}")
    return "\n\n".join(pages).strip()

def split_text(text, max_chars=12000):
    # Keep requests at a manageable size.
    return [text[i:i + max_chars] for i in range(0, len(text), max_chars)]

def ask_groq(client, model_id, prompt):
    response = client.chat.completions.create(
        model=model_id,
        messages=[
            {"role": "system", "content": "You are a helpful teacher. Use clear, student-friendly language. Do not invent facts that are not in the provided document."},
            {"role": "user", "content": prompt},
        ],
        temperature=0.4,
    )
    return response.choices[0].message.content.strip()

def make_outputs(client, model_id, document_text):
    chunks = split_text(document_text)
    partial_summaries = []
    for index, chunk in enumerate(chunks, start=1):
        partial_summaries.append(ask_groq(
            client, model_id,
            f"Summarize this part of a PDF in simple English. Keep important facts and headings. "
            f"This is part {index} of {len(chunks)}.\n\n{chunk}"
        ))

    combined = "\n\n".join(partial_summaries)
    summary = ask_groq(
        client, model_id,
        "Create a clear overall summary of this PDF in simple English. Use headings and bullet points. "
        "Keep the important ideas and do not add outside information.\n\n" + combined
    )
    notes = ask_groq(
        client, model_id,
        "Make student-friendly study notes from this PDF. Include: topic headings, key points, "
        "important definitions, and a short 'Remember' section. Use simple English.\n\n" + document_text[:30000]
    )
    questions = ask_groq(
        client, model_id,
        "Create 10 useful study questions from this PDF: 6 short-answer questions and 4 multiple-choice "
        "questions. Give the correct answers in a separate answer key. Use only the PDF content.\n\n" + document_text[:30000]
    )
    script = ask_groq(
        client, model_id,
        "Write a short educational video narration based only on this PDF. Use simple spoken language. "
        "Return 5 to 8 scenes. For each scene, use exactly this format:\n"
        "SCENE: short title\nNARRATION: 2 to 4 short sentences\n"
        "Avoid markdown tables and keep each scene concise.\n\n" + document_text[:30000]
    )
    return summary, notes, questions, script

def parse_scenes(script):
    blocks = re.split(r"(?im)(?=^SCENE\s*:)", script)
