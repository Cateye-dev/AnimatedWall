"""Просьбы и слова поиска на остальных языках. Программа понимает русский и английский (wishes.py, things.py, foreign.py), а знакомые
слова других языков здесь переводим на английский. Так у нового языка нет своих правил, и сломать чужие он не может.

Строка словаря: английское слово: как его говорят. Звёздочка в конце: дальше любые буквы. Пусто слева: слово ничего не меняет.
Чего в словаре нет, того не угадываем: в просьбе это останется чату, а в поиске спросим Википедию на этом языке.
"""
import re
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache

from . import lang

RUSSIAN = re.compile('[а-яё]', re.I)
NAMES = {'pt-BR': 'pt', 'zh-CN': 'zh', 'zh-TW': 'zh'}   # у двух видов китайского словарь общий, в нём обе письменности
SOLID = ('ja', 'zh')                                   # слова пишут без пробелов
STRICT = ('de', 'vi', 'ko', *SOLID)                    # значки над буквами меняют смысл. В остальных языках их часто не пишут
MARKS = str.maketrans('，、。；：！？　', ',,.;:!? ')
LETTERS = {'ł': 'l', 'đ': 'd', 'ı': 'i', 'œ': 'oe', 'æ': 'ae', 'ß': 'ss'}
LATE = ('ja', 'ko', 'tr')                             # отказ и место стоят после слова
THERE = {name: re.compile(words) for name, words in {'ja': r'\|(?:に|で|の(?:上|中|下|周|そば|向こう|前|後))', 'zh': '\\|(?:上|里|裡|中|旁|边|邊|下(?!雨|雪))',
                                                     'ko': r'에(?:서)?\||\| ?(?:위|안|속|아래|옆|주변|앞|뒤)', 'tr': r'(?<!per)[dt][ae](?:ki)?\||\| (?:uzerin|ustun|icin|altin|yanin|arkasin)d?e'}.items()}
KOREAN = r'(?:들|이|가|은|는|을|를|도|와|과|로|으로|에|에서|의|만|이랑|랑|하고)*'      # частицы приклеены к слову

THINGS = {'rain', 'snow', 'blizzard', 'stars', 'starry sky', 'fog', 'fireflies', 'water', 'sea', 'ocean', 'lake', 'river', 'waves', 'waterfall', 'sky', 'clouds',
          'fire', 'campfire', 'fireplace', 'lava', 'light', 'lamp', 'fairy lights', 'candle', 'lantern', 'moon', 'sun', 'city', 'window', 'wind', 'trees', 'branches', 'leaves',
          'falling leaves', 'autumn leaves', 'grass', 'flag', 'curtain', 'hair', 'clothes', 'dress', 'cloak', 'breathing', 'blinking', 'look at', 'smoke', 'steam',
          'rays', 'lightning', 'petals', 'feathers', 'confetti', 'hearts', 'butterflies', 'birds', 'bubbles', 'sparkles', 'sparks', 'pollen', 'aurora borealis',
          'rainbow', 'shooting stars', 'music'}
AGAINST = {'fast': 'slow', 'slow': 'fast', 'big': 'small', 'small': 'big', 'strong': 'weak', 'weak': 'strong', 'bright': 'dim', 'dim': 'bright', 'dense': 'weak'}
TOO = {'too fast': 'slow', 'too slow': 'fast'}
JOINS = ('and', 'but', 'with')
PLACES = ('in', 'on', 'at', 'over', 'under', 'near', 'behind')
IDLE = {'no', 'more', 'less', 'add', 'make', 'everything', 'picture', 'wallpaper', 'move', 'animate', *PLACES, *JOINS}      # в поиске не нужны

