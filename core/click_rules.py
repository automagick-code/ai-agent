"""What does this button do? The app reads its words and what stands around it. Paying, sending, posting, an account, terms, deleting: for each of them HE sets
what is enough (Computer use, Browser, settings browser.pay ... browser.confirm): a box, his words in the chat, or nothing (his word, 12-26 18:47). When the app can not tell what a button does it counts as "confirm"."""
from __future__ import annotations

import re


def _r(text: str) -> re.Pattern:
    return re.compile(r"(?<!\w)(?:" + text + r")(?!\w)", re.I)


ACCOUNT = r"accounts?|konto|benutzerkonto|compte|cuenta|conta|profile?|profil"
HEAVY = [
    ("this may cost money", _r(r"pay|pay now|payment|buy|purchase|order(?! history)|place (?:your |my )?order|check ?out|subscribe|start (?:my |your )?(?:free )?(?:trial|membership)|donate|book(?: now)?|reserve|place bid|bid|upgrade|top ?up|transfer|withdraw"
                              r"|(?:jetzt )?(?:kaufen|bezahlen|zahlen|bestellen|buchen|spenden|abonnieren)|kostenpflichtig\w*|zahlungspflichtig\w*|überweisen|acheter|payer|commander|réserver|s'abonner|comprar|pagar|pedir|suscribirse|acquista|compra|paga|ordina|abbonati|betalen|kopen|afrekenen|assinar")),
    ("this makes an account", _r(rf"sign ?up|register|registration|join(?: now| us| free)?|(?:create|make|open|set up|delete|close|remove|deactivate|disable|erstellen|anlegen|löschen|schließen|créer|supprimer|fermer|crear|eliminar|borrar|cerrar|crea|chiudi|criar|excluir|maak|verwijder)\s(?:[\w']+\s){{0,3}}(?:{ACCOUNT})"
                                          rf"|(?:{ACCOUNT})\s(?:erstellen|anlegen|eröffnen|löschen|schließen|deaktivieren|aanmaken|verwijderen)|registrieren|s'inscrire|inscription|registrarse|regístrate|iscriviti|registrati|cadastrar|cadastre-se|registreren"
                                          r"|(?:continue|sign in|log ?in|sign up|weiter|anmelden|continuer|continuar|continua|accedi)\s(?:with|using|mit|avec|con|com)\s\w+")),
    ("this accepts terms", _r(r"(?:i )?(?:accept|agree)(?: \w+)*|i consent|consent|allow all(?: \w+)?|got it,? i agree|(?:alle )?akzeptieren|zustimmen|einverstanden|(?:tout )?accepter|j'accepte|aceptar(?: todo)?|acepto|accetta(?: tutto)?|accetto|aceitar|aceito|accepteren|akkoord")),
    ("this sends or posts something", _r(r"send|submit|share|invite|reply|respond|apply|post|publish|tweet|comment|add comment|review|report|vote|upvote|like|follow|upload|merge|release|(?:ab)?senden|abschicken|einreichen|teilen|antworten|veröffentlichen|kommentieren|posten|hochladen|folgen"
                                        r"|envoyer|partager|publier|répondre|commenter|enviar|publicar|compartir|responder|comentar|invia|pubblica|condividi|rispondi|commenta|compartilhar|verzenden|versturen|verstuur|plaatsen|delen")),
    ("this deletes something", _r(r"delete|remove|erase|destroy|wipe|clear (?:all|history)|unsubscribe|cancel (?:my |your |the )?(?:order|subscription|membership|plan|booking)|löschen|entfernen|abbestellen|kündigen|supprimer|effacer|désabonner|résilier|eliminar|borrar|quitar|elimina|rimuovi|cancella|excluir|remover|apagar|verwijder\w*|opzeggen")),
    ("this gives a permission or confirms something", _r(r"confirm|authori[sz]e|allow|grant|approve|connect|link account|bestätigen|erlauben|genehmigen|verbinden|confirmer|autoriser|approuver|confirmar|autorizar|permitir|conferma|autorizza|consenti|bevestig\w*|toestaan")),
]
CLOSES = re.compile(r"\b(?:delete|close|remove|deactivate|disable|cancel|löschen|schließen|deaktivieren|supprimer|fermer|eliminar|borrar|cerrar|elimina|chiudi|excluir|encerrar|verwijderen)\b", re.I)
KINDS = {"pay": "pay, buy or order something", "account": "make an account", "close": "close an account", "terms": "accept terms", "cookies": "accept cookies", "post": "send or post something", "delete": "delete or cancel something", "unknown": "press a button when the app can not tell what it does", "confirm": "confirm something, or press a button the app can not read"}
_KIND = [("cost money", "pay"), ("closes an account", "close"), ("an account", "account"), ("accepts cookies", "cookies"), ("accepts terms", "terms"), ("sends or", "post"), ("deletes", "delete"), ("can not read what", "unknown")]


