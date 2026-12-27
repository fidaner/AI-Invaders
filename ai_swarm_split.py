"""AI Swarm: a vertical arcade shooter with regular mathematical AI-logo formations."""
import math, random
from array import array
from pathlib import Path
from urllib.request import urlopen, Request
from io import BytesIO
import pygame as p

W,H=960,800
ASSETS=Path(__file__).resolve().parent/'logos'
BASE='https://cdn.jsdelivr.net/npm/@lobehub/icons-static-svg@latest/icons/'
FILES=['openai.svg','claude-color.svg','grok.svg','gemini-color.svg']
COLORS=['#10a37f','#d97757','#eeeeee','#819cff']

# Render the original vector at high resolution before downsampling.
# Preserve the SVG viewport ratio and all paths, fills and gradients.
def render_logo_hd(data):
    import re
    import xml.etree.ElementTree as ET
    svg = ET.fromstring(data)
    view = svg.get('viewBox')
    def dimension(value):
        match = re.fullmatch(r'([0-9.]+)(?:px)?', value or '')
        return float(match.group(1)) if match else None
    w, h = dimension(svg.get('width')), dimension(svg.get('height'))
    if view:
        _, _, vw, vh = map(float, re.split(r'[\s,]+', view.strip()))
        if not (w and h):
            w, h = vw, vh
    elif w and h:
        view = f'0 0 {w} {h}'
    else:
        raise ValueError('SVG has no usable viewport')
    if min(w, h) <= 0:
        raise ValueError('Invalid SVG dimensions')
    factor = 512 / max(w, h)
    # Change only the root viewport attributes; keep namespace prefixes intact.
    def resize_root(match):
        tag = match.group(0)
        tag = re.sub(r'\s(?:width|height)\s*=\s*(?:"[^"]*"|\'[^\']*\')', '', tag)
        extra = f' width="{max(1, round(w*factor))}" height="{max(1, round(h*factor))}"'
        if not svg.get('viewBox'):
            extra += f' viewBox="{view}"'
        return tag[:-1] + extra + '>'
    text = re.sub(r'<(?:[\w.-]+:)?svg\b[^>]*>', resize_root, data.decode('utf-8-sig'), count=1)
    return p.image.load(BytesIO(text.encode('utf-8')), 'logo.svg').convert_alpha()

def load_logos():
    # Reuse the original vector artwork from the previous games; never redraw brand marks.
    ASSETS.mkdir(exist_ok=True)
    result=[]
    for name in FILES:
        path=ASSETS/name
        try:
            data=path.read_bytes() if path.exists() else urlopen(Request(BASE+name,headers={'User-Agent':'Mozilla/5.0'}),timeout=20).read()
            img=render_logo_hd(data.replace(b'currentColor',b'#ffffff'))
            if not path.exists(): path.write_bytes(data)
            result.append(img)
        except Exception as exc:
            raise SystemExit(f'Cannot load {name}. Place the SVG in {ASSETS}: {exc}')
    return result

# Size tiers have deliberately nonlinear durability.
HP = {28: 1, 40: 3, 58: 6, 112: 16}

