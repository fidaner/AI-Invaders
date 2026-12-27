# AI PAC-MAN — GAME DESIGN PHILOSOPHY
# Replace the four classic ghosts with recognizable AI brand marks. Each mark
# has a different pursuit strategy, making visual identity a gameplay cue.
# Collecting pellets rewards exploration; power pellets reverse the predator
# relationship temporarily, creating a choice between escape and pursuit.
# The maze uses a connected tile graph, with smooth movement between junctions.
# Native pygame-ce SVG rendering avoids Cairo and external Windows DLLs.
import math, random, os
from pathlib import Path
from urllib.request import urlopen, Request
from io import BytesIO
import pygame as p

MAZE = (
'#####################',
'#o........#........o#',
'#.###.###.#.###.###.#',
'#...................#',
'#.###.#.#####.#.###.#',
'#.....#...#...#.....#',
'#####.###.#.###.#####',
'#......... .........#',
'#.###.#.#####.#.###.#',
'#.....#.......#.....#',
'#.###.###.#.###.###.#',
'#.........#.........#',
'#.###.#.#####.#.###.#',
'#o....#.......#....o#',
'#####################',
)
T=36; COLS=len(MAZE[0]); ROWS=len(MAZE); HUD=64
DIRS=((1,0),(-1,0),(0,1),(0,-1))
START=(10,13); HOMES=[(8,7),(9,7),(11,7),(12,7)]
NAMES=['ChatGPT','Claude','Grok','Gemini']
FILES=['openai.svg','claude-color.svg','grok.svg','gemini-color.svg']
BASE='https://cdn.jsdelivr.net/npm/@lobehub/icons-static-svg@latest/icons/'
ASSETS=Path(__file__).resolve().parent/'logos'

def add(a,b): return a[0]+b[0],a[1]+b[1]
def legal(a): return 0<=a[0]<COLS and 0<=a[1]<ROWS and MAZE[a[1]][a[0]]!='#'
def neighbors(a): return [add(a,d) for d in DIRS if legal(add(a,d))]
def dist(a,b): return abs(a[0]-b[0])+abs(a[1]-b[1])
def pixel(a): return (round((a[0]+.5)*T),round((a[1]+.5)*T+HUD))

# Cache vector assets and preserve their proportions. White monochrome marks
# remain readable on the dark maze; colored marks retain their SVG fills.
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

def load_logo(i):
    ASSETS.mkdir(exist_ok=True)
    path=ASSETS/FILES[i]
    try:
        data=path.read_bytes() if path.exists() else urlopen(Request(BASE+FILES[i],headers={'User-Agent':'Mozilla/5.0'}),timeout=20).read()
        data_render=data.replace(b'currentColor',b'#ffffff')
        im=render_logo_hd(data_render)
        if not path.exists(): path.write_bytes(data)
        w,h=im.get_size(); s=30/max(w,h)
        return p.transform.smoothscale(im,(max(1,round(w*s)),max(1,round(h*s))))
    except Exception as exc:
        raise SystemExit(f'Cannot load {FILES[i]}. Place the original SVG in {ASSETS}. {exc}')

# A moving actor commits to one corridor segment at a time. Direction changes
# occur at tile centers, preventing wall clipping and allowing buffered input.
class Actor:
    def __init__(self,tile):
        self.tile=tile; self.target=tile; self.progress=0.; self.direction=(0,0)
    def position(self):
        return tuple(a+(b-a)*self.progress for a,b in zip(self.tile,self.target))
    def move(self,dt,speed,choose):
        remaining=dt*speed
        while remaining>1e-8:
            if self.tile==self.target:
                nxt=choose(self)
                if nxt==self.tile: return
                self.target=nxt; self.direction=(nxt[0]-self.tile[0],nxt[1]-self.tile[1])
            step=min(remaining,1-self.progress); self.progress+=step; remaining-=step
            if self.progress>=1-1e-8:
                self.tile=self.target; self.progress=0.

# Breadth-first distances let enemies navigate real corridors instead of
# blindly pursuing a target through walls.
def distances(target):
    from collections import deque
    if not legal(target): target=min(WALK,key=lambda a:dist(a,target))
    q=deque([target]); out={target:0}
    while q:
        a=q.popleft()
        for b in neighbors(a):
            if b not in out: out[b]=out[a]+1; q.append(b)
    return out
WALK=[(x,y) for y,row in enumerate(MAZE) for x,c in enumerate(row) if c!='#']

