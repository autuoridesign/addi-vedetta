#!/usr/bin/env python3
"""La vedetta dei siti di addiplatform: guarda DA FUORI se un sito cade o un orologio si ferma, e lo dice a Marco.

Gira su GitHub ogni 10 minuti (.github/workflows/vedetta.yml), fuori da Ergonet: se cade il server dei siti, la vedetta no.
La sveglia la dà cron-job.org (campanello.py): l'orario di GitHub da solo partiva ogni 2,5-6,5 ore e resta di riserva.
Per ogni sito di siti.json:
  1. la prima pagina: deve rispondere 200, oppure 403 con la pagina della password (il sito chiuso: risponde lo stesso);
  2. /api/stato.php: deve dire che il database risponde (il PHP e il database dietro la cache, che la prima pagina può
     nascondere);
  3. gli orologi che quel sito deve avere (in siti.json, coi minuti oltre i quali sono fermi): l'ultima volta che sono
     finiti bene, e se no perché (rifiutati per la chiave sbagliata, finiti con un errore, interrotti, mai chiamati).
Un sito che non risponde si riprova 3 volte, a 15 secondi l'una dall'altra: un singhiozzo non è un avviso.
La Centrale FusynPlatform (in siti.json col «tipo»: «centrale», dal 13/12/26) si guarda in un altro modo: /stato deve dire
che è viva, e com'è andato l'ultimo giro della notte (parte alle 3:30): un giro mai partito, fermo a metà da più di un'ora,
interrotto, finito con errori della Centrale, o più vecchio di 26 ore è un avviso, che di notte aspetta le 8 come gli orologi.
Dal 15/12/26 /stato dice anche la posta della Centrale (le sue email di avviso): l'ultimo passo della posta più vecchio di 30
minuti, un passo finito con un errore, 4 tentativi di fila non partiti, email rifiutate dal server nelle ultime 24 ore, o il
tetto delle email pieno è un avviso (anche questo di notte aspetta le 8). La posta spenta no. Nei primi 10 minuti dopo
l'accensione della Centrale la posta non si giudica (il primo passo parte dopo mezzo minuto), e la Centrale di prima, che la
posta non la dice, nemmeno.
Dal 16/12/26 /stato dice anche gli Aggiornamenti della Centrale: l'ultimo giro delle fonti (le falle e le notizie di quello
che usiamo, ogni mattina alle 6) e l'ultimo passo del controllo dei servizi (ogni 15 minuti). Un giro mai partito, fermo a
metà da più di un'ora, interrotto, caduto, finito con errori della Centrale (non quello lanciato a mano da Dudu), o più
vecchio di 26 ore è un avviso; il controllo dei servizi mai partito, fermo da più di un'ora, fermo a metà da più di
mezz'ora, o che non finisce (interrotto, caduto, con errori) anche. Di notte aspettano le 8, nei primi 10 minuti dopo
l'accensione non si giudicano, e la Centrale di prima, che non li dice, nemmeno. Le fonti che non rispondono le dice già la
Centrale, con le sue email.

Gli avvisi sono «issue» di questo repository, una per problema: GitHub manda l'email a Marco (e la notifica sull'app GitHub).
Una volta sola: finché il problema c'è l'avviso resta aperto (un promemoria al giorno). Quando passa, la vedetta scrive nel
testo dell'avviso da quando è a posto (cambiare il testo non manda email) e lo chiude solo dopo 4 ore di fila senza il
problema, con un'email sola: un problema che va e viene è UN avviso. Se Marco ne chiude uno lui (una cosa voluta), la
vedetta non lo riapre per 7 giorni.
Quello che non si è potuto guardare (gli orologi di un sito che non risponde) non si apre e non si chiude.
L'elenco degli avvisi che dà GitHub può arrivare incompleto senza un errore (il guasto del 22/10/26): prima di aprirne uno
nuovo la vedetta rilegge col numero quelli che l'elenco non ha mostrato; se GitHub non risponde bene, aspetta il giro dopo.

Se la vedetta stessa non può lavorare (la rete del giro, GitHub che rifiuta), il giro finisce in rosso e GitHub manda la sua
email «Run failed»: anche questo è un avviso.

  python3 vedetta.py            un giro
  python3 vedetta.py --prova    un avviso di prova, aperto e chiuso subito (arriva l'email?)
Le prove: python3 prova_vedetta.py (siti e GitHub finti, sul computer).
"""
import concurrent.futures, datetime, json, os, re, socket, ssl, sys, time, urllib.error, urllib.request
from zoneinfo import ZoneInfo

