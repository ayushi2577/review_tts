"""Blind listening test. Scores are saved in the results folder after every page."""
import hmac
import json
import os
import random
import re
import sqlite3
from pathlib import Path

import streamlit as st

import store

HERE = Path(__file__).parent
CLIPS_PER_PAGE = 4
CRITERIA = {
    "naturalness": ("Naturalness", "sounds like a real person"),
    "similarity": ("Similarity", "same person as the original"),
    "pronunciation": ("Pronunciation", "all words said correctly"),
    "clarity": ("Clarity", "clean, no noise or tearing"),
    "emotion": ("Emotion", "the feeling is right"),
}
EMOTIONS = {"happy", "sad", "angry"}

st.set_page_config(page_title="Voice rating", page_icon="🎧")

# Keeps the original voice in view while the rater scrolls through the clips.
STYLE = """<style>
.stMainBlockContainer {padding-top: 3.5rem;}
[data-testid="stLayoutWrapper"]:has(> .st-key-original) {position: sticky; top: 3.5rem; z-index: 50;}
.st-key-original {padding: .5rem 0 .75rem;
  background: var(--st-background-color, white);}
</style>"""
# Streamlit keeps the old scroll position when a new page appears, so move to the top.
TO_TOP = """<script>
/* page %d */
document.querySelector('[data-testid="stMain"]')?.scrollTo(0, 0);
</script>"""


@st.cache_data
def load_clips():
    return json.loads((HERE / "clips.json").read_text(encoding="utf-8"))


@st.cache_data
def audio(name):
    return (HERE / "audio" / f"{name}.wav").read_bytes()


def clean_name(text):
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r"^[^\w]+", "", text)[:40].strip()


def make_pages(rater, clips):
    """Same rater name always gives the same shuffled order, so they can resume."""
    rng = random.Random(rater.casefold())
    by_line = {}
    for clip in clips:
        by_line.setdefault(clip["line"], []).append(clip)
    pages = []
    for group in by_line.values():
        rng.shuffle(group)
        pages += [group[i:i + CLIPS_PER_PAGE] for i in range(0, len(group), CLIPS_PER_PAGE)]
    rng.shuffle(pages)
    return pages


def check_access():
    if st.session_state.get("allowed"):
        return
    given = st.query_params.get("code", "")
    if not given:
        given = st.text_input("Access code")
    if same(given, os.environ.get("TTS_ACCESS_CODE")):
        st.session_state.allowed = True
        return
    if given:
        st.error("That code is not right. Please open the full link you were sent.")
    st.stop()


def same(given, wanted):
    return bool(wanted) and hmac.compare_digest(given.strip().encode(), wanted.encode())


def results_page(total):
    st.title("Results")
    rows = store.load_rows()
    if st.button("Refresh"):
        st.rerun()
    if not rows:
        st.info("No scores yet.")
        return
    tables = store.summary(rows, total)
    for title, table in zip(store.TITLES, tables):
        st.subheader(title, anchor=False)
        st.dataframe(table, hide_index=True, width="stretch")
    st.caption(store.NOTE)
    try:
        store.write_excel(total)
    except OSError:
        st.warning("TTS_ratings.xlsx is open in Excel. Close it and refresh this page to update it.")
    else:
        st.download_button("Download Excel sheet", store.EXCEL.read_bytes(), "TTS_ratings.xlsx")
    with st.expander("Remove a rater, for example your own test"):
        names = {r["rater_key"]: r["rater"] for r in rows}
        key = st.selectbox("Rater", names, format_func=names.get, index=None)
        if st.button("Remove all scores of this rater", disabled=key is None):
            store.remove_rater(key, total)
            st.rerun()


def start_page(total):
    st.title("🎧 Voice rating")
    st.write(
        f"You will hear the original voice, then {total} short computer-made clips of it. "
        "Give each clip a score from **1 (very bad)** to **5 (excellent)**."
    )
    st.write(
        "Use headphones if you can. It takes about 20 to 25 minutes. Your scores are saved after "
        "every page, so you can stop and come back later with the same name."
    )
    with st.form("start"):
        name = clean_name(st.text_input("Your full name", max_chars=40))
        go = st.form_submit_button("Start", type="primary", width="stretch")
    if not go:
        return
    if len(name) < 2:
        st.error("Please enter your name.")
        return
    done = store.rated_clips(name)
    st.session_state.rater = name
    st.session_state.done = done
    st.session_state.returning = bool(done)
    st.rerun()


