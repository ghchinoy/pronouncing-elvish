#!/usr/bin/env python3
"""
generate_report.py

Generates a beautiful, self-contained HTML review report (audio_outputs/report.html)
for the Elvish workbook phrases (and/or custom phrases), synthesizing audio files
into the audio_outputs/ folder. This is designed for SME (Subject Matter Expert)
review and visual/auditory validation of the G2P engine.
"""

import html
import os
import re
import subprocess
import sys
from datetime import datetime

# Make sure we can import pronounce
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from pronounce import __version__, process_word
except ImportError as e:
    sys.stderr.write(f"Error: Could not import pronounce module: {e}\n")
    sys.exit(1)

# Default workbook phrases
WORKBOOK_EXAMPLES = [
    {
        "id": "phrase-1",
        "title": "Phrase 1: Frodo's Greeting (Quenya)",
        "phrase": "Elen síla lúmenn’ omentielvo",
        "expected_ipa": "ˈɛlɛn ˈsiːla ˈluːmɛnn ɔmɛntiˈɛlvɔ",
        "voice": "af_bella",
    },
    {
        "id": "phrase-2",
        "title": "Phrase 2: Galadriel's Farewell (Quenya)",
        "phrase": "Namárië",
        "expected_ipa": "naˈmaːɹiɛ",
        "voice": "af_sarah",
    },
    {
        "id": "phrase-3",
        "title": "Phrase 3: Gandalf's Moria Command (Sindarin)",
        "phrase": "Lasto beth lammen",
        "expected_ipa": "ˈlastɔ ˈbɛθ ˈlammɛn",
        "voice": "am_adam",
    },
    {
        "id": "phrase-4",
        "title": "Phrase 4: Battle Cry of Húrin (Quenya)",
        "phrase": "Aurë entuluva",
        "expected_ipa": "ˈaʊɹɛ ɛnˈtuluva",
        "voice": "am_michael",
    },
    {
        "id": "phrase-5",
        "title": "Phrase 5: Hymn to Varda (Sindarin)",
        "phrase": "A Elbereth Gilthoniel",
        "expected_ipa": "ˈa ɛlˈbɛɹɛθ ɡilˈθɔniɛl",
        "voice": "af_nicole",
    },
]


def sanitize_filename(text: str) -> str:
    """Helper to create a clean, safe filename from word/phrase."""
    words = text.split()
    last_word = words[-1] if words else "elvish"
    return re.sub(r"[^\w]", "", last_word.lower())


def main(output_dir: str = "audio_outputs") -> None:
    print("\033[1;36mElvish Pronunciation Report Generator\033[0m")

    os.makedirs(output_dir, exist_ok=True)

    kokoro_cli_path = os.environ.get(
        "KOKORO_CLI_PATH",
        os.path.expanduser("~/projects/kokoro-rs/target/release/kokoro-cli"),
    )
    if not os.path.exists(kokoro_cli_path):
        print(
            f"\033[31mError: Compiled kokoro-cli not found at {kokoro_cli_path}\033[0m"
        )
        print("Please build kokoro-rs first.")
        sys.exit(1)

    print(f"Synthesis engine found: {kokoro_cli_path}")
    print(f"Generating audio outputs to: {output_dir}/\n")

    report_items = []

    for idx, item in enumerate(WORKBOOK_EXAMPLES, 1):
        phrase = item["phrase"]
        expected_ipa = item["expected_ipa"]
        voice = item["voice"]
        title = item["title"]

        print(f"[{idx}/5] Processing: '{phrase}' using voice: '{voice}'...")

        # Analyze using process_word
        words = phrase.split()
        translated_words = []
        syllable_displays = []

        for w in words:
            ipa, syll_disp = process_word(w)
            if ipa:
                translated_words.append(ipa)
            if syll_disp:
                syllable_displays.append(syll_disp)

        actual_ipa = " ".join(translated_words)
        syllables_string = "  ".join(syllable_displays)

        # Generate the audio file
        safe_name = sanitize_filename(phrase)
        audio_file_name = f"{safe_name}_pronounce.wav"
        audio_filepath = os.path.join(output_dir, audio_file_name)

        cmd = [
            kokoro_cli_path,
            "speak",
            "--phonemes",
            "--voice",
            voice,
            "--out",
            audio_filepath,
            "--",
            actual_ipa,
        ]

        res = subprocess.run(
            cmd, check=False, capture_output=True, text=True, timeout=45
        )
        if res.returncode != 0:
            print(
                f"\033[31mWarning: Failed to generate audio for '{phrase}': {res.stderr}\033[0m"
            )
            status = "failed"
        else:
            status = "success"

        # Determine mismatch
        mismatch = expected_ipa != actual_ipa

        report_items.append(
            {
                "title": title,
                "phrase": phrase,
                "syllables": syllables_string,
                "expected_ipa": expected_ipa,
                "actual_ipa": actual_ipa,
                "mismatch": mismatch,
                "voice": voice,
                "audio_url": audio_file_name,
                "status": status,
            }
        )

    # Build HTML Content
    html_template = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Elvish Pronunciation SME Review Report</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Cinzel:wght@500;700&family=Lora:ital,wght@0,400;0,600;1,400&family=JetBrains+Mono:wght@400;500&display=swap');
        
        h1, h2, h3 {{
            font-family: 'Cinzel', serif;
        }}
        body {{
            font-family: 'Lora', serif;
            background-color: #0f172a; /* Slate 900 */
        }}
        .font-mono {{
            font-family: 'JetBrains Mono', monospace;
        }}
    </style>
