"""Daily two-question flash anzan Short in the channel's established style."""
import argparse
import array
import base64
import io
import json
import math
import random
import subprocess
import tempfile
import wave
from dataclasses import dataclass, asdict
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

W, H = 720, 1280
FPS = 30
FONT = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
# (digits, terms, total display seconds). Match the previous channel series.
LEVELS = {8: (2, 4, 7), 7: (2, 5, 8), 6: (2, 6, 9),
          5: (2, 7, 10), 4: (2, 8, 11)}
NAVY = "#132d47"
BLUE = "#086da4"
PALE = "#edf4f9"
INK = "#152e46"
MUTED = "#415b70"
GOLD = "#e9aa38"
WHITE = "#ffffff"
CX = 320  # Keep essential text to the left of the Shorts action buttons.


@dataclass(frozen=True)
class Scene:
    kind: str
    frames: int
    question: int = 0
    value: int = 0
    index: int = 0


def questions_for(date):
    rng = random.Random(date)
    level = rng.choice(list(LEVELS))
    digits, terms, seconds = LEVELS[level]
    questions = [[rng.randint(10 ** (digits - 1), 10 ** digits - 1)
                  for _ in range(terms)] for _ in range(2)]
    # Avoid consecutive identical flash cards; otherwise two identical numbers
    # can look like one prolonged number to the viewer.
    for q in questions:
        for i in range(1, len(q)):
            while q[i] == q[i - 1]:
                q[i] = rng.randint(10 ** (digits - 1), 10 ** digits - 1)
    return level, questions


def build_timeline(level, questions):
    _, terms, seconds = LEVELS[level]
    scenes = [Scene("intro", 45)]
    # Round cumulative frame boundaries, not individual intervals, so the
    # total number display time is exactly the advertised seconds.
    edges = [round(i * seconds * FPS / terms) for i in range(terms + 1)]
    for n, q in enumerate(questions, 1):
        for number in (3, 2, 1):
            scenes.append(Scene("countdown", 24, n, number))
        for i, value in enumerate(q):
            scenes.append(Scene("number", edges[i + 1] - edges[i], n, value, i + 1))
        scenes.append(Scene("think", 36, n))
        scenes.append(Scene("answer", 72, n, sum(q)))
    scenes.append(Scene("outro", 60))
    return scenes


def font(size):
    return ImageFont.truetype(FONT, size)


def label(draw, x, y, text, size, color=INK, max_width=550):
    f = font(size)
    while draw.textlength(text, font=f) > max_width and size > 12:
        size -= 1
        f = font(size)
    box = draw.textbbox((0, 0), text, font=f)
    draw.text((x - (box[0] + box[2]) / 2, y - box[1]), text, font=f, fill=color)


def pill(draw, box, fill, text, size, color=WHITE, outline=None):
    x0, y0, x1, y1 = box
    draw.rounded_rectangle(box, radius=18, fill=fill, outline=outline, width=2)
    f = font(size)
    while draw.textlength(text, font=f) > x1 - x0 - 20:
        size -= 1
        f = font(size)
    b = draw.textbbox((0, 0), text, font=f)
    draw.text(((x0 + x1 - b[0] - b[2]) / 2,
               (y0 + y1 - b[1] - b[3]) / 2), text, font=f, fill=color)


def doctor():
    data = Path(__file__).with_name("doctor.b64").read_text().strip()
    # Use the original channel character, not a regenerated look-alike.
    return Image.open(io.BytesIO(base64.b64decode(data))).convert("RGB")


