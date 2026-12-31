"""Просьбы в чат на английском. По смыслу строка в строку с prompts_ru.py: правим оба файла сразу."""

RULES = '''Code requirements
1. One complete HTML file in a single code block, right in the message. Do not open a separate code panel, do not attach it as a file, do not shorten anything.
2. First line: {mark}. Last line: </html>.
3. Nothing from the internet: no libraries, no fonts, no images, no requests.
4. Put the settings in <head>: <script type="application/json" id="aw-settings">. Inside are title (the name of the wallpaper), about (one sentence: what the wallpaper shows) and properties: from 3 to 8 settings that really change the picture. Types: slider (value, min, max, step), color ("#RRGGBB"), checkbox. Names in Latin letters, starting with a lowercase one; labels (text) in the language of the description. Any value from min to max works without errors.
5. Declare ordinary global functions, the script is not a module:
   livelyPropertyListener(name, value): a setting has changed;
   livelyAudioListener(bands): 128 numbers from 0 to 1, the sound of the computer;
   livelyWallpaperPlaybackChanged(text): if JSON.parse(text).IsPaused, freeze.
6. Full screen, adapts to the window size. Beautiful at once: with no sound and before the first setting arrives. The values in the code are the same as in the settings.
7. Drive the motion by time, not by frames. devicePixelRatio no higher than 1.5. Load under 10% of one core: no shadowBlur, no full-screen blur, no looping over pixels in JavaScript. No sharp flashes.
8. The top left corner stays calm: desktop icons live there.

How a correct answer starts:
{mark}
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<script type="application/json" id="aw-settings">
{{ "title": "Snow over the lake",
  "about": "A mountain lake at night with snow slowly falling over it.",
  "properties": {{
    "speed": {{ "type": "slider", "text": "Speed", "value": 1, "min": 0.1, "max": 3, "step": 0.1 }},
    "moon": {{ "type": "color", "text": "Moon", "value": "#F4F1E0" }},
    "music": {{ "type": "checkbox", "text": "React to music", "value": true }} }} }}
</script>'''

FROM_SCRATCH = '''Make a live wallpaper for Windows: {what}

First decide for yourself.
Is it a scene: a place, a landscape, a room, a character? Then for now only draw the background as one 16:9 picture, with no text and no frame. Leave out whatever is going to move (snow, rain, glints). Do not write the code yet.
Is it a pattern, particles, an abstraction or a music visualizer? Then no picture is needed: write the code right away, following the requirements.

{rules}'''

# для чата, который не рисует картинки: сразу код
FROM_SCRATCH_CODE = '''Make a live wallpaper for Windows: {what}

There will be no pictures: draw everything with code. Write the code right away, following the requirements.

{rules}'''