QUI = os.path.dirname(os.path.abspath(__file__))
ROMA = ZoneInfo('Europe/Rome')
# ⚠️ Il firewall davanti ai siti (FireShield di Ergonet) risponde 403 a un nome di programma inventato: ci si presenta come
# un browser, sennò ogni sito sembra giù (provato l'11/9 e il 15/10/26 su questi server).
NAVIGATORE = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36'
TEMPO = float(os.environ.get('VEDETTA_TEMPO', '20'))          # secondi di attesa per una risposta
TENTATIVI = int(os.environ.get('VEDETTA_TENTATIVI', '3'))
ATTESA = float(os.environ.get('VEDETTA_ATTESA', '15'))        # secondi fra un tentativo e l'altro
CONTROLLO = os.environ.get('VEDETTA_CONTROLLO', 'https://www.google.com/generate_204')   # la rete del giro c'è?
API = os.environ.get('GITHUB_API_URL', 'https://api.github.com').rstrip('/')
REPO = os.environ.get('GITHUB_REPOSITORY', 'autuoridesign/addi-vedetta')
GETTONE = os.environ.get('GITHUB_TOKEN', '')
AVVISA = os.environ.get('VEDETTA_AVVISA', 'autuoridesign')   # chi viene chiamato nell'avviso (così l'email arriva di sicuro)
ETICHETTA, RISOLTO = 'vedetta', 'risolto'
SILENZIO = 7 * 86400          # un avviso chiuso da Marco non si riapre per 7 giorni
PROMEMORIA = 24 * 3600        # un avviso aperto da un giorno: «ancora così»
CALMA = float(os.environ.get('VEDETTA_CALMA', str(4 * 3600)))   # un avviso si chiude solo dopo 4 ore di fila senza il problema
PAGINA_CHIUSA = 'class="addi-privato"'   # la pagina della password dei siti chiusi (addi_sito_privato_pagina)
GIRO_VECCHIO = 26 * 3600      # il giro della notte della Centrale parte ogni notte alle 3:30: oltre 26 ore è fermo
GIRO_IN_CORSO = 3600          # un giro dura qualche minuto (la Centrale lo ferma dopo 45): in corso da un'ora è fermo a metà
POSTA_FERMA = 30 * 60         # il passo della posta della Centrale parte ogni 5 minuti: senza un passo da 30 minuti è ferma
POSTA_GRAZIA = 10 * 60        # dopo l'accensione il primo passo parte in mezzo minuto e dura al massimo 5: prima non si giudica
POSTA_FALLITE = 4             # tentativi di fila non partiti (fra l'uno e l'altro 5, 10, 20 minuti): più di mezz'ora di guasto
FONTI_VECCHIO = 26 * 3600     # il giro degli Aggiornamenti della Centrale parte ogni mattina alle 6: oltre 26 ore è fermo
FONTI_IN_CORSO = 3600         # un giro delle fonti dura pochi minuti (la Centrale lo ferma dopo 10): in corso da un'ora è fermo a metà
SERVIZI_FERMI = 3600          # il controllo dei servizi parte ogni 15 minuti: senza un passo da un'ora è fermo
SERVIZI_IN_CORSO = 30 * 60    # un passo dei servizi dura meno di un minuto (la Centrale lo ferma dopo 3)

# il nome di ogni orologio e la lettera che lo accorda («fermo», «ferma»)
OROLOGI = {'avvisi': ("l'orologio degli avvisi", 'o'), 'posta': ('la lettura della posta', 'a'), 'pulizia': ('la pulizia della notte', 'a')}


def durata(s):
    s = max(0, int(s))
    if s < 90: return 'un minuto' if s >= 45 else 'meno di un minuto'
    if s < 5400: return f'{round(s / 60)} minuti'
    if s < 129600: return f'{round(s / 3600)} ore' if round(s / 3600) != 1 else "un'ora"
    g = round(s / 86400)
    return 'un giorno' if g == 1 else f'{g} giorni'


def fa(s):
    return 'adesso' if s < 45 else durata(s) + ' fa'


def adesso():
    finta = os.environ.get('VEDETTA_ORA')    # solo per le prove: «adesso» a un'ora scelta
    return datetime.datetime.fromisoformat(finta).astimezone(ROMA) if finta else datetime.datetime.now(ROMA)


# Di notte (dalle 22 alle 8) un orologio fermo aspetta il mattino: è un problema lento (una pulizia della notte rifiutata
# si vede alle 3). Un sito giù invece avvisa subito, a qualunque ora.
def notte():
    return not 8 <= adesso().hour < 22


def quando(t=None):
    t = t or adesso()
    return t.strftime('%H:%M del %d/%m')


def perche(e):
    """Il motivo di una risposta mancata, in parole: si legge dopo «Il sito» o «/api/stato.php»."""
    r = getattr(e, 'reason', e)
    if isinstance(r, (socket.timeout, TimeoutError)) or 'timed out' in str(r):
        return f'non risponde entro {TEMPO:.0f} secondi'
    if isinstance(r, ConnectionRefusedError): return 'rifiuta la connessione'
    if isinstance(r, ConnectionResetError): return 'chiude la connessione a metà'
    if isinstance(r, ssl.SSLCertVerificationError): return f'ha un certificato che non va ({r.verify_message})'
    if isinstance(r, ssl.SSLError): return f'non riesce a fare la connessione sicura ({r})'[:160]
    if isinstance(r, socket.gaierror): return "non si trova: il suo nome non c'è nel DNS"
    return f'non risponde ({r})'[:160]


