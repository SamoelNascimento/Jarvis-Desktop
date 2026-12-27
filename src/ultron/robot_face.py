# Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
"""Small native companion. The porcelain shell is painted once per DPI."""
from dataclasses import dataclass
from functools import lru_cache
import math

from PIL import Image, ImageDraw, ImageFilter, ImageTk


@dataclass
class FacePose:
    x: float = 0.
    y: float = 0.
    openness: float = 1.
    joy: float = 0.
    talk: float = 0.
    lift: float = 0.


class RobotMotion:
    def __init__(self):
        self.pose = FacePose()
        self.next_blink = self.blink_at = self.last = None
        self.count = 0
        self.hovered = False
        self.greet_until = 0.

    def step(self, now, state, gaze=(0., 0.), motion=True, listening=True, hover=False):
        if not motion:
            self.last = now
            self.blink_at = None
            self.next_blink = now + 4
            self.pose = FacePose(openness=1 if listening else .5)
            return self.pose, 400
        dt = .05 if self.last is None else min(.08, max(0., now - self.last))
        self.last = now
        if hover and not self.hovered:
            self.greet_until = now + .68
        self.hovered = hover
        if self.next_blink is None:
            self.next_blink = now + 3.7
        if self.blink_at is None and now >= self.next_blink:
            self.blink_at = now
        openness = 1.
        if self.blink_at is not None:
            t = (now - self.blink_at) / .22
            if t >= 1:
                self.blink_at = None
                self.count += 1
                self.next_blink = now + 5 + self.count % 3 * .9
            else:
                openness = max(.06, abs(2*t - 1))
        x, y = gaze
        if state == 'thinking' and not hover:
            x, y = math.sin(now * 2.2)*.8, -.8
        approach = 1 - math.exp(-dt/.08)
        p = self.pose
        x, y = max(-1, min(1, x)), max(-1, min(1, y))
        p.x += (x - p.x) * approach
        p.y += (y - p.y) * approach
        p.openness = openness * (1.1 if state == 'hearing' else 1) if listening else .5
        joy = float(hover and now < self.greet_until and listening)
        p.joy += (joy - p.joy) * approach
        p.talk = (.55 + .45*math.sin(now * 17)) if listening and state == 'speaking' else 0.
        p.lift += ((float(hover) + .55*p.joy) - p.lift) * approach
        moving = abs(p.x-x) + abs(p.y-y) + abs(joy-p.joy) + abs(p.lift-float(hover)) > .015
        if moving or self.blink_at is not None:
            return p, 25
        return p, 42 if state in ('speaking','thinking') else 300


def _shell_layer(im, box, radius, stops):
    """Shade one curved surface in local coordinates."""
    x, y, right, bottom = box
    mask = Image.new('L', im.size)
    ImageDraw.Draw(mask).rounded_rectangle(box, radius, fill=255)
    layer = Image.new('RGBA', im.size)
    d = ImageDraw.Draw(layer)
    for row in range(y, bottom+1):
        fraction = (row-y)/(bottom-y)*(len(stops)-1)
        i = min(int(fraction), len(stops)-2)
        color = tuple(round(a+(b-a)*(fraction-i)) for a,b in zip(stops[i],stops[i+1]))
        d.line((x,row,right,row),fill=color)
    im.paste(layer,mask=mask)