</head>
<body class="text-slate-100 min-h-screen">

    <!-- Header Section -->
    <header class="border-b border-emerald-900/50 bg-slate-950/70 py-10 px-6 backdrop-blur-md sticky top-0 z-50">
        <div class="max-w-6xl mx-auto flex flex-col md:flex-row justify-between items-center gap-6">
            <div>
                <span class="text-xs uppercase tracking-widest text-emerald-400 font-semibold">Alignment & Review</span>
                <h1 class="text-3xl md:text-4xl font-bold mt-1 text-emerald-100 tracking-wide">Mithlond Elvish G2P Report</h1>
                <p class="text-sm text-slate-400 mt-2 max-w-xl">
                    SME (Subject Matter Expert) review sheet checking alignment of actual computed IPA phonemes against reference workbook targets with synthesized Kokoro-rs audio.
                </p>
            </div>
            <div class="flex flex-col items-end gap-2 bg-slate-900/80 border border-emerald-800/40 p-4 rounded-lg text-right text-xs text-slate-400 font-mono shadow-lg">
                <div>Generated: <span class="text-emerald-300 font-semibold">{date_str}</span></div>
                <div>G2P Engine: <span class="text-emerald-300 font-semibold">v{engine_version}</span></div>
                <div>Syllabifier: <span class="text-emerald-300 font-semibold">Arda Linguistic Parser</span></div>
            </div>
        </div>
    </header>

    <!-- Main Content Container -->
    <main class="max-w-6xl mx-auto px-6 py-12">
        <div class="space-y-12">
            {cards_html}
        </div>
    </main>

    <!-- Footer -->
    <footer class="border-t border-emerald-950/60 bg-slate-950/80 py-8 px-6 text-center text-xs text-slate-500 font-mono">
        <div class="max-w-6xl mx-auto">
            <p>Mithlond Elvish Speech Synthesis Project &copy; {year_str}. All rights reserved.</p>
            <p class="mt-1">Designed for high-fidelity offline SME auditory reviews.</p>
        </div>
    </footer>