TABLES = {
    'de': '''
rain: regen, regnet, regnen, regentropfen, nieselregen, regenschauer
snow: schnee, schneit, schneien, schneeflocke*, schneefall
blizzard: schneesturm, schneestürme
snowman: schneemann, schneemänner
stars: stern, sterne, sternen
starry sky: sternenhimmel, sternennacht
shooting stars: sternschnuppe*, meteor*, fallende sterne
milky way: milchstraße
fog: nebel, nebels, dunst, nebelschwaden
fireflies: glühwürmchen
water: wasser, wassers
sea: meer, meere, meeres
sea coast: meeresküste
ocean: ozean*
lake: see, seen, sees
mountain lake: bergsee*
river: fluss, flüsse, flusses, bach, bäche
waves: welle, wellen
waterfall: wasserfall, wasserfälle
pond: teich*
underwater: unterwasser*, unter wasser
sky: himmel, himmels
clouds: wolke, wolken
storm clouds: gewitterwolke*
skyscrapers: wolkenkratzer*
fire: feuer, flamme, flammen
fireworks: feuerwerk*
firefighters: feuerwehr*
campfire: lagerfeuer
fireplace: kamin*
lava: lava
light: licht, lichter, lichtern, lichts
lamp: lampe, lampen
fairy lights: lichterkette, lichterketten, girlande*, weihnachtsbeleuchtung
candle: kerze, kerzen
lantern: laterne*
moon: mond, mondes, mondlicht
full moon: vollmond
sun: sonne
rays: sonnenstrahl*, lichtstrahl*, strahl, strahlen
city: stadt, städte, städten
city night: stadt bei nacht, nächtliche stadt
old town: altstadt
window: fenster, fenstern, fensters
wind: wind, winde
trees: baum, bäume, bäumen
christmas tree: weihnachtsbaum, tannenbaum
christmas: weihnachten
branches: ast, äste, ästen, zweig, zweige, zweigen
leaves: blatt, blätter, blättern, laub
autumn leaves: herbstblatt, herbstblätter*, herbstlaub, laubfall
petals: blütenblatt, blütenblätter*, rosenblätter*, kirschblütenblätter*
cherry blossom: kirschblüte*
grass: gras, gräser
flag: flagge*, fahne*
curtain: vorhang, vorhänge*, gardine*
hair: haar, haare, haaren
clothes: kleidung, gewand, stoff
dress: kleid, kleider, rock
cloak: mantel, umhang
breathing: atmen, atmet, atmung, atem
blinking: blinzel*, zwinker*
look at: schau, schaut, blickt, blicken, blick folgt
view over: blick auf, aussicht auf
follow: folgt, folgen, verfolgt
mouse: maus, mauszeiger, cursor
smoke: rauch, rauchs
steam: dampf*
lightning: blitz, blitze, blitzen, gewitter
feathers: feder, federn
confetti: konfetti
hearts: herz, herzen, herzchen
butterflies: schmetterling*, falter
birds: vogel, vögel, vögeln, vogelschwarm, möwe*
bubbles: blase, blasen, seifenblase*
sparkles: glitzer*, funkeln
sparks: funke, funken, funkenflug
pollen: pollen, pusteblume*, flaum
aurora borealis: polarlicht*, nordlicht*
rainbow: regenbogen, regenbögen
music: musik
colours: farbe, farben, farbiger
fall: fallen, fällt, fallend*, herunterfallen, rieseln, rieselt
fly: fliegen, fliegt, fliegend*, schweben, schwebt
fast: schnell*
slow: langsam*, ruhiger
big: groß, große, großen, größer, größere, größeren, riesig*
small: klein, kleine, kleinen, kleiner, kleinere, winzig*
strong: stark, starker, starke, stärker, kräftig*
weak: schwach, schwächer, sanft, sanfter
bright: hell, heller, helle
dim: dunkler, gedimmt, matter
dense: dicht, dichter
more: mehr
less: weniger
few: wenig, wenige, ein paar, paar
many: viel, viele, vielen
left to right: von links nach rechts
right to left: von rechts nach links
to the left: nach links
to the right: nach rechts
upwards: nach oben, aufwärts, steigen, steigt
downwards: nach unten, abwärts
white: weiß*
black: schwarz, schwarze*
black forest: schwarzwald
grey: grau*, silber*
red: rot, rote, roten, roter, rotes
orange: orange*
yellow: gelb*
gold: gold, golden, goldene*
green: grün*
cyan: türkis*, hellblau*
blue: blau*
purple: lila, violett*
pink: rosa, pink*
brown: braun*
add: hinzufügen, füge, hinzu, dazu, ergänze
no: ohne, kein, keine, keinen, nicht, entferne, entfernen, weg, ausschalten, abschalten, löschen, stoppen, anhalten, stillsteh*, stehen still, steht still, still stehen
move: bewegen, bewegt, bewege, bewegung
animate: belebe, beleben, belebt, lebendig, animieren, animiere
make: mach, mache, machen
everything: alles
picture: bild, bilder, bildes, foto, fotos
wallpaper: hintergrund*, live-hintergrund*
cat: katze, katzen, kater, kätzchen
dog: hund, hunde, hunden
horse: pferd, pferde, pferden
wolf: wolf, wölfe
fox: fuchs, füchse
bear: bär, bären
deer: hirsch*, reh, rehe
dragon: drache, drachen
fish: fisch, fische, fischen
owl: eule*
lion: löwe*
whale: wal, wale
dolphin: delfin*
turtle: schildkröte*
jellyfish: qualle*
animal: tier, tiere, tieren
car: auto, autos
train: zug, züge, zügen
tram: straßenbahn*
motorcycle: motorrad, motorräder
ship: schiff, schiffe, schiffen
sailing ship: segelschiff*
fishing boat: fischerboot*
boat: boot, boote, booten
airplane: flugzeug*
spaceship: raumschiff*
robot: roboter*
door: tür, türen
clock: uhr, uhren
woman: frau, frauen
man: mann, männer
girl: mädchen
boy: junge, jungen
child: kind, kinder, kindern
people: mensch, menschen, person, personen, leute
eyes: auge, augen
face: gesicht, gesichter
knight: ritter*
mountains: berg, berge, bergen, gebirge
alps: alpen
hills: hügel*
valley: tal, täler
cliffs: klippe*, felsen
forest: wald, wälder, wäldern
autumn forest: herbstwald
winter forest: winterwald
pine forest: nadelwald, kiefernwald, tannenwald
jungle: dschungel
night: nacht, nächte, nachts
morning: morgen, morgens
evening: abend, abends
sunset: sonnenuntergang*
sunrise: sonnenaufgang*, morgendämmerung
autumn: herbst*
winter: winter*
spring: frühling*
summer: sommer*
castle: burg, burgen, schloss, schlösser
palace: palast, paläste
church: kirche*, kathedrale*
tower: turm, türme
space: weltraum, weltall
galaxy: galaxie*
nebula: sternennebel
planet: planet*
earth: erde
rocket: rakete*
volcano: vulkan*
storm: sturm, stürme
ice: eis
field: feld, felder, wiese, wiesen
flower field: blumenfeld*, blumenwiese*
flowers: blume, blumen
roses: rose
sunflowers: sonnenblume*
lavender: lavendel*
village: dorf, dörfer
house: haus, häuser
street: straße, straßen
bridge: brücke*
harbor: hafen, häfen
beach: strand, strände
coast: küste*
island: insel, inseln
desert: wüste*
cave: höhle*
road: weg durch, landstraße
garden: garten, gärten
room: zimmer, innenraum
lighthouse: leuchtturm, leuchttürme
coffee: kaffee
library: bibliothek*
books: buch, bücher
fantasy: zauber*, magisch*
old: alt, alte, alten, altes, alter
abandoned: verlassen*
cozy: gemütlich*
calm: ruhig, ruhige*
dark: dunkel, dunkle*
landscape: landschaft*
nature: natur
painting: gemälde, malerei
watercolor: aquarell*
abstract: abstrakt*
in: in, im
on: auf, am, an
at: bei
over: über
under: unter
near: neben, vor, um
behind: hinter
and: und
but: aber
with: mit
too fast: zu schnell, viel zu schnell
too slow: zu langsam
less: zu viel, zu viele
pink roses: rosen
volcano: vulkane
roof: dach, dächer*
: der, die, das, den, dem, des, ein, eine, einem, einen, einer, eines, es, er, sie, bitte, etwas, bisschen, leicht, leichter, sehr, lass, lasse, soll, sollen, wird, werden, sich, zu, zum, zur, von, vom, aus, durch, für, ist, sind, so, noch, auch, mir, meine*, schön*, desktop
''',
    'es': '''
rain: lluvia*, llueve, llover, llueva, lloviendo, llovizna
snow: nieve, nieva, nevar, nevada, nevando, copo* de nieve, copos
blizzard: ventisca*
stars: estrella, estrellas
starry sky: cielo estrellado, noche estrellada
shooting stars: estrella* fugaz, estrellas fugaces, lluvia de estrellas, meteoro*
milky way: via lactea
fog: niebla*, neblina*, bruma*
fireflies: luciernaga*
water: agua, aguas
sea: mar, mares
ocean: oceano*
lake: lago, lagos, laguna
river: rio, rios, arroyo*
waves: ola, olas, onda, ondas
waterfall: cascada*, catarata*
sky: cielo, cielos
clouds: nube, nubes
fire: fuego, llama, llamas
fireworks: fuegos artificiales
campfire: hoguera*, fogata*
fireplace: chimenea*
lava: lava
light: luz, luces
lamp: lampara*
fairy lights: guirnalda*, luces de navidad, luces navidenas
candle: vela, velas
lantern: farol, faroles, farola*, linterna*
moon: luna
full moon: luna llena
sun: sol
rays: rayo* de sol, rayo* de luz, haz de luz
city: ciudad, ciudades
window: ventana*
wind: viento*
trees: arbol, arboles
branches: rama, ramas
leaves: hoja, hojas
grass: hierba*, cesped, pasto
flag: bandera*
curtain: cortina*
hair: pelo, cabello*
clothes: ropa
dress: vestido*, falda*
cloak: capa, capas
breathing: respira*, respire*
blinking: parpade*
look at: mira, miran, mirar, mirada
follow: sigue, siguen, sigan
mouse: raton, cursor
smoke: humo
steam: vapor
lightning: rayo, rayos, relampago*, tormenta electrica
petals: petalo*
cherry blossom: cerezo* en flor, flor* de cerezo
feathers: pluma, plumas
confetti: confeti
hearts: corazon, corazones, corazoncito*
butterflies: mariposa*
birds: pajaro*, ave, aves, gaviota*
bubbles: burbuja*, pompa*
sparkles: destello*, purpurina, brillantina
sparks: chispa*
pollen: polen, diente* de leon, pelusa*
aurora borealis: aurora*
rainbow: arcoiris, arco iris
music: musica
colours: color, colores
fall: cae, caen, caer, caiga, caigan, cayendo, caida
fly: vuela, vuelan, volar, volando, vuele, vuelen
fast: rapid*, deprisa, acelera
slow: lent*, despacio
big: grande, grandes, gigante*
small: pequen*, diminut*
strong: fuerte*, intens*
weak: suave*, debil*
bright: brillante*, claro, clara
dim: tenue*, oscuro, oscura
dense: dens*
more: mas
less: menos
few: poc*, algunos, algunas
many: mucho*, mucha*
to the left: a la izquierda, hacia la izquierda
to the right: a la derecha, hacia la derecha
upwards: hacia arriba, suben, sube
downwards: hacia abajo
white: blanc*
black: negr*
grey: gris*, platead*
red: rojo*, roja*
orange: naranja*
yellow: amarill*
gold: dorad*, oro
green: verde*
cyan: turquesa*, celeste*
blue: azul, azules
purple: morad*, violeta*, purpura*
pink: rosa, rosad*
brown: marron*
add: anade*, anadir, agrega*, pon, poner
no: sin, no, quita*, elimina*, apaga*, ningun*, para de, deten*, quiet*, inmovil*
move: mueve, mueven, mover, mueva*, movimiento
animate: anima, animar, anima la, vida
make: haz, hacer, haga*
everything: todo, toda, todos, todas
picture: imagen, imagenes, foto, fotos, dibujo*
wallpaper: fondo de pantalla, fondos de pantalla, fondo, fondos
cat: gato*, gata*
dog: perr*
horse: caballo*
wolf: lobo*
fox: zorro*
bear: oso, osos
deer: ciervo*, venado*
dragon: dragon*
fish: pez, peces
animal: animal, animales
car: coche*, auto, autos, carro*
train: tren, trenes
ship: barco*
boat: bote, botes, barca*
airplane: avion, aviones
robot: robot*
door: puerta*
clock: reloj*
woman: mujer*
man: hombre*
girl: chica*, nina, ninas
boy: chico*, nino
child: ninos
people: gente, persona*
eyes: ojo, ojos
face: cara, rostro*
mountains: montana*
forest: bosque*
night: noche, noches
evening: tarde, atardeceres
sunset: atardecer, puesta de sol, ocaso
sunrise: amanecer*, alba
autumn: otono
winter: invierno
spring: primavera
summer: verano
castle: castillo*
space: espacio, cosmos
galaxy: galaxia*
planet: planeta*
field: campo*, prado*
flowers: flor, flores
village: pueblo*, aldea*
house: casa, casas
street: calle*
bridge: puente*
beach: playa*
island: isla, islas
desert: desierto*
road: camino*, carretera*
garden: jardin*
room: habitacion*, cuarto
lighthouse: faro, faros
coffee: cafe
books: libro*
old: viej*, antigu*
in: en, dentro de
over: sobre, encima de
under: bajo, debajo de
near: cerca de, junto a
behind: detras de, tras
and: y, e
but: pero
with: con
too fast: demasiado rapid*, muy rapid*
too slow: demasiado lent*, muy lent*
less: demasiad*
pink roses: rosas
volcano: volcan, volcanes
storm: tormenta*
tower: torre*
hills: colina*
valley: valle*
coast: costa*
cave: cueva*
rocket: cohete*
whale: ballena*
turtle: tortuga*
jellyfish: medusa*
dolphin: delfin*
owl: buho*
lion: leon, leones
abstract: abstract*
landscape: paisaje*
nature: naturaleza
painting: pintura*
calm: tranquil*
cozy: acogedor*
christmas: navidad
roof: tejado*, techo*
: tan
: el, la, los, las, un, una, unos, unas, de, del, al, a, que, un poco, poco a poco, ligeramente, algo, por favor, muy, se, me, este, esta, esto, lo, le, es, hay, quiero, mi, por, brille, brilla, brillen
''',
    'pt': '''
rain: chuva, chuvas, chove, chover, chuvisco, garoa
snow: neve, neva, nevar, nevando, nevasca, floco* de neve
stars: estrela, estrelas
starry sky: ceu estrelado, noite estrelada
shooting stars: estrela* cadente*, chuva de estrelas, chuva de meteoros, meteoro*
milky way: via lactea
fog: nevoa*, neblina*, nevoeiro*
fireflies: vaga lume, vaga lumes, vagalume*
water: agua, aguas
sea: mar, mares
ocean: oceano*
lake: lago, lagos, lagoa*
river: rio, rios, riacho*
waves: onda, ondas
waterfall: cachoeira*, cascata*
sky: ceu, ceus
clouds: nuvem, nuvens
fire: fogo, chama, chamas
fireworks: fogos de artificio
campfire: fogueira*
fireplace: lareira*
lava: lava
light: luz, luzes
lamp: lampada*, luminaria*
fairy lights: guirlanda*, pisca pisca, luzes de natal, luzes natalinas
candle: vela, velas
lantern: lanterna*
moon: lua
full moon: lua cheia
sun: sol
rays: raio* de sol, raio* de luz, feixe*
city: cidade*
window: janela*
wind: vento*
trees: arvore*
branches: galho*, ramo, ramos
leaves: folha, folhas
grass: grama, capim, relva
flag: bandeira*
curtain: cortina*
hair: cabelo*
clothes: roupa*
dress: vestido*, saia, saias
cloak: capa
breathing: respira*, respire*
blinking: pisca, piscar, piscam, piscando
look at: olha, olhar, olhando, olham
follow: segue, seguem, seguir
mouse: mouse, cursor
smoke: fumaca*
steam: vapor
lightning: raio, raios, relampago*, trovao, trovoes
petals: petala*
cherry blossom: cerejeira*
feathers: pena, penas, pluma, plumas
confetti: confete*
hearts: coracao, coracoes, coracaozinho
butterflies: borboleta*
birds: passaro*, ave, aves, gaivota*
bubbles: bolha*
sparkles: brilhos, glitter, purpurina
sparks: faisca*
pollen: polen, dente* de leao
aurora borealis: aurora*
rainbow: arco iris
music: musica
colours: cor, cores
fall: cai, caem, cair, caia, caiam, caindo, queda
fly: voa, voam, voar, voando, voem
fast: rapid*, acelera
slow: devagar, lent*
big: grande*, maior*
small: pequen*, menor*
strong: forte*, intens*
weak: frac*, suave*
bright: brilhante*, claro, clara
dim: escuro, escura
dense: dens*
more: mais, aumente, aumenta
less: menos, diminua, diminui
few: poucos, poucas, alguns, algumas
many: muito*, muita*
to the left: para a esquerda
to the right: para a direita
upwards: para cima, sobem, sobe
downwards: para baixo
white: branc*
black: pret*, negr*
grey: cinza*, pratead*
red: vermelh*
orange: laranja*
yellow: amarel*
gold: dourad*, ouro
green: verde*
cyan: turquesa*, ciano
blue: azul, azuis
purple: rox*, violeta*
pink: rosa
brown: marrom, marrons
add: adicion*, acrescent*, coloque, colocar, ponha
no: sem, nao, tire, tira, tirar, remov*, deslig*, nenhum*, pare, parad*, imovel, imoveis
move: move, movem, mover, mova, mexe, mexer, mexa, movimento
animate: anima, animar, anime a, anime esta, vida
make: faca, fazer, deixe
everything: tudo
picture: imagem, imagens, foto, fotos, desenho*
wallpaper: papel de parede, papeis de parede, fundo
cat: gato*, gata*
dog: cachorr*, cao, caes
horse: cavalo*
wolf: lobo*
fox: raposa*
bear: urso*
deer: cervo*, veado*
dragon: dragao, dragoes
fish: peixe*
animal: animal, animais
car: carro*
train: trem, trens
ship: navio*
boat: barco*
airplane: aviao, avioes
robot: robo, robos
door: porta, portas
clock: relogio*
woman: mulher*
man: homem, homens
girl: menina*, garota*
boy: menino*, garoto*
child: crianca*
people: pessoa*, gente
eyes: olho, olhos
face: rosto*
mountains: montanha*
forest: floresta*
night: noite, noites
sunset: por do sol, entardecer
sunrise: nascer do sol, amanhecer
autumn: outono
winter: inverno
spring: primavera
summer: verao
castle: castelo*
space: espaco, cosmos
galaxy: galaxia*
planet: planeta*
field: campo*
flowers: flor, flores
village: vila, vilarejo, aldeia*
house: casa, casas
street: rua, ruas
bridge: ponte*
beach: praia*
island: ilha*
desert: deserto*
road: estrada*
garden: jardim, jardins
room: quarto*, sala
lighthouse: farol, farois
coffee: cafe
books: livro*
old: velh*, antig*
in: em, no, na, nos, nas, dentro de
over: sobre, acima de
under: sob, embaixo de
near: perto de
behind: atras de
and: e
but: mas
with: com
too fast: rapid* demais, muito rapid*
too slow: lent* demais, muito lent*, devagar demais
less: demais
pink roses: rosas
volcano: vulcao, vulcoes
storm: tempestade*
tower: torre*
hills: colina*
valley: vale, vales
coast: costa
cave: caverna*
rocket: foguete*
whale: baleia*
turtle: tartaruga*
jellyfish: agua viva
dolphin: golfinho*
owl: coruja*
lion: leao, leoes
abstract: abstrat*
landscape: paisagem, paisagens
nature: natureza
painting: pintura*
calm: calm*, tranquil*
cozy: aconchegante*
christmas: natal
roof: telhado*
: tao
: o, a, os, as, um, uma, uns, umas, de, do, da, dos, das, ao, que, um pouco, pouco, levemente, por favor, muito pouco, se, me, este, isso, de leve, quero, esta, estao, brilhe, brilha, brilhem
''',
    'fr': '''
rain: pluie*, pleut, pleuvoir, pleuve, averse*, bruine
snow: neige, neiger, neiges, flocon, flocons, flocon* de neige
blizzard: blizzard, tempete de neige
stars: etoile, etoiles
starry sky: ciel etoile, nuit etoilee
shooting stars: etoile* filante*, pluie d etoiles, meteore*
milky way: voie lactee
fog: brouillard*, brume*
fireflies: luciole*
water: eau, eaux
sea: mer, mers
ocean: ocean*
lake: lac, lacs
river: riviere*, fleuve*, ruisseau*
waves: vague, vagues, onde, ondes
waterfall: cascade*, chute* d eau
sky: ciel, cieux
clouds: nuage*
fire: feu, flamme, flammes
fireworks: feux d artifice, feu d artifice
campfire: feu de camp
fireplace: cheminee*
lava: lave
light: lumiere*, lueur*
lamp: lampe*, lampadaire*
fairy lights: guirlande*
candle: bougie*, chandelle*
lantern: lanterne*
moon: lune
full moon: pleine lune
sun: soleil
rays: rayon, rayons, rayon* de soleil, rayon* de lumiere
city: ville, villes
window: fenetre*
wind: vent, vents
trees: arbre*
branches: branche, branches
leaves: feuille, feuilles, feuillage*
grass: herbe*
flag: drapeau*
curtain: rideau*
hair: cheveu, cheveux
clothes: vetement*
dress: robe, robes, jupe*
cloak: cape, manteau*
breathing: respir*
blinking: clign*
look at: regard, regarde, regardent, regards
follow: suit, suivent, suive
mouse: souris, curseur
smoke: fumee*
steam: vapeur*
lightning: eclair, eclairs, foudre, orage*
petals: petale*
cherry blossom: cerisier*, fleur* de cerisier
feathers: plume, plumes
confetti: confetti*
hearts: coeur, coeurs
butterflies: papillon*
birds: oiseau*, mouette*
bubbles: bulle*
sparkles: paillette*, scintillement*
sparks: etincelle*
pollen: pollen, duvet, pissenlit*
aurora borealis: aurore*
rainbow: arc en ciel, arcs en ciel
music: musique
colours: couleur, couleurs
fall: tombe, tombent, tomber, tombant*
fly: vole, volent, voler, volant, volants, virevolt*
fast: vite, rapide*, accelere*
slow: lent, lente, lents, lentement, ralenti*, doucement
big: grand*, gros, grosse*
small: petit*
strong: fort, forte*, intense*
weak: faible*
bright: brillant*, lumineu*, clair, claire
dim: sombre*
dense: dense*, epais*
more: plus, davantage
less: moins
few: quelques, peu de
many: beaucoup, beaucoup de, plein de
to the left: a gauche, vers la gauche
to the right: a droite, vers la droite
upwards: vers le haut, montent, monte
downwards: vers le bas
white: blanc, blancs, blanche*
black: noir*
grey: gris*, argente*
red: rouge*
orange: orange*
yellow: jaune*
gold: dore*
green: vert, verts, verte*
cyan: turquoise*, cyan
blue: bleu*
purple: violet*, mauve*
pink: rose
brown: marron*, brun*
add: ajoute, ajoutez, ajouter, mets, mettez
no: sans, pas, ne, n, aucun*, enleve*, enlever, retire*, supprim*, arrete*, coupe, immobile*
move: bouge*, mouvement
animate: animez, animer, anime la, anime le, anime l, anime cette, vie
make: fais, faites, rends, rendez
everything: tout, toute, tous
picture: image, images, photo, photos, dessin*
wallpaper: fond d ecran, fonds d ecran, fond
cat: chat, chats, chaton*
dog: chien*
horse: cheval, chevaux
wolf: loup, loups
fox: renard*
bear: ours
deer: cerf, cerfs
dragon: dragon*
fish: poisson*
animal: animal, animaux
car: voiture*
train: train, trains
ship: navire*
boat: bateau*, barque*
airplane: avion*
robot: robot*
door: porte, portes
clock: horloge*, montre
woman: femme*
man: homme*
girl: fille*
boy: garcon*
child: enfant*
people: gens, personne*
eyes: yeux, oeil
face: visage*
mountains: montagne*
forest: foret*
night: nuit, nuits
sunset: coucher* de soleil
sunrise: lever* de soleil, aube
autumn: automne
winter: hiver
spring: printemps
summer: ete
castle: chateau*
space: espace, cosmos
galaxy: galaxie*
planet: planete*
field: champ, champs, prairie*
flowers: fleur, fleurs
village: village*
house: maison*
street: rue, rues
bridge: pont, ponts
beach: plage*
island: ile, iles
desert: desert*
road: route*, chemin*
garden: jardin*
room: chambre*, piece
lighthouse: phare*
coffee: cafe
books: livre, livres
old: vieux, vieille*, ancien*
in: dans, en
at: a, au, aux
over: sur, au dessus de, au dessus d, au dessus du
under: sous
near: pres de, pres du
behind: derriere
and: et
but: mais
with: avec
too fast: trop vite, trop rapide*
too slow: trop lent*, trop lentement
less: trop de, trop d
pink roses: roses
volcano: volcan*
storm: tempete*
tower: tour, tours
hills: colline*
valley: vallee*
coast: cote
cave: grotte*
rocket: fusee*
whale: baleine*
turtle: tortue*
jellyfish: meduse*
dolphin: dauphin*
owl: hibou*, chouette*
lion: lion, lions
abstract: abstrait*
landscape: paysage*
nature: nature
painting: peinture*
calm: calme*, tranquille*
cozy: chaleureu*
christmas: noel
roof: toit*
: si
: qu, j, c, plein
: le, la, les, l, un, une, des, du, de, d, il, elle, y, que, qui, un peu, peu, legerement, tres, s, se, ce, cette, cet, mon, ma, est, sont, svp, stp, plait, vous, te, je, veux, brille, brillent
''',
    'pl': '''
rain: deszcz*, ulew*, mzaw*
snow: snieg*, sniez*, platk* sniegu
blizzard: zamiec*, sniezyc*
stars: gwiazd*
starry sky: gwiazdziste niebo, rozgwiezdzone niebo
shooting stars: spadajac* gwiazd*, deszcz meteorow, meteor*
milky way: droga mleczna
fog: mgla, mgly, mgle, mglisty, mglista
fireflies: swietlik*
water: woda, wody, wode, wodzie
sea: morz*, morsk*
ocean: ocean*
lake: jezior*
river: rzek*, rzece, strumie*
waves: fala, fale, fal, falami, falach
waterfall: wodospad*
sky: niebo, nieba, niebie
clouds: chmur*, oblok*
fire: ogien, ognia, ogniem, ogniu, plomien*
fireworks: fajerwerk*
campfire: ognisk*
fireplace: kominek, kominka, kominku
lava: lawa, lawy, lawe
light: swiatlo, swiatla, swiatel, swiatlem, swiatelk*
lamp: lampa, lampy, lampe, lampk*
fairy lights: girland*, lampki choinkowe, lampek choinkowych
candle: swieca, swiece, swiec, swieczk*
lantern: latarni*, lampion*
moon: ksiezyc*
full moon: pelnia ksiezyca
sun: slonce, slonca, sloncu
rays: promien*, promyk*
city: miasto, miasta, miescie
window: okno, okna, oknie, oknem, okien
wind: wiatr, wiatru, wietrze, wiatrem
trees: drzewo, drzewa, drzew, drzewami
branches: galaz, galez*
leaves: lisc, liscie, lisci, liscmi, listk*
grass: trawa, trawy, trawe, trawie
flag: flaga, flagi, flage
curtain: zaslon*, firan*
hair: wlos*
clothes: ubran*, odziez
dress: sukien*, spodnic*
cloak: plaszcz*, peleryn*
breathing: oddech*, oddycha*
blinking: mruga*
look at: patrz*, spojrzen*, wzrok*
follow: sledz*, podaz*
mouse: mysz, myszk*, myszy, kursor*
smoke: dym, dymu, dymem
steam: para, pary, pare
lightning: blyskawic*, piorun*, burza, burzy
petals: platki, platek, platkow, platkami
cherry blossom: kwiat* wisni, kwitnac* wisni*
feathers: pioro, piora, pior, piorka
confetti: konfetti
hearts: serce, serca, serc, serdusz*
butterflies: motyl*
birds: ptak*, ptaszk*, mewa, mewy
bubbles: banka, banki, baniek, babel*
sparkles: brokat*, blyskotk*
sparks: iskra, iskry, iskier, iskierk*
pollen: pylek, pylki, puch, dmuchaw*
aurora borealis: zorza*, zorze, zorzy
rainbow: tecza, tecze, teczy
music: muzyka, muzyki, muzyke, muzyce
colours: kolor, kolory, kolorow, barwy
fall: spada, spadaj*, spadac, pada, padaj*, padac, opada*
fly: leca, leci, leciec, lataj*, lata, latac, fruwa*
fast: szybk*, szybciej
slow: woln*, wolniej, powol*
big: duzy, duza, duze, duzych, wieksz*, ogromn*
small: maly, mala, male, malych, malutk*, mniejsz*
strong: siln*, mocn*
weak: slab*, delikatn*
bright: jasn*
dim: ciemniej*, przygas*
dense: gest*
more: wiecej, bardziej
less: mniej
few: kilka, malo
many: duzo, wiele, mnostwo
to the left: w lewo
to the right: w prawo
upwards: w gore, do gory
downwards: w dol, na dol
white: bialy, biala, biale, bialych
black: czarn*
grey: szar*, srebrn*
red: czerwon*
orange: pomaranczow*
yellow: zolt*
gold: zlot*
green: zielon*
cyan: turkusow*, blekitn*
blue: niebiesk*, granatow*
purple: fiolet*
pink: rozow*
brown: brazow*
add: dodaj, dodac, dorzuc
no: bez, nie, usun*, wylacz*, zatrzymaj, zadn*, nieruchom*
move: rusza*, porusza*, ruch
animate: ozyw, ozywic, ozywia, animuj
make: zrob, zrobic
everything: wszystko, calosc
picture: obraz, obrazek, obrazu, obrazie, zdjec*, rysun*
wallpaper: tapet*, tlo
cat: kot, kota, koty, kotek, kotk*
dog: pies, psa, psy, psem, piesek
horse: kon, konie, konia
wolf: wilk*
fox: lis, lisa, lisy
bear: niedzwied*
deer: jelen*
dragon: smok*
fish: ryba, ryby, rybk*, rybe
animal: zwierz*
car: samochod*, auto, auta
train: pociag*
ship: statek, statk*, okret*
boat: lodz, lodk*, lodzie
airplane: samolot*
robot: robot*
door: drzwi
clock: zegar*
woman: kobiet*
man: mezczyzn*
girl: dziewczyn*
boy: chlop*
child: dzieck*, dzieci
people: ludzi*, ludzie, czlowiek*, osob*
eyes: oczy, oko, oczu
face: twarz*
mountains: gory, gora, gor, gorach
forest: las, lasu, lesie, lasy
night: noc, nocy, noca, nocne
sunset: zachod slonca
sunrise: wschod slonca, swit*, swic*
autumn: jesien*, jesienn*
winter: zima, zimy, zimow*
spring: wiosn*
summer: lato, letni*
castle: zamek, zamk*
space: kosmos*, kosmiczn*
galaxy: galaktyk*
planet: planet*
field: pole, pola, lak*
flowers: kwiat*
village: wies, wiosk*
house: dom, domu, domy
street: ulic*
bridge: most, mostu, mosty
beach: plaz*
island: wysp*
desert: pustyn*
road: drog*
garden: ogrod*
room: pokoj*
lighthouse: latarni* morsk*
coffee: kawa, kawy, kawe
books: ksiazk*
old: star*
in: w, we
on: na
over: nad, ponad
under: pod
near: przy, obok, kolo
behind: za
and: i, oraz
but: ale
too fast: za szybk*, zbyt szybk*
too slow: za woln*, zbyt woln*
less: za duzo, zbyt duzo
pink roses: roze
volcano: wulkan*
storm: sztorm*
tower: wieza, wieze
hills: wzgorz*
valley: dolin*
coast: wybrzez*
cave: jaskini*
rocket: rakiet*
whale: wieloryb*
turtle: zolw, zolwie
jellyfish: meduz*
dolphin: delfin*
owl: sowa, sowy
lion: lew, lwy
abstract: abstrak*
landscape: krajobraz*, pejzaz*
nature: natura, przyroda
painting: malarstw*
calm: spokojn*
cozy: przytuln*
christmas: swieta, bozonarodzeniow*
roof: dach, dachu, dachy
: tak, o
: a, z, ze, do, od, dla, sie, niech, troche, lekko, nieco, prosze, ten, ta, to, te, tego, jest, sa, by, zeby, moja, moj, moje, bardzo, jak
''',
    'cs': '''
rain: dest, deste, desti, destem, prsi, prset
snow: snih, snehu, snehem, snehov*, snezi, snezeni, vlocky, vlocek, vlocka
blizzard: vanic*
stars: hvezda, hvezdy, hvezd, hvezdami
starry sky: hvezdna obloha, hvezdne nebe
shooting stars: padajic* hvezd*, meteor*
milky way: mlecna draha
fog: mlha, mlhy, mlhu, mlze, mlzny
fireflies: svetlusk*, svetlusek
water: voda, vody, vodu, vode, vodou
sea: more, mori, morsk*
ocean: ocean*
lake: jezero, jezera, jezere, jezerem
river: reka, reky, reku, rece, rekou, potok*
waves: vlna, vlny, vln, vlnami
waterfall: vodopad*
sky: nebe, nebi, obloha, oblohy, obloze, oblohu
clouds: mrak, mraky, mraku, oblak*
fire: ohen, ohne, ohni, ohnem, plamen*
fireworks: ohnostroj*
campfire: taborak*, taborov* ohen
fireplace: krb, krbu, krbem
lava: lava, lavy, lavu
light: svetlo, svetla, svetel, svetlem
lamp: lampa, lampy, lampu, lampicka
fairy lights: girland*, svetelny retez, svetelne retezy, vanocni svetylka
candle: svicka, svicky, svicku, svicek
lantern: lucern*, lampion*
moon: mesic, mesice, mesici
full moon: uplnek, uplnku
sun: slunce, slunci
rays: paprsek, paprsk*
city: mesto, mesta, meste
window: okno, okna, okne, oknem, oken
wind: vitr, vetru, vetrem
trees: strom*
branches: vetev, vetve, vetvi, vetvicky
leaves: list, listi, listy, listu, listim
petals: okvetni listk*, okvetnich listk*, okvetni platk*, okvetnimi listky, platky
grass: trava, travy, travu, trave
flag: vlajk*, vlajek
curtain: zaves*, zaclon*
hair: vlasy, vlasu, vlas
clothes: obleceni
dress: saty, satu, sukne
cloak: plast, plaste
breathing: dychani, dycha, dychat, dech
blinking: mrka, mrkani, mrkat
look at: pohled*, diva, divat, hledi
follow: sleduj*, sledovat
mouse: mys, mysi, kurzor*
smoke: kour, koure, kourem
steam: para, pary, paru
lightning: blesk*, bourk*, bourka
cherry blossom: kvetouc* tresn*, sakur*
feathers: peri, perko, perka, pirko, pirka
confetti: konfet*
hearts: srdce, srdci, srdic*
butterflies: motyl*
birds: ptak*, ptaci, ptacci, rack*
bubbles: bublin*
sparkles: trpyt*
sparks: jiskra, jiskry, jisker
pollen: pyl, pylu, chmyri, pampelisk*
aurora borealis: polarni zar*
rainbow: duha, duhy, duhu
music: hudba, hudby, hudbu, hudbe, hudbou
colours: barva, barvy, barev
fall: pada, padaj*, padat, padajic*, opadav*
fly: leti, letaj*, letat, litaj*, litat, poletuj*
fast: rychl*
slow: pomal*
big: velk*, vetsi*, zvets*
small: maly, mala, male, malych, mensi*, zmens*
strong: siln*
weak: slab*, jemn*
bright: jasn*
dim: tlumen*
dense: hust*
more: vic, vice
less: mene, min
few: nekolik, par, malo
many: hodne, mnoho, spoust*
to the left: doleva
to the right: doprava
upwards: nahoru, stoupa*
downwards: dolu
white: bily, bila, bile, bilych
black: cern*
grey: sed*, stribrn*
red: cerven*
orange: oranzov*
yellow: zlut*
gold: zlat*
green: zelen*
cyan: tyrkysov*
blue: modr*
purple: fialov*
pink: ruzov*
brown: hned*
add: pridej*, pridat, dej
no: bez, ne, zadn*, odstran*, odeber*, odebrat, vypn*, vypni, smaz*, zastav*, nehyb*
move: hybe, hybou, hybat, pohyb*
animate: oziv*, rozpohyb*
make: udelej, udelat
everything: vsechno, vse
picture: obraz, obraze*, obrazk*, fotk*, fotograf*
wallpaper: pozadi, tapet*
cat: kocka, kocky, kocku, kocour*, kote, kotatk*
dog: pes, psa, psi, psy, pejsek
horse: kun, kone, koni
wolf: vlk*
fox: lisk*
bear: medved*
deer: jelen*
dragon: drak*
fish: ryba, ryby, ryb, rybu
animal: zvire*, zvirat*
car: auto, auta
train: vlak*
ship: lod, lode, lodi
boat: lodka, lodky, lodku, clun*
airplane: letadl*
robot: robot*
door: dvere
clock: hodiny
woman: zena, zeny, zenu
man: muz, muze, muzi
girl: divka, divky, divku, holk*
boy: kluk*, chlapec, chlapc*
child: dite, ditete, deti
people: lide, lidi, clovek*
eyes: oci, oko
face: oblicej*, tvar, tvare
mountains: hora, hory, hor, horach, horami
forest: les, lesa, lese, lesy
night: noc, noci, nocni*
sunset: zapad slunce
sunrise: vychod slunce, usvit*
autumn: podzim*
winter: zima, zimy, zimni*
spring: jaro, jarni*, jare
summer: leto, letni*
castle: hrad*, zamek, zamk*
space: vesmir*
galaxy: galaxi*
planet: planet*
field: pole, louka, louky, louce
flowers: kvetin*, kvet, kvety, kvetu
village: vesnic*
house: dum, domu, domy
street: ulic*
bridge: most, mostu, mosty
beach: plaz*
island: ostrov*
desert: poust*
road: cesta, cesty, silnic*
garden: zahrad*
room: pokoj*
lighthouse: majak*
coffee: kava, kavy, kavu
books: knih*
old: star*
in: v, ve
on: na
over: nad
under: pod
near: u, vedle
behind: za
and: a, i
but: ale
with: s, se
too fast: moc rychl*, prilis rychl*
too slow: moc pomal*, prilis pomal*
less: prilis mnoho, prilis
pink roses: ruze
volcano: sopk*
storm: boure, bouri
tower: vez, veze
hills: kopc*, kopec
valley: udoli
coast: pobrezi
cave: jeskyn*
rocket: raket*
whale: velryb*
turtle: zelv*
jellyfish: meduz*
dolphin: delfin*
owl: sova, sovy
lion: lev, lvi
abstract: abstrak*
landscape: krajin*
nature: priroda, prirody
painting: malba, malby
calm: klidn*
cozy: utuln*
christmas: vanoc*
roof: strech*, strese
: tak
: z, ze, do, od, pro, at, trochu, lehce, mirne, prosim, ten, ta, to, ty, je, jsou, by, moje, muj, si, jen, velmi, leskne, sviti
''',
    'tr': '''
rain: yagmur, yagmuru, yagmurun, yagmurlu, yagmurlar
no rain: yagmursuz
snow: kar, kari, karin, karlar, karli, kar tane*
no snow: karsiz
blizzard: kar firtinasi, tipi
stars: yildiz, yildizlar*, yildizi, yildizlari
starry sky: yildizli gokyuzu, yildizli gece
shooting stars: kayan yildiz*, yildiz yagmuru, yildiz kay*, meteor*
milky way: samanyolu
fog: sis, sisi, sisin, sisli, pus
no fog: sissiz
fireflies: ates boceg*, ates bocek*
water: su, suyu, suyun, suda, sular*
sea: deniz, denizi, denizin, denizde, denizler
ocean: okyanus*
lake: gol, golu, golun, golde, goller
river: nehir*, nehri, nehrin, irmak*, dere
waves: dalga*
waterfall: selale*
sky: gokyuzu*, gokyuzunde, gok
clouds: bulut*
fire: ates, atesi, atesin, alev, alevler*, alevi
fireworks: havai fisek*
campfire: kamp atesi*
fireplace: somine*
lava: lav, lavlar*
light: isik, isigi, isigin, isiklar*
lamp: lamba*
fairy lights: isik zincir*, yilbasi isiklari*, noel isiklari*
candle: mum, mumlar*, mumu
lantern: fener, fenerler*
moon: ay, ayi, ayin, ay isigi
full moon: dolunay*
sun: gunes, gunesi, gunesin
rays: isin, isinlar*, isini, gunes isin*, huzme*
city: sehir, sehirler*, sehri, sehrin, kent
window: pencere*
wind: ruzgar*
trees: agac, agaclar*, agaci
branches: dal, dallar*, dali
leaves: yaprak, yapraklar*, yapragi
petals: cicek yaprak*, cicek yaprag*, tac yaprak*
cherry blossom: kiraz cicek*, sakura
grass: cimen*, otlar
flag: bayrak*, bayragi
curtain: perde*
hair: sac, saci, saclar*, sacin
clothes: giysi*, kiyafet*
dress: elbise*, etek*
cloak: pelerin*
breathing: nefes*
blinking: goz kirp*, gozunu kirp*, gozlerini kirp*
look at: bakis*, bakiyor, baksin, bakan
follow: takip, izle*
mouse: fare, fareyi, imlec*
smoke: duman*
steam: buhar*
lightning: simsek*, simsegi, yildirim*
feathers: tuy, tuyler*
confetti: konfeti*
hearts: kalp, kalpler*, kalbi
butterflies: kelebek*
birds: kus, kuslar*, marti*
bubbles: baloncuk*, kabarcik*
sparkles: simler*, parilti*, isilti*
sparks: kivilcim*
pollen: polen*, karahindiba*
aurora borealis: kuzey isik*, aurora*, kutup isik*
rainbow: gokkusag*
music: muzik*, muzigi
no music: muziksiz
colours: renk, renkler*
fall: dusuyor, dussun, dusen, dusmesi, dussun*, yagiyor, yagsin, yagan, dokulsun, dokuluyor
fly: ucuyor, ucsun, ucan, ucusuyor, ucussun, ucusan
fast: hizli*, hizlan*
slow: yavas*
big: buyuk*, buyut*, iri
small: kucuk*, kucult*, minik
strong: guclu*, siddetli*, kuvvetli*
weak: zayif*
bright: parlak*, aydinlik*
dim: soluk, los, karanlik
dense: yogun*
more: daha, fazla, artir*
less: daha az, az, azalt*
few: birkac
many: cok, bircok
to the left: sola
to the right: saga
upwards: yukari*
downwards: asagi*
white: beyaz*
black: siyah*
grey: gri, gumus*
red: kirmizi*
orange: turuncu*
yellow: sari
gold: altin*
green: yesil*
cyan: turkuaz*, acik mavi
blue: mavi*
purple: mor
pink: pembe*
brown: kahverengi*
add: ekle, eklensin, ekler
no: kaldir, kaldirin, olmasin, olmadan, sil, kapat, durdur, yok, degil, istemiyorum, yagmasin, hareketsiz, dursun*
move: hareket, kimildasin
animate: canlandir*, canlansin
make: yap, yapin
everything: her sey, hersey, tumu, tum, hepsi
picture: resim*, resmi, resme, foto, fotograf*, gorsel*
wallpaper: duvar kagid*, arka plan*
cat: kedi*
dog: kopek*, kopegi
horse: at, atlar, ati
wolf: kurt, kurtlar
fox: tilki*
bear: ayi*, ayilar
deer: geyik*
dragon: ejderha*
fish: balik*, baligi
animal: hayvan*
car: araba*
train: tren*
ship: gemi*
boat: tekne*, kayik*
airplane: ucak*, ucagi
robot: robot*
door: kapi, kapilar
clock: saat*
woman: kadin*
man: adam*, erkek*
girl: kiz, kizi, kizin, kizlar
boy: oglan*
child: cocuk*, cocugu
people: insan*, kisi*
eyes: goz, gozler*, gozu
face: yuz, yuzu
mountains: dag, daglar*, dagda
forest: orman*
night: gece, geceleyin
sunset: gun batimi*
sunrise: gun dogumu*, safak*
autumn: sonbahar*
winter: kis, kisin
spring: ilkbahar*, bahar
summer: yaz, yazin
castle: kale, kalesi, sato*
space: uzay*
galaxy: galaksi*
planet: gezegen*
field: tarla*, cayir*
flowers: cicek, cicekler*
village: koy, koyu
house: ev, evi, evler*
street: sokak*, sokagi
bridge: kopru*
beach: plaj*, sahil*
island: ada, adasi, adalar
desert: col, colu, coller
road: yol, yolu, yollar
garden: bahce*
room: oda, odasi, odada
lighthouse: deniz feneri
coffee: kahve
books: kitap*
old: eski*
and: ve
but: ama
with: ile
too fast: cok hizli, fazla hizli
too slow: cok yavas, fazla yavas
less: cok fazla
pink roses: guller*
volcano: yanardag*, volkan*
storm: firtina*
tower: kule*
hills: tepe, tepeler*
valley: vadi*
coast: kiyi*
cave: magara*
rocket: roket*
whale: balina*
turtle: kaplumbaga*
jellyfish: denizanasi*
dolphin: yunus*
owl: baykus*
lion: aslan*
abstract: soyut*
landscape: manzara*
nature: doga
painting: tablo*
calm: sakin*
cozy: samimi, rahat
christmas: noel, yilbasi
roof: cati*
: kadar
: bir, biraz, hafif, hafifce, lutfen, bu, su an, o, de, da, icin, gibi, cok az, uzerinde, uzerine, ustunde, icinde, altinda, olsun, parlasin, parlasinlar, benim, bana, sadece
''',
    'id': '''
rain: hujan, gerimis, kehujanan
snow: salju, bersalju, kepingan salju
blizzard: badai salju
stars: bintang, bintang-bintang
starry sky: langit berbintang
shooting stars: bintang jatuh, hujan meteor, hujan bintang, meteor
milky way: bima sakti
fog: kabut, berkabut
fireflies: kunang-kunang
water: air
sea: laut, lautan
ocean: samudra, samudera
lake: danau
river: sungai
waves: ombak, gelombang
waterfall: air terjun
sky: langit
clouds: awan
fire: api
fireworks: kembang api
campfire: api unggun
fireplace: perapian
lava: lava, lahar
light: cahaya
lamp: lampu, lampu-lampu
fairy lights: lampu hias, lampu natal, lampu kelap kelip
candle: lilin
lantern: lentera, lampion
moon: bulan
full moon: bulan purnama
sun: matahari
rays: sinar, sinar matahari, berkas cahaya
city: kota
window: jendela
wind: angin
trees: pohon, pepohonan
branches: ranting, dahan
leaves: daun, dedaunan
autumn leaves: daun musim gugur
petals: kelopak, kelopak bunga
cherry blossom: bunga sakura, sakura
grass: rumput
flag: bendera
curtain: tirai, gorden
hair: rambut
clothes: pakaian, baju
dress: gaun, rok
cloak: jubah
breathing: napas, bernapas, pernapasan
blinking: berkedip, kedip, kedipan
look at: menatap, tatapan
follow: mengikuti, ikuti
mouse: mouse, kursor, tetikus
smoke: asap
steam: uap
lightning: petir, kilat
feathers: bulu
confetti: konfeti
hearts: hati
butterflies: kupu-kupu
birds: burung, burung-burung, camar
bubbles: gelembung
sparkles: kilauan, kerlip, gliter
sparks: percikan, percikan api
pollen: serbuk, serbuk sari, dandelion
aurora borealis: aurora
rainbow: pelangi
music: musik
colours: warna
fall: jatuh, turun, berjatuhan, berguguran
fly: terbang, beterbangan
fast: cepat
slow: lambat, pelan, perlahan
big: besar, perbesar
small: kecil, perkecil
strong: kuat, lebat, deras
weak: lemah, lembut
bright: terang
dim: redup, gelap
dense: tebal
more: lebih, makin, lebih banyak, perbanyak
less: kurang, kurangi, lebih sedikit
few: beberapa
many: banyak
to the left: ke kiri
to the right: ke kanan
upwards: ke atas, naik
downwards: ke bawah
white: putih
black: hitam
grey: abu-abu, perak
red: merah
orange: oranye, jingga
yellow: kuning
gold: emas, keemasan
green: hijau
cyan: toska
blue: biru
purple: ungu
pink: merah muda, pink
brown: cokelat, coklat
add: tambah, tambahkan, beri
no: tanpa, hapus, hilangkan, matikan, jangan, tidak, bukan, hentikan, diam, berhenti
move: bergerak, gerakkan, gerakan
animate: hidupkan, hidup
make: buat, jadikan
everything: semua, semuanya
picture: gambar, foto
wallpaper: wallpaper, latar belakang
cat: kucing
dog: anjing
horse: kuda
wolf: serigala
fox: rubah
bear: beruang
deer: rusa
dragon: naga
fish: ikan
animal: hewan, binatang
car: mobil
train: kereta, kereta api
ship: kapal
boat: perahu
airplane: pesawat
robot: robot
door: pintu
clock: jam
woman: wanita, perempuan
man: pria, laki-laki
girl: gadis, cewek
boy: cowok
child: anak, anak-anak
people: orang, orang-orang, manusia
eyes: mata
face: wajah, muka
mountains: gunung, pegunungan
forest: hutan
night: malam
sunset: matahari terbenam, senja
sunrise: matahari terbit, fajar
autumn: musim gugur
winter: musim dingin
spring: musim semi
summer: musim panas
castle: kastil, istana
space: luar angkasa, angkasa
galaxy: galaksi
planet: planet
field: ladang, padang
flowers: bunga
village: desa
house: rumah
street: jalan
bridge: jembatan
beach: pantai
island: pulau
desert: gurun
garden: taman, kebun
room: kamar, ruangan
lighthouse: mercusuar
coffee: kopi
books: buku
old: tua, kuno
in: di, di dalam, pada
over: di atas
under: di bawah
near: di dekat
behind: di balik, di belakang
and: dan
but: tapi, tetapi
with: dengan
too fast: terlalu cepat
too slow: terlalu lambat, terlalu pelan
less: terlalu banyak
roses: mawar
volcano: gunung berapi, gunung api
storm: badai
tower: menara
hills: bukit, perbukitan
valley: lembah
coast: pesisir
cave: gua
rocket: roket
whale: paus
turtle: kura-kura, penyu
jellyfish: ubur-ubur
dolphin: lumba-lumba
owl: burung hantu
lion: singa
abstract: abstrak
landscape: pemandangan, lanskap
nature: alam
painting: lukisan
calm: tenang
cozy: nyaman
christmas: natal
road: jalan raya
roof: atap
: seorang, sebuah, seekor, saat, terlalu
: yang, sedikit, agak, tolong, biarkan, sangat, ini, itu, ke, dari, untuk, agar, supaya, hari, berkilau, mau, aku, saya, terus
''',
    'vi': '''
rain: mưa
snow: tuyết, bông tuyết, tuyết rơi
stars: sao, ngôi sao, vì sao
starry sky: trời sao, bầu trời sao, bầu trời đầy sao
shooting stars: sao băng, mưa sao băng
milky way: dải ngân hà
fog: sương mù, sương
fireflies: đom đóm
water: nước, mặt nước
sea: biển
ocean: đại dương
lake: hồ
river: sông, suối
waves: sóng, làn sóng
waterfall: thác, thác nước
sky: bầu trời, trời
clouds: mây, đám mây
fire: lửa, ngọn lửa
fireworks: pháo hoa
campfire: lửa trại
fireplace: lò sưởi
lava: dung nham
light: ánh sáng, ánh đèn
lamp: đèn
fairy lights: đèn nháy, dây đèn, dây đèn nháy, đèn nhấp nháy
candle: nến
lantern: đèn lồng
moon: trăng, mặt trăng, ánh trăng
full moon: trăng tròn
sun: mặt trời
rays: tia sáng, tia nắng, luồng sáng
city: thành phố
window: cửa sổ
wind: gió
trees: cây, cây cối
branches: cành, cành cây
leaves: lá, lá cây
autumn leaves: lá thu, lá mùa thu
petals: cánh hoa
cherry blossom: hoa anh đào
grass: cỏ
flag: cờ, lá cờ
curtain: rèm, rèm cửa
hair: tóc, mái tóc
clothes: quần áo, trang phục
dress: váy
cloak: áo choàng
breathing: thở, nhịp thở
blinking: chớp mắt
look at: nhìn, ánh mắt
follow: theo dõi
mouse: chuột, con trỏ
smoke: khói
steam: hơi nước
lightning: sét, chớp, tia chớp, sấm sét
feathers: lông vũ
confetti: hoa giấy
hearts: trái tim, tim
butterflies: bướm, con bướm
birds: chim, con chim, đàn chim
bubbles: bong bóng
sparkles: kim tuyến
sparks: tia lửa
pollen: phấn hoa, bồ công anh
aurora borealis: cực quang
rainbow: cầu vồng
music: nhạc, âm nhạc, theo nhạc
colours: màu, màu sắc
fall: rơi
fly: bay
fast: nhanh
slow: chậm, chậm lại
big: to, lớn
small: nhỏ
strong: mạnh, to hơn nữa
weak: yếu, nhẹ
bright: sáng
dim: mờ, tối
dense: dày
more: hơn, nhiều hơn, tăng
less: ít hơn, giảm, bớt
few: vài, ít
many: nhiều
to the left: sang trái
to the right: sang phải
upwards: lên trên, bay lên
downwards: xuống dưới
white: trắng
black: đen
grey: xám, bạc
red: đỏ
orange: cam
yellow: vàng
gold: vàng kim
green: xanh lá, xanh lục
cyan: xanh ngọc
blue: xanh, xanh dương, xanh lam
purple: tím
pink: hồng
brown: nâu
add: thêm
no: không, không có, bỏ, xóa, tắt, đừng, ngừng, dừng, đứng yên
move: chuyển động, di chuyển
animate: sống động, làm sống động
make: làm, làm cho
everything: mọi thứ, tất cả
picture: ảnh, bức ảnh, hình ảnh
wallpaper: hình nền
cat: mèo, con mèo
dog: chó, con chó
horse: ngựa, con ngựa
wolf: sói, con sói
fox: cáo, con cáo
bear: gấu, con gấu
deer: hươu, nai
dragon: rồng, con rồng
fish: cá, con cá
animal: động vật, con vật
car: xe hơi, ô tô, xe
train: tàu hỏa, xe lửa
ship: tàu, con tàu
boat: thuyền
airplane: máy bay
robot: robot, rô bốt
door: cửa, cánh cửa
clock: đồng hồ
woman: phụ nữ, người phụ nữ
man: đàn ông, người đàn ông
girl: cô gái
boy: chàng trai, cậu bé
child: trẻ em, em bé
people: người
eyes: mắt, đôi mắt
face: mặt, khuôn mặt
mountains: núi
forest: rừng
night: đêm, ban đêm
sunset: hoàng hôn
sunrise: bình minh
autumn: mùa thu
winter: mùa đông
spring: mùa xuân
summer: mùa hè
castle: lâu đài
space: vũ trụ
galaxy: thiên hà
planet: hành tinh
field: cánh đồng
flowers: hoa, bông hoa
village: làng
house: nhà, ngôi nhà
street: phố, đường phố
bridge: cầu, cây cầu
beach: bãi biển
island: đảo, hòn đảo
desert: sa mạc
road: con đường
garden: vườn, khu vườn
room: phòng, căn phòng
lighthouse: hải đăng
coffee: cà phê
books: sách
old: cũ, cổ
in: trong, vào
on: trên
under: dưới
near: gần
behind: sau
and: và
but: nhưng
with: với, cùng
too fast: nhanh quá, quá nhanh
too slow: chậm quá, quá chậm
less: nhiều quá, quá nhiều
roses: hoa hồng
volcano: núi lửa
storm: bão, cơn bão
tower: tháp, tòa tháp
hills: đồi
valley: thung lũng
coast: bờ biển
cave: hang động
rocket: tên lửa
whale: cá voi
turtle: rùa, con rùa
jellyfish: sứa
dolphin: cá heo
owl: cú mèo
lion: sư tử
abstract: trừu tượng
landscape: phong cảnh
nature: thiên nhiên
painting: hội họa, bức tranh
calm: yên tĩnh, bình yên
cozy: ấm cúng
christmas: giáng sinh
roof: mái nhà
: thế, như thế, quá
: nữa, lên, xuống, một ít, chút, vừa, hình, vào ban đêm, lúc
: một, một chút, hãy, cho, các, những, của, này, đó, là, có, được, rất, nhẹ nhàng, lấp lánh, xin, đang, sẽ, ra, đi, theo, tôi, muốn
''',
    'ja': '''
rain: 雨, 小雨, 雨粒
snow: 雪, 粉雪, 雪の結晶, 雪片
blizzard: 吹雪
stars: 星, 星々
starry sky: 星空, 満天の星
shooting stars: 流れ星, 流星, 流星群
milky way: 天の川
fog: 霧, もや, 霞
fireflies: ホタル, 蛍, ほたる
water: 水, 水面
sea: 海
ocean: 大海原, 大洋
lake: 湖
river: 川, 小川
waves: 波, 波紋
waterfall: 滝
sky: 空, 大空
clouds: 雲
fire: 炎, 火
fireworks: 花火
campfire: 焚き火, たき火, キャンプファイヤー
fireplace: 暖炉
lava: 溶岩, マグマ
light: 光, 灯り, 明かり, ライト
lamp: ランプ, 照明, 電灯
fairy lights: イルミネーション, ガーランド, 電飾
candle: キャンドル, ろうそく, ロウソク
lantern: ランタン, 提灯
moon: 月
full moon: 満月
sun: 太陽
rays: 光線, 木漏れ日, 日差し, 光の筋
city: 街, 都市, 町
window: 窓
wind: 風
landscape: 風景, 景色
trees: 木, 木々, 樹木
branches: 枝, 木の枝
leaves: 葉, 葉っぱ, 木の葉
falling leaves: 落ち葉, 枯れ葉
autumn leaves: 紅葉, もみじ, 秋の落ち葉, 秋の葉
petals: 花びら, 花弁, 桜吹雪, 花吹雪
cherry blossom: 桜
grass: 草
flag: 旗
curtain: カーテン
hair: 髪, 髪の毛
clothes: 服, 衣装
dress: ドレス, スカート
cloak: マント
breathing: 呼吸, 息
blinking: まばたき, 瞬き
look at: 視線, 見つめ
follow: 追う, 追って, 追いかけ
mouse: マウス, カーソル
smoke: 煙
steam: 湯気, 蒸気
lightning: 稲妻, 雷, 落雷
feathers: 羽根, 羽
confetti: 紙吹雪
hearts: ハート
butterflies: 蝶, ちょうちょ, チョウ, 蝶々
birds: 鳥, 小鳥, カモメ
bubbles: 泡, シャボン玉
sparkles: キラキラ, ラメ
sparks: 火花, 火の粉
pollen: 綿毛, 花粉, タンポポ
aurora borealis: オーロラ
rainbow: 虹
music: 音楽
colours: 色, 色合い
fall: 降る, 降って, 降らせ, 降り, 落ち, 舞う, 舞い, 舞って, 舞わせ, 散る, 散らせ
fly: 飛ぶ, 飛んで, 飛ばし, 飛ばせ
fast: 速く, 速い, 早く
slow: ゆっくり, 遅く, 遅い
big: 大きく, 大きい, 大きな, 大きめ
small: 小さく, 小さい, 小さな, 小さめ
strong: 強く, 強い, 激しく, 激しい
weak: 弱く, 弱い, 弱め
bright: 明るく, 明るい
dim: 暗く, 暗い
dense: 濃く, 濃い
more: もっと, 増やし, 増やす, 多く, 多め
less: 減らし, 減らす, 少なく, 少なめ
many: たくさん, いっぱい
to the left: 左へ, 左に
to the right: 右へ, 右に
upwards: 上へ
downwards: 下へ
white: 白, 白い, 白く
black: 黒, 黒い, 黒く
grey: 灰色, 銀色, グレー
red: 赤, 赤い, 赤く
orange: オレンジ
yellow: 黄色, 黄色い
gold: 金色, 金
green: 緑, 緑色
cyan: 水色
blue: 青, 青い, 青く
purple: 紫, 紫色
pink: ピンク
brown: 茶色
add: 追加, 加え, 足し, 付け, つけ
no: 消し, 消す, なし, 無し, 止め, 止まっ, やめ, ない, なく, いらない, 除い, 外し, 削除, オフ
move: 動かし, 動かす, 動く, 動い, 動か
animate: アニメーション
everything: 全部, 全体, すべて, 全て
picture: 画像, 絵, 写真, イラスト
wallpaper: 壁紙, 背景
cat: 猫, ネコ, 子猫
dog: 犬, イヌ, 子犬
horse: 馬
wolf: 狼, オオカミ
fox: 狐, キツネ
bear: 熊, クマ
deer: 鹿
dragon: 竜, 龍, ドラゴン
fish: 魚
animal: 動物
car: 車, 自動車
train: 電車, 列車, 汽車
ship: 船
boat: ボート, 小舟
airplane: 飛行機
robot: ロボット
door: ドア, 扉
clock: 時計
woman: 女性, 女の人
man: 男性, 男の人
girl: 女の子, 少女
boy: 男の子, 少年
child: 子供, 子ども
people: 人, 人物, 人々
eyes: 目, 瞳
face: 顔
mountains: 山, 山々
forest: 森, 森林
night: 夜
night view: 夜景
sunset: 夕焼け, 夕日, 夕暮れ
sunrise: 日の出, 朝日, 夜明け
autumn: 秋
winter: 冬
spring: 春
summer: 夏
castle: 城, お城
space: 宇宙
galaxy: 銀河
planet: 惑星
anime: アニメ
field: 野原, 草原, 畑
flowers: 花, お花
village: 村
house: 家
street: 通り, 路地
bridge: 橋
beach: 海岸, ビーチ, 砂浜
island: 島
desert: 砂漠
road: 道
garden: 庭, 庭園
room: 部屋
japan: 日本
lighthouse: 灯台
coffee: コーヒー
books: 本
and: と, そして
too fast: 速すぎ, 早すぎ
too slow: 遅すぎ
less: 多すぎ
roses: 薔薇, バラ
volcano: 火山
storm: 嵐, 暴風雨
tower: 塔, タワー
hills: 丘
valley: 谷, 渓谷
coast: 沿岸
cave: 洞窟
rocket: ロケット
whale: クジラ, 鯨
turtle: 亀, カメ
jellyfish: クラゲ
dolphin: イルカ
owl: フクロウ
lion: ライオン
abstract: 抽象, 抽象的
nature: 自然
painting: 絵画
calm: 静か, 穏やか
christmas: クリスマス
temple: 神社, お寺, 寺
roof: 屋根, 屋上
: 上, 下, 中, 前, 後
: 少し, ちょっと, してください, ください, お願いします
''',
    'ko': '''
rain: 비, 빗방울*, 빗줄기*, 소나기*
snow: 눈, 눈송이*, 눈꽃*, 함박눈*
blizzard: 눈보라*
stars: 별, 별빛*
starry sky: 밤하늘의 별, 별이 빛나는 밤*, 별이 빛나는 하늘*
shooting stars: 별똥별*, 유성, 유성우*
milky way: 은하수*
fog: 안개*
fireflies: 반딧불*
water: 물, 수면
sea: 바다*
ocean: 대양
lake: 호수*
river: 강, 강물*, 시냇물*
waves: 파도*, 물결*
waterfall: 폭포*
sky: 하늘, 밤하늘*
clouds: 구름*
fire: 불, 불길*, 화염*
fireworks: 불꽃놀이*
campfire: 모닥불*, 캠프파이어*
fireplace: 벽난로*
lava: 용암*
light: 빛, 조명*, 불빛*
lamp: 램프*, 전등*
fairy lights: 꼬마전구*, 알전구*, 전구 장식*
candle: 촛불*, 양초*
lantern: 랜턴*, 등불*
moon: 달, 달빛*
full moon: 보름달*
sun: 태양*, 해
rays: 빛줄기*, 햇살*, 햇빛*, 광선*
city: 도시*
window: 창문*, 창밖*, 창가*, 창
wind: 바람*
trees: 나무*
branches: 나뭇가지*, 가지
leaves: 나뭇잎*, 잎, 잎사귀*
falling leaves: 낙엽*
autumn leaves: 단풍*, 가을 낙엽*, 가을 잎*
petals: 꽃잎*, 벚꽃잎*, 벚꽃 잎*
cherry blossom: 벚꽃
grass: 풀, 잔디*, 풀밭*
flag: 깃발*
curtain: 커튼*
hair: 머리카락*, 머릿결*, 머리
clothes: 옷, 옷자락*
dress: 드레스*, 치마*
cloak: 망토*
breathing: 숨, 호흡*, 숨쉬*
blinking: 눈 깜빡*, 눈을 깜빡*, 깜빡*
look at: 시선*, 쳐다보*, 바라보*
follow: 따라가*, 따라와*, 따라오*
mouse: 마우스*, 커서*
smoke: 연기*
steam: 김, 수증기*, 증기*
lightning: 번개*, 천둥*
feathers: 깃털*
confetti: 색종이*, 콘페티*
hearts: 하트*
butterflies: 나비*
birds: 새, 갈매기*
bubbles: 거품*, 비눗방울*
sparkles: 반짝이*, 반짝임*
sparks: 불꽃, 불티*, 불똥*
pollen: 솜털*, 꽃가루*, 민들레*
aurora borealis: 오로라*
rainbow: 무지개*
music: 음악*
colours: 색, 색감*, 색상*
fall: 내려*, 내리*, 내린*, 떨어지*, 떨어져*, 떨어진*
fly: 날려*, 날리*, 날아*, 날게*, 흩날리*
fast: 빠르*, 빨리, 빠른*
slow: 느리*, 천천히, 느린*
big: 크게, 큰, 커다란
small: 작게, 작은
strong: 세게, 강하*, 강한*
weak: 약하*, 약한*
bright: 밝게, 밝은
dim: 어둡*, 어두운*, 흐리*
dense: 짙*
more: 더, 늘려*, 많이
less: 덜, 줄여*, 줄이*, 적게
many: 많은, 가득*
to the left: 왼쪽으로
to the right: 오른쪽으로
upwards: 위로
downwards: 아래로
white: 하얀*, 흰, 흰색*, 하얗*
black: 검은*, 검정*
grey: 회색*, 은색*
red: 빨간*, 빨강*, 붉은*
orange: 주황*, 오렌지*
yellow: 노란*, 노랑*
gold: 금색*, 황금*
green: 초록*, 녹색*
cyan: 하늘색*, 청록*
blue: 파란*, 파랑*, 푸른*
purple: 보라*
pink: 분홍*, 핑크*
brown: 갈색*
add: 추가*, 넣어*, 더해*
no: 없이, 없애*, 없는*, 없게*, 빼, 빼고*, 빼줘*, 제거*, 지워*, 꺼*, 끄*, 말고, 멈춰*, 멈추*, 않*, 안, 가만히
move: 움직*
animate: 살아*
everything: 전체*, 모두, 전부, 다
picture: 이미지*, 그림*, 사진*
wallpaper: 배경화면*, 배경*, 새 배경화면*
cat: 고양이*
dog: 강아지*, 개
horse: 말
wolf: 늑대*
fox: 여우*
bear: 곰
deer: 사슴*
dragon: 용
fish: 물고기*
animal: 동물*
car: 자동차*, 차
train: 기차*, 열차*
ship: 배
boat: 보트*
airplane: 비행기*
robot: 로봇*
door: 문
clock: 시계*
woman: 여자*, 여성*
man: 남자*, 남성*
girl: 소녀*, 여자아이*
boy: 소년*, 남자아이*
child: 아이*, 어린이*
people: 사람*, 인물*
eyes: 눈동자*
face: 얼굴*
mountains: 산, 산맥*, 산속*
forest: 숲, 숲속*
night: 밤, 밤에*
sunset: 노을*, 일몰*, 석양*
sunrise: 일출*, 새벽*
autumn: 가을*
winter: 겨울*
spring: 봄
summer: 여름*
castle: 성, 궁전*
space: 우주*
galaxy: 은하*
planet: 행성*
anime: 애니메, 애니메이션*
field: 들판*, 초원*
flowers: 꽃
village: 마을*
house: 집
street: 거리*, 골목*
bridge: 다리
beach: 해변*
island: 섬
desert: 사막*
road: 길, 도로*
garden: 정원*
room: 방
japan: 일본*
lighthouse: 등대*
coffee: 커피*
books: 책
and: 그리고
too fast: 너무 빨*, 너무 빠르*
too slow: 너무 느리*, 너무 느려*
less: 너무 많*
roses: 장미*
volcano: 화산*
storm: 폭풍*
tower: 탑, 타워*
hills: 언덕*
valley: 계곡*
coast: 해안*
cave: 동굴*
rocket: 로켓*
whale: 고래*
turtle: 거북*
jellyfish: 해파리*
dolphin: 돌고래*
owl: 올빼미*, 부엉이*
lion: 사자*
abstract: 추상*
landscape: 풍경*, 경치*
nature: 자연*
painting: 회화*
calm: 잔잔*, 고요*
cozy: 아늑*
christmas: 크리스마스*
roof: 지붕*
: 너무
: 새 그림*, 새 이미지*, 새로*, 새로운*
: 조금, 살짝, 좀, 해 줘*, 해줘*, 해주세요*, 주세요*, 줘*, 줘요, 전체적으로 조금, 위, 위에, 위로는, 아래, 안에, 해요, 하게, 있는, 반짝이게
''',
    'zh': '''
rain: 雨, 下雨, 雨滴, 细雨, 細雨
snow: 雪, 下雪, 飘雪, 飄雪, 雪花, 落雪, 下着雪, 下著雪
blizzard: 暴风雪, 暴風雪
stars: 星, 星星, 繁星
starry sky: 星空
shooting stars: 流星, 流星雨
milky way: 银河, 銀河
fog: 雾, 霧, 雾气, 霧氣, 薄雾, 薄霧
fireflies: 萤火虫, 螢火蟲
water: 水, 水面
sea: 海, 大海, 海洋, 海面
ocean: 大洋
lake: 湖, 湖面, 湖泊, 湖水
river: 河, 河流, 江, 小溪, 溪
waves: 波浪, 海浪, 浪, 水波, 涟漪, 漣漪
waterfall: 瀑布
sky: 天空, 天上
clouds: 云, 雲, 云朵, 雲朵, 白云, 白雲
fire: 火, 火焰, 烈火
fireworks: 烟花, 煙火, 烟火, 煙花
campfire: 篝火, 营火, 營火
fireplace: 壁炉, 壁爐
lava: 岩浆, 岩漿, 熔岩
light: 光, 灯光, 燈光, 光芒
lamp: 灯, 燈
fairy lights: 彩灯, 彩燈, 灯串, 燈串, 串灯, 串燈
candle: 蜡烛, 蠟燭, 烛光, 燭光
lantern: 灯笼, 燈籠
moon: 月, 月亮, 月光
full moon: 满月, 滿月
sun: 太阳, 太陽
rays: 阳光, 陽光, 光线, 光線, 光束
city: 城市, 都市
window: 窗, 窗户, 窗戶, 窗外
wind: 风, 風
landscape: 风景, 風景
trees: 树, 樹, 树木, 樹木
branches: 树枝, 樹枝
leaves: 叶, 葉, 叶子, 葉子, 树叶, 樹葉
falling leaves: 落叶, 落葉
autumn leaves: 秋叶, 秋葉, 枫叶, 楓葉
petals: 花瓣
cherry blossom: 樱花, 櫻花
grass: 草, 小草
flag: 旗, 旗帜, 旗幟
curtain: 窗帘, 窗簾
hair: 头发, 頭髮
clothes: 衣服, 衣
dress: 裙, 裙子
cloak: 斗篷, 披风, 披風
breathing: 呼吸
blinking: 眨眼, 眨眼睛
look at: 视线, 視線, 目光, 注视, 注視
follow: 跟随, 跟隨, 跟着, 跟著
mouse: 鼠标, 滑鼠
smoke: 烟, 煙
steam: 蒸汽, 蒸氣, 热气, 熱氣
lightning: 闪电, 閃電, 雷, 打雷
feathers: 羽毛
confetti: 彩纸, 彩紙, 彩屑, 紙屑
hearts: 爱心, 愛心, 心形
butterflies: 蝴蝶
birds: 鸟, 鳥, 飞鸟, 飛鳥, 小鸟, 小鳥, 海鸥, 海鷗
bubbles: 气泡, 氣泡, 泡泡
sparkles: 闪粉, 閃粉, 亮片, 星光
sparks: 火花, 火星
pollen: 绒毛, 絨毛, 花粉, 蒲公英
aurora borealis: 极光, 極光
rainbow: 彩虹
music: 音乐, 音樂
colours: 颜色, 顏色, 色彩
fall: 飘落, 飄落, 落下, 飘, 飄, 落
fly: 飞, 飛, 飞舞, 飛舞
fast: 快, 加快, 快速
slow: 慢, 放慢, 缓慢, 緩慢, 慢慢
big: 大, 放大
small: 小, 缩小, 縮小
strong: 强, 強, 强烈, 強烈, 猛
weak: 弱, 轻柔, 輕柔
bright: 亮, 明亮
dim: 暗
dense: 浓, 濃, 密
more: 更, 多, 更多, 增加, 增多
less: 少, 减少, 減少, 更少
many: 许多, 許多, 很多
to the left: 向左, 往左
to the right: 向右, 往右
upwards: 向上, 往上
downwards: 向下, 往下
white: 白, 白色
black: 黑, 黑色
grey: 灰, 灰色, 银色, 銀色
red: 红, 紅, 红色, 紅色
orange: 橙, 橙色, 橘色
yellow: 黄, 黃, 黄色, 黃色
gold: 金, 金色
green: 绿, 綠, 绿色, 綠色
cyan: 青色, 青
blue: 蓝, 藍, 蓝色, 藍色
purple: 紫, 紫色
pink: 粉, 粉色, 粉红, 粉紅, 粉红色, 粉紅色
brown: 棕色, 褐色
add: 添加, 加, 加上, 加入, 新增
no: 不要, 没有, 沒有, 去掉, 移除, 关掉, 關掉, 关闭, 關閉, 停止, 别, 別, 不, 无, 無, 去除, 取消, 删除, 刪除, 静止, 靜止
move: 动, 動, 动起来, 動起來, 移动, 移動
make: 变成, 變成, 改成
everything: 全部, 整体, 整體, 所有, 一切
picture: 图片, 圖片, 图, 圖, 画面, 畫面, 照片, 这张图, 這張圖
wallpaper: 壁纸, 壁紙, 桌布, 背景
cat: 猫, 貓, 小猫, 小貓
dog: 狗, 小狗
horse: 马, 馬
wolf: 狼
fox: 狐狸
bear: 熊
deer: 鹿
dragon: 龙, 龍
fish: 鱼, 魚
animal: 动物, 動物
car: 汽车, 汽車, 车, 車
train: 火车, 火車, 列车, 列車
ship: 船, 轮船, 輪船
boat: 小船
airplane: 飞机, 飛機
robot: 机器人, 機器人
door: 门, 門
clock: 时钟, 時鐘
woman: 女人, 女性
man: 男人, 男性
girl: 女孩, 少女
boy: 男孩, 少年
child: 孩子, 小孩
people: 人, 人物
eyes: 眼睛
face: 脸, 臉
mountains: 山, 山脉, 山脈, 高山, 雪山
forest: 森林, 树林, 樹林
night: 夜, 夜晚, 晚上
night view: 夜景
sunset: 日落, 夕阳, 夕陽, 黄昏, 黃昏
sunrise: 日出, 黎明
autumn: 秋, 秋天
winter: 冬, 冬天
spring: 春, 春天
summer: 夏, 夏天
castle: 城堡
space: 太空, 宇宙
galaxy: 星系
planet: 行星
anime: 动漫, 動漫, 动画, 動畫
field: 田野, 草原, 草地
flowers: 花, 花朵, 鲜花, 鮮花
village: 村庄, 村莊
house: 房子, 房屋
street: 街, 街道
bridge: 桥, 橋
beach: 海滩, 海灘, 沙滩, 沙灘
island: 岛, 島
desert: 沙漠
road: 路, 道路
garden: 花园, 花園
room: 房间, 房間
japan: 日本
lighthouse: 灯塔, 燈塔
coffee: 咖啡
books: 书, 書
and: 和, 与, 與, 还有, 還有, 并, 並
too fast: 太快, 太快了
too slow: 太慢, 太慢了
less: 太多, 太多了
fall: 下着, 下著
roses: 玫瑰
volcano: 火山
storm: 暴风雨, 暴風雨
tower: 塔, 高塔
hills: 山丘, 丘陵
valley: 山谷, 峡谷, 峽谷
coast: 海岸
cave: 洞穴
rocket: 火箭
whale: 鲸鱼, 鯨魚
turtle: 乌龟, 烏龜, 海龟, 海龜
jellyfish: 水母
dolphin: 海豚
owl: 猫头鹰, 貓頭鷹
lion: 狮子, 獅子
abstract: 抽象
nature: 自然
painting: 油画, 油畫
calm: 平静, 平靜, 宁静, 寧靜
christmas: 圣诞, 聖誕, 圣诞节, 聖誕節
temple: 寺庙, 寺廟
roof: 屋顶, 屋頂
: 中, 那么, 那麼, 这么, 這麼, 太, 里面, 裡面, 中间, 中間, 下面, 旁边, 旁邊
: 的, 了, 着, 著, 让, 讓, 把, 请, 請, 一点, 一點, 稍微, 一些, 一下, 起来, 起來, 在, 里, 裡, 上, 上面, 正在, 能, 会, 會, 得, 它, 这, 這, 那, 微微, 闪烁, 閃爍, 闪亮, 閃亮, 有, 给, 給, 我, 想, 再, 也, 是, 一
'''}

