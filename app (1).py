import re
import streamlit as st
from groq import Groq
from youtube_transcript_api import YouTubeTranscriptApi

CHUNK = 10000  # characters sent to the AI at a time


def get_video_id(url):
    match = re.search(r"(?:v=|youtu\.be/|shorts/|live/|embed/)([\w-]{11})", url)
    return match.group(1) if match else None


def get_transcript(video_id):
    options = list(YouTubeTranscriptApi().list(video_id))
    chosen = next((t for t in options if t.language_code.startswith("en")), options[0])
    return " ".join(line.text for line in chosen.fetch())


def ask_ai(client, model, messages):
    response = client.chat.completions.create(
        model=model, messages=messages,
        max_completion_tokens=2000, reasoning_effort="low")
    return response.choices[0].message.content


def make_notes(client, model, text):
    parts = [text[i:i + CHUNK] for i in range(0, len(text), CHUNK)]
    if len(parts) == 1:
        return text
    words = max(60, 1500 // len(parts))
    bar = st.progress(0.0, "Reading a long video, please wait...")
    notes = []
    for i, part in enumerate(parts):
        prompt = f"Take notes in English, under {words} words:\n\n{part}"
        notes.append(ask_ai(client, model, [{"role": "user", "content": prompt}]))
        bar.progress((i + 1) / len(parts), "Reading a long video, please wait...")
    return "\n".join(notes)[:12000]


def summarize(client, model, notes):
    prompt = ("Summarize this video in clear English with exactly these headings: "
              "## Overview, ## Key Points (bullets), ## Conclusion.\n\n" + notes)
    return ask_ai(client, model, [{"role": "user", "content": prompt}])


st.title("🎬 YouTube Video Summarizer")
with st.sidebar:
    st.header("⚙️ Configuration")
    api_key = st.text_input("Enter your API key", type="password")
    model = st.selectbox("Model", ["openai/gpt-oss-120b", "openai/gpt-oss-20b"])

url = st.text_input("YouTube link")
pasted = st.text_area("...or paste the transcript here")

if st.button("Summarize"):
    st.session_state.clear()
    if not api_key:
        st.error("Enter your Groq API key in the sidebar.")
    else:
        try:
            text = pasted.strip()
            if not text:
                video_id = get_video_id(url)
                if not video_id:
                    st.error("Enter a valid YouTube link or paste a transcript.")
                    st.stop()
                text = get_transcript(video_id)
            client = Groq(api_key=api_key, max_retries=8)
            with st.spinner("Summarizing..."):
                notes = make_notes(client, model, text)
                st.session_state.summary = summarize(client, model, notes)
                st.session_state.notes = notes
                st.session_state.chat = []
        except Exception as e:
            st.error(f"Something went wrong: {e}")
            st.info("If YouTube blocked the request, paste the transcript instead.")

if "summary" in st.session_state:
    st.markdown(st.session_state.summary)
    st.divider()
    for message in st.session_state.chat:
        st.chat_message(message["role"]).write(message["content"])

    question = st.chat_input("Ask a follow-up question about the video")
    if question and api_key:
        st.chat_message("user").write(question)
        system = {"role": "system", "content":
                  "Answer using only this video content. If it isn't there, say so.\n\n"
                  + st.session_state.notes}
        user = {"role": "user", "content": question}
        try:
            client = Groq(api_key=api_key, max_retries=8)
            answer = ask_ai(client, model, [system] + st.session_state.chat[-4:] + [user])
            st.chat_message("assistant").write(answer)
            st.session_state.chat += [user, {"role": "assistant", "content": answer}]
        except Exception as e:
            st.error(f"Something went wrong: {e}")