def leggi(url):
    """(codice, testo), o (None, perché) se non risponde."""
    r = urllib.request.Request(url, headers={'User-Agent': NAVIGATORE, 'Accept': 'text/html,application/json,*/*', 'Cache-Control': 'no-cache'})
    try:
        with urllib.request.urlopen(r, timeout=TEMPO) as h:
            return h.status, h.read(400_000).decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        return e.code, e.read(400_000).decode('utf-8', 'replace')
    except Exception as e:   # tempo scaduto, connessione rifiutata, certificato, nome che non si trova
        return None, perche(e)


def spiega(c):
    return {403: ' (vietato: un blocco davanti al sito?)', 404: ' (non trovata)', 500: ' (un errore del sito)',
            502: ' (il server dietro non risponde)', 503: ' (il server non ce la fa o è spento)', 504: ' (il server dietro non risponde in tempo)'}.get(c, '')


def una_volta(sito):
    """({'sito': (titolo, dettaglio)} o {}, lo stato letto o None)."""
    base = sito['indirizzo'].rstrip('/')
    if sito.get('tipo') == 'centrale':
        c, t = leggi(base + '/stato')
        if c is None:
            return {'sito': ('la Centrale non risponde', f'/stato {t}.')}, None
        try: j = json.loads(t)
        except ValueError: j = None
        if c != 200 or not isinstance(j, dict) or j.get('viva') is not True:
            return {'sito': ('la Centrale non dice che è viva', f'/stato risponde {c}{spiega(c) if c != 200 else ""}.')}, None
        return {}, j
    c, t = leggi(base + '/')
    if c is None:
        return {'sito': ('il sito non risponde', f'Il sito {t}.')}, None
    if not (c == 200 or (c == 403 and PAGINA_CHIUSA in t)):
        return {'sito': (f'il sito risponde con un errore ({c})', f'La prima pagina risponde {c}{spiega(c)}.')}, None
    c, t = leggi(base + '/api/stato.php')
    if c is None:
        return {'sito': ('il sito non dice come sta', f'La prima pagina risponde, ma /api/stato.php {t}.')}, None
    try: j = json.loads(t)              # anche il 503 di stato.php dice cosa manca: {"database": false}
    except ValueError: j = None
    if c != 200 or not isinstance(j, dict) or j.get('database') is not True:
        db = ': il database non risponde' if isinstance(j, dict) and j.get('database') is False else ''
        return {'sito': ('il sito non dice come sta', f'La prima pagina risponde, ma /api/stato.php risponde {c}{spiega(c) if c != 200 else ""}{db}.')}, None
    return {}, j


def orologi(sito, stato):
    """(problemi, noti) degli orologi: noti = le chiavi di cui si sa com'è (a posto o no)."""
    attesi = sito.get('orologi') or {}
    o = stato.get('orologi')
    if not isinstance(o, dict):
        if not attesi: return {}, {'orologi'}
        return {'orologi': ('il sito non dice come vanno gli orologi', 'In /api/stato.php gli orologi non ci sono (la tabella addi_orologi manca?).')}, {'orologi'}
    problemi, noti = {}, {'orologi'} | {f'orologio:{n}' for n in OROLOGI}
    num = lambda v: isinstance(v, int) and not isinstance(v, bool)
    for nome, minuti in attesi.items():
        lim = int(minuti) * 60
        recente = lambda v: num(v) and v <= lim
        x = o.get(nome) if isinstance(o.get(nome), dict) else {}
        ok, chiamata, rifiuto, da, esito = (x.get(k) for k in ('ultimo_ok', 'ultima_chiamata', 'ultimo_rifiuto', 'ascolta_da', 'esito'))
        if recente(ok): continue
        cosa, g = OROLOGI.get(nome, (nome, 'o'))
        lo = 'lo' if g == 'o' else 'la'
        ogni = f'(deve finire bene almeno ogni {durata(lim)})'
        dal = f"l'ultima volta che è finit{g} bene è {fa(ok)}" if num(ok) else f'da quando il sito {lo} segna non è mai finit{g} bene'
        if recente(rifiuto):
            t = (f'{cosa} è rifiutat{g}', f'Il pannello di Ergonet {lo} chiama con la chiave sbagliata: rifiutat{g} l\'ultima volta {fa(rifiuto)}; {dal} {ogni}. '
                 'Va rimesso l\'indirizzo giusto nel pannello di Ergonet (CRON.md di addiplatform).')
        elif recente(chiamata) and esito == 'errore':
            t = (f'{cosa} finisce con un errore', f'Viene chiamat{g} (l\'ultima volta {fa(chiamata)}) ma finisce con un errore; {dal} {ogni}. Il perché sta nella tabella addi_orologi del sito.')
        elif recente(chiamata) and esito == 'interrotto':
            t = (f'{cosa} si interrompe a metà', f'Viene chiamat{g} (l\'ultima volta {fa(chiamata)}) ma si ferma a metà (memoria o tempo finiti); {dal} {ogni}.')
        elif recente(chiamata) and esito == 'in corso' and chiamata < 900:
            continue                                            # sta girando adesso
        elif recente(chiamata):
            t = (f'{cosa} non finisce', f'Viene chiamat{g} (l\'ultima volta {fa(chiamata)}, esito «{esito or "?"}») ma non finisce bene; {dal} {ogni}.')
        elif chiamata is None and rifiuto is None:
            if num(da) and da <= lim: continue                  # il sito lo segna da poco: «mai» non vuol dire fermo
            t = (f'{cosa} non è mai partit{g}', f'Da quando il sito {lo} segna ({durata(da) if num(da) else "?"}) nessuno l\'ha chiamat{g} {ogni}: nel pannello di Ergonet manca il cron?')
        else:
            ultime = [v for v in (chiamata, rifiuto) if num(v)]
            ultima = min(ultime) if ultime else None
            come = ' (ed era rifiutata: chiave sbagliata)' if num(rifiuto) and rifiuto == ultima else ''
            t = (f'{cosa} è ferm{g}', (f'L\'ultima chiamata è arrivata {fa(ultima)}{come}; ' if ultima is not None else '')
                 + f'{dal} {ogni}. Il cron del pannello di Ergonet non chiama più.')
        problemi[f'orologio:{nome}'] = t
    return problemi, noti


