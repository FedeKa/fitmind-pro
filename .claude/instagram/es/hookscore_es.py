#!/usr/bin/env python3
"""
hookscore_es.py - copia en español de hookscore.py, adaptada al español de Argentina.

Puntúa la primera frase de un Reel en español con seis comprobaciones:
LONGITUD, CONCRECIÓN, TENSIÓN, CURIOSIDAD, ARRANQUE y DESTINATARIO.

Cambios frente a hookscore.py:
  - Entiende tildes, ñ, ¿ y ¡.
  - Cuenta números escritos con letra ("veinte kilos", "trescientos euros").
  - Añade CURIOSIDAD: palabras de curiosidad y preguntas.
  - DESTINATARIO detecta la segunda persona del singular, con voseo
    ("tenés", "probá", "decime") y también tuteo.
  - Arranques flojos y eliminatorios rioplatenses ("che", "buenas",
    "les traigo", "hoy les voy a mostrar").

Aviso: las listas y los pesos son una adaptación. No están validados con
ganchos reales en español, como sí lo estaban los del original en inglés.

Uso
  python3 hookscore_es.py ganchos.txt            # un gancho por línea
  python3 hookscore_es.py --hook "Perdí 18.000 euros por un contrato."
  python3 hookscore_es.py ganchos.txt --json
"""

import argparse
import json
import re
import statistics
import sys
import unicodedata

LETTERS = "A-Za-zÁÉÍÓÚÜÑáéíóúüñ"
WORD_RE = re.compile(rf"[{LETTERS}0-9$€%'’-]+")
NUMBER_RE = re.compile(
    r"[$€]\s?\d[\d.,]*"
    r"|\b\d[\d.,]*\s?"
    r"(?:%|€|k\b|x\b|h\b|min\b|kg\b|kcal\b|kilos?\b|horas?\b|minutos?\b"
    r"|d[ií]as?\b|semanas?\b|meses\b|mes\b|a[ñn]os?\b|euros?\b|d[oó]lares\b|pesos\b)?",
    re.IGNORECASE)
PROPER_RE = re.compile(r"^[ÁÉÍÓÚÑA-Z][a-záéíóúüñ]{2,}$")
HASHTAG_RE = re.compile(r"(?:^|\s)#\w+")
EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF☀-➿]")


def norm(w):
    """Minúsculas y sin tildes, para comparar con las listas."""
    w = unicodedata.normalize("NFD", w.lower())
    return "".join(c for c in w if unicodedata.category(c) != "Mn").strip("'’")


# Números dichos en voz alta. "uno", "una" y "primer" no cuentan:
# casi siempre son relleno, igual que "one" y "first" en el original.
SPOKEN_NUMBERS = {norm(w) for w in """
cero dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce
quince dieciséis diecisiete dieciocho diecinueve veinte treinta cuarenta
cincuenta sesenta setenta ochenta noventa cien ciento mil miles millón millones
billón docena docenas mitad doble triple
""".split()}
SPOKEN_NUMBER_RE = re.compile(r"^(?:veinti\w+|\w+cientos|\w+cientas)$")
MONEY_WORDS = {norm(w) for w in """
euros euro dólares dólar pesos pavos lucas céntimos centavos sueldo salario
alquiler hipoteca facturación lucas palos mangos guita verdes ganancias beneficio ingresos millonario
kilos calorías
""".split()}

# Palabras que ponen algo en juego.
STAKES = {norm(w) for w in """
deja dejé dejar nunca jamás nadie nada no ni sin error errores equivocas
equivocado mal fallo fallé fracaso perder perdí pierdes perdiste pierde cuesta
costó caro gratis pagas pagué pagar roto rota odio peor prohibido mentira
mienten engañan verdad trampa estafa antes hasta pero excepto salvo problema
riesgo peligro cuidado aviso arrepiento ojalá deberías debes todavía aún ya
solo contra despidieron borra borré tiras malgastas desperdicias ahorra
ahorré ahorras cambió dejaste dejá perdés pagás gastás tirás ojo
""".split()}