ENGLISH = {word for lines in TABLES.values() for line in lines.splitlines() for word in line.partition(':')[0].split()} | {'falling', 'flying', 'slower', 'faster', 'bigger', 'smaller', 'butterfly', 'bird', 'petal', 'star', 'cloud',
                                                                                                                      'neon', 'pixel', 'cyberpunk', 'manga', 'retro', 'vintage', 'synthwave', 'without', 'the', 'of'}



@dataclass
class Word:
    """Слово просьбы: где стоит, что значит и знакомо ли. Незнакомое оставлено как есть, но без значков над буквами."""
    start: int
    end: int
    text: str
    known: bool
    pause: bool = False                                # после него начинается другая мысль: «…떨어지고 …»


@dataclass
class Said:
    """Просьба по-английски. mine: {её кусок: те же слова человека}. sure: куски, где понятно каждое слово."""
    text: str
    whole: str = ''
    mine: dict = field(default_factory=dict)
    sure: set | None = None                            # None: переводить было нечего

    def own(self, part):
        """Как это сказал сам человек."""
        return part if self.sure is None else self.mine.get(part, self.whole)

    def ear(self, ear):
        """Маленькая модель (hear.py) слышит только русский и английский: недопереведённое ей не показываем."""
        return ear if ear is None or self.sure is None else lambda words: ear(words) if words in self.sure else []