def giro_della_notte(stato):
    """(problemi, noti) del giro della notte della Centrale, da /stato: {"partito", "finito", "esito"} dell'ultimo giro."""
    g = stato.get('ultimo_giro')
    if not isinstance(g, dict):
        return {'giro': ('il giro della notte non è mai partito', '/stato non dice nessun giro: l\'orologio della Centrale non è partito, o il suo file dei dati non si legge.')}, {'giro'}
    try: partito = momento(g.get('partito'))
    except (TypeError, ValueError): partito = None
    if partito is None:
        return {'giro': ('il giro della notte non si legge', '/stato dice un giro senza l\'ora di partenza.')}, {'giro'}
    da = (adesso() - partito).total_seconds()
    esito = str(g.get('esito'))[:40]
    if esito == 'in corso':
        if da < GIRO_IN_CORSO: return {}, {'giro'}
        t = ('il giro della notte è fermo a metà', f'È partito {fa(da)} e non è ancora finito: un giro dura qualche minuto, e la Centrale lo ferma dopo 45.')
    elif esito == 'interrotto':
        t = ('il giro della notte si è interrotto', f'L\'ultimo giro è partito {fa(da)} e si è interrotto (la Centrale spenta durante il giro, o il tempo finito). La Centrale lo rifà da sola entro le 9:30 (3 giri in tutto al massimo).')
    elif esito == 'caduto':
        t = ('il giro della notte è caduto', f'L\'ultimo giro è partito {fa(da)} ed è morto a metà (la memoria finita, o fermato perché non finiva). La Centrale lo rifà da sola entro le 9:30 (3 giri in tutto al massimo), saltando il sito su cui è caduto (che diventa rosso).')
    elif esito == 'errori':
        t = ('il giro della notte ha errori della Centrale', f'L\'ultimo giro (partito {fa(da)}) è finito con errori della Centrale: il perché è nel suo registro (docker logs).')
    elif esito != 'finito':
        t = ('il giro della notte non si legge', f'/stato dice un esito che la vedetta non conosce («{esito}»).')
    elif da > GIRO_VECCHIO:
        t = ('il giro della notte non parte', f'L\'ultimo giro è partito {fa(da)}: ne deve partire uno ogni notte alle 3:30.')
    else:
        return {}, {'giro'}
    return {'giro': t}, {'giro'}