MARKUP = '''Mark up this picture for a live wallpaper. There is no need to write code: my program will move it. I need you to show exactly what is where.
What should move: {what}

There is a grid on the picture: x goes from 0 to 100 left to right, y from 0 to 100 top to bottom, with lines every 10. Name every place in these numbers: [x, y], tenths are fine. The grid itself is not part of the picture.

Kinds of motion (type)
water: water. area; waves from 0 (calm) to 1 (storm); dir: where the waves go, right and down are positive, for example [0.4, 0.8].
clouds: clouds (only if clouds are really visible in the sky; do not add on a blurred bokeh backdrop or sky with snow already painted on it). area: all of the sky with them; dir; speed from 0.3 to 2.
stars: a starry sky. area; falling: true if falling stars are wanted.
rain: rain. If it is behind a window: glass true and area only over the glass. Outdoors: no area, slant from -0.4 to 0.4.
snow: snow. area if it does not fall everywhere, for example only behind a window; wind from -1 to 1.
fire: fire. area: only the flames and embers, without the logs at the edges and without the walls.
light: a light. at: its center; size: the radius of the lamp itself, of the candle flame, of the disc of the moon or the sun, in shares of the height, like y; kind: candle, lamp, moon or sun; color. Always mark the moon and the sun in the sky.
smoke: steam or smoke. at: where it rises from; size: its height, like y.
fog: fog. area.
sway: what the wind or water moves: branches, grass, a flag, a curtain, a boat. Not furniture, blankets or a whole decorated Christmas tree with lights (unless asked). area; anchor: which edge stays still (top, bottom, left or right). A character's hair: kind hair, their clothes: kind cloth, a rough area is enough for these.
breath: a person, a drawn character or an animal breathes. area: the whole figure. If there is a person and an animal (or two separate creatures), add a separate breath with its own area for each.
blink: they blink. area: the face. Only if it is turned to us and the eyes are open.
gaze: their eyes follow the mouse. area: the face, on the same condition.
rays: a visible beam of light. from: where it shines from; area: the beam itself.
lightning: lightning that is already in the picture. area: around it.
glow: fireflies or dust in the air that are not in the picture. area; kind: fireflies or dust; color.
twinkle: lights that are already in the picture: a distant city, a garland (kind garland), windows, neon signs. area.

What is not in the picture but I may ask for. No area if it is all over the picture. Each can have color, amount from 0.3 to 2 (how many), scale from 0.5 to 2 (how big), speed from 0.3 to 2 and dir
petal: petals.
leaf: falling leaves.
feather: feathers.
confetti: confetti.
heart: hearts.
butterfly: butterflies.
bubble: soap bubbles, or bubbles in water: then area is the water.
star: glitter, magic dust.
spark: sparks. at: where they fly from.
dust: fluff, pollen.
bird: a distant flock of birds. area: the sky.
aurora: northern lights. area: the sky.
rainbow: a rainbow. area: the sky.
meteors: shooting stars. area: the sky.

Rules
1. area: a polygon [[x, y], ...], from 4 to 24 points exactly along the edge. Several separate places: a list of polygons.
2. Outline everything that stands in front of the area (furniture, rocks, people, branches, trees with a small margin around sticking-out tips) in except, with the same kind of polygons.
3. Take what I ask for and add what would move by itself in such a picture. If there is a person, a character or an animal, add breath for each (and for a person also blink, gaze and hair); the program will find the exact eyes, pose and strands by itself. From 2 to 10 motions in total. Do not add what is not in the picture and what I did not ask for.
4. title: the name of the wallpaper, about: one sentence on what it shows, name: a short label for the slider. All in the language of the description.
5. Answer: one JSON code block right in the message, with no explanations and no comments.

What the answer looks like. Write {number} in place of NUMBER
{{ "animated-wall": "NUMBER", "title": "Rainy evening", "about": "A cafe in the evening: rain behind the window, a candle on the table.",
  "effects": [
    {{ "type": "rain", "name": "Rain", "glass": true, "area": [[55.5, 6], [83, 9], [83, 43], [55.5, 47]], "except": [[[70, 36], [78, 34], [79, 45], [70, 46]]] }},
    {{ "type": "light", "name": "Candle", "kind": "candle", "at": [12, 64.5], "size": 1.8, "color": "#FFC98A" }} ] }}'''

AGAIN = '''{what}

Return the whole file again, following the same requirements.
First line: {mark}'''

MARKUP_AGAIN = '''The markup did not work: {what}.
Send all of it again, by the same rules and in the same form: one JSON code block. Write {number} in place of NUMBER'''

ANOTHER = '''Draw another version of the picture for this wallpaper: {what}
Again 16:9, with no text and no frame. Leave out whatever is going to move. Do not write code.'''

# правка живой картинки: сначала в том же разговоре, ниже в новом
MARKUP_EDIT = '''Change this in the live wallpaper: {what}. Leave the rest as it was.
{redraw}Send all of the markup again, by the same rules and in the same form: one JSON code block. Write {number} in place of NUMBER'''
MARKUP_WAS = '''

I already have a markup of this picture, start from it:
{was}

Change this in the wallpaper: {what}. Leave the rest as it was.{redraw}'''
REDRAW = '''Is different motion enough? Then do not touch the picture. Does the picture itself have to change? Then draw it again, also 16:9 and without the grid, and do not send the markup yet.'''

# правка в новом разговоре: чат этих обоев ещё не видел
EDIT_NEW = '''Here is my live wallpaper for Windows, one HTML file:

```html
{html}
```

Change this in it: {what}. Keep everything else and return the whole file, following the requirements.

{rules}'''

ANYTHING = 'everything that would move by itself in such a picture'
EDIT = 'Change this in the wallpaper: {what}. Keep everything else.'
FIX = 'The wallpaper did not work: {what}. Fix it.'
CUT = 'The file is cut off. Send it again, shorter and complete.'