# Palabras de curiosidad. Las interrogativas solo cuentan con tilde
# ("qué", no "que"), por eso van en un conjunto aparte.
CURIOSITY = {norm(w) for w in """
secreto secretos truco trucos nadie descubrí descubrir razón motivo clave
oculto oculta escondido sorpresa sorprendente sabías imagina adivina misterio
resulta realmente verdad esto así nunca nadie posta
""".split()}
INTERROGATIVES = {"qué", "cómo", "cuál", "cuáles", "cuánto", "cuánta",
                  "cuántos", "cuántas", "dónde", "cuándo", "quién", "porqué"}

# Arranques que gastan el primer segundo sin decir nada.
WEAK_OPENERS = [norm(w) for w in [
    "bueno", "vale", "ok", "hola", "hey", "eh", "em", "pues", "entonces",
    "chicos", "chicas", "gente", "amigos", "bienvenidos", "bienvenidas", "hoy",
    "básicamente", "sinceramente", "simplemente", "en este", "en el vídeo",
    "quería", "quiero contaros", "os quiero", "esto es", "hay", "como ya",
    "cuando se trata", "si eres de", "si sos de", "una de las", "mucha gente",
    "a ver", "che", "buenas", "o sea", "tipo", "bah", "les traigo", "les quiero",
    "hoy les", "hoy te", "les cuento", "en este video",
]]

# Imperativos en tú y en vos que merecen ir delante.
IMPERATIVES = {norm(w) for w in """
deja para prueba mira guarda copia borra usa haz empieza toma come bebe entrena
evita olvida escribe manda envía sigue apunta aprende cambia añade quita lee
escucha compra nunca dejá probá mirá guardá hacé empezá comé entrená evitá
frená cortá sacá poné tomá decí seguí escribí elegí anotá
""".split()}

# Segunda persona del singular: pronombres y verbos frecuentes (tú y vos).
SECOND_SING = {norm(w) for w in """
tú tu tus te ti contigo vos eres estás tienes puedes quieres sabes haces
necesitas sientes comes entrenas duermes crees piensas vas das llevas buscas
intentas pierdes ganas gastas sabías has habías debes deberías podrías harías
sos tenés podés querés sabés hacés necesitás comés entrenás vivís decís
contame seguime dejame guardalo anotate
""".split()}
PRETERITE_2S_RE = re.compile(r"^\w{3,}(?:aste|iste)$")
PRETERITE_FALSE = {"contraste", "desgaste", "triste", "existe", "insiste",
                   "consiste", "resiste", "asiste", "viste"}
SECOND_PLURAL = {norm(w) for w in
                 "vosotros vosotras os vuestro vuestra vuestros vuestras ustedes les".split()}
# Imperativo de voseo con pronombre pegado: "rebobinalo", "guardalo", "decime".
ENCLITIC_RE = re.compile(r"^[a-zñ]{4,}[aei](?:lo|la|los|las|me|te|nos)$")
ENCLITIC_FALSE = {"intervalo", "escándalo", "estímulo", "regalo", "caramelo",
                  "pañuelo", "abuelo", "abuela", "cabello", "martillo"}
# Voseo: presente ("tenés", "vivís") e imperativo ("probá", "hacé", "decí").
# Se mira la palabra con tilde, antes de normalizar.
# Solo -ás, -és, -ís y -á: "bajé" o "perdí" (yo) terminan igual que
# "hacé" o "decí" (vos), así que esos imperativos van en una lista con tilde.
VOSEO_RE = re.compile(r"^[a-zñ]{2,}(?:ás|és|ís|á)$")
VOSEO_EXPLICIT = {"hacé", "poné", "tené", "comé", "bebé", "leé", "corré", "movete",
                  "decí", "vení", "seguí", "escribí", "elegí", "subí", "abrí", "dormí",
                  "salí", "medí", "pedí", "sentí", "viví", "decime", "hacelo", "probalo"}
