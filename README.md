# Video Player (Python)

A desktop video player built with Python and PySide6 (Qt). It is the Python counterpart of the HTML player.

## Run from source

    python -m pip install -r requirements.txt
    python main.py

You can also pass files on the command line: `python main.py movie.mp4`.

## Build the .exe (Windows)

1. Install Python 3.10 or newer from python.org, and tick "Add Python to PATH".
2. Double-click `build_exe.bat`, or run it from a terminal in this folder.
3. The finished program is `dist\VideoPlayer.exe`. It runs without Python installed.

The first build takes a few minutes and the file is roughly 80–150 MB, because Qt and its video codecs are bundled.

## Features

- Playlist with add files, add link, remove, clear, double-click to play
- Drag and drop video files onto the window
- Play/pause, seek (click or drag the bar), back/forward 10 s
- Volume, mute, playback speed 0.25×–2×
- Previous/next, auto-play next, repeat
- Fullscreen (double-click the video or press F)
- Screenshots saved as PNG
- Frame stepping with , and .
- Keyboard shortcuts: Space/K play-pause, J/L ±10 s, ←/→ ±5 s, ↑/↓ volume, M mute, F fullscreen, S screenshot, N/B next/previous, R repeat, [ ] speed, 0–9 jump to percentage, Esc exit fullscreen

## Limitations

- External .vtt subtitles are not supported (Qt's player does not load them from separate files). Subtitles embedded in the video file are shown when the codec supports them.
- Playing a web link requires the server to allow direct video streaming.
- Supported formats depend on the codecs in the bundled Qt. MP4 (H.264), WebM, and MKV usually work.