def posta_della_centrale(stato):
    """(problemi, noti) della posta della Centrale (dal 15/12/26), da /stato: {"passo", "accesa", "ferma", "fallite_di_fila",
    "rifiutate_24h"} dell'ultimo passo. La Centrale di prima la posta non la dice, e appena accesa non si giudica: in quei casi
    non si sa com'è (un avviso già aperto resta com'è)."""
    if 'posta' not in stato or appena_accesa(stato): return {}, set()
    p = stato['posta']
    try: passo = momento(p.get('passo')) if isinstance(p, dict) else None
    except (TypeError, ValueError, AttributeError): passo = None
    if passo is None:
        return {'posta': ('la posta della Centrale non si legge', '/stato non dice com\'è andato l\'ultimo passo della posta: il suo file (stato-posta.json) manca o non si legge, e il passo lo scrive ogni 5 minuti.')}, {'posta'}
    num = lambda v: isinstance(v, int) and not isinstance(v, bool)
    da = (adesso() - passo).total_seconds()
    ferma, fallite, rifiutate = p.get('ferma'), p.get('fallite_di_fila'), p.get('rifiutate_24h')
    if da > POSTA_FERMA:
        t = ('la posta della Centrale è ferma', f'L\'ultimo passo della posta è di {fa(da)}, e ne parte uno ogni 5 minuti: l\'orologio della Centrale non lo lancia più, o il passo muore prima di finire. Il perché è nel registro della Centrale (docker logs).')
    elif ferma == 'errore':
        t = ('la posta della Centrale ha un errore', 'L\'ultimo passo della posta è finito con un errore (il file della casella che manca o non si legge, o un errore della Centrale), e le email aspettano. Il perché è nel registro della Centrale (docker logs).')
    elif num(fallite) and fallite >= POSTA_FALLITE:
        t = ('le email della Centrale non partono', f'{fallite} tentativi di fila non sono partiti: il server di posta non risponde, o rifiuta l\'accesso o le email. Le email aspettano, e la Centrale riprova sempre più distanziata (fino a un\'ora).')
    elif num(rifiutate) and rifiutate > 0:
        n = 'un\'email' if rifiutate == 1 else f'{rifiutate} email'
        t = ('il server di posta rifiuta le email della Centrale', f'Nelle ultime 24 ore il server di posta ha rifiutato per sempre {n} della Centrale. Dopo un rifiuto la Centrale manda subito la forma corta della stessa email (se ti è arrivata, sai già quello che diceva), e le cose ancora aperte tornano nel promemoria del giorno dopo. Il perché del rifiuto è nel registro della Centrale (docker logs).')
    elif ferma == 'tetto':
        t = ('la posta della Centrale è al tetto', 'Nelle ultime 24 ore la Centrale ha mandato tutte le email che può (30, più 10 urgenti): le altre aspettano che il tetto si liberi. Sono tante cose nuove insieme: conviene guardare la Centrale.')
    else:
        return {}, {'posta'}
    return {'posta': t}, {'posta'}


def appena_accesa(stato):
    """La Centrale accesa da meno di 10 minuti (`accesa_il` in /stato): la posta e gli Aggiornamenti dicono ancora com'erano
    prima dello spegnimento, e non si giudicano."""
    try: accesa = momento(stato.get('accesa_il'))
    except (TypeError, ValueError, AttributeError): accesa = None
    return accesa is not None and (adesso() - accesa).total_seconds() < POSTA_GRAZIA


def partenza(l):
    """I secondi dalla partenza di un lavoro della Centrale, o None se l'ora non si legge."""
    try: p = momento(l.get('partito'))
    except (TypeError, ValueError, AttributeError): p = None
    return None if p is None else (adesso() - p).total_seconds()


def giro_degli_aggiornamenti(g):
    """(titolo, dettaglio) del problema dell'ultimo giro delle fonti (ogni mattina alle 6), o None."""
    if not isinstance(g, dict):
        return ('il giro degli Aggiornamenti non è mai partito', '/stato non dice nessun giro degli Aggiornamenti (le falle e le notizie di quello che usiamo, ogni mattina alle 6): l\'orologio della Centrale non lo lancia, o il suo file (stato-fonti.json) manca o non si legge.')
    da = partenza(g)
    if da is None: return ('il giro degli Aggiornamenti non si legge', '/stato dice un giro degli Aggiornamenti senza l\'ora di partenza.')
    esito = str(g.get('esito'))[:40]
    if esito == 'in corso':
        if da < FONTI_IN_CORSO: return None
        return ('il giro degli Aggiornamenti è fermo a metà', f'È partito {fa(da)} e non è ancora finito: un giro dura pochi minuti, e la Centrale lo ferma dopo 10.')
    # un giro lanciato a mano (da Dudu) e fermato, o finito male, non è un guasto dell'orologio: conta solo che non sia vecchio
    if g.get('come') == 'a mano' and esito in ('interrotto', 'caduto', 'errori'):
        esito = 'finito'
    if esito == 'interrotto':
        return ('il giro degli Aggiornamenti si è interrotto', f'L\'ultimo giro è partito {fa(da)} e si è interrotto (la Centrale spenta durante il giro, o il tempo finito). La Centrale lo rifà da sola entro mezzogiorno (3 giri in tutto al massimo).')
    if esito == 'caduto':
        return ('il giro degli Aggiornamenti è caduto', f'L\'ultimo giro è partito {fa(da)} ed è morto a metà (la memoria finita, o fermato perché non finiva). La Centrale lo rifà da sola entro mezzogiorno (3 giri in tutto al massimo).')
    if esito == 'errori':
        return ('il giro degli Aggiornamenti ha errori della Centrale', f'L\'ultimo giro (partito {fa(da)}) è finito con errori della Centrale: il perché è nel suo registro (docker logs).')
    if esito != 'finito':
        return ('il giro degli Aggiornamenti non si legge', f'/stato dice un esito che la vedetta non conosce («{esito}»).')
    if da > FONTI_VECCHIO:
        return ('il giro degli Aggiornamenti non parte', f'L\'ultimo giro è partito {fa(da)}: ne deve partire uno ogni mattina alle 6.')
    return None