VOSEO_FALSE = {"más", "jamás", "además", "atrás", "detrás", "demás", "después",
               "inglés", "francés", "interés", "través", "país", "maíz", "compás",
               "está", "estás", "allá", "acá", "ahí", "aquí", "allí", "sí", "qué",
               "café", "bebé", "mamá", "papá", "sofá", "será", "habrá", "podrá",
               "tendrá", "hará", "dirá", "irá", "verá", "quizá", "ojalá", "aún",
               "según", "también", "algún", "ningún", "mí", "tú", "él", "dé", "sé",
               "fé", "té", "vé", "reí", "leí", "oí", "caí", "creí", "perdí", "comí",
               "viví", "salí", "decidí", "aprendí", "descubrí", "sentí", "pedí",
               "elegí", "seguí", "escribí", "subí", "abrí", "metí", "rompí",
               "corrí", "bebí", "vendí", "entendí", "conseguí", "dormí", "medí"}
FIRST_PERSON = {norm(w) for w in
                "yo mi mis me conmigo nosotros nosotras nuestro nuestra nuestros nuestras".split()}

DEALBREAKERS = [
    (re.compile(r"(?i)^\s*(?:dej[aá] de (?:hacer )?scroll(?:ear)?|no hagas scroll|par[aá] de deslizar|fren[aá] (?:el|tu) scroll)"),
     "Empieza con \"deja de hacer scroll\". Pedir atención demuestra que no te la ganaste."),
    (re.compile(r"(?i)\b(?:en (?:este|el) v[ií]deo(?: de hoy)?|(?:hoy )?(?:te|os|les) voy a (?:enseñar|mostrar|contar)|(?:te|les) (?:enseño|muestro) c[oó]mo|les traigo)\b"),
     "Preámbulo de video. Borralo y arrancá por lo importante."),
    (re.compile(r"(?i)^\s*[¡¿]?\s*(?:che\b[\s,]*)?(?:hola|hey|buenas|qu[eé] tal|qu[eé] onda|bienvenid)"),
     "Saludo. Nadie entra al feed para que lo saluden."),
    (HASHTAG_RE, "Hashtag en el gancho. Los hashtags van al final de la descripción."),
    (EMOJI_RE, "Emoji en el gancho. En el texto en pantalla caben palabras o un emoji, no ambos."),
]


def clamp(n):
    return max(0.0, min(100.0, n))


def words(text):
    # "18.000" y "18,000" se dicen como una sola palabra.
    text = re.sub(r"(?<=\d)[.,](?=\d{3}\b)", "", text)
    return WORD_RE.findall(text)


def is_spoken_number(n):
    return n in SPOKEN_NUMBERS or bool(SPOKEN_NUMBER_RE.match(n))


def is_second_sing(n, raw=""):
    r = raw.lower()
    return (n in SECOND_SING
            or (bool(PRETERITE_2S_RE.match(n)) and n not in PRETERITE_FALSE)
            or r in VOSEO_EXPLICIT
            or (bool(ENCLITIC_RE.match(r)) and r not in ENCLITIC_FALSE)
            or (bool(VOSEO_RE.match(r)) and r not in VOSEO_FALSE and not r.endswith("rá")))


def is_proper(text, w, i):
    """Mayúscula que no está al inicio de la frase."""
    if i == 0 or not PROPER_RE.match(w):
        return False
    before = text[:text.find(w)].rstrip()
    return not before.endswith((".", "!", "?", "¿", "¡"))


def check_length(text):
    """El gancho tiene que llegar antes de que se mueva el pulgar."""
    n = len(words(text))
    secs = n / 2.75
    chars = len(text.strip())
    if 5 <= n <= 12:
        score = 100.0
    elif n < 5:
        score = clamp(100 - (5 - n) * 20)
    else:
        score = clamp(100 - (n - 12) * 11)
    if chars > 60:
        score -= 12
    return clamp(score), f"{n} palabras, {chars} caracteres, ~{secs:.1f}s hablado (lo ideal: 5 a 12 palabras)"


