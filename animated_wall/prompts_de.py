"""Просьбы в чат на немецком. По смыслу строка в строку с prompts_ru.py: правим файлы сразу."""

RULES = '''Anforderungen an den Code
1. Eine vollständige HTML-Datei in einem einzigen Codeblock direkt in der Nachricht. Kein separates Code-Fenster öffnen, nicht als Datei anhängen, nichts kürzen.
2. Erste Zeile: {mark}. Letzte Zeile: </html>.
3. Nichts aus dem Internet: keine Bibliotheken, keine Schriftarten, keine Bilder, keine Anfragen.
4. Lege die Einstellungen in <head> ab: <script type="application/json" id="aw-settings">. Darin stehen title (Name des Hintergrunds), about (ein Satz: was auf dem Hintergrund zu sehen ist) und properties: 3 bis 8 Einstellungen, die das Bild wirklich verändern. Typen: slider (value, min, max, step), color ("#RRGGBB"), checkbox. Namen aus lateinischen Kleinbuchstaben, Beschriftungen (text) in der Sprache der Beschreibung. Jeder Wert von min bis max funktioniert fehlerfrei.
5. Deklariere normale globale Funktionen, das Skript ist kein module:
   livelyPropertyListener(name, value): eine Einstellung wurde geändert;
   livelyAudioListener(bands): 128 Zahlen von 0 bis 1, der Ton des Computers;
   livelyWallpaperPlaybackChanged(text): wenn JSON.parse(text).IsPaused wahr ist, einfrieren.
6. Vollbild, passt sich der Fenstergröße an. Sofort ansprechend: ohne Ton und vor der ersten Einstellung. Die Werte im Code entsprechen denen in den Einstellungen.
7. Berechne die Bewegung zeitbasiert, nicht nach Frames. devicePixelRatio höchstens 1.5. Last unter 10% eines Kerns: kein shadowBlur, kein Vollbild-Weichzeichner, keine Pixelschleifen in JavaScript. Keine harten Blitze.
8. Die obere linke Ecke bleibt ruhig: Dort liegen die Desktop-Symbole.

So beginnt eine richtige Antwort:
{mark}
<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<script type="application/json" id="aw-settings">
{{ "title": "Schnee über dem See",
  "about": "Ein Bergsee bei Nacht, über dem langsam Schnee fällt.",
  "properties": {{
    "speed": {{ "type": "slider", "text": "Geschwindigkeit", "value": 1, "min": 0.1, "max": 3, "step": 0.1 }},
    "moon": {{ "type": "color", "text": "Mond", "value": "#F4F1E0" }},
    "music": {{ "type": "checkbox", "text": "Auf Musik reagieren", "value": true }} }} }}
</script>'''

FROM_SCRATCH = '''Erstelle einen Live-Hintergrund für Windows: {what}

Entscheide zuerst selbst.
Ist es eine Szene: ein Ort, eine Landschaft, ein Zimmer, eine Figur? Dann zeichne jetzt nur den Hintergrund als ein einzelnes 16:9-Bild ohne Text und Rahmen. Lass alles weg, was sich bewegen soll (Schnee, Regen, Reflexe). Schreibe noch keinen Code.
Ist es ein Muster, Partikel, eine Abstraktion oder eine Musikvisualisierung? Dann ist kein Bild nötig: Schreibe den Code sofort nach den Anforderungen.

{rules}'''

# для чата, который не рисует картинки: сразу код
FROM_SCRATCH_CODE = '''Erstelle einen Live-Hintergrund für Windows: {what}

Es gibt keine Bilder: Zeichne alles per Code. Schreibe den Code sofort nach den Anforderungen.

{rules}'''

