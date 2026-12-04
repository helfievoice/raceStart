import re
from datetime import datetime, timedelta, time

import requests
import streamlit as st
import pandas as pd

# ---------- Step 1: get the playlist ID out of the link ----------
def get_playlist_id(link):
    link = link.strip()
    # Short share links (link.deezer.com/...) redirect to the full link, so follow them first
    if "link.deezer.com" in link or "deezer.page.link" in link:
        link = requests.get(link, allow_redirects=True, timeout=10).url
    match = re.search(r"playlist/(\d+)", link)
    return match.group(1) if match else None


# ---------- Step 2: ask Deezer for the songs ----------
@st.cache_data(ttl=600)
def fetch_tracks(playlist_id):
    url = f"https://api.deezer.com/playlist/{playlist_id}/tracks?limit=100"
    tracks = []
    while url:  # Deezer sends songs in pages of 100, so keep asking for the next page
        data = requests.get(url, timeout=10).json()
        if "error" in data:
            raise ValueError(data["error"].get("message", "Unknown Deezer error"))
        for t in data["data"]:
            tracks.append({
                "title": t["title"],
                "artist": t["artist"]["name"],
                "duration": t["duration"],  # in seconds
            })
        url = data.get("next")
    return tracks


# ---------- Step 3: the calculation ----------
def schedule(tracks, target_index, target_time, offset=0):
    # Songs before the chosen one, plus the seconds into the chosen song
    seconds_before = sum(t["duration"] for t in tracks[:target_index]) + offset
    current = target_time - timedelta(seconds=seconds_before)
    result = []
    for t in tracks:
        result.append((t, current))
        current = current + timedelta(seconds=t["duration"])
    return result


def mmss(seconds):
    return f"{seconds // 60}:{seconds % 60:02d}"


# ---------- Step 4: the web page ----------
st.set_page_config(page_title="Playlist Timer", page_icon="🎵")
st.title("🎵 Playlist Timer")
st.write("Paste a Deezer playlist link, pick a song and the exact time it should play.")

link = st.text_input("Deezer playlist link", placeholder="https://www.deezer.com/playlist/...")

if link:
    playlist_id = get_playlist_id(link)
    if not playlist_id:
        st.error("That doesn't look like a Deezer playlist link.")
        st.stop()

    try:
        tracks = fetch_tracks(playlist_id)
    except Exception as e:
        st.error(f"Couldn't load the playlist: {e}")
        st.stop()

    if not tracks:
        st.warning("This playlist is empty.")
        st.stop()

    labels = [f"{i + 1}. {t['artist']} – {t['title']} ({mmss(t['duration'])})"
              for i, t in enumerate(tracks)]
    target_index = st.selectbox("Which song?", range(len(tracks)),
                                format_func=lambda i: labels[i])

    col1, col2, col3 = st.columns(3)
    h = col1.number_input("Hour", 0, 23, 18)
    m = col2.number_input("Minute", 0, 59, 0)
    s = col3.number_input("Second", 0, 59, 0)

    song_length = tracks[target_index]["duration"]
    offset = st.number_input("How many seconds into the song?", 0, song_length - 1, 0)

    target_time = datetime.combine(datetime.today(), time(int(h), int(m), int(s)))
    plan = schedule(tracks, target_index, target_time, int(offset))

    start = plan[0][1]
    song_start = plan[target_index][1]
    st.success(f"▶️ Press play at **{start.strftime('%H:%M:%S')}**")
    st.write(f"Your song starts at {song_start.strftime('%H:%M:%S')}, "
             f"so at {target_time.strftime('%H:%M:%S')} it will be "
             f"{mmss(int(offset))} in.")
    if start.date() < target_time.date():
        st.caption("Note: that's the day before.")

        st.subheader("Timetable")
    table = pd.DataFrame([
        {"Start": when.strftime("%H:%M:%S"),
         "Song": f"{'⭐ ' if i == target_index else ''}{t['artist']} – {t['title']}",
         "Length": mmss(t["duration"])}
        for i, (t, when) in enumerate(plan)
    ])

    # Colour the row of the chosen song
    def highlight(row):
        if row.name == target_index:
            return ["background-color: #ffe08a; color: black; font-weight: bold"] * len(row)
        return [""] * len(row)

    st.dataframe(table.style.apply(highlight, axis=1), hide_index=True)

    st.info("Turn off shuffle and crossfade, and use an ad-free account, "
            "or the timing will drift. All times are calculated from the song "
            "lengths provided by Deezer and are for guidance only. No liability "
            "is accepted for the accuracy of the timings or for any consequences "
            "of their use.")
