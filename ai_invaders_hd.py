# AI INVADERS — GAME DESIGN PHILOSOPHY
# This game reinterprets the classic Space Invaders format by replacing alien
# invaders with the recognizable logos of ChatGPT, Claude, Grok, and Gemini.
# The player controls a human-operated spacecraft facing an organized formation
# of artificial intelligence systems. The contrast between contemporary AI
# branding and retro arcade mechanics gives the game its visual identity.
# The four brands function as enemy categories with distinct score values,
# while sharing the same movement and attack rules. Their scores represent
# arcade rewards based on formation position, rather than AI capabilities.
# The central gameplay loop is movement, aiming, shooting, dodging, and
# clearing waves. Escalating pressure rewards accuracy and reaction speed.
# The dark starfield, cyan player ship, red enemy projectiles, and recognizable
# logos create a readable visual hierarchy with minimal interface clutter.
# The design uses Pygame's native SVG support to avoid external Cairo DLLs.

import pygame as p
import math, random
# Initialize the game window, timing system, and rendering resources.
p.init()
W,H=900,700
screen=p.display.set_mode((W,H)); p.display.set_caption('AI Invaders')
clock=p.time.Clock(); font=p.font.SysFont('consolas',24); big=p.font.SysFont('consolas',52,bold=True)
colors=['#10a37f','#d97757','#eeeeee','#819cff']
from pathlib import Path
from urllib.request import urlopen, Request
from io import BytesIO

# Cache downloaded logo assets beside the script for reuse on later launches.
ASSETS = Path(__file__).resolve().parent / 'logos'
ASSETS.mkdir(exist_ok=True)
BASE = 'https://cdn.jsdelivr.net/npm/@lobehub/icons-static-svg@latest/icons/'
FILES = ['openai.svg', 'claude-color.svg', 'grok.svg', 'gemini-color.svg']

# Load the original vector artwork and fit it into a consistent enemy sprite.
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

def logo(i):
 # Download each asset only when its local cached copy is missing.
 path = ASSETS / FILES[i]
 if not path.exists():
  try:
   with urlopen(Request(BASE + FILES[i], headers={'User-Agent':'Mozilla/5.0'}), timeout=20) as response:
    data = response.read()
   render_logo_hd(data.replace(b'currentColor', b'#ffffff'))
   path.write_bytes(data)
  except Exception as exc:
   raise SystemExit(f'Logo indirilemedi: {FILES[i]}. SVG dosyasini {ASSETS} klasorune koyun. {exc}')
 data = path.read_bytes()
 # Monochrome marks use white on the dark game background.
 if i in (0, 2):
  data = data.replace(b'currentColor', b'#ffffff')
 try:
  image = render_logo_hd(data)
 except p.error as exc:
  raise SystemExit(f'SVG okunamadi: {path}: {exc}')
 # Preserve the logo aspect ratio while normalizing its maximum dimension.
 w, h = image.get_size()
 scale = 48 / max(w, h)
 image = p.transform.smoothscale(image, (max(1, round(w*scale)), max(1, round(h*scale))))
 tile = p.Surface((48, 48), p.SRCALPHA)
 tile.blit(image, image.get_rect(center=(24, 24)))
 return tile