MARKUP = '''Markiere dieses Bild für einen Live-Hintergrund. Code ist nicht nötig: Das Programm bewegt das Bild selbst. Zeige genau, wo sich was befindet.
Was sich bewegen soll: {what}

Auf dem Bild liegt ein Raster: x läuft von links nach rechts von 0 bis 100, y von oben nach unten von 0 bis 100, Linien alle 10. Gib jede Stelle in diesen Zahlen an: [x, y], Zehntel sind erlaubt. Zähle das Raster selbst nicht als Teil des Bildes.

Welche Bewegungen es gibt (type)
water: Wasser. area; waves von 0 (ruhig) bis 1 (Sturm); dir: wohin die Wellen ziehen, nach rechts und unten positiv, zum Beispiel [0.4, 0.8].
clouds: Wolken (nur wenn am Himmel wirklich Wolken zu sehen sind, nicht auf unscharfem Bokeh-Hintergrund und nicht am Himmel mit schon gemaltem Schnee). area: der gesamte Himmel mit ihnen; dir; speed von 0.3 bis 2.
stars: Sternenhimmel. area; falling: true, wenn Sternschnuppen gewünscht sind.
rain: Regen. Wenn er vor dem Fenster fällt: glass true und area nur über dem Glas. Draußen: ohne area, slant von -0.4 bis 0.4.
snow: Schnee. area, wenn er nicht überall fällt, zum Beispiel nur vor dem Fenster; wind von -1 bis 1.
fire: Feuer. area: nur Flammen und Glut, ohne Holzscheite am Rand und ohne Wände.
light: Licht. at: Mittelpunkt; size: Radius der Lampe, der Kerzenflamme, der Mond- oder Sonnenscheibe als Anteil der Höhe wie y; kind: candle, lamp, moon oder sun; color. Mond und Sonne am Himmel immer markieren.
smoke: Dampf oder Rauch. at: wo er aufsteigt; size: Höhe wie y.
fog: Nebel. area.
sway: Was Wind oder Wasser bewegt: Zweige, Gras, Flagge, Vorhang, Boot. Keine Möbel, keine Decken und keinen ganzen geschmückten Weihnachtsbaum mit Lichtern (außer auf Wunsch). area; anchor: welche Kante fest bleibt (top, bottom, left oder right). Haare einer Figur: kind hair, Kleidung: kind cloth, dafür reicht eine grobe area.
breath: Eine Person, eine gezeichnete Figur oder ein Tier atmet. area: die ganze Figur. Wenn eine Person und ein Tier (oder zwei verschiedene Wesen) nebeneinander sind, erstelle für jedes ein eigenes breath mit eigener area.
blink: Blinzeln. area: das Gesicht. Nur wenn es uns zugewandt ist und die Augen offen sind.
gaze: Die Augen folgen der Maus. area: das Gesicht, gleiche Bedingung.
rays: Sichtbarer Lichtstrahl. from: woher das Licht scheint; area: der Strahl selbst.
lightning: Ein Blitz, der schon im Bild ist. area: rund um den Blitz.
glow: Glühwürmchen oder Staub in der Luft, die noch nicht im Bild sind. area; kind: fireflies oder dust; color.
twinkle: Lichter, die schon im Bild sind: Stadt in der Ferne, Lichterkette (kind garland), Fenster, Leuchtschilder. area.

Was nicht im Bild ist, aber gewünscht sein kann. Ohne area, wenn es über das ganze Bild gilt. Jedes erlaubt color, amount von 0.3 bis 2 (Menge), scale von 0.5 bis 2 (Größe), speed von 0.3 bis 2 und dir
petal: Blütenblätter.
leaf: fallende Blätter.
feather: Federn.
confetti: Konfetti.
heart: Herzen.
butterfly: Schmetterlinge.
bubble: Seifenblasen oder Blasen im Wasser: dann area des Wassers.
star: Glitzer, Feenstaub.
spark: Funken. at: woher sie fliegen.
dust: Pollen, Flaum.
bird: Vogelschwarm in der Ferne. area: Himmel.
aurora: Polarlicht. area: Himmel.
rainbow: Regenbogen. area: Himmel.
meteors: Sternschnuppen. area: Himmel.

Regeln
1. area: Polygon [[x, y], ...], 4 bis 24 Punkte genau an der Kante. Mehrere getrennte Stellen: eine Liste von Polygonen.
2. Alles, was den Bereich verdeckt (Möbel, Felsen, Personen, Zweige, Bäume mit etwas Abstand um herausragende Spitzen), mit gleichen Polygonen in except umranden.
3. Übernimm das Gewünschte und ergänze, was sich auf so einem Bild von selbst bewegen würde. Gibt es eine Person, eine Figur oder ein Tier: ergänze breath für jedes (und bei einer Person zusätzlich blink, gaze und Haare); genaue Augen, Haltung und Strähnen findet das Programm selbst. Insgesamt 2 bis 10 Bewegungen. Nichts hinzufügen, was weder im Bild noch gewünscht ist.
4. title: Name des Hintergrunds, about: ein Satz darüber, was darauf zu sehen ist, name: kurze Beschriftung für den Regler. Alles in der Sprache der Beschreibung.
5. Antwort: ein einzelner JSON-Codeblock direkt in der Nachricht, ohne Erklärungen und ohne Kommentare.

So sieht die Antwort aus. Schreibe {number} anstelle von NUMMER
{{ "animated-wall": "NUMMER", "title": "Regnerischer Abend", "about": "Ein Café am Abend: Vor dem Fenster regnet es, auf dem Tisch brennt eine Kerze.",
  "effects": [
    {{ "type": "rain", "name": "Regen", "glass": true, "area": [[55.5, 6], [83, 9], [83, 43], [55.5, 47]], "except": [[[70, 36], [78, 34], [79, 45], [70, 46]]] }},
    {{ "type": "light", "name": "Kerze", "kind": "candle", "at": [12, 64.5], "size": 1.8, "color": "#FFC98A" }} ] }}'''