def code():
    """Чьим словарём пользоваться. Пусто: программа и так понимает этот язык."""
    name = NAMES.get(lang.now, lang.now)
    return name if name in TABLES else ''


def plain(text, name):
    """Буквы в том виде, в каком они стоят в словаре, и где каждая была в самом тексте."""
    letters, at = [], []
    for i, letter in enumerate(text):
        letter = letter.translate(MARKS)
        letter = {'I': 'ı', 'İ': 'i'}.get(letter, letter.lower()) if name == 'tr' else letter.lower()
        if name not in STRICT:
            letter = ''.join(LETTERS.get(c, c) for c in unicodedata.normalize('NFD', letter) if not unicodedata.combining(c))
        letters.extend(letter)
        at.extend([i] * len(letter))
    return ''.join(letters), at


@lru_cache(maxsize=2)
def table(name):
    """Одно выражение на весь словарь, длинные слова впереди: «звёздное небо» раньше, чем «небо». И что значит каждая его группа."""
    entries = []
    for line in TABLES[name].strip().splitlines():
        meaning, _, words = line.partition(':')
        entries += [(word.strip(), meaning.strip()) for word in words.split(',')]
    entries.sort(key=lambda e: -len(e[0]))
    tail = KOREAN if name == 'ko' else ''

    def pattern(word):
        body = r"[^\w\s,.;:!?]*[\s'’-]+".join(re.escape(piece.rstrip('*')) + (r'\w*' if piece.endswith('*') else '') for piece in word.split())
        return f'({body})' if name in SOLID else f'({body}){"" if word.endswith("*") else tail}(?!\\w)'
    start = '' if name in SOLID else r'(?<!\w)'
    return re.compile(start + '(?:' + '|'.join(pattern(word) for word, _ in entries) + ')'), [meaning for _, meaning in entries]