def controllo_dei_servizi(s):
    """(titolo, dettaglio) del problema dell'ultimo passo del controllo dei servizi (ogni 15 minuti), o None."""
    if not isinstance(s, dict):
        return ('il controllo dei servizi non è mai partito', '/stato non dice nessun passo del controllo dei servizi (GitHub, Stripe, PayPal, Brevo, Google, jsDelivr e il VPS, ogni 15 minuti): l\'orologio della Centrale non lo lancia, o il suo file (stato-servizi.json) manca o non si legge.')
    da = partenza(s)
    if da is None: return ('il controllo dei servizi non si legge', '/stato dice un passo del controllo dei servizi senza l\'ora di partenza.')
    esito = str(s.get('esito'))[:40]
    if esito == 'in corso':
        if da < SERVIZI_IN_CORSO: return None
        return ('il controllo dei servizi è fermo a metà', f'L\'ultimo passo è partito {fa(da)} e non è ancora finito: un passo dura meno di un minuto, e la Centrale lo ferma dopo 3.')
    if da > SERVIZI_FERMI:
        return ('il controllo dei servizi è fermo', f'L\'ultimo passo è partito {fa(da)}, e ne parte uno ogni 15 minuti: l\'orologio della Centrale non lo lancia più. Il perché è nel registro della Centrale (docker logs).')
    come = {'interrotto': 'si è interrotto (la Centrale spenta durante il passo, o il tempo finito)',
            'caduto': 'è morto a metà (la memoria finita, o fermato perché non finiva)', 'errori': 'è finito con errori della Centrale'}
    if esito in come:
        return ('il controllo dei servizi non finisce', f'L\'ultimo passo (partito {fa(da)}) {come[esito]}: il perché è nel registro della Centrale (docker logs). Ne riparte uno ogni 15 minuti.')
    if esito != 'finito':
        return ('il controllo dei servizi non si legge', f'/stato dice un esito che la vedetta non conosce («{esito}»).')
    return None


def aggiornamenti_della_centrale(stato):
    """(problemi, noti) degli Aggiornamenti della Centrale (dal 16/12/26), da /stato: «fonti»: {"giro", "servizi"}, ognuno
    {"partito", "finito", "esito", "ferme"}. La Centrale di prima non li dice, e appena accesa non si giudicano: in quei casi
    non si sa come sono (un avviso già aperto resta com'è). Le fonti che non rispondono («ferme») le dice già la Centrale."""
    if 'fonti' not in stato or appena_accesa(stato): return {}, set()
    f = stato['fonti'] if isinstance(stato['fonti'], dict) else {}
    problemi = {}
    for chiave, t in (('fonti', giro_degli_aggiornamenti(f.get('giro'))), ('servizi', controllo_dei_servizi(f.get('servizi')))):
        if t: problemi[chiave] = t
    return problemi, {'fonti', 'servizi'}


def guarda(sito):
    """(problemi, noti) di un sito: {chiave: (titolo, dettaglio)} e le chiavi di cui si sa com'è."""
    for i in range(TENTATIVI):
        problemi, stato = una_volta(sito)
        if not problemi: break
        if i < TENTATIVI - 1: time.sleep(ATTESA)
    else:
        titolo, dettaglio = problemi['sito']
        return {'sito': (titolo, dettaglio + f' ({TENTATIVI} tentativi, a {ATTESA:.0f} secondi l\'uno dall\'altro.)')}, {'sito'}
    if sito.get('tipo') == 'centrale':
        (p, noti), (pp, nn), (pa, na) = giro_della_notte(stato), posta_della_centrale(stato), aggiornamenti_della_centrale(stato)
        return {**p, **pp, **pa}, {'sito'} | noti | nn | na
    p, noti = orologi(sito, stato)
    return p, {'sito'} | noti


# ---- gli avvisi: le issue di questo repository ----------------------------------------------------------------------

