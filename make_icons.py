from PIL import Image, ImageDraw, ImageFont
import os

NAVY=(15,39,64); TEAL=(15,118,110); WHITE=(255,255,255)
FONT="/workspace/work/fonts/NotoSansCJKkr-Bold.otf"

def rounded(size):
    s=size*4
    img=Image.new("RGBA",(s,s),(0,0,0,0))
    d=ImageDraw.Draw(img)
    # vertical-ish gradient navy -> teal
    for y in range(s):
        t=y/(s-1)
        col=(int(NAVY[0]+(TEAL[0]-NAVY[0])*t), int(NAVY[1]+(TEAL[1]-NAVY[1])*t), int(NAVY[2]+(TEAL[2]-NAVY[2])*t),255)
        d.line([(0,y),(s,y)],fill=col)
    mask=Image.new("L",(s,s),0)
    ImageDraw.Draw(mask).rounded_rectangle([0,0,s-1,s-1],radius=int(s*0.225),fill=255)
    img.putalpha(mask)
    return img,s

def text_center(img,s,text,size_ratio,dy=0):
    d=ImageDraw.Draw(img)
    f=ImageFont.truetype(FONT,int(s*size_ratio))
    bb=d.textbbox((0,0),text,font=f)
    w=bb[2]-bb[0]; h=bb[3]-bb[1]
    d.text(((s-w)/2-bb[0],(s-h)/2-bb[1]+dy),text,font=f,fill=WHITE)

for px in (192,512):
    base,_=rounded(px)
    s=px*4
    # white calculator body
    d=ImageDraw.Draw(base)
    bw,bh=int(s*0.50),int(s*0.60)
    x0=(s-bw)//2; y0=int(s*0.20)
    d.rounded_rectangle([x0,y0,x0+bw,y0+bh],radius=int(s*0.075),fill=WHITE)
    # screen
    d.rounded_rectangle([x0+int(bw*0.11),y0+int(bh*0.10),x0+bw-int(bw*0.11),y0+int(bh*0.30)],radius=int(s*0.022),fill=(231,244,241))
    # keys grid 3x3
    gx=x0+int(bw*0.11); gy=y0+int(bh*0.40)
    kw=int(bw*0.20); kh=int(bh*0.13); gapx=int(bw*0.075); gapy=int(bh*0.075)
    for r in range(3):
        for c in range(3):
            kx=gx+c*(kw+gapx); ky=gy+r*(kh+gapy)
            col=(15,118,110) if (r==2 and c==2) else (198,208,218)
            d.rounded_rectangle([kx,ky,kx+kw,ky+kh],radius=int(s*0.012),fill=col)
    base.resize((px,px),Image.LANCZOS).save(f"work/ltc-calc/icons/icon-{px}.png")
    print("wrote",px)