def words(text):
    """Все слова по порядку: Word. Чужое слово, которого нет в словаре, тоже здесь."""
    name = code()
    find, meanings = table(name)
    flat, at = plain(text, name)
    out, last, there = [], 0, THERE.get(name)

    def add(start, end, meaning, known, pause=False):
        out.append(Word(at[start], at[end - 1] + 1, meaning, known, pause))

    def strange(start, end):
        for m in re.finditer(r'[^\W\d_ぁ-ゖ]+(?:-[^\W\d_]+)*', flat[start:end]):      # в японском хирагана это частицы и окончания
            add(start + m.start(), start + m.end(), m[0], False)
    for m in find.finditer(flat):
        strange(last, m.start())
        meaning = meanings[m.lastindex - 1]
        if there and meaning in THINGS and there.search(flat[m.start():m.end()] + '|' + flat[m.end():m.end() + 10]):
            add(m.start(), m.end(), 'in', True)        # «湖に», «호수에», «gölde»: предлог стоит после слова
        add(m.start(), m.end(), meaning, True, name in LATE and meaning == 'no' or name == 'ko' and m[0].endswith('고'))
        last = m.end()
    strange(last, len(flat))
    return whole(out) if name in SOLID else out


def whole(found):
    """Слова без пробелов: «水族館» это аквариум, а не вода и что-то ещё. Знакомую букву, приросшую к незнакомому слову, отдаём ему."""
    out = []
    for w in found:
        last = out[-1] if out else None
        if last and last.end == w.start and last.known != w.known and all(x.end - x.start == 1 and x.text and x.text not in IDLE for x in (last, w) if x.known):
            out[-1] = Word(last.start, w.end, '', False)
        else:
            out.append(w)
    return out


