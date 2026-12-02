import asyncio
import numpy as np
import sounddevice as sd
import http.server
import html
import socketserver
import threading
import io
import wave
import csv
import os
import datetime
from shazamio import Shazam
from collections import deque

# Audio Recording Configuration
SHAZAM_RATE = 16000
HARDWARE_RATE = 48000  # Change to 44100 if your USB mic prefers 44.1k
RECORD_SECONDS = 7
PORT = 8000
CSV_FILE = "/home/pi/now_playing/music_history.csv"
MAX_IDLE_MISSES = 12  # ~15 seconds per cycle -> 12 misses = ~3 minutes
SILENCE_THRESHOLD = 700  # Ambient noise ~300, quiet music ~2000

# Global variable to avoid duplicate logging if a song is sampled twice in a row
last_identified_song = ""

def get_last_three_songs(playing):
    """Reads the CSV log file and extracts the 3 most recently added tracks."""
    if not os.path.exists(CSV_FILE):
        return []
    
    try:
        with open(CSV_FILE, mode='r', encoding='utf-8') as f:
            reader = list(csv.reader(f))
            # Exclude header row if file only contains headers
            if len(reader) <= 1:
                return []
            
            # Extract up to the last 4 data rows
            # Filter out any empty rows to prevent a possible error in generate_html()
            data_rows = [row for row in reader[1:] if len(row) >= 3]
            last_three = data_rows[-4:]
            # Reverse them so the most recent is at the top of the history list
            last_three.reverse()
            # Remove the song currently being played or 4th song in list if nothing is playing
            # This will properly show the last three songs that were played after a service restart and before another song is detected
            if playing and last_three:
                del last_three[0]
            elif len(last_three) >= 4:
                del last_three[3]
            return last_three
    except Exception as e:
        print(f"Error reading history for HTML: {e}")
        return []