class Game:
    def __init__(self):
        self.score=0; self.lives=3; self.level=1; self.over=False; self.new_level()
    def new_level(self):
        self.pellets={(x,y) for y,row in enumerate(MAZE) for x,c in enumerate(row) if c=='.'}
        self.power={(x,y) for y,row in enumerate(MAZE) for x,c in enumerate(row) if c=='o'}
        self.reset_positions()
    def reset_positions(self):
        self.player=Actor(START); self.enemies=[Actor(a) for a in HOMES]
        self.want=(0,0); self.fright=0.; self.safe=1.5; self.combo=0; self.cool=[0.]*4
    def player_choice(self,a):
        for d in (self.want,a.direction):
            b=add(a.tile,d)
            if d!=(0,0) and legal(b): return b
        return a.tile
    # Distinct pursuit personalities create complementary pressure. Claude
    # aims ahead, Grok occasionally explores, and Gemini flanks relative to
    # ChatGPT. Frightened enemies instead prefer routes away from the player.
    def enemy_choice(self,i,a):
        opts=neighbors(a.tile); back=add(a.tile,(-a.direction[0],-a.direction[1]))
        if len(opts)>1 and back in opts: opts.remove(back)
        target=self.player.tile; d=self.player.direction
        if self.fright>0:
            ds=distances(target); return max(opts,key=lambda b:ds.get(b,0))
        if i==1: target=add(target,(4*d[0],4*d[1]))
        elif i==2 and random.random()<.45: return random.choice(opts)
        elif i==3:
            ahead=add(target,(2*d[0],2*d[1])); lead=self.enemies[0].tile
            target=(2*ahead[0]-lead[0],2*ahead[1]-lead[1])
        ds=distances(target); return min(opts,key=lambda b:ds.get(b,9999))
    def update(self,dt):
        if self.over: return
        self.fright=max(0,self.fright-dt); self.safe=max(0,self.safe-dt)
        self.player.move(dt,5.8,self.player_choice)
        tile=tuple(round(v) for v in self.player.position())
        if tile in self.pellets: self.pellets.remove(tile); self.score+=10
        if tile in self.power:
            self.power.remove(tile); self.score+=50; self.fright=max(4,9-.5*self.level); self.combo=0
        for i,a in enumerate(self.enemies):
            self.cool[i]=max(0,self.cool[i]-dt)
            if self.cool[i]>0: continue
            a.move(dt,2.7 if self.fright else min(5.4,3.6+.22*self.level),lambda a:self.enemy_choice(i,a))
            if math.dist(a.position(),self.player.position())<.66:
                if self.fright:
                    self.score+=200*2**self.combo; self.combo+=1; self.enemies[i]=Actor(HOMES[i]); self.cool[i]=2
                elif self.safe<=0:
                    self.lives-=1
                    if self.lives==0: self.over=True
                    else: self.reset_positions()
                    return
        if not self.pellets and not self.power: self.level+=1; self.new_level()

def main():
    p.init(); screen=p.display.set_mode((COLS*T,ROWS*T+HUD)); p.display.set_caption('AI Pac-Man')
    clock=p.time.Clock(); font=p.font.Font(None,28); big=p.font.Font(None,58)
    logos=[load_logo(i) for i in range(4)]; game=Game(); paused=False
    keys={p.K_RIGHT:(1,0),p.K_d:(1,0),p.K_LEFT:(-1,0),p.K_a:(-1,0),p.K_UP:(0,-1),p.K_w:(0,-1),p.K_DOWN:(0,1),p.K_s:(0,1)}
    # Render walls, collectibles, actors and HUD in separate visual layers.
    # A blue halo communicates vulnerability without altering brand artwork.
    while True:
        dt=min(clock.tick(60)/1000,.05)
        for e in p.event.get():
            if e.type==p.QUIT or (e.type==p.KEYDOWN and e.key==p.K_ESCAPE): p.quit(); return
            if e.type==p.KEYDOWN:
                if e.key in keys: game.want=keys[e.key]
                elif e.key==p.K_r: game=Game(); paused=False
                elif e.key==p.K_p: paused=not paused
        if not paused: game.update(dt)
        screen.fill((5,7,18))
        for y,row in enumerate(MAZE):
            for x,c in enumerate(row):
                if c=='#':
                    r=p.Rect(x*T+2,y*T+HUD+2,T-4,T-4)
                    p.draw.rect(screen,(12,25,75),r,border_radius=6); p.draw.rect(screen,(43,91,240),r,2,border_radius=6)
        for a in game.pellets: p.draw.circle(screen,(255,218,175),pixel(a),3)
        for a in game.power: p.draw.circle(screen,(255,235,205),pixel(a),7+int(2*math.sin(p.time.get_ticks()/120)))
        for i,a in enumerate(game.enemies):
            pos=pixel(a.position())
            if game.cool[i]>0: continue
            if game.fright: p.draw.circle(screen,(45,125,255),pos,17,2)
            screen.blit(logos[i],logos[i].get_rect(center=pos))
        pos=pixel(game.player.position()); d=game.player.direction
        angle=math.atan2(d[1],d[0]); mouth=.12+.48*abs(math.sin(p.time.get_ticks()/95))
        pts=[pos]+[(pos[0]+15*math.cos(angle+mouth+(2*math.pi-2*mouth)*j/40),pos[1]+15*math.sin(angle+mouth+(2*math.pi-2*mouth)*j/40)) for j in range(41)]
        p.draw.polygon(screen,(255,224,30),pts)
        screen.blit(font.render(f'SCORE {game.score}     LIVES {game.lives}     LEVEL {game.level}',True,(240,240,255)),(16,10))
        screen.blit(font.render(f'POWER {game.fright:.1f}s' if game.fright else 'Arrows / WASD   P: Pause   R: Restart',True,(130,180,255)),(16,36))
        if game.over or paused:
            shade=p.Surface(screen.get_size(),p.SRCALPHA); shade.fill((0,0,0,175)); screen.blit(shade,(0,0))
            for text,f,y in [('GAME OVER' if game.over else 'PAUSED',big,260),('R: Restart' if game.over else 'P: Resume',font,320)]:
                im=f.render(text,True,(255,225,50)); screen.blit(im,im.get_rect(center=(COLS*T//2,y)))
        p.display.flip()

if __name__=='__main__': main()