def check_specificity(text):
    """Una cosa concreta vale más que tres abstractas."""
    w = words(text)
    nums = [n.strip() for n in NUMBER_RE.findall(text) if n.strip()]
    propers = sorted({x for i, x in enumerate(w) if is_proper(text, x, i)})
    # Una unidad que sigue a una cifra ("6 kilos") ya cuenta en nums.
    spoken = [x for i, x in enumerate(w)
              if (is_spoken_number(norm(x)) or norm(x) in MONEY_WORDS)
              and not (norm(x) in MONEY_WORDS and i and w[i - 1][-1:].isdigit())]
    hits = len(nums) + len(propers) + len(spoken)
    score = 15.0 if hits == 0 else clamp(45 + hits * 30)
    found = ", ".join(nums[:2] + propers[:2] + spoken[:2])
    return score, (f"{hits} dato(s) concreto(s)" + (f": {found}" if found else
                   " - sin número, sin nombre, nada comprobable"))


def check_stakes(text):
    """Tensión, coste, negación. Algo que se puede perder."""
    markers = sorted({x.lower() for x in words(text) if norm(x) in STAKES})
    if re.search(r"[$€]\s?\d|\d\s?€", text):
        markers.append("un precio")
    n = len(markers)
    score = {0: 20.0, 1: 70.0}.get(n, 100.0)
    return score, f"{n} marcador(es) de tensión" + (
        f": {', '.join(markers[:4])}" if markers else " - no hay nada en juego")


def check_curiosity(text):
    """Una pregunta o una palabra que abre un hueco que hay que cerrar."""
    w = words(text)
    found = sorted({x.lower() for x in w if norm(x) in CURIOSITY}
                   | {x.lower() for x in w if x.lower() in INTERROGATIVES})
    if re.search(r"\bpor qu[eé]\b", text, re.IGNORECASE) and "por qué" not in found:
        found.append("por qué")
    question = "?" in text or text.strip().startswith("¿")
    # Una frase que queda cortada ("viene con…") abre un hueco.
    if re.search(r"(?:…|\.\.\.)\s*$", text):
        found.append("frase cortada")
    score = 20.0 + 35 * len(found) + (45 if question else 0)
    parts = (["es pregunta"] if question else []) + found[:4]
    return clamp(score), (", ".join(parts) if parts else "ni pregunta ni palabra de curiosidad")


def check_frontload(text):
    """La palabra interesante no puede ir en la posición nueve."""
    w = words(text)
    if not w:
        return 0.0, "vacío"
    low = [norm(x) for x in w]
    opener = " ".join(low[:2])
    penalty, hit = 0, None
    for weak in WEAK_OPENERS:
        if opener.startswith(weak) or low[0] == weak:
            penalty, hit = 30, weak
            break
    payload = None
    for i, t in enumerate(low):
        if (t in STAKES or t in CURIOSITY or is_spoken_number(t) or t in MONEY_WORDS
                or NUMBER_RE.match(w[i]) or w[i].lower() in INTERROGATIVES
                or is_proper(text, w[i], i)):
            payload = i
            break
    if payload is None:
        base, where = 30.0, "ninguna palabra fuerte en la frase"
    elif payload <= 3:
        base, where = 100.0, f"palabra fuerte en la posición {payload + 1}"
    elif payload <= 6:
        base, where = 70.0, f"palabra fuerte en la posición {payload + 1}, adelantala"
    else:
        base, where = 40.0, f"palabra fuerte en la posición {payload + 1}, demasiado tarde"
    return clamp(base - penalty), where + (f"; arranque flojo \"{hit}\"" if hit else "")


def check_address(text):
    """Le habla a una persona, o a nadie."""
    raw = words(text)
    low = [norm(x) for x in raw]
    hits = [r.lower() for r, x in zip(raw, low) if is_second_sing(x, r)]
    if hits:
        return 100.0, f"segunda persona del singular ({', '.join(hits[:3])})"
    if low and (low[0] in IMPERATIVES or is_second_sing(low[0], raw[0])):
        return 90.0, f"empieza con imperativo (\"{raw[0].lower()}\")"
    if any(x in SECOND_PLURAL for x in low):
        return 75.0, "le habla a muchos (ustedes), no a uno"
    if any(x in FIRST_PERSON for x in low):
        return 70.0, "primera persona, sin destinatario"
    return 35.0, "tercera persona, no le habla a nadie"