def save_to_csv(title, artist):
    global last_identified_song
    current_song_key = f"{title} - {artist}"
    
    if current_song_key == last_identified_song:
        return
        
    last_identified_song = current_song_key

    # Check currently playing song against the last logged song before adding it to the log.
    # This fixes a bug where the same song is logged twice if the service is restarted while a song is playing.
    last_logged_song_key = None
    if os.path.exists(CSV_FILE):
        with open(CSV_FILE, "r", encoding="utf-8") as f:
            reader = csv.reader(f)
            rows=deque(reader, maxlen=1)
            # Ensure that our row has at least three values and that it's not the header row
            if rows and len(rows[0]) >= 3 and rows[0][0] != "Timestamp":
                last_logged_song_key = f"{rows[0][1]} - {rows[0][2]}"

    if current_song_key == last_logged_song_key:
        return
        
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    file_exists = os.path.isfile(CSV_FILE)
    
    try:
        with open(CSV_FILE, mode='a', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            if not file_exists:
                writer.writerow(["Timestamp", "Song Title", "Artist"])
            writer.writerow([timestamp, title, artist])
            print(f" Saved to log: {title} by {artist}")
    except Exception as e:
        print(f"Error saving to CSV: {e}")

def generate_html(title="Waiting...", artist="Play some music!", image_url=None, playing=False):
    # 1. Main Cover & Ambient Background Setup
    if not image_url:
        # Minimalist vector placeholder with subtle animation classes
        image_html = '''
        <div class="vinyl-wrapper">
            <svg viewBox="0 0 24 24" class="vinyl">
                <circle cx="12" cy="12" r="10" fill="#1a1a1a" stroke="#333" stroke-width="0.2"/>
                <circle cx="12" cy="12" r="7" fill="none" stroke="#262626" stroke-width="0.5" stroke-dasharray="1,1"/>
                <circle cx="12" cy="12" r="4" fill="#0b0b0a"/>
                <circle cx="12" cy="12" r="1" fill="#1db954"/>
            </svg>
            <div class="pulse-glow"></div>
        </div>
        '''
        bg_html = '<div class="ambient-bg fallback-bg"></div>'
    else:
        image_html = f"<img src='{image_url}' class='album-art'>"
        bg_html = f"<div class='ambient-bg' style='background-image: url(\"{image_url}\");'></div>"

    # 2. Build the History list blocks dynamically (incorporating your slice update!)
    history_entries = get_last_three_songs(playing)
    history_html = ""
    
    if history_entries:
        history_html += '<div class="history-panel"><div class="history-header">RECENTLY PLAYED</div>'
        for row in history_entries:
            # row format: [Timestamp, Song Title, Artist]
            history_html += f"""
            <div class="history-item">
                <div class="history-meta">
                    <span class="h-title">{html.escape(row[1])}</span>
                    <span class="h-artist">{html.escape(row[2])}</span>
                </div>
            </div>
            """
        history_html += '</div>'

    # 3. Output the entire unified UI code structure
    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <meta http-equiv="refresh" content="3">
        <style>
            body {{
                font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "Segoe UI", Roboto, sans-serif;
                background-color: #050505;
                color: #ffffff;
                margin: 0;
                display: flex;
                justify-content: center;
                align-items: center;
                height: 100vh;
                width: 100vw;
                overflow: hidden;
                position: relative;
            }}
            
            /* Immersive Ambient Blur Layer */
            .ambient-bg {{
                position: absolute;
                top: -10%; left: -10%; right: -10%; bottom: -10%;
                background-size: cover;
                background-position: center;
                filter: blur(80px) brightness(0.35) saturate(1.4);
                z-index: 1;
                transition: background-image 1s ease-in-out;
            }}
            .fallback-bg {{
                background: radial-gradient(circle, #1c1a24 0%, #050505 100%);
            }}
            
            /* Main Content Container Layer */
            .main-layout {{
                position: relative;
                z-index: 2;
                display: flex;
                flex-direction: column;
                align-items: center;
                justify-content: center;
                width: 100%;
                max-width: 900px;
                padding: 20px;
                box-sizing: border-box;
            }}
            
            /* Glassmorphic Media Engine Card */
            .player-card {{
                background: rgba(255, 255, 255, 0.03);
                backdrop-filter: blur(30px);
                -webkit-backdrop-filter: blur(30px);
                border: 1px solid rgba(255, 255, 255, 0.08);
                padding: 50px 60px;
                border-radius: 32px;
                box-shadow: 0 30px 60px rgba(0,0,0,0.6), inset 0 1px 0 rgba(255,255,255,0.1);
                text-align: center;
                width: 100%;
                box-sizing: border-box;
            }}
            
            /* Graphics Components */
            .album-art, .vinyl-wrapper {{
                width: 320px;
                height: 320px;
                border-radius: 24px;
                box-shadow: 0 25px 50px rgba(0,0,0,0.8);
                margin: 0 auto 35px auto;
                position: relative;
            }}
            .album-art {{
                object-fit: cover;
                transition: transform 0.4s cubic-bezier(0.16, 1, 0.3, 1);
            }}
            .vinyl-wrapper {{
                display: flex;
                align-items: center;
                justify-content: center;
            }}
            .vinyl {{
                width: 100%;
                height: 100%;
                animation: spin 25s linear infinite;
                z-index: 3;
            }}
            @keyframes spin {{ 100% {{ transform: rotate(360deg); }} }}
            
            /* Ambient Pulse Animation for Listening mode */
            .pulse-glow {{
                position: absolute;
                width: 90%; height: 90%;
                background: rgba(29, 185, 84, 0.15);
                border-radius: 50%;
                z-index: 2;
                animation: pulse 2.5s ease-out infinite;
            }}
            @keyframes pulse {{
                0% {{ transform: scale(0.9); opacity: 0.2; }}
                50% {{ transform: scale(1.1); opacity: 0.6; filter: blur(10px); }}
                100% {{ transform: scale(1.3); opacity: 0; }}
            }}
            
            /* Active Song Typography */
            h1 {{
                font-size: 3.2rem;
                font-weight: 800;
                margin: 0 0 12px 0;
                letter-spacing: -1.5px;
                line-height: 1.15;
                color: #ffffff;
                text-shadow: 0 4px 12px rgba(0,0,0,0.3);
            }}
            .artist-subtitle {{
                font-size: 1.8rem;
                color: rgba(255, 255, 255, 0.65);
                margin: 0 0 40px 0;
                font-weight: 400;
                letter-spacing: -0.5px;
            }}
            
            /* Elegant History Elements Layout */
            .history-panel {{
                border-top: 1px solid rgba(255, 255, 255, 0.1);
                padding-top: 30px;
                margin-top: 10px;
                text-align: left;
                width: 100%;
            }}
            .history-header {{
                margin: 0 0 18px 0;
                color: rgba(255, 255, 255, 0.3);
                font-size: 0.85rem;
                font-weight: 700;
                letter-spacing: 2px;
            }}
            .history-item {{
                display: flex;
                align-items: center;
                padding: 10px 14px;
                border-radius: 12px;
                margin-bottom: 6px;
                background: rgba(255, 255, 255, 0.01);
                transition: background 0.2s ease;
            }}
            .history-item:hover {{
                background: rgba(255, 255, 255, 0.04);
            }}
            .history-item:last-child {{
                margin-bottom: 0;
            }}
            .history-meta {{
                display: flex;
                justify-content: space-between;
                width: 100%;
                font-size: 1.15rem;
                white-space: nowrap;
                overflow: hidden;
            }}
            .h-title {{
                color: rgba(255, 255, 255, 0.9);
                font-weight: 600;
                text-overflow: ellipsis;
                overflow: hidden;
                padding-right: 20px;
            }}
            .h-artist {{
                color: rgba(255, 255, 255, 0.45);
                font-weight: 400;
                text-align: right;
            }}
            
            /* Status Identifier Bar */
            .status-bar {{
                position: absolute;
                bottom: 25px;
                font-size: 0.75rem;
                color: rgba(255, 255, 255, 0.2);
                text-transform: uppercase;
                letter-spacing: 3px;
                font-weight: 500;
            }}
        </style>
    </head>
    <body>
        {bg_html}
        <div class="main-layout">
            <div class="player-card">
                {image_html}
                <h1>{html.escape(title)}</h1>
                <div class="artist-subtitle">{html.escape(artist)}</div>
                {history_html}
            </div>
            <div class="status-bar">Ambient Acoustic Node Active</div>
        </div>
    </body>
    </html>
    """
    with open("index.html", "w", encoding="UTF-8") as f:
        f.write(html_content)

def start_web_server():
    Handler = http.server.SimpleHTTPRequestHandler
    Handler.log_message = lambda a, b, c, d, e: None
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("", PORT), Handler) as httpd:
        httpd.serve_forever()

async def identify_audio():
    shazam = Shazam()
    generate_html("System Active", "Play a song to begin...", None, False)
    
    consecutive_misses = 0
    is_currently_playing = False
    
    while True:
        audio_data = sd.rec(int(RECORD_SECONDS * HARDWARE_RATE), samplerate=HARDWARE_RATE, channels=1, dtype='int16')
        sd.wait()
        
        # Calculate RMS volume (cast to float64 first to avoid int16 overflow)
        rms_volume = np.sqrt(np.mean(audio_data.astype(np.float64) ** 2))
        print(f"RMS Volume: {rms_volume}");
        if rms_volume < SILENCE_THRESHOLD:
            if is_currently_playing:
                consecutive_misses += 1
                if consecutive_misses >= MAX_IDLE_MISSES:
                    is_currently_playing = False
                    consecutive_misses = 0
                    generate_html("Waiting...", "Play some music!", None, False)
            await asyncio.sleep(8)
            continue
            
        num_samples = int(len(audio_data) * SHAZAM_RATE / HARDWARE_RATE)
        audio_flattened = audio_data.flatten()
        resampled_audio = np.interp(
            np.linspace(0, len(audio_flattened), num_samples, endpoint=False),
            np.arange(len(audio_flattened)),
            audio_flattened
        ).astype(np.int16)
        
        wav_buffer = io.BytesIO()
        with wave.open(wav_buffer, 'wb') as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(SHAZAM_RATE)
            wf.writeframes(resampled_audio.tobytes())
        
        virtual_wav_bytes = wav_buffer.getvalue()
        
        try:
            out = await shazam.recognize(virtual_wav_bytes)
            if out.get('track'):
                consecutive_misses = 0
                is_currently_playing = True

                track_info = out['track']
                title = track_info.get('title', 'Unknown Title')
                artist = track_info.get('subtitle', 'Unknown Artist')
                cover = track_info.get('images', {}).get('coverart', None)
                
                # 1. Log to database file first
                save_to_csv(title, artist)
                # 2. Refresh UI (it will automatically read the updated log)
                generate_html(title, artist, cover, True)
            else:
                if is_currently_playing:
                    consecutive_misses += 1
                    if consecutive_misses >= MAX_IDLE_MISSES:
                        is_currently_playing = False
                        consecutive_misses = 0
                        generate_html("Waiting...", "Play some music!", None, False)
        except Exception as e:
            print(f"Network error updating dashboard: {e}")
            
        await asyncio.sleep(8)

if __name__ == "__main__":
    server_thread = threading.Thread(target=start_web_server, daemon=True)
    server_thread.start()
    
    try:
        asyncio.run(identify_audio())
    except KeyboardInterrupt:
        print("\nExiting Dashboard.")