def api(metodo, percorso, dati=None):
    r = urllib.request.Request(API + percorso, method=metodo, data=None if dati is None else json.dumps(dati).encode(),
                               headers={'Authorization': f'Bearer {GETTONE}', 'Accept': 'application/vnd.github+json',
                                        'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'addi-vedetta', 'Content-Type': 'application/json'})
    with urllib.request.urlopen(r, timeout=30) as h:
        b = h.read()
        return json.loads(b) if b else None


def segno(sito, chiave):
    return f'<!-- vedetta:{sito["chiave"]}:{chiave} -->'


def momento(s):
    return datetime.datetime.fromisoformat(s.replace('Z', '+00:00')) if s else None


def apri(sito, chiave, titolo, dettaglio):
    corpo = (f'**{sito["nome"]}** ({sito["indirizzo"]}): {dettaglio}\n\n'
             f'Visto dalla vedetta alle {quando()} (ora di Roma). Quando è tutto a posto da {durata(CALMA)} di fila, questo avviso si chiude da solo. '
             f'Se è una cosa voluta, chiudilo tu: la vedetta non lo riapre per 7 giorni.\n\n@{AVVISA}\n\n{segno(sito, chiave)}\n')
    n = api('POST', f'/repos/{REPO}/issues', {'title': f'{sito["nome"]}: {titolo}', 'body': corpo, 'labels': [ETICHETTA]})['number']
    print(f'  APERTO #{n} {sito["nome"]}: {titolo}')


# ⚠️ Un problema che va e viene è UN avviso (11/12/26). Dal 9/12 /api/stato.php di Top Color a tratti non rispondeva in
# tempo, e la vedetta apriva e chiudeva un avviso ogni mezz'ora: 18 in tre giorni, tre email l'uno (aperto, il commento
# «tornato a posto», chiuso). Marco: «Bastaaaa con queste mail di github... me ne arrivano 40 al giorno!!!». Ora, quando il
# problema passa, la vedetta scrive nel testo dell'avviso da quando è a posto (cambiare il testo non manda email); se torna
# prima di CALMA la riga si cancella e l'avviso resta quello; dopo CALMA di fila senza il problema lo chiude con una
# scrittura sola (testo, stato ed etichette insieme): un'email sola, quella della chiusura.
A_POSTO = re.compile(r'\s*<!-- a-posto:(\d+) -->.*?<!-- /a-posto -->\s*', re.S)


def a_posto_da(avviso):
    """Da quando l'avviso è a posto (secondi dal 1970), o None: il problema c'è ancora, o è appena tornato."""
    m = A_POSTO.search(avviso.get('body') or '')
    return int(m.group(1)) if m else None


def corpo_con(avviso, riga=''):
    """Il testo dell'avviso senza la riga «a posto», con riga in fondo se c'è."""
    corpo = A_POSTO.sub('\n\n', avviso.get('body') or '').rstrip()
    return corpo + (f'\n\n{riga}' if riga else '') + '\n'


def apposto(sito, chiave, avviso):
    """Il problema non c'è più: la prima volta si scrive da quando (nessuna email); dopo CALMA di fila, si chiude."""
    da, ora_ = a_posto_da(avviso), adesso()
    if da is None:
        fine = ora_ + datetime.timedelta(seconds=CALMA)
        riga = (f'<!-- a-posto:{int(ora_.timestamp())} -->✅ A posto dalle {quando(ora_)} (ora di Roma): se resta così, '
                f'questo avviso si chiude da solo alle {quando(fine)}.<!-- /a-posto -->')
        api('PATCH', f'/repos/{REPO}/issues/{avviso["number"]}', {'body': corpo_con(avviso, riga)})
        print(f'  A POSTO #{avviso["number"]} {sito["nome"]} ({chiave}): si chiude alle {quando(fine)}, se resta così')
    elif ora_.timestamp() - da >= CALMA:
        chiudi(sito, chiave, avviso, da)
    else:
        print(f'  a posto da {durata(ora_.timestamp() - da)}: #{avviso["number"]} si chiude dopo {durata(CALMA)} di fila')


def di_nuovo(sito, chiave, avviso):
    """Il problema è tornato prima della calma: la riga «a posto» si cancella (nessuna email), l'avviso resta quello."""
    api('PATCH', f'/repos/{REPO}/issues/{avviso["number"]}', {'body': corpo_con(avviso)})
    print(f'  DI NUOVO #{avviso["number"]} {sito["nome"]} ({chiave}): va e viene, l\'avviso resta quello')


def chiudi(sito, chiave, avviso, da):
    inizio, torna = momento(avviso.get('created_at')), datetime.datetime.fromtimestamp(da, ROMA)
    dopo = f', {durata((torna - inizio).total_seconds())} dopo l\'avviso' if inizio else ''
    riga = f'✅ Tornato a posto alle {quando(torna)} (ora di Roma){dopo}; chiuso dopo {durata(CALMA)} di fila senza il problema.'
    corpo = corpo_con(avviso, riga)
    api('PATCH', f'/repos/{REPO}/issues/{avviso["number"]}', {'body': corpo, 'state': 'closed', 'state_reason': 'completed', 'labels': [ETICHETTA, RISOLTO]})
    print(f'  CHIUSO #{avviso["number"]} {sito["nome"]} ({chiave}): a posto da {durata(CALMA)} di fila')


def promemoria(sito, chiave, avviso, titolo, dettaglio):
    agg, inizio = momento(avviso.get('updated_at')), momento(avviso.get('created_at'))
    if not agg or (adesso() - agg).total_seconds() < PROMEMORIA: return
    da = f' da {durata((adesso() - inizio).total_seconds())}' if inizio else ''
    api('POST', f'/repos/{REPO}/issues/{avviso["number"]}/comments', {'body': f'Ancora così alle {quando()} (ora di Roma){da}: {titolo}. {dettaglio}'})
    print(f'  PROMEMORIA #{avviso["number"]} {sito["nome"]}: {titolo}')


def avvisi_di_prima():
    """Gli avvisi di prima, aperti e chiusi: l'ultimo toccato per primo."""
    return api('GET', f'/repos/{REPO}/issues?state=all&labels={ETICHETTA}&per_page=100&sort=updated&direction=desc') or []


def numero(n):
    """L'avviso n letto col suo numero: None se quel numero non c'è ancora, {} se è stato cancellato."""
    try:
        return api('GET', f'/repos/{REPO}/issues/{n}')
    except urllib.error.HTTPError as e:
        if e.code == 404: return None
        if e.code == 410: return {}
        raise


# ⚠️ L'elenco di GitHub può arrivare incompleto senza un errore: il 22/10/26, nel guasto di GitHub sulle issue, la vedetta
# non vedeva gli avvisi già aperti e ne ha aperti sei uguali in due ore (sei email a Marco). La lettura col numero non passa
# dall'elenco: prima di un avviso nuovo si leggono così i numeri dopo l'ultimo mostrato, fino al primo che non c'è, e i buchi.
def ricontrolla(elenco):
    """L'elenco completato, o None se GitHub non risponde bene (l'avviso nuovo aspetta il giro dopo)."""
    visti = {a.get('number') for a in elenco}
    n, letti = max(visti, default=0), []
    try:
        while len(letti) < 100 and (a := numero(n + 1)) is not None:
            n += 1
            letti.append(a)
        buchi = [m for m in range(max(visti, default=0), 0, -1) if m not in visti][:100]
        letti += [numero(m) for m in buchi]
    except Exception as e:
        print(f'  GitHub non risponde bene alla lettura col numero ({e})')
        return None
    return elenco + [a for a in letti if a]


def smista(elenco):
    """{segno: avviso aperto} e {segno: chiuso da Marco da meno di 7 giorni}."""
    aperti, zitti = {}, {}
    for a in elenco:
        if a.get('pull_request'): continue
        corpo = a.get('body') or ''
        i = corpo.find('<!-- vedetta:')
        if i < 0: continue
        s = corpo[i:corpo.find('-->', i) + 3]
        if a.get('state') == 'open':
            aperti.setdefault(s, a)
        elif RISOLTO not in {l.get('name') for l in a.get('labels') or []}:
            chiuso = momento(a.get('closed_at'))
            if chiuso and (adesso() - chiuso).total_seconds() < SILENZIO: zitti.setdefault(s, a)
    return aperti, zitti


def prova():
    sito = {'nome': 'Prova della vedetta', 'chiave': 'prova', 'indirizzo': 'https://github.com/' + REPO}
    corpo = (f'Se ti arriva questa email, gli avvisi della vedetta funzionano. Mandata alle {quando()} (ora di Roma); '
             f'si chiude subito da sola.\n\n@{AVVISA}\n\n{segno(sito, "prova")}\n')
    n = api('POST', f'/repos/{REPO}/issues', {'title': 'Prova della vedetta: se ti arriva questa email, gli avvisi funzionano', 'body': corpo, 'labels': [ETICHETTA]})['number']
    api('PATCH', f'/repos/{REPO}/issues/{n}', {'state': 'closed', 'state_reason': 'completed', 'labels': [ETICHETTA, RISOLTO]})
    print(f'avviso di prova #{n}: aperto e chiuso')
    return 0


def principale(argv):
    if '--prova' in argv: return prova()
    siti = json.load(open(os.path.join(QUI, os.environ.get('VEDETTA_SITI', 'siti.json')), encoding='utf-8'))['siti']
    c, t = leggi(CONTROLLO)
    if c is None or c >= 500:
        print(f'NO: la rete della vedetta non va ({t if c is None else c}): non guardo i siti, non apro né chiudo niente')
        return 2
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(siti)) as ex:
        visti = list(ex.map(guarda, siti))
    elenco = avvisi_di_prima()
    aperti, zitti = smista(elenco)
    riletto, sicuro = False, True        # prima di un avviso nuovo l'elenco si rilegge col numero, una volta per giro
    for sito, (problemi, noti) in zip(siti, visti):
        print(f'{sito["nome"]}: ' + ('a posto' if not problemi else '; '.join(t for t, _ in problemi.values())))
        for chiave in sorted(noti):
            s = segno(sito, chiave)
            if chiave in problemi:
                titolo, dettaglio = problemi[chiave]
                if s not in aperti and s not in zitti and not riletto:
                    riletto, completo = True, ricontrolla(elenco)
                    sicuro = completo is not None
                    if sicuro: aperti, zitti = smista(completo)
                if s in aperti:
                    if a_posto_da(aperti[s]) is not None: di_nuovo(sito, chiave, aperti[s])
                    else: promemoria(sito, chiave, aperti[s], titolo, dettaglio)
                elif s in zitti: print(f'  zitto: #{zitti[s]["number"]} chiuso da Marco da meno di 7 giorni')
                elif chiave != 'sito' and notte(): print('  di notte: l\'avviso di un orologio aspetta le 8')
                elif not sicuro: print('  l\'elenco degli avvisi non è sicuro: questo avviso aspetta il giro dopo')
                else: apri(sito, chiave, titolo, dettaglio)
            elif s in aperti:
                apposto(sito, chiave, aperti[s])
    return 0


if __name__ == '__main__':
    sys.exit(principale(sys.argv[1:]))