def kind(reason: str) -> str:
    return next((k for words, k in _KIND if words in reason), "confirm")


def left(found: list[str], opt) -> list[str]:
    """What still needs a yes after his settings."""
    return [r for r in found if opt("browser." + kind(r)) not in ("yes", "reject")]


COOKIE = re.compile(r"\bcookies?\b|consent (?:preferences|choices)|we (?:and our partners )?(?:value|care about) your privacy", re.I)
SAYS_YES = re.compile(r"\b(?:accept|agree|allow|consent|ok(?:ay)?|got it|understood|akzeptieren|zustimmen|einverstanden|accepter|aceptar|accetta|aceitar|accepteren)\b", re.I)
CHOOSE = re.compile(r"\b(?:reject|decline|refuse|deny|only (?:necessary|essential|required)|(?:necessary|essential|required)(?: cookies)? only|without accepting|manage|customi[sz]e|preferences|(?:cookie |more )?settings|options|choices|ablehnen|nur (?:notwendige|erforderliche)|einstellungen|refuser|rechazar|rifiuta)\b", re.I)


def no_to(d: dict, found: list[str], opt) -> str:
    """What his settings forbid: a kind that is on Never, or all cookies when he only wants the necessary ones and the page offers a choice."""
    if (never := next((r for r in found if opt("browser." + kind(r)) == "never"), "")):
        return f"The user has set that this is never done: {KINDS[kind(never)]}. Do not try another way; leave it, or say what he has to do himself."
    if "this accepts cookies" in found and opt("browser.cookies") == "reject" and CHOOSE.search(str(d.get("around") or "").replace(d["name"], " ", 1)):
        return "The user only wants the necessary cookies. This page offers a choice: press the button that rejects or keeps only the necessary ones; is there none, open its settings, switch off what is optional and save."
    return ""


REFUSE = _r(r"(?:reject|decline|refuse|deny|disagree|do not (?:accept|agree|allow)|don'?t (?:accept|agree|allow)|ablehnen|nicht zustimmen|refuser|rechazar|rifiuta|recusar|weigeren|(?:only |nur )?(?:necessary|essential|notwendige|erforderliche)).{0,40}")
LOGIN = _r(r"log ?in|sign in|log on|anmelden|einloggen|connexion|se connecter|iniciar sesión|entrar|accedi|inloggen")
STEP_OUT = re.compile(r"\W*(?:cancel|close|back|go back|previous|not now|no thanks|skip|later|abbrechen|schließen|zurück|später|überspringen|annuler|fermer|retour|cancelar|cerrar|atrás|annulla|chiudi|indietro|fechar|voltar|annuleren|sluiten|terug|x|×)\W*", re.I)
PLAIN = re.compile(r"\W*(?:(?:search|find|filter|sort|go|next|continue|edit|clear|reset|refresh|reload|menu|open menu|help|settings|(?:show|view|see|load|read) (?:more|less|all)|expand|collapse|more|details|home|suchen?|weiter|filtern|bearbeiten|mehr(?: anzeigen)?|hilfe|rechercher|suivant|continuer|plus"
                   r"|buscar|siguiente|continuar|más|cerca|avanti|continua|zoeken|volgende|verder|(?:show|hide|toggle) (?:\w+ ){0,2}(?:menu|filters?|details|options|navigation))|" + LOGIN.pattern + r")\W*", re.I)
TERMS = re.compile(r"\bterms\b|\bconditions\b|privacy (?:policy|notice)|\bi(?:'ve| have)? (?:read|agree|accept|consent)|\bagree\b|\bconsent\b|user agreement|\bAGB\b|nutzungsbedingungen|geschäftsbedingungen|datenschutz|stimme .{0,60}zu|einverstanden|conditions générales|politique de confidentialité|j'accepte"
                   r"|términos|política de privacidad|acepto|termini|informativa|accetto|termos|aceito|voorwaarden|privacybeleid|akkoord", re.I)
WRAP = re.compile(r"(?:\bby\s+(?:\w+\s+){0,3}(?:clicking|continuing|signing|creating|joining|registering|using|proceeding|submitting|placing|selecting|tapping|pressing|logging)|mit (?:dem |der |deiner |ihrer )?(?:klick|anmeldung|registrierung)|indem (?:du|sie)|en (?:cliquant|continuant|créant|vous)"
                  r"|al (?:hacer clic|continuar|registrar|crear|iniciar)|(?:cliccando|continuando|proseguendo|registrando)|ao (?:clicar|continuar|criar)|door (?:te klikken|verder|op))", re.I)
