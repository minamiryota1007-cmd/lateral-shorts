import array
import math
import wave
import base64
import io
import argparse
import datetime as dt
import random
import subprocess
import tempfile
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

W,H=720,1280
FONT="/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
LEVELS={8:(2,3,1.2),7:(2,4,1.0),6:(3,3,1.0),5:(3,4,0.85),4:(3,5,0.75)}
BG="#102b55"
GOLD="#ffd15a"

def font(size):
    return ImageFont.truetype(FONT,size)

def center(draw, y, text, size, color="white"):
    f=font(size)
    box=draw.textbbox((0,0),text,font=f)
    draw.text(((W-(box[2]-box[0]))/2,y-box[1]),text,font=f,fill=color)

def screen():
    im=Image.new("RGB",(W,H),BG)
    return im, ImageDraw.Draw(im)

def doctor(im):
    data=Path(__file__).with_name("doctor.b64").read_text().strip()
    character=Image.open(io.BytesIO(base64.b64decode(data))).convert("RGB")
    character.thumbnail((300,420))
    im.paste(character,((W-character.width)//2,380))

def make_audio(path, terms, interval):
    rate=22050
    samples=array.array("h",[0])*(rate*41)
    def tone(start, frequency, length=0.09):
        offset=int(start*rate)
        count=int(length*rate)
        for j in range(count):
            envelope=min(1.0,j/(rate*0.01),(count-j)/(rate*0.025))
            if offset+j<len(samples):
                samples[offset+j]=int(4200*envelope*math.sin(2*math.pi*frequency*j/rate))
    for start in (5,17):
        for i in range(terms):
            tone(start+i*interval,660)
    tone(28,784,0.15)
    tone(28.18,988,0.18)
    with wave.open(str(path),"wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(samples.tobytes())

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--date",required=True)
    p.add_argument("--output",default="anzan.mp4")
    args=p.parse_args()
    rng=random.Random(args.date)
    level=rng.choice(list(LEVELS))
    digits,terms,interval=LEVELS[level]
    questions=[[rng.randint(10**(digits-1),10**digits-1) for _ in range(terms)] for _ in range(2)]
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        slides=[]
        def add(im, seconds):
            path=root/f"{len(slides):03d}.png"
            im.save(path)
            slides.append((path,seconds))
        im,d=screen()
        center(d,280,"フラッシュ暗算",66,GOLD)
        center(d,435,f"{level}級に挑戦",72)
        center(d,620,"全2問",46)
        center(d,900,"数字を順番に足そう！",38,GOLD)
        add(im,4)
        for n,q in enumerate(questions,1):
            im,d=screen()
            center(d,510,f"第{n}問",80,GOLD)
            add(im,1)
            for value in q:
                im,d=screen()
                center(d,560,f"{value:,}",120)
                add(im,interval)
            im,d=screen()
            center(d,540,"暗算中",58,GOLD)
            add(im,11-terms*interval)
        im,d=screen()
        center(d,180,"答え合わせ",64,GOLD)
        for i,q in enumerate(questions):
            center(d,400+i*300,f"第{i+1}問",42)
            center(d,470+i*300,f"{sum(q):,}",82,GOLD)
        add(im,9)
        im,d=screen()
        center(d,220,"そろばん博士",62,GOLD)
        doctor(im)
        center(d,820,"解けたかな？",52)
        center(d,930,"この調子で一緒に頑張ろう",34,GOLD)
        add(im,4)
        concat=root/"slides.txt"
        concat.write_text("".join(f"file '{path}'\nduration {seconds:.4f}\n" for path,seconds in slides)+f"file '{slides[-1][0]}'\n",encoding="utf-8")
        make_audio(root/"beeps.wav",terms,interval)
        subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-f","concat","-safe","0","-i",str(concat),
                        "-i",str(root/"beeps.wav"),"-c:a","aac","-b:a","96k","-vf","fps=30,format=yuv420p","-t","41","-c:v","libx264","-preset","veryfast","-crf","22","-movflags","+faststart",args.output],check=True)
    print(f"level={level} date={args.date} output={args.output}")
if __name__=="__main__":
    main()