def rating_page(page, number, page_count, total):
    first = page[0]
    st.progress((number - 1) / page_count, text=f"Page {number} of {page_count}")
    if st.session_state.pop("returning", False):
        st.info(
            f"Welcome back, {st.session_state.rater}. Continuing where you stopped. "
            "If you have not rated before, someone else used this name: reload the page "
            "and enter your full name."
        )
    with st.container(key="original", gap="xsmall"):
        st.markdown("🎙️ **Original voice** (listen to this first)")
        st.audio(audio("original_voice"), format="audio/wav")
    st.markdown(f"These {len(page)} clips should all say:")
    st.subheader(first["text"], anchor=False)
    criteria = list(CRITERIA)
    if first["type"] in EMOTIONS:
        st.markdown(f"It should sound **{first['type']}**.")
    else:
        criteria.remove("emotion")

    st.caption("1 = very bad, 2 = bad, 3 = okay, 4 = good, 5 = excellent")

    with st.form(f"page_{number}", border=False):
        scores = {}
        # Widget keys end up in the page source, so they must not contain the model name.
        for i, clip in enumerate(page, 1):
            with st.container(border=True):
                st.markdown(f"#### Clip {i}")
                st.audio(audio(clip["id"]), format="audio/wav")
                scores[clip["id"]] = {
                    c: st.segmented_control(
                        f"**{CRITERIA[c][0]}**: {CRITERIA[c][1]}",
                        [1, 2, 3, 4, 5],
                        key=f"p{number}_{i}_{c}",
                        width="stretch",
                    )
                    for c in criteria
                }
        last = number == page_count
        submitted = st.form_submit_button(
            "Submit" if last else "Save and next", type="primary", width="stretch"
        )
    if not submitted:
        return
    missing = [
        f"Clip {i}: " + ", ".join(CRITERIA[c][0] for c in criteria if scores[clip["id"]][c] is None)
        for i, clip in enumerate(page, 1)
        if None in scores[clip["id"]].values()
    ]
    if missing:
        st.error("Please fill in the missing scores.\n\n" + "\n\n".join(missing))
        return
    try:
        store.save(
            st.session_state.rater, [{**clip, **scores[clip["id"]]} for clip in page], total
        )
    except (OSError, sqlite3.Error):
        st.error("Not saved yet. Your scores are still here, please press the button again.")
        return
    st.session_state.done.update(scores)
    st.rerun()

def connection_check():
    st.title("Connection check")
    try:
        url, key = st.secrets["sheet_url"].strip(), st.secrets["sheet_key"]
    except Exception:
        st.error("NOT CONNECTED: sheet_url or sheet_key is missing in Streamlit Secrets.")
        return
    st.write("This app is using the script link that ends with:")
    st.code(url[-20:])
    try:
        call_sheet("load", rater="Connection check")
        st.success("CONNECTED: the script answered and the key is correct.")
    except SheetError as e:
        st.error(f"NOT CONNECTED: {e}")
        return
    if st.button("Save one test row"):
        row = {"line": 1, "type": "test", "text": "test", "model": "TEST",
               "emotion_setting": "Off", "naturalness": 3, "similarity": 3,
               "pronunciation": 3, "clarity": 3, "id": "test"}
        try:
            call_sheet("save", rater="Test", total=51, ratings=[row])
            st.success("SAVED: now look for the Test row in the Ratings tab.")
        except SheetError as e:
            st.error(f"NOT SAVED: {e}")

def main():
    st.html(STYLE)
    if "check" in st.query_params:
        connection_check()
        return
    #check_access()
    if "rater" not in st.session_state:
        start_page(len(clips))
        return
    pages = make_pages(st.session_state.rater, clips)
    for number, page in enumerate(pages, 1):
        if any(clip["id"] not in st.session_state.done for clip in page):
            st.html(TO_TOP % number, unsafe_allow_javascript=True)
            rating_page(page, number, len(pages), len(clips))
            return
    st.success(f"All done. Thank you, {st.session_state.rater}! Your scores are saved.")


main()