HUMAN = re.compile(r"not a robot|(?:i'?m|i am|you are|you're) (?:a )?human|verify (?:that )?(?:you|i)|kein roboter|captcha|pas un robot|no soy un robot|non sono un robot|geen robot|não sou um robô|press (?:and|&) hold", re.I)
REVEAL = re.compile(r"(?:show|reveal|view|display|unmask|see|toggle|copy)\b.{0,12}\bpass(?:word|code)|passwort\w* (?:an)?zeigen|passwort .{0,12}sichtbar|(?:afficher|voir) .{0,8}mot de passe|(?:mostrar|ver) .{0,8}(?:contraseña|senha)|mostra .{0,4}password|(?:toon|bekijk) .{0,6}wachtwoord", re.I)
ACTS = re.compile(r"(?:^|[/?&=])(?:delete|remove|unsubscribe|confirm|deactivate|approve|authorize|accept|purchase|buy|close-account|delete-account)(?=$|[/?&=.#])", re.I)


HARMLESS = re.compile(r"\b(?:close|dismiss|menu|hamburger|search|magnif\w*|next|prev(?:ious)?|arrows?|chevrons?|carets?|slider?|carousel|swiper|expand|collapse|toggle|zoom|play|pause|mute|scroll|gallery|thumb(?:nail)?s?|filters?|sort|info|tooltip|help|back|home)\b", re.I)


def address(url: str) -> list[str]:
    """Some addresses do something as soon as they are opened."""
    rest = url.split("://", 1)[-1]
    return ["opening this address may already do something (its words say so)"] if ACTS.search("/" + rest.split("/", 1)[-1]) else []


def forbidden(d: dict) -> str:
    """Not pressed at all."""
    if HUMAN.search(d["name"]):
        return "This box asks whether a human is there. The user presses it himself in that tab: ask him, and go on with whatever else can be done."
    if REVEAL.search(d["name"]):
        return "Passwords are not made visible, and you do not need to see them."
    if d["kind"] == "link" and not re.match(r"https?:", d.get("href") or "", re.I) and re.match(r"(?!javascript:|#|$)[a-z][a-z0-9+.-]*:", d.get("href") or "", re.I):
        return "This link leaves the browser (it opens a program or a file). It is not pressed."
    return ""


def reasons(d: dict) -> list[str]:
    """What _reasons says; an account is made or closed, each with a setting of its own (his word 12-28 20:08)."""
    return ["this closes an account" if r == "this makes an account" and CLOSES.search(d["name"]) else r for r in _reasons(d)]


def _reasons(d: dict) -> list[str]:
    """Why he has to be asked before this is pressed. Empty = go on. d: what extension/page.js says about the control."""
    name, out = " ".join(d["name"].split()), []
    if d["kind"] in ("button", "link") and SAYS_YES.search(name) and len(name) < 60 and COOKIE.search(f"{name} {d.get('around') or ''}") and not d.get("secrets") and not re.search(r"\bterms\b|\bbuy\b|\bpay\b|subscri", name, re.I):
        return ["this accepts cookies"]
    if d["kind"] in ("checkbox", "radio", "switch"):
        return ["this accepts terms"] if TERMS.search(name) else [why for why, words in HEAVY if words.search(name) and len(name) < 80]
    if d["kind"] in ("textbox", "password box", "list", "option", "tab"):
        return []
    link = d["kind"] == "link" and re.match(r"https?:", d.get("href") or "", re.I) and not d.get("here")
    if link:                                          # it only shows another page: the first word tells, "Latest posts" is no posting
        short = len(name.split()) <= 5
        out = [why for why, words in HEAVY if short and (m := words.search(name)) and m.start() < 3 and why != "this makes an account"]
        return out + [w for w in address(d["href"])]
    if not name or not re.search(r"[A-Za-z]", name):
        if STEP_OUT.fullmatch(name) and name:
            return []
        if re.fullmatch(r"[\d\s.,<>«»‹›+-]+", name):
            return []
        code = " ".join(str(d.get("code") or "").split())      # no words on it: what the page's own code calls it (his word 12-28 21:49)
        hit = [why for why, words in HEAVY if words.search(re.sub(r"\b(?:trash|garbage|rubbish|bin)\b", "delete", code))]
        if hit or not d.get("card") and not (d.get("submits") and (d.get("dirty") or d.get("secrets"))):
            return hit or ([] if HARMLESS.search(code) else ["the app can not read what this button does"])
    if REFUSE.search(name) or STEP_OUT.fullmatch(name):
        return []
    out = [why for why, words in HEAVY if words.search(name)]
    if d.get("card"):
        out.append("this may cost money")
    if d.get("secrets") and not LOGIN.search(name) and not (d.get("kind") == "button" and not d.get("submits") and PLAIN.fullmatch(name)):
        out.append("this makes an account or changes a password")
    around = d.get("around") or ""
    if any(TERMS.search(around[m.start():m.start() + 400]) for m in WRAP.finditer(around)):
        out.append("this accepts terms (it says so beside the button)")
    if not out and d.get("dirty") and not PLAIN.fullmatch(name) and not (d.get("submits") and d.get("method") == "get"):
        out.append("this sends or keeps what was typed on this page")
    return list(dict.fromkeys(out))
