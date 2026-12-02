import asyncio
import numpy as np
import sounddevice as sd
import http.server
import socketserver
import threading
import io
import wave
import csv
import os
import datetime
from shazamio import Shazam

# Audio Recording Configuration
SHAZAM_RATE = 16000
HARDWARE_RATE = 48000  # Change to 44100 if your USB mic prefers 44.1k
RECORD_SECONDS = 7
PORT = 8000
CSV_FILE = "music_history.csv"

# Global variable to avoid duplicate logging if a song is sampled twice in a row
last_identified_song = ""

def get_last_three_songs():
    ""q"Reads the CSV log file and extracts the 3 most recently added tracks."""
    if not os.path.exists(CSV_FILE):
        return []
    
    try:
        with open(CSV_FILE, mode='r', encoding='utf-8') as f:
            reader = list(csv.reader(f))
            # Exclude header row if file only contains headers
            if len(reader) <= 1:
                return []
            
            # Extract up to the last 4 data rows
            data_rows = reader[1:]
            last_three = data_rows[-4:]
            # Reverse them so the most recent is at the top of the history list
            last_three.reverse()
            # Remove the song currently being played
            del last_three[0]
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

def generate_html(title="Waiting...", artist="Play some music!", image_url=None):
    # 1. Main Cover Image Setup
    if not image_url:
        image_html = '''
        <svg viewBox="0 0 24 24" class="vinyl">
            <circle cx="12" cy="12" r="10" fill="#333"/>
            <circle cx="12" cy="12" r="4" fill="#121212"/>
            <circle cx="12" cy="12" r="1" fill="#fff"/>
        </svg>
        '''
    else:
        image_html = f"<img src='{image_url}' class='album-art'>"

    # 2. Build the History list blocks dynamically
    history_entries = get_last_three_songs()
    history_html = ""
    
    if history_entries:
        history_html += '<div class="history-panel"><h3>Recently Played</h3>'
        for row in history_entries:
            # row format: [Timestamp, Song Title, Artist]
            history_html += f'<div class="history-item"><span class="h-title">{row[1]}</span> - <span class="h-artist">{row[2]}</span></div>'
        history_html += '</div>'

    # 3. Output entire unified string
    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta http-equiv="refresh" content="3">
        <style>
            body {{
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
                background-color: #0b0b0a;
                color: #ffffff;
                margin: 0;
                display: flex;
                justify-content: center;
                align-items: center;
                height: 100vh;
                overflow: hidden;
            }}
            .container {{
                text-align: center;
                max-width: 800px;
                padding: 20px;
            }}
            .album-art, .vinyl {{
                width: 300px;
                height: 300px;
                border-radius: 20px;
                box-shadow: 0 20px 40px rgba(0,0,0,0.8);
                margin-bottom: 25px;
            }}
            .vinyl {{
                animation: spin 20s linear infinite;
            }}
            @keyframes spin {{ 100% {{ transform: rotate(360deg); }} }}
            h1 {{
                font-size: 3rem;
                font-weight: 800;
                margin: 0 0 10px 0;
                letter-spacing: -1px;
                line-height: 1.1;
            }}
            p {{
                font-size: 1.8rem;
                color: #a0a0a0;
                margin: 0 0 25px 0;
                font-weight: 400;
            }}
            .history-panel {{
                background: rgba(255, 255, 255, 0.04);
                border: 1px solid rgba(255, 255, 255, 0.08);
                padding: 20px;
                border-radius: 15px;
                margin-top: 15px;
                text-align: left;
                display: inline-block;
                min-width: 450px;
            }}
            .history-panel h3 {{
                margin: 0 0 12px 0;
                color: #666;
                font-size: 0.9rem;
                text-transform: uppercase;
                letter-spacing: 1.5px;
            }}
            .history-item {{
                font-size: 1.1rem;
                margin-bottom: 8px;
                color: #888;
                white-space: nowrap;
                overflow: hidden;
                text-overflow: ellipsis;
            }}
            .history-item:last-child {{
                margin-bottom: 0;
            }}
            .h-title {{
                color: #ddd;
                font-weight: 500;
            }}
            .h-artist {{
                color: #999;
            }}
            .status-bar {{
                margin-top: 25px;
                font-size: 0.85rem;
                color: #333;
                text-transform: uppercase;
                letter-spacing: 2px;
            }}
        </style>
    </head>
    <body>
        <div class="container">
            {image_html}
            <h1>{title}</h1>
            <p>{artist}</p>
            {history_html}
            <div class="status-bar">Ambient Listening Node Active</div>
        </div>
    </body>
    </html>
    """
    with open("index.html", "w") as f:
        f.write(html_content)

def start_web_server():
    Handler = http.server.SimpleHTTPRequestHandler
    Handler.log_message = lambda a, b, c, d, e: None
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("", PORT), Handler) as httpd:
        httpd.serve_forever()

async def identify_audio():
    shazam = Shazam()
    generate_html("System Active", "Play a song to begin...")
    
    while True:
        audio_data = sd.rec(int(RECORD_SECONDS * HARDWARE_RATE), samplerate=HARDWARE_RATE, channels=1, dtype='int16')
        sd.wait()
        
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
                track_info = out['track']
                title = track_info.get('title', 'Unknown Title')
                artist = track_info.get('subtitle', 'Unknown Artist')
                cover = track_info.get('images', {}).get('coverart', None)
                
                # 1. Log to database file first
                save_to_csv(title, artist)
                # 2. Refresh UI (it will automatically read the updated log)
                generate_html(title, artist, cover)
            else:
                # If no match this round, re-render current state to keep history present
                pass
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