</body>
</html>
"""

    cards_html = ""
    for entry in report_items:
        # Check alignment badge
        if entry["status"] == "failed":
            badge = '<span class="px-2.5 py-1 text-xs font-semibold rounded bg-red-950/80 border border-red-800 text-red-400">Synthesis Failed</span>'
        elif entry["mismatch"]:
            badge = '<span class="px-2.5 py-1 text-xs font-semibold rounded bg-amber-950/80 border border-amber-800 text-amber-400">IPA Differences</span>'
        else:
            badge = '<span class="px-2.5 py-1 text-xs font-semibold rounded bg-emerald-950/80 border border-emerald-800 text-emerald-400">Aligned</span>'

        # Highlight actual vs expected IPA
        mismatch_class = "text-amber-400" if entry["mismatch"] else "text-emerald-400"
        esc_title = html.escape(str(entry["title"]))
        esc_phrase = html.escape(str(entry["phrase"]))
        esc_syllables = html.escape(str(entry["syllables"]))
        esc_expected_ipa = html.escape(str(entry["expected_ipa"]))
        esc_actual_ipa = html.escape(str(entry["actual_ipa"]))
        esc_audio_url = html.escape(str(entry["audio_url"]), quote=True)
        esc_voice = html.escape(str(entry["voice"]))

        cards_html += f"""
            <div class="bg-slate-950/40 border border-slate-800/80 rounded-2xl p-6 md:p-8 flex flex-col lg:flex-row justify-between gap-8 hover:border-emerald-900/60 transition-colors shadow-2xl relative">
                <!-- Left Section: Details -->
                <div class="flex-1 space-y-6">
                    <div class="flex flex-wrap items-center justify-between gap-4">
                        <h2 class="text-lg md:text-xl font-bold text-slate-200 tracking-wide">{esc_title}</h2>
                        {badge}
                    </div>
                    
                    <!-- Text and Syllables -->
                    <div class="grid grid-cols-1 md:grid-cols-2 gap-6 bg-slate-900/40 p-4 rounded-xl border border-slate-800/40">
                        <div>
                            <span class="text-xs text-slate-500 uppercase tracking-widest font-mono block">Input Phrase</span>
                            <span class="text-xl md:text-2xl font-semibold text-emerald-100 italic mt-1 block">"{esc_phrase}"</span>
                        </div>
                        <div>
                            <span class="text-xs text-slate-500 uppercase tracking-widest font-mono block">Syllable Breakdown</span>
                            <span class="text-lg md:text-xl font-medium text-slate-300 font-mono tracking-wide mt-1 block">{esc_syllables}</span>
                        </div>
                    </div>

                    <!-- Side-by-Side IPA Comparison -->
                    <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
                        <div class="p-4 bg-slate-900/20 border border-slate-800/60 rounded-xl">
                            <span class="text-xs text-slate-500 uppercase tracking-widest font-mono block">Expected IPA (Workbook)</span>
                            <span class="text-base md:text-lg font-mono text-slate-300 mt-1 block select-all">{esc_expected_ipa}</span>
                        </div>
                        <div class="p-4 bg-slate-900/30 border border-emerald-900/20 rounded-xl">
                            <span class="text-xs text-slate-500 uppercase tracking-widest font-mono block">Actual Computed IPA</span>
                            <span class="text-base md:text-lg font-mono {mismatch_class} mt-1 block font-semibold select-all">{esc_actual_ipa}</span>
                        </div>
                    </div>
                </div>

                <!-- Right Section: Audio Player -->
                <div class="w-full lg:w-80 flex flex-col justify-center items-center gap-4 bg-slate-900/30 border border-slate-800/60 rounded-xl p-6 shadow-inner">
                    <span class="text-xs text-slate-500 uppercase tracking-widest font-mono">Audio Player</span>
                    <audio class="w-full mt-2" controls src="{esc_audio_url}"></audio>
                    <div class="flex items-center gap-2 mt-4 text-xs font-mono text-slate-400 bg-slate-950/60 px-3 py-1.5 rounded-full border border-slate-800/60">
                        <span>Voice:</span>
                        <span class="text-emerald-400 font-semibold">{esc_voice}</span>
                    </div>
                </div>
            </div>
        """

    date_str = datetime.now().strftime("%B %d, %Y")
    year_str = datetime.now().strftime("%Y")

    html_content = html_template.format(
        date_str=date_str,
        year_str=year_str,
        engine_version=html.escape(__version__),
        cards_html=cards_html,
    )

    report_path = os.path.join(output_dir, "report.html")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(html_content)

    print(
        f"\n\033[32mSuccess! Static HTML review page written to: {report_path}\033[0m"
    )
    print(
        "Bundle files 'audio_outputs/*' are fully ready for portable distribution or SME review."
    )


if __name__ == "__main__":
    main()
