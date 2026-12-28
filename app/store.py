"""Scores live in results/ratings.db. TTS_ratings.xlsx is rewritten from it after every save."""
import os
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font

RESULTS = Path(os.environ.get("TTS_RESULTS", Path(__file__).parent.parent / "results"))
DB = RESULTS / "ratings.db"
EXCEL = RESULTS / "TTS_ratings.xlsx"
CORE = ["naturalness", "similarity", "pronunciation", "clarity"]
SCORES = CORE + ["emotion"]
FIELDS = ["time", "rater", "line", "type", "text", "model", "emotion_setting", *SCORES, "clip"]
HEADERS = ["Time", "Rater", "Sentence no.", "Type", "Sentence", "Model", "Emotion setting",
           "Naturalness", "Similarity", "Pronunciation", "Clarity", "Emotion", "Clip"]
_lock = threading.Lock()


def _connect():
    RESULTS.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB, timeout=20)
    db.row_factory = sqlite3.Row
    db.execute(
        "CREATE TABLE IF NOT EXISTS ratings (rater_key TEXT, "
        + ", ".join(FIELDS) + ", PRIMARY KEY (rater_key, clip))"
    )
    return db


def load_rows():
    db = _connect()
    try:
        return [dict(r) for r in db.execute("SELECT * FROM ratings ORDER BY rowid")]
    finally:
        db.close()


def rated_clips(rater):
    return {r["clip"] for r in load_rows() if r["rater_key"] == rater.casefold()}


def save(rater, ratings, total):
    """Saving a clip again replaces that rater's earlier scores for it."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    values = [
        [rater.casefold(), now, rater, int(r["line"]), r["type"], r["text"], r["model"],
         r["emotion_setting"], *(r.get(s) for s in SCORES), r["id"]]
        for r in ratings
    ]
    db = _connect()
    try:
        with db:
            db.executemany(
                f"INSERT OR REPLACE INTO ratings VALUES ({','.join('?' * (len(FIELDS) + 1))})", values
            )
    finally:
        db.close()
    try:
        write_excel(total)
    except OSError:
        pass  # The file is open in Excel. The scores are safe, and the next save rewrites it.


def remove_rater(rater_key, total):
    db = _connect()
    try:
        with db:
            db.execute("DELETE FROM ratings WHERE rater_key = ?", (rater_key,))
    finally:
        db.close()
    try:
        write_excel(total)
    except OSError:
        pass


def _mean(values):
    values = [v for v in values if v is not None]
    return round(sum(values) / len(values), 2) if values else None


def _overall(rows):
    return _mean([r[s] for r in rows for s in CORE])


def summary(rows, total):
    """Returns four tables, each a list of dicts."""
    normal = [r for r in rows if r["emotion_setting"] == "Off"]
    by_model = {m: [r for r in normal if r["model"] == m] for m in dict.fromkeys(r["model"] for r in rows)}
    models = sorted(by_model, key=lambda m: -(_overall(by_model[m]) or 0))
    performance = [
        {"Rank": i, "Model": m, "Overall": _overall(by_model[m]),
         **{s.capitalize(): _mean([r[s] for r in by_model[m]]) for s in SCORES},
         "Raters": len({r["rater_key"] for r in by_model[m]}), "Clips rated": len(by_model[m])}
        for i, m in enumerate(models, 1)
    ]
    emotion = []
    for m in models:
        for setting in ("Off", "On"):
            part = [r for r in rows if r["model"] == m and r["emotion_setting"] == setting
                    and r["emotion"] is not None]
            if part:
                emotion.append({"Model": m, "Emotion setting": setting, "Overall": _overall(part),
                                "Emotion": _mean([r["emotion"] for r in part]), "Clips rated": len(part)})
    types = dict.fromkeys(r["type"] for r in sorted(normal, key=lambda r: r["line"]))
    by_type = [
        {"Type": t, **{m: _overall([r for r in by_model[m] if r["type"] == t]) for m in models}}
        for t in types
    ]
    raters = []
    for key in dict.fromkeys(r["rater_key"] for r in rows):
        mine = [r for r in rows if r["rater_key"] == key]
        raters.append({"Name": mine[0]["rater"], "Clips rated": len(mine), "Out of": total,
                       "Finished": "Yes" if len(mine) >= total else "No"})
    return performance, emotion, by_type, raters


TITLES = [
    "Overall performance (1 to 5, best model first)",
    "Emotion setting off or on (happy, sad and angry sentences only)",
    "Overall score by sentence type",
    "Raters",
]
NOTE = ("Overall is the average of naturalness, similarity, pronunciation and clarity. Emotion is "
        "separate because only the happy, sad and angry sentences have it.")


def write_excel(total):
    with _lock:
        rows = load_rows()
        book = Workbook()
        sheet = book.active
        sheet.title = "Summary"
        bold = Font(bold=True)
        for title, table in zip(TITLES, summary(rows, total)):
            sheet.append([title])
            sheet.cell(sheet.max_row, 1).font = Font(bold=True, size=13)
            if table:
                sheet.append(list(table[0]))
                for cell in sheet[sheet.max_row]:
                    cell.font = bold
                for row in table:
                    sheet.append(list(row.values()))
            sheet.append([" "])
        sheet.append([NOTE])
        for letter, width in zip("ABCDEFGHIJ", [22, 22, 20, 20, 20, 15, 12, 12, 10, 12]):
            sheet.column_dimensions[letter].width = width
        data = book.create_sheet("Ratings")
        data.append(HEADERS)
        for cell in data[1]:
            cell.font = bold
        for r in rows:
            data.append([r[f] for f in FIELDS])
            for cell in data[data.max_row]:
                if cell.data_type == "f":  # never let typed text become a formula
                    cell.data_type = "s"
        data.freeze_panes = "A2"
        for letter, width in zip("ABCDEFGHIJKLM", [19, 20, 12, 12, 50, 20, 15, 12, 11, 13, 9, 9, 28]):
            data.column_dimensions[letter].width = width
        temp = EXCEL.with_suffix(".tmp")
        book.save(temp)
        os.replace(temp, EXCEL)