class Synth:
    # Generate original arcade effects and a looping minor-key synth sequence.
    # PCM synthesis uses only the standard library and pygame's mixer.
    def __init__(self):
        self.sounds = {}
        self.music = None
        if not p.mixer.get_init():
            return
        rate, fmt, channels = p.mixer.get_init()
        if fmt != -16:
            return
        rng = random.Random(81)
        def make(duration, fn):
            samples = array('h')
            for i in range(int(rate*duration)):
                v = int(32767*max(-1,min(1,fn(i/rate))))
                samples.extend([v]*channels)
            return p.mixer.Sound(buffer=samples.tobytes())
        def sweep(a,b,d,vol,noise=0):
            return make(d, lambda t: vol*min(1,t/.005)*(1-t/d)**2*(math.sin(math.tau*(a*t+(b-a)*t*t/(2*d)))+noise*rng.uniform(-1,1)))
        for name,args in {'laser':(1200,260,.12,.16), 'enemy':(420,760,.15,.12), 'hit':(180,85,.08,.18,.5), 'boom':(130,35,.32,.25,.8), 'giant':(90,24,.8,.32,.8), 'damage':(300,45,.45,.28,.5), 'wave':(330,880,.35,.16)}.items():
            self.sounds[name]=sweep(*args)
        notes=[110,130.81,164.81,196,110,130.81,164.81,220,98,123.47,146.83,196,98,123.47,146.83,174.61]
        def music(t):
            step=int(t/.25)%16; u=t%.25; f=notes[step]; bass=notes[(step//4)*4]/2
            env=min(1,u/.008)*math.exp(-9*u)
            return .065*env*(math.sin(math.tau*f*u)+.35*math.sin(math.tau*2*f*u))+.045*math.sin(math.tau*bass*t)*min(1,u/.015)*math.exp(-3*u)
        self.music=make(4,music)
        self.music.play(loops=-1)
    def play(self,name):
        if name in self.sounds: self.sounds[name].play()
    def mute(self, muted):
        if self.music: self.music.set_volume(0 if muted else 1)
        for sound in self.sounds.values(): sound.set_volume(0 if muted else 1)

PATTERNS = ('Logarithmic', 'Fermat', 'Rose', 'Hypotrochoid', 'Galaxy', 'Wave spiral')

def formation(wave, pattern):
    # Variation belongs to the wave, while each formation follows a coherent geometry.
    arms = 2 if pattern == 'Logarithmic' else 3 if pattern in ('Galaxy', 'Hypotrochoid') else 4
    steps = min(13, 7 + wave // 3)
    radius = 215
    nodes = [[0., 0., 0, 112, (wave-1)%4, HP[112], 0.]]
    # Sample each arm at matching intervals, preserving rotational symmetry.
    groups = []
    for j in range(steps):
        group = []
        u = j / (steps - 1)
        for k in range(arms):
            phase = math.tau * k / arms
            if pattern == 'Logarithmic':
                r = radius * math.exp(1.65 * (u - 1)); a = 1.05 * math.tau * u + phase
            elif pattern == 'Fermat':
                r = radius * math.sqrt(.08 + .92*u); a = .85 * math.tau * u + phase
            elif pattern == 'Rose':
                a = phase + (u-.5)*math.pi/arms*.9
                r = radius * (.32 + .68*math.sin(math.pi*u))
            elif pattern == 'Hypotrochoid':
                t = math.tau*(j*arms+k)/(steps*arms)
                x = radius*(.72*math.cos(t)+.28*math.cos(2*t))
                y = radius*(.72*math.sin(t)-.28*math.sin(2*t))
                r,a = math.hypot(x,y),math.atan2(y,x)
            elif pattern == 'Galaxy':
                r = radius*(.24+.76*u); a = .75*math.tau*u+phase
            else:
                r = radius*(.24+.76*u); a = .85*math.tau*u+phase+.12*math.sin(math.tau*u)
            # Use distinct size tiers rather than a nearly uniform gradient.
            # Repeated tiers preserve the symmetry of each complete arm group.
            d = (1, 3, 2, 3)[j % 4]
            size = (112, 58, 40, 28)[d]
            group.append([r*math.cos(a),r*math.sin(a),d,size,(j+k+wave)%4,HP[size],0.])
        groups.append(group)
    # Reserve space for the largest satellites first. Reject whole symmetric
    # groups if their bounding circles overlap even at minimum breathing scale.
    def fits(a, b):
        return math.hypot(a[0]-b[0], a[1]-b[1])*.92 >= (a[3]+b[3])/2+3
    for group in sorted(groups, key=lambda g: -g[0][3]):
        if all(fits(a,b) for a in group for b in nodes) and all(
            fits(a,b) for i,a in enumerate(group) for b in group[:i]):
            nodes.extend(group)
    return nodes

def world(s,n):
    # Rigid rotation and a shared breathing factor preserve the formation's symmetry.
    age=s['age']; r=math.hypot(n[0],n[1]); theta=math.atan2(n[1],n[0])
    a=theta+age*s['spin']*s['speed']
    r*=1+.08*math.sin(age*1.3)
    return s['x']+s['drift']*math.sin(age*s['frequency']+s['phase'])+r*math.cos(a),s['y']+r*math.sin(a)

def ship_surface():
    # An original top-down X-wing-inspired sprite: four wingtip cannons,
    # red squadron stripes, four engines and a narrow central fuselage.
    s=p.Surface((100,100),p.SRCALPHA)
    for side in (-1,1):
        for dy in (0,13):
            def pts(seq): return [(50+side*x,y+dy) for x,y in seq]
            p.draw.polygon(s,'#adb9c5',pts([(7,39),(39,49),(40,65),(8,60)]))
            p.draw.polygon(s,'#a62c38',pts([(13,43),(34,49),(34,54),(13,49)]))
            p.draw.line(s,'#e8edf0',(50+side*40,30+dy),(50+side*40,73+dy),4)
            p.draw.circle(s,'#ff794b',(50+side*13,65+dy),5)
    p.draw.polygon(s,'#e4e8e9',[(50,5),(59,43),(58,78),(42,78),(41,43)])
    p.draw.polygon(s,'#344e68',[(50,25),(55,40),(45,40)])
    p.draw.line(s,'#b52d3b',(50,9),(50,23),3)
    return s

def main():
    p.mixer.pre_init(22050,-16,2,512); p.init(); audio=Synth(); muted=False; screen=p.display.set_mode((W,H)); p.display.set_caption('AI Swarm - Regular Spirals'); clock=p.time.Clock()
    font=p.font.SysFont('consolas',22); big=p.font.SysFont('consolas',52,bold=True)
    logos=load_logos(); sprite=ship_surface(); cache={}
    def icon(kind,size):
        key=kind,size
        if key not in cache:
            img=logos[kind]; w,h=img.get_size(); scale=size/max(w,h)
            cache[key]=p.transform.smoothscale(img,(max(1,round(w*scale)),max(1,round(h*scale))))
        return cache[key]
    stars=[[random.randrange(W),random.randrange(H),random.uniform(30,180)] for _ in range(160)]
    def reset():
        return p.Vector2(W/2,H-100),3,0,0,[],[],[],[],0.,0.,0.,False
    pos,lives,score,wave,swarms,shots,bombs,particles,spawn,cool,immune,over=reset(); paused=False
    fading=[]
    def angle(s,n):
        # Individual logos spin independently of the rotating formation.
        return math.degrees(s['age']*(1.4+112/n[3]*.35))*s['spin']
    def split(s,n,x,y):
        # Spawn independent, armed child logos at the parent position.
        size=40 if n[3]==112 else 28
        count=3 if n[3]==112 else 2
        phase=random.uniform(0,math.tau)
        for k in range(count):
            a=phase+math.tau*k/count
            swarms.append(dict(x=x,y=y,age=0.,nodes=[[0.,0.,0,size,n[4],HP[size],0.]],spin=random.choice([-1,1]),pattern=s['pattern'],speed=.8,drift=0.,frequency=0.,phase=0.,vx=math.cos(a)*100,vy=math.sin(a)*100))

    def fade(s,n,x,y,alpha):
        # Destroyed enemies become non-interactive fading sprites.
        fading.append([n[4],n[3],x,y,0.30,alpha,angle(s,n)])
    def burst(x,y,color):
        for _ in range(12):
            particles.append([x,y,random.uniform(-160,160),random.uniform(-160,160),.45,color])
    while True:
        dt=min(clock.tick(60)/1000,.04)
        for e in p.event.get():
            if e.type==p.QUIT or (e.type==p.KEYDOWN and e.key==p.K_ESCAPE): p.quit(); return
            if e.type==p.KEYDOWN and e.key==p.K_m: muted=not muted; audio.mute(muted)
            if e.type==p.KEYDOWN and e.key==p.K_p: paused=not paused
            if e.type==p.KEYDOWN and e.key==p.K_r:
                pos,lives,score,wave,swarms,shots,bombs,particles,spawn,cool,immune,over=reset(); paused=False; fading.clear()
        if not over and not paused:
            keys=p.key.get_pressed(); direction=p.Vector2(int(keys[p.K_RIGHT] or keys[p.K_d])-int(keys[p.K_LEFT] or keys[p.K_a]),int(keys[p.K_DOWN] or keys[p.K_s])-int(keys[p.K_UP] or keys[p.K_w]))
            if direction.length_squared(): pos+=direction.normalize()*370*dt
            pos.x=max(48,min(W-48,pos.x)); pos.y=max(65,min(H-45,pos.y)); cool-=dt; immune-=dt; spawn-=dt
            if keys[p.K_SPACE] and cool<=0:
                for dx in (-40,40): shots.append([pos.x+dx,pos.y-24])
                cool=.13; audio.play("laser")
            # Timed arrivals overlap: the next swarm enters even while earlier
            # enemies survive. Increasing speed and fire rate create pressure.
            if spawn<=0:
                wave+=1; audio.play("wave")
                pattern=PATTERNS[(wave-1)%len(PATTERNS)]
                nodes=formation(wave,pattern)
                swarms.append({'x':random.uniform(280,W-280),'y':-290.,'age':0.,'nodes':nodes,'spin':random.choice([-1,1]),'pattern':pattern,'speed':random.uniform(.65,1.15),'drift':random.uniform(15,30),'frequency':random.uniform(.45,.75),'phase':random.uniform(0,math.tau)})
                spawn=max(2.2,4.8-wave*.10)
            for s in swarms[:]:
                s['age']+=dt; s['y']+=(65+min(wave,35)*3)*dt
                # Children spread outward, then settle into the downward stream.
                if 'vx' in s:
                    s['x']+=s['vx']*dt; s['y']+=s['vy']*dt
                    s['vx']*=math.exp(-1.2*dt); s['vy']*=math.exp(-1.2*dt)
                if s['y']>H+300 or s['x']<-300 or s['x']>W+300 or not s['nodes']: swarms.remove(s)
            targets=[(s,n,*world(s,n)) for s in swarms for n in s['nodes']]
            visible=[t for t in targets if 40<t[3]<H-100]
            if visible and random.random()<dt*min(7,1.5+wave*.24):
                s,n,x,y=random.choice(visible); v=p.Vector2(pos.x-x,pos.y-y)
                if v.length_squared(): v=v.normalize()*(180+min(wave,30)*4); bombs.append([x,y,v.x,v.y]); audio.play("enemy")
            for b in shots[:]:
                b[1]-=720*dt
                if b[1]<-20: shots.remove(b); continue
                for s,n,x,y in targets:
                    if n in s['nodes'] and (b[0]-x)**2+(b[1]-y)**2<(n[3]*.48+3)**2:
                        shots.remove(b); n[5]-=1
                        if n[5]<=0: s['nodes'].remove(n); score+=10*HP[n[3]]; fade(s,n,x,y,round(255/HP[n[3]])); audio.play("giant" if n[3]==112 else "boom")
                        elif n[3]>=58 and n[5]==HP[n[3]]//2 and random.random()<.40:
                            s['nodes'].remove(n); fade(s,n,x,y,round(255*(n[5]+1)/HP[n[3]])); split(s,n,x,y); audio.play("giant"); score+=5*HP[n[3]]
                        else: audio.play("hit")
                        break
            hit=False
            for b in bombs[:]:
                b[0]+=b[2]*dt; b[1]+=b[3]*dt
                if not -20<b[0]<W+20 or not -20<b[1]<H+20: bombs.remove(b)
                elif (b[0]-pos.x)**2+(b[1]-pos.y)**2<17**2: bombs.remove(b); hit=True
            for s,n,x,y in targets:
                if n in s['nodes'] and (x-pos.x)**2+(y-pos.y)**2<(n[3]*.42+12)**2:
                    s['nodes'].remove(n); fade(s,n,x,y,round(255*n[5]/HP[n[3]])); hit=True
            if hit and immune<=0:
                audio.play("damage"); lives-=1; immune=1.8; burst(*pos,'#ff9c55'); over=lives<=0
            for q in particles[:]:
                q[0]+=q[2]*dt; q[1]+=q[3]*dt; q[4]-=dt
                if q[4]<=0: particles.remove(q)
            for st in stars: st[1]=(st[1]+st[2]*dt)%H
        screen.fill('#070b19')
        for x,y,v in stars: p.draw.line(screen,'#53617c',(x,y),(x,y+v/45),1)
        for s in swarms:
            for n in s['nodes']:
                x,y=world(s,n)
                # Encode remaining durability in opacity, preserving the original artwork.
                img=p.transform.rotozoom(icon(n[4],n[3]),angle(s,n),1)
                img.set_alpha(round(255*n[5]/HP[n[3]]))
                screen.blit(img,img.get_rect(center=(x,y)))
        # Fade the final visible fraction to zero without rings or health bars.
        for q in fading[:]:
            kind,size,x,y,remaining,alpha,rotation=q
            img=p.transform.rotozoom(icon(kind,size),rotation,1)
            img.set_alpha(round(alpha*max(0,remaining)/.30))
            screen.blit(img,img.get_rect(center=(x,y)))
            if not paused:
                q[4]-=dt
                q[6]+=90*dt
                q[3]+=(65+min(wave,35)*3)*dt
                if q[4]<=0: fading.remove(q)
        for x,y in shots: p.draw.line(screen,'#ff414b',(x,y),(x,y+15),3)
        # Neon magenta separates hostile projectiles from logos and red player lasers.
        for x,y,_,_ in bombs: p.draw.circle(screen,'#ff00cc',(x,y),5)
        for x,y,_,_,life,color in particles: p.draw.circle(screen,color,(x,y),max(1,int(life*9)))
        if immune<=0 or int(immune*12)%2==0: screen.blit(sprite,sprite.get_rect(center=pos))
        screen.blit(font.render(f'SCORE {score:07}    LIVES {lives}    SWARM {wave}',True,'white'),(20,16))
        screen.blit(font.render('M: SOUND '+('OFF' if muted else 'ON'),True,'#aabbdc'),(W-190,42))
        if swarms: screen.blit(font.render(swarms[-1]['pattern'].upper(),True,'#aabbdc'),(20,42))
        if over or paused:
            overlay=p.Surface((W,H),p.SRCALPHA); overlay.fill((0,0,0,190)); screen.blit(overlay,(0,0))
            for f,t,y in [(big,'GAME OVER' if over else 'PAUSED',H//2-40),(font,'R: RESTART' if over else 'P: RESUME',H//2+30)]:
                img=f.render(t,True,'white'); screen.blit(img,img.get_rect(center=(W//2,y)))
        p.display.flip()

if __name__=='__main__': main()
