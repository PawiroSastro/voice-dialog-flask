from flask import Flask, render_template, request, jsonify, send_file
import edge_tts
import asyncio
from pydub import AudioSegment
import os
import uuid
import json

app = Flask(__name__)

OUTPUT_FOLDER = "static/output"
PROJECT_FOLDER = "static/projects"

os.makedirs(OUTPUT_FOLDER, exist_ok=True)
os.makedirs(PROJECT_FOLDER, exist_ok=True)

VOICES = {
    "andika": {"voice": "id-ID-ArdiNeural", "rate": "+8%", "pitch": "+4Hz", "speed": 1.05, "effect": "normal"},
    "budi": {"voice": "id-ID-ArdiNeural", "rate": "-12%", "pitch": "-12Hz", "speed": 0.90, "effect": "bass"},
    "rizal": {"voice": "id-ID-ArdiNeural", "rate": "+0%", "pitch": "-4Hz", "speed": 1.00, "effect": "radio"},
    "dimas": {"voice": "id-ID-ArdiNeural", "rate": "+15%", "pitch": "+8Hz", "speed": 1.08, "effect": "treble"},
    "fajar": {"voice": "id-ID-ArdiNeural", "rate": "-5%", "pitch": "-8Hz", "speed": 0.95, "effect": "robot"},

    "siti": {"voice": "id-ID-GadisNeural", "rate": "+5%", "pitch": "+8Hz", "speed": 1.03, "effect": "normal"},
    "johana": {"voice": "id-ID-GadisNeural", "rate": "-8%", "pitch": "+2Hz", "speed": 0.96, "effect": "radio"},
    "rina": {"voice": "id-ID-GadisNeural", "rate": "+12%", "pitch": "+12Hz", "speed": 1.07, "effect": "treble"},
    "ayu": {"voice": "id-ID-GadisNeural", "rate": "+0%", "pitch": "+6Hz", "speed": 1.00, "effect": "echo"},
    "putri": {"voice": "id-ID-GadisNeural", "rate": "-5%", "pitch": "+14Hz", "speed": 0.97, "effect": "robot"},

    "guy": {"voice": "en-US-GuyNeural", "rate": "+0%", "pitch": "+0Hz", "speed": 1.00, "effect": "normal"},
    "ryan": {"voice": "en-GB-RyanNeural", "rate": "-5%", "pitch": "-4Hz", "speed": 0.97, "effect": "bass"},
    "jenny": {"voice": "en-US-JennyNeural", "rate": "+5%", "pitch": "+6Hz", "speed": 1.03, "effect": "treble"},
    "sonia": {"voice": "en-GB-SoniaNeural", "rate": "+0%", "pitch": "+4Hz", "speed": 1.00, "effect": "radio"},
}


def apply_voice_effect(audio, effect):
    if effect == "bass":
        audio = audio.low_pass_filter(180)
        audio = audio.apply_gain(+8)
        bass = audio - 6
        audio = audio.overlay(bass, position=12)

    elif effect == "treble":
        audio = audio.high_pass_filter(2500)
        audio = audio.apply_gain(+6)

    elif effect == "echo":
        echo1 = audio - 8
        echo2 = audio - 12
        audio = audio.overlay(echo1, position=120)
        audio = audio.overlay(echo2, position=240)

    elif effect == "radio":
        audio = audio.high_pass_filter(400)
        audio = audio.low_pass_filter(2200)
        audio = audio.apply_gain(+9)

    elif effect == "robot":
        robot = audio.low_pass_filter(900)
        audio = audio.overlay(robot - 10, position=30)
        audio = audio.high_pass_filter(200)

    return audio


async def generate_voice(text, voice_data, filename):
    communicate = edge_tts.Communicate(
        text=text,
        voice=voice_data["voice"],
        rate=voice_data["rate"],
        pitch=voice_data["pitch"]
    )
    await communicate.save(filename)


def change_speed(audio, speed=1.0):
    if speed == 1.0:
        return audio

    new_frame_rate = int(audio.frame_rate * speed)
    changed = audio._spawn(
        audio.raw_data,
        overrides={"frame_rate": new_frame_rate}
    )

    return changed.set_frame_rate(audio.frame_rate)


def parse_dialog(dialog_text):
    lines = dialog_text.split("\n")
    result = []
    current_speaker = None

    for line in lines:
        line = line.strip()

        if not line:
            continue

        if line.endswith(":"):
            current_speaker = line.replace(":", "").strip()
        else:
            if current_speaker:
                result.append({
                    "speaker": current_speaker,
                    "text": line
                })

    return result


def get_speaker_voice_from_form():
    return {
        "Pewawancara": request.form.get("voice_pewawancara", "andika"),
        "Narasumber": request.form.get("voice_narasumber", "siti"),
        "Moderator": request.form.get("voice_moderator", "rizal"),
        "Peserta": request.form.get("voice_peserta", "johana"),
        "Narator": request.form.get("voice_narator", "fajar"),
    }