# Preload all four enemy sprites to avoid loading assets during gameplay.
logos=[logo(i) for i in range(4)]
# Generate a static starfield to establish the space setting without distractions.
stars=[(random.randrange(W),random.randrange(H),random.randrange(1,3)) for _ in range(130)]
# Build a formation of forty enemies: one row per AI brand, ten per row.
def wave(): return [[150+c*65,85+r*58,r] for r in range(4) for c in range(10)]
# Restore the initial player position, three lives, score, wave, and timers.
def reset(): return 450,3,0,1,wave(),[],[],[],1,0,0,False
x,lives,score,level,enemies,shots,bombs,particles,direction,cool,immune,over=reset()
# Main game loop: process input, update simulation, render, and repeat.
while True:
 # Use elapsed seconds for frame-rate-independent movement and cap long frames.
 dt=min(clock.tick(60)/1000,0.05)
 # Handle quitting and restarting through discrete keyboard events.
 for e in p.event.get():
  if e.type==p.QUIT or (e.type==p.KEYDOWN and e.key==p.K_ESCAPE): p.quit(); raise SystemExit
  if e.type==p.KEYDOWN and e.key==p.K_r and over: x,lives,score,level,enemies,shots,bombs,particles,direction,cool,immune,over=reset()
 # Read held keys for continuous horizontal movement and firing.
 keys=p.key.get_pressed()
 # Freeze combat after defeat while keeping the interface responsive.
 if not over:
  # Constrain the spacecraft to the visible playfield.
  x=max(25,min(W-25,x+((keys[p.K_RIGHT] or keys[p.K_d])-(keys[p.K_LEFT] or keys[p.K_a]))*380*dt))
  # Track firing cooldown and temporary damage immunity in seconds.
  cool-=dt; immune-=dt
  # Limit the firing rate to encourage timing and aiming.
  if keys[p.K_SPACE] and cool<=0: shots.append([x,H-65]); cool=.22
  # Increase formation speed with each level and each destroyed enemy.
  speed=35+level*12+(40-len(enemies))*1.5
  # Reverse the entire formation at a screen edge and advance it downward.
  if any(not 30<=a[0]+direction*speed*dt<=W-30 for a in enemies):
   direction*=-1
   for a in enemies:a[1]+=22
  for a in enemies:a[0]+=direction*speed*dt
  # Select random attackers, with a higher firing frequency on later levels.
  if enemies and random.random()<dt*(1.1+level*.35):
   a=random.choice(enemies); bombs.append([a[0],a[1]+24])
  # Move player projectiles upward and check rectangular enemy hit regions.
  for b in shots[:]:
   b[1]-=530*dt
   if b[1]<0: shots.remove(b); continue
   for a in enemies[:]:
    if abs(a[0]-b[0])<24 and abs(a[1]-b[1])<24:
     # Award points according to enemy row and remove the consumed projectile.
     enemies.remove(a); shots.remove(b); score+=10*(4-a[2]);
     # Create short-lived, brand-colored explosion particles as hit feedback.
     for _ in range(18):particles.append([a[0],a[1],random.uniform(-150,150),random.uniform(-150,150),.5,colors[a[2]]])
     break
  # Move hostile projectiles downward and detect collisions with the player.
  for b in bombs[:]:
   b[1]+=(190+level*15)*dt
   if b[1]>H: bombs.remove(b)
   elif abs(b[0]-x)<24 and abs(b[1]-(H-42))<20:
    bombs.remove(b)
    # Provide a brief recovery window so consecutive hits cannot drain lives instantly.
    if immune<=0:lives-=1; immune=1.5
  # End the game when lives run out or the formation reaches the defense line.
  if lives<=0 or any(a[1]>H-100 for a in enemies):over=True
  # Reward a cleared wave with a fresh formation and increased difficulty.
  if not enemies and not over:level+=1; enemies=wave(); bombs=[]; shots=[]; direction=1
 # Render the background first, then sprites and projectiles in foreground layers.
 screen.fill('#080b19')
 for sx,sy,r in stars:p.draw.circle(screen,'#39415c',(sx,sy),r)
 for a in enemies:screen.blit(logos[a[2]],(a[0]-24,a[1]-24))
 for b in shots:p.draw.rect(screen,'#69faff',(b[0]-2,b[1],4,15),border_radius=2)
 for b in bombs:p.draw.circle(screen,'#ff526e',(int(b[0]),int(b[1])),5)
 # Animate and expire explosion particles independently of combat state.
 for q in particles[:]:
  q[0]+=q[2]*dt;q[1]+=q[3]*dt;q[4]-=dt
  if q[4]<=0:particles.remove(q)
  else:p.draw.circle(screen,q[5],(int(q[0]),int(q[1])),max(1,int(q[4]*7)))
 # Blink the player ship during temporary immunity to communicate its state.
 if immune<=0 or int(immune*12)%2==0:p.draw.polygon(screen,'#69faff',[(x,H-65),(x-24,H-25),(x,H-34),(x+24,H-25)])
 # Keep score, remaining lives, and level visible in a compact HUD.
 screen.blit(font.render(f'SCORE {score:06}     LIVES {lives}     LEVEL {level}',True,'white'),(20,18))
 # Darken the playfield and display the final score and restart instruction.
 if over:
  overlay=p.Surface((W,H),p.SRCALPHA);overlay.fill((0,0,0,190));screen.blit(overlay,(0,0))
  for f,t,y in [(big,'GAME OVER',H//2-60),(font,f'SCORE: {score}   |   R: RESTART',H//2+15)]:
   img=f.render(t,True,'white');screen.blit(img,img.get_rect(center=(W//2,y)))
 # Present the completed frame to the player.
 p.display.flip()