def ours(found):
    """Человек пишет по-английски, хотя язык программы другой: знакомых английских слов здесь больше, чем слов из словаря."""
    return sum(w.text in ENGLISH for w in found if not w.known) > sum(w.text not in IDLE for w in found if w.known)


def phrase(found):
    """Кусок просьбы по-английски, в том порядке слов, который понимает wishes.py. found: слова из words()."""
    out = [w.text if w.known or w.text in ENGLISH else f'_{w.text}' for w in found if w.text or not w.known]      # с чертой впереди слово ни на что не похоже
    for i in range(len(out) - 1, -1, -1):              # «más lento», «更慢», «daha yavaş»: просто медленнее. «Менее быстро»: наоборот
        near = next((j for j in (i + 1, i - 1) if 0 <= j < len(out) and out[j] in AGAINST), None) if out[i] in ('more', 'less') else None
        if near is not None:
            out[near] = out[near] if out[i] == 'more' else AGAINST[out[near]]
            del out[i]
    if 'no' not in out:
        return ' '.join(TOO.get(word, word) for word in out)
    # В английском отказ стоит перед словом, а здесь бывает и после: «Regen entfernen», «雨を消して»
    first = out.index('no')
    out = [word for word in out if word != 'no']
    mine = [i for i, word in enumerate(out) if word in THINGS and (not i or out[i - 1] not in PLACES)]
    after, before = [i for i in mine if i >= first], [i for i in mine if i < first]
    if mine:
        for i in (before or after) if code() in LATE else (after or before):
            out[i] = f'no {out[i]}'
    elif any(word in AGAINST for word in out):         # «не так быстро»
        out = [AGAINST.get(word, word) for word in out]
    else:
        out.insert(0, 'no')
    return ' '.join(TOO.get(word, word) for word in out)