def paste_doctor(im, character, center_x, top, height):
    mascot = character.copy()
    mascot.thumbnail((round(height * character.width / character.height), height),
                     Image.Resampling.LANCZOS)
    # Asset is a JPEG with its own pale backdrop. A rounded mask keeps the
    # portrait natural without cutting off the doctor's hat, hands or shoes.
    mask = Image.new("L", mascot.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, mascot.width-1, mascot.height-1),
                                           radius=14, fill=255)
    im.paste(mascot, (center_x - mascot.width//2, top), mask)


def frame_base():
    im = Image.new("RGB", (W, H), WHITE)
    d = ImageDraw.Draw(im)
    pill(d, (46, 88, 594, 150), NAVY, "そろばん博士の暗算教室", 28)
    return im, d


def progress(d, n, index, terms):
    pill(d, (48, 200, 256, 258), BLUE, f"第{n}問 / 2", 29)
    pill(d, (274, 200, 592, 258), PALE, f"{index} / {terms} 口", 27, INK)
    # A fixed-width progress indicator (no numerical hints).
    gap = 8
    width = (544 - (terms-1)*gap) / terms
    for i in range(terms):
        left = 48 + i*(width+gap)
        d.rounded_rectangle((round(left), 281, round(left+width), 295), radius=7,
                            fill=BLUE if i < index else "#dce8ef")


def render(scene, level, questions, character):
    digits, terms, seconds = LEVELS[level]
    spec = f"{digits}桁・{terms}口・{seconds}秒"
    im, d = frame_base()
    if scene.kind == "intro":
        label(d, CX, 195, "フラッシュ", 67, BLUE)
        label(d, CX, 276, "暗算", 76)
        pill(d, (62, 380, 578, 513), BLUE, f"{level}級", 86)
        pill(d, (62, 532, 578, 612), PALE, spec, 40, INK)
        label(d, 225, 704, "2問とも", 45, BLUE, 310)
        label(d, 225, 764, "正解できる？", 42, INK, 310)
        paste_doctor(im, character, 467, 668, 270)
        pill(d, (62, 997, 578, 1067), NAVY, "3・2・1でスタート！", 32)
    elif scene.kind == "outro":
        label(d, CX, 202, "今日の挑戦", 54, BLUE)
        label(d, CX, 290, "2問中、何問正解？", 48)
        paste_doctor(im, character, CX, 400, 345)
        pill(d, (62, 804, 578, 892), BLUE, "コメントで教えて！", 37)
        label(d, CX, 955, "明日も18時に挑戦！", 33, MUTED)
    else:
        n = scene.question
        progress(d, n, scene.index if scene.kind == "number" else
                 terms if scene.kind in ("think", "answer") else 0, terms)
        if scene.kind == "countdown":
            label(d, CX, 359, "数字を順番に足そう", 39, MUTED)
            label(d, CX, 494, str(scene.value), 206, BLUE)
            paste_doctor(im, character, CX, 815, 220)
        elif scene.kind == "number":
            label(d, CX, 370, f"{level}級・{spec}", 30, MUTED)
            label(d, CX, 469, str(scene.value), 208)
            # Mascot is present but kept small and away from the number.
            paste_doctor(im, character, 126, 840, 176)
            label(d, 380, 909, "順番に足してね", 28, MUTED, 335)
        elif scene.kind == "think":
            label(d, CX, 465, "合計は？", 75, BLUE)
            label(d, CX, 610, "答えを思い浮かべて", 36, MUTED)
            paste_doctor(im, character, CX, 790, 230)
        elif scene.kind == "answer":
            pill(d, (62, 352, 578, 430), BLUE, f"第{n}問の答え", 44)
            label(d, CX, 483, f"{scene.value:,}", 150)
            q = questions[n-1]
            # Keep the check on one line when it fits; split longer equations.
            groups = [q] if len(q) <= 6 else [q[:4], q[4:]]
            for j, group in enumerate(groups):
                equation = " ＋ ".join(map(str, group))
                if j:
                    equation = "＋ " + equation
                label(d, CX, 674 + 52*j, equation, 32, MUTED)
            paste_doctor(im, character, 132, 805, 220)
            label(d, 390, 849, "合ってた？", 40, BLUE, 310)
            label(d, 390, 920, "次の問題へ！" if n == 1 else "おつかれさま！", 30, INK, 310)
    return im


def tone_events(scenes):
    events, frame = [], 0
    for scene in scenes:
        if scene.kind == "countdown":
            events.append((frame, 440 if scene.value != 1 else 550, .07))
        elif scene.kind == "number":
            events.append((frame, 660, .09))
        elif scene.kind == "answer":
            events.extend([(frame, 784, .15), (frame + 6, 988, .18)])
        frame += scene.frames
    return events, frame


def make_audio(path, scenes):
    rate = 24000  # divisible by 30: frame-accurate sound effects
    events, frames = tone_events(scenes)
    samples = array.array("h", [0]) * (frames * rate // FPS)
    for frame, frequency, length in events:
        offset = frame * rate // FPS
        count = int(length * rate)
        for j in range(count):
            envelope = min(1.0, j/(rate*.01), (count-j)/(rate*.025))
            if offset+j < len(samples):
                samples[offset+j] = int(4100 * envelope * math.sin(2*math.pi*frequency*j/rate))
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(samples.tobytes())


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--date", required=True)
    p.add_argument("--output", default="anzan.mp4")
    p.add_argument("--timeline", help="Optional JSON for preview/QA")
    args = p.parse_args()
    level, questions = questions_for(args.date)
    scenes = build_timeline(level, questions)
    mascot = doctor()
    frames = sum(s.frames for s in scenes)
    if args.timeline:
        Path(args.timeline).write_text(json.dumps({
            "date": args.date, "level": level, "conditions": LEVELS[level],
            "questions": questions, "answers": [sum(q) for q in questions],
            "fps": FPS, "frames": frames, "scenes": [asdict(s) for s in scenes]
        }, ensure_ascii=False, indent=2), encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        audio = root / "beeps.wav"
        make_audio(audio, scenes)
        # Stream each still for the exact number of CFR frames. This avoids
        # concat-demuxer time rounding and keeps beeps aligned with numbers.
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
               "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
               "-r", str(FPS), "-i", "pipe:0", "-i", str(audio),
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
               "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k",
               "-frames:v", str(frames), "-movflags", "+faststart", args.output]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
            try:
                for s in scenes:
                    raw = render(s, level, questions, mascot).tobytes()
                    for _ in range(s.frames):
                        proc.stdin.write(raw)
                proc.stdin.close()
                if proc.wait():
                    raise subprocess.CalledProcessError(proc.returncode, cmd)
            except BaseException:
                if proc.poll() is None:
                    proc.kill()
                raise
    print(f"level={level} date={args.date} duration={frames/FPS:.1f}s output={args.output}")


if __name__ == "__main__":
    main()