@lru_cache(maxsize=1)
def _shell():
    im = Image.new('RGBA', (360,288))
    d = ImageDraw.Draw(im)
    pearl = [(255,255,255),(223,245,255),(143,192,220),(72,115,157)]
    blue = [(123,225,255),(34,144,228),(20,60,120)]
    for left in (4,302):
        _shell_layer(im,(left,109,left+54,216),26,blue)
        _shell_layer(im,(left+8,116,left+46,205),19,pearl)
        d.rounded_rectangle((left+18,141,left+36,180),9,fill='#1071cb')
        d.rounded_rectangle((left+22,146,left+32,168),5,fill='#67faff')
    # Two soft, swept-back sensor fins.
    for mirror in (False,True):
        def flip(pts):
            return [(360-x if mirror else x,y) for x,y in pts]
        d.line(flip([(97,66),(72,16)]),fill='#347cb9',width=22)
        d.line(flip([(96,60),(72,16)]),fill='#beedff',width=13)
        x = 288 if mirror else 72
        d.ellipse((x-13,3,x+13,29),fill='#27c9ff')
        d.ellipse((x-9,5,x+6,19),fill='#c7ffff')
    _shell_layer(im,(27,32,333,278),111,pearl)
    _shell_layer(im,(31,34,329,265),106,[(255,255,255),(229,248,255),(176,218,244)])
    d.rounded_rectangle((151,43,209,53),5,fill='#8cb6d0')
    d.rounded_rectangle((159,44,201,51),4,fill='#10c0ff')
    _shell_layer(im,(46,63,314,251),88,[(123,163,203),(17,56,97),(248,255,255)])
    _shell_layer(im,(50,68,310,243),83,[(21,61,104),(4,17,44),(3,13,34),(10,36,66)])
    d.arc((62,78,298,223),192,285,fill='#477aa0',width=3)
    d.arc((62,78,298,223),293,316,fill='#467696',width=3)
    d.arc((75,110,285,233),42,122,fill='#1c5278',width=3)
    return im


@lru_cache(maxsize=4)
def _scaled_shell(size):
    return _shell().resize(size,Image.Resampling.LANCZOS)


def render_face(width, height, pose, listening):
    """Render only on a quantized pose change. No background timer or sprite atlas."""
    scale = min(width/360,height/288)
    size = (round(360*scale),round(288*scale))
    surface = _scaled_shell(size).copy()
    lights = Image.new('RGBA', (360,288))
    d = ImageDraw.Draw(lights)
    cx, cy = 180 + round(pose.x*17), 149 + round(pose.y*11)
    ink = '#52f6ff' if listening else '#83a4cf'
    for side in (-1,1):
        x = cx + 56*side
        y = cy - round(side*pose.x*3)
        ry = max(4,round(35*pose.openness))
        if not listening or pose.joy > .42:
            bow = round(21*pose.joy) if listening else -10
            pts = [(x+i, y+round(bow*(i*i/484-.55))) for i in range(-22,23)]
            d.line(pts, fill=ink,width=14,joint='curve')
            for a,b in [pts[0],pts[-1]]:
                d.ellipse((a-7,b-7,a+7,b+7),fill=ink)
        else:
            d.rounded_rectangle((x-22,y-ry,x+22,y+ry),radius=min(22,ry),fill=ink)
            if ry > 18:
                d.ellipse((x-14,y-ry+7,x+2,y-ry+22),fill='#efffff')
                d.rounded_rectangle((x-10,y+ry-10,x+10,y+ry-5),3,fill='#14befa')
        if listening:
            a = x+side*17
            d.ellipse((a-14,y+39,a+14,y+49),fill='#ff91b3')
    if pose.talk > .12:
        h = round(5+pose.talk*10)
        d.ellipse((cx-12,cy+35-h,cx+12,cy+35+h),fill=ink)
    elif listening:
        d.arc((cx-17,cy+14,cx+17,cy+43),10,170,fill=ink,width=7)
    else:
        d.rounded_rectangle((cx-12,cy+34,cx+12,cy+39),3,fill=ink)
    # Soften just the visor highlights before downsampling for Windows scaling.
    lights = lights.resize(size,Image.Resampling.BILINEAR)
    surface.alpha_composite(lights.filter(ImageFilter.GaussianBlur(max(1,scale*8))))
    surface.alpha_composite(lights)
    return surface


class RobotFace:
    def __init__(self, canvas, x, y, width, height):
        self.canvas, self.x, self.y, self.w, self.h = canvas, x, y, width, height
        self.last = None
        self.item = canvas.create_image(x+width/2, y+height/2)
        self.update(FacePose(),True)

    def update(self, pose, listening):
        key = (round(pose.x*12),round(pose.y*9),round(pose.openness*16),
               round(pose.joy*8),round(pose.talk*7),round(pose.lift*3),listening)
        if key == self.last:
            return False
        self.last = key
        img = render_face(self.w,self.h,pose,listening)
        self.photo = ImageTk.PhotoImage(img,master=self.canvas)
        self.canvas.itemconfigure(self.item,image=self.photo)
        self.canvas.coords(self.item,self.x+self.w/2+pose.x*self.w*.035,
                           self.y+self.h/2+(1-pose.lift)*self.h*.04)
        return True