CHECKS = ["LONGITUD", "CONCRECIÓN", "TENSIÓN", "CURIOSIDAD", "ARRANQUE", "DESTINATARIO"]


def run(text):
    results = {
        "LONGITUD": check_length(text),
        "CONCRECIÓN": check_specificity(text),
        "TENSIÓN": check_stakes(text),
        "CURIOSIDAD": check_curiosity(text),
        "ARRANQUE": check_frontload(text),
        "DESTINATARIO": check_address(text),
    }
    flags = [msg for p, msg in DEALBREAKERS if p.search(text)]
    scores = [results[c][0] for c in CHECKS]
    overall = clamp(statistics.mean(scores) * 0.6 + min(scores) * 0.4 - len(flags) * 15)
    verdict = "FUERTE" if overall >= 70 and min(scores) >= 55 and not flags else (
        "VALE" if overall >= 50 else "DÉBIL")
    return results, overall, verdict, flags


def bar(score, width=24):
    filled = round(score / 100 * width)
    return "#" * filled + "." * (width - filled)


def render_one(text, results, overall, verdict, flags):
    print("\nNOTA DEL GANCHO\n" + "=" * 62)
    print(f"  \"{text.strip()}\"\n")
    for name in CHECKS:
        s, d = results[name]
        print(f"  {name:<13} {bar(s)} {s:5.1f}\n  {'':<13} {d}")
    print("-" * 62)
    print(f"  {'NOTA':<13} {bar(overall)} {overall:5.1f}   {verdict}")
    for f in flags:
        print(f"\n  ELIMINATORIO  {f}")
    if verdict != "FUERTE":
        weakest = min(CHECKS, key=lambda c: results[c][0])
        print(f"\n  Lo más flojo: {weakest}. Arreglá eso y volvé a puntuar.")
    print()


def render_table(rows):
    print("\nRANKING DE GANCHOS\n" + "=" * 78)
    for i, r in enumerate(rows, 1):
        hook = r["hook"] if len(r["hook"]) <= 62 else r["hook"][:59] + "..."
        print(f"{'->' if i == 1 else '  '} {r['score']:5.1f} {r['verdict']:<7} {hook}")
        print(f"        lo más flojo: {r['weakest']} ({r['checks'][r['weakest']]['score']:.0f})")
        for f in r["flags"]:
            print(f"        eliminatorio: {f}")
    print("\nGrabá el primero. Si el primero baja de 50, ninguno es el gancho.\n")


def main():
    ap = argparse.ArgumentParser(description="Puntúa un gancho de Reel en español.")
    ap.add_argument("input", nargs="?", default="-")
    ap.add_argument("--hook")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    if args.hook:
        lines = [args.hook]
    else:
        raw = sys.stdin.read() if args.input == "-" else open(args.input, encoding="utf-8").read()
        lines = [l.strip() for l in raw.splitlines() if l.strip()]
    if not lines:
        print("nada que puntuar", file=sys.stderr)
        sys.exit(2)
    payload = []
    for line in lines:
        results, overall, verdict, flags = run(line)
        payload.append({
            "hook": line,
            "checks": {k: {"score": round(v[0], 1), "detail": v[1]} for k, v in results.items()},
            "weakest": min(CHECKS, key=lambda c: results[c][0]),
            "flags": flags, "score": round(overall, 1), "verdict": verdict,
        })
    if args.json:
        print(json.dumps(payload if len(payload) > 1 else payload[0], indent=2, ensure_ascii=False))
        return
    if len(payload) == 1:
        render_one(lines[0], *run(lines[0]))
    else:
        render_table(sorted(payload, key=lambda r: -r["score"]))
    sys.exit(0 if max(p["score"] for p in payload) >= 70 else 1)


if __name__ == "__main__":
    main()