def build_audio(dialog_text, speaker_voice):
    dialog_parts = parse_dialog(dialog_text)

    final_audio = AudioSegment.silent(duration=500)
    temp_files = []

    for item in dialog_parts:
        speaker = item["speaker"]
        text = item["text"]

        voice_key = speaker_voice.get(speaker, "andika")
        voice_data = VOICES.get(voice_key, VOICES["andika"])

        temp_filename = os.path.join(
            OUTPUT_FOLDER,
            f"temp_{uuid.uuid4().hex}.mp3"
        )

        asyncio.run(generate_voice(text, voice_data, temp_filename))

        audio = AudioSegment.from_file(temp_filename)

        audio = change_speed(audio, voice_data["speed"])

        effect = voice_data.get("effect", "normal")
        audio = apply_voice_effect(audio, effect)

        final_audio += audio
        final_audio += AudioSegment.silent(duration=400)

        temp_files.append(temp_filename)

    output_filename = os.path.join(
        OUTPUT_FOLDER,
        f"part_{uuid.uuid4().hex}.mp3"
    )

    final_audio.export(output_filename, format="mp3")

    for file in temp_files:
        if os.path.exists(file):
            os.remove(file)

    return output_filename


def project_meta_path(project_id):
    return os.path.join(PROJECT_FOLDER, f"{project_id}.json")


def load_project(project_id):
    path = project_meta_path(project_id)

    if not os.path.exists(path):
        return {
            "project_id": project_id,
            "parts": []
        }

    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


def save_project(project):
    path = project_meta_path(project["project_id"])

    with open(path, "w", encoding="utf-8") as file:
        json.dump(project, file, indent=2, ensure_ascii=False)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/new_project")
def new_project():
    project_id = uuid.uuid4().hex

    project = {
        "project_id": project_id,
        "parts": []
    }

    save_project(project)

    return jsonify({
        "project_id": project_id
    })


@app.route("/preview_part", methods=["POST"])
def preview_part():
    dialog_text = request.form.get("dialog", "")

    if not dialog_text.strip():
        return jsonify({
            "error": "Dialog masih kosong."
        }), 400

    speaker_voice = get_speaker_voice_from_form()

    output_filename = build_audio(dialog_text, speaker_voice)

    return jsonify({
        "audio_url": "/" + output_filename.replace("\\", "/")
    })


@app.route("/save_part", methods=["POST"])
def save_part():
    project_id = request.form.get("project_id", "")
    dialog_text = request.form.get("dialog", "")
    part_title = request.form.get("part_title", "Bagian Baru")

    if not dialog_text.strip():
        return jsonify({
            "error": "Dialog masih kosong."
        }), 400

    if not project_id:
        return jsonify({
            "error": "Project belum dibuat."
        }), 400

    speaker_voice = get_speaker_voice_from_form()
    output_filename = build_audio(dialog_text, speaker_voice)

    audio_info = AudioSegment.from_file(output_filename)
    duration_seconds = len(audio_info) / 1000
    file_size_mb = os.path.getsize(output_filename) / (1024 * 1024)

    project = load_project(project_id)

    part = {
        "id": uuid.uuid4().hex,
        "title": part_title,
        "audio_file": output_filename.replace("\\", "/"),
        "dialog": dialog_text,
        "duration_seconds": round(duration_seconds, 2),
        "file_size_mb": round(file_size_mb, 2)
    }

    project["parts"].append(part)
    save_project(project)

    return jsonify({
        "message": "Part berhasil disimpan.",
        "project": project,
        "audio_url": "/" + part["audio_file"]
    })


@app.route("/get_project")
def get_project():
    project_id = request.args.get("project_id", "")

    if not project_id:
        return jsonify({
            "parts": []
        })

    project = load_project(project_id)

    return jsonify(project)


@app.route("/delete_part", methods=["POST"])
def delete_part():
    project_id = request.form.get("project_id", "")
    part_id = request.form.get("part_id", "")

    project = load_project(project_id)

    new_parts = []

    for part in project["parts"]:
        if part["id"] == part_id:
            audio_path = part["audio_file"]

            if os.path.exists(audio_path):
                os.remove(audio_path)
        else:
            new_parts.append(part)

    project["parts"] = new_parts
    save_project(project)

    return jsonify(project)


@app.route("/merge_project")
def merge_project():
    project_id = request.args.get("project_id", "")
    project = load_project(project_id)

    if not project["parts"]:
        return jsonify({
            "error": "Belum ada part yang disimpan."
        }), 400

    final_audio = AudioSegment.silent(duration=700)

    for part in project["parts"]:
        audio_file = part["audio_file"]

        if os.path.exists(audio_file):
            audio = AudioSegment.from_file(audio_file)
            final_audio += audio
            final_audio += AudioSegment.silent(duration=800)

    final_filename = os.path.join(
        PROJECT_FOLDER,
        f"final_{project_id}.mp3"
    )

    final_audio.export(final_filename, format="mp3")

    return jsonify({
        "final_url": "/" + final_filename.replace("\\", "/")
    })


@app.route("/clean_temp", methods=["POST"])
def clean_temp():
    deleted = 0

    for filename in os.listdir(OUTPUT_FOLDER):
        file_path = os.path.join(OUTPUT_FOLDER, filename)

        if os.path.isfile(file_path):
            os.remove(file_path)
            deleted += 1

    return jsonify({
        "message": f"{deleted} file sementara berhasil dibersihkan."
    })


@app.route("/download")
def download():
    file_path = request.args.get("file", "")

    if file_path.startswith("/"):
        file_path = file_path[1:]

    return send_file(file_path, as_attachment=True)


app.run(
    host="0.0.0.0",
    port=5000,
    debug=True
)