AGAIN = '''{what}

Gib die ganze Datei erneut zurück, nach denselben Anforderungen.
Erste Zeile: {mark}'''

MARKUP_AGAIN = '''Die Markierung hat nicht gepasst: {what}.
Sende sie erneut vollständig, nach denselben Regeln und im selben Format: ein einzelner JSON-Codeblock. Schreibe {number} anstelle von NUMMER'''

ANOTHER = '''Zeichne für diesen Hintergrund eine andere Bildvariante: {what}
Wieder in 16:9, ohne Text und Rahmen. Lass alles weg, was sich bewegen soll. Schreibe keinen Code.'''

# правка живой картинки: сначала в том же разговоре, ниже в новом
MARKUP_EDIT = '''Ändere an diesem Live-Hintergrund: {what}. Lass alles andere wie es war.
{redraw}Sende die Markierung erneut vollständig, nach denselben Regeln und im selben Format: ein einzelner JSON-Codeblock. Schreibe {number} anstelle von NUMMER'''
MARKUP_WAS = '''

Für dieses Bild gibt es schon eine Markierung, nimm sie als Grundlage:
{was}

Ändere an diesem Hintergrund: {what}. Lass alles andere wie es war.{redraw}'''
REDRAW = '''Reicht eine andere Bewegung? Dann lass das Bild unverändert. Muss das Bild selbst geändert werden? Dann zeichne es neu, wieder in 16:9 und ohne Raster, und sende noch keine Markierung.'''

# правка в новом разговоре: чат этих обоев ещё не видел
EDIT_NEW = '''Hier ist der Live-Hintergrund für Windows, eine einzelne HTML-Datei:

```html
{html}
```

Ändere darin: {what}. Behalte alles andere bei und gib die ganze Datei nach den Anforderungen zurück.

{rules}'''

ANYTHING = 'alles, was sich auf so einem Bild von selbst bewegen würde'
EDIT = 'Ändere am Hintergrund: {what}. Behalte alles andere bei.'
FIX = 'Der Hintergrund hat nicht funktioniert: {what}. Korrigiere das.'
CUT = 'Die Datei wurde abgeschnitten. Sende sie erneut, kürzer und vollständig.'