def wish(text):
    """Просьба человека словами, которые понимает программа."""
    if not code() or RUSSIAN.search(text):
        return Said(text)
    text = unicodedata.normalize('NFC', text)
    found = words(text)
    if ours(found):
        return Said(text)
    parts, now, last, stop = [], [], 0, False
    for w in found:
        mark = stop or re.search(r'[,.;:!?\n]', text[last:w.start].translate(MARKS))
        if now and (mark or w.known and w.text in JOINS):
            parts.append((now, ', ' if mark else f' {w.text} '))
            now = []
        if not (w.known and w.text in JOINS):
            now.append(w)
        last, stop = w.end, w.pause
    if now:
        parts.append((now, ''))
    parts = [(said, piece, gap) for piece, gap in parts if (said := phrase(piece))]
    if not parts:                                      # одни «пожалуйста» и «чуть-чуть»: это не к нам
        return Said('_', text.strip(), {}, set())
    out = Said('', text.strip(), {}, set())
    for i, (said, piece, gap) in enumerate(parts):
        out.text += said + (gap if i < len(parts) - 1 else '')
        out.mine[said] = text[piece[0].start:piece[-1].end]
        if all(w.known for w in piece):
            out.sure.add(said)
    return out


def english(text, ask=lambda word: ''):
    """Слова для поиска и для жанра. ask(незнакомое слово): как оно по-английски, пусто: никто не знает."""
    if not code() or RUSSIAN.search(text):
        return text
    text = unicodedata.normalize('NFC', text)
    found = words(text)
    if ours(found):
        return text
    known, out, gap = lambda w: w.known or w.text in ENGLISH, [], False
    for w in found:
        if known(w):
            gap = gap or not w.text                    # «de» и «la» внутри имени: «Pão de Açúcar»
            if w.text not in IDLE and w.text:
                out.append(w.text)
                gap = False
        else:
            near = out and isinstance(out[-1], list) and re.fullmatch(r'[\w\s\'’-]*', text[out[-1][-1].end:w.start])
            if near and (gap or not text[out[-1][-1].end:w.start].strip()):
                out[-1].append(w)
            else:
                out.append([w])
            gap = False

    def name(group):
        """Несколько незнакомых слов подряд это чаще всего имя: «Tour Eiffel». Такого нет: каждое слово само по себе."""
        whole = ask(text[group[0].start:group[-1].end])
        return whole or (' '.join(filter(None, (ask(text[w.start:w.end]) for w in group))) if len(group) > 1 else '')
    strange = [text[x[0].start:x[-1].end] for x in out if isinstance(x, list)]
    out = [name(x) if isinstance(x, list) else x for x in out]
    return ' '.join(dict.fromkeys(' '.join(x for x in out if x).split())) or ' '.join(strange) or text
