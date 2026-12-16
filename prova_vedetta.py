#!/usr/bin/env python3
"""Le prove della vedetta: siti finti e un GitHub finto sul computer, nessuna rete vera (18/10/26).

Ogni caso prepara i siti finti (prima pagina, /api/stato.php, ritardi, singhiozzi) e gli avvisi che ci sono già, fa girare
vedetta.py VERO in un processo a parte, e guarda cosa ha chiesto al GitHub finto (avvisi aperti, commenti, chiusure):

  1 tutto a posto (un sito aperto, uno chiuso con la password): nessun avviso
  2 un sito che rifiuta la connessione: un avviso, col nome, il perché, i tentativi, la chiamata a Marco, il segno
  3 lo stesso giro di nuovo: niente di nuovo (né avviso né commento)
  4 il sito torna su: la riga «a posto» nel testo, nessuna email; dopo 4 ore di fila chiuso con «risolto», in una scrittura sola
  5 la prima pagina in errore (500)            6 un 403 che NON è la pagina della password: giù
  7 stato.php dice che il database non risponde 8 il sito che non risponde in tempo
  9 un singhiozzo (il primo tentativo cade, il secondo no): nessun avviso, ma il secondo tentativo c'è stato
 10 l'orologio fermo                           11 rifiutato (chiave sbagliata) anche nelle prime ore dopo il caricamento
 12 finisce con un errore                      13 appena caricato e mai chiamato: si aspetta
 14 mai chiamato da troppo: avviso             15 un orologio che quel sito non deve avere: non si guarda
 16 sito giù: l'avviso di un suo orologio NON si chiude (non si è potuto guardare)
 17 stato.php senza orologi: avviso solo dove gli orologi servono, e quelli già aperti restano
 18 il promemoria dopo un giorno, non prima    19 chiuso da Marco: zitto per 7 giorni, poi di nuovo; chiuso da «risolto»: subito
 20 la rete del giro che non va: il giro finisce in rosso e non tocca gli avvisi
 21 l'avviso di prova: aperto e chiuso         22 GitHub che rifiuta: il giro finisce in rosso
 23 due siti giù: due avvisi                   24 «in corso» da poco: si aspetta; da un quarto d'ora: avviso
 25 un orologio tolto da siti.json: il suo avviso si chiude
 26 stato.php che risponde 500 anche con dentro «database: true»: giù
 27 stato.php che risponde 200 con «database: false»: giù (la regola del database da sola)
 28 di notte (dalle 22 alle 8) un sito giù avvisa subito, un orologio aspetta le 8
 29 l'elenco di GitHub arriva vuoto (il guasto del 22/10/26): gli avvisi si leggono col numero, nessun doppione
 30 l'elenco coi buchi e un numero cancellato: si trovano lo stesso
 31 l'elenco vuoto e la lettura col numero che non risponde: nessun avviso nuovo, il giro resta verde
 32 va e viene (Top Color, 9-11/12/26): un avviso solo; la riga «a posto» si scrive e si cancella senza email
 33-40 la Centrale (13/12/26): viva o no, e l'ultimo giro della notte (mai partito, interrotto, caduto, in corso, vecchio,
       con errori, di notte, di nuovo a posto)
 41-49 la posta della Centrale (15/12/26): a posto, spenta, in attesa, la Centrale di prima; il passo vecchio; appena
       accesa non si giudica; l'errore, i tentativi non partiti, le rifiutate, il tetto, lo stato che non si legge; il giro e
       la posta insieme, di notte, di nuovo a posto

  python3 prova_vedetta.py            le prove (~15 s)
  python3 prova_vedetta.py --morsi    ogni rottura di vedetta.py deve far diventare rosso il caso che la deve vedere
"""
import datetime, hashlib, http.server, json, os, pathlib, re, socket, subprocess, sys, tempfile, threading, time, urllib.parse

QUI = pathlib.Path(__file__).resolve().parent
VEDETTA = pathlib.Path(os.environ.get('VEDETTA_FILE') or QUI / 'vedetta.py')
esiti = []


def prova(nome, ok, dettaglio=''):
    esiti.append(bool(ok))
    print(('  OK   ' if ok else '  NO   ') + nome + ('' if ok else f'  ← {str(dettaglio)[:300]}'))


# ---- il mondo finto ---------------------------------------------------------------------------------------------------
SITI = {}          # chiave → {'home': (codice, corpo), 'stato': (codice, corpo), 'ritardo': s, 'cade': n, 'visite': n}
AVVISI = []        # le issue del GitHub finto
CHIAMATE = []      # (metodo, percorso, dati)
GUASTI = {'rete': None, 'api': False, 'elenco': None, 'numero': False}   # elenco: quali avvisi l'elenco mostra ancora
CHIUSA = '<!DOCTYPE html><html><body class="addi-privato"><form>password</form></body></html>'
APERTA = '<!DOCTYPE html><html><body class="bt-theme">ciao</body></html>'


def oggi_alle(h, m=0):
    """Oggi alle h e m minuti di Roma (le prove vedono gli avvisi «di adesso» come fatti poco prima di quell'ora)."""
    from zoneinfo import ZoneInfo
    return datetime.datetime.now(ZoneInfo('Europe/Rome')).replace(hour=h, minute=m, second=0, microsecond=0).isoformat()


def ora(s=0):
    """Un momento per il GitHub finto: s secondi prima dell'«adesso» della vedetta (le 12 di Roma di oggi)."""
    base = datetime.datetime.fromisoformat(oggi_alle(12)).astimezone(datetime.timezone.utc)
    return (base - datetime.timedelta(seconds=s)).strftime('%Y-%m-%dT%H:%M:%SZ')


class Finto(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def rispondi(self, codice, corpo, tipo='text/html'):
        b = corpo.encode() if isinstance(corpo, str) else json.dumps(corpo).encode()
        try:
            self.send_response(codice); self.send_header('Content-Type', tipo); self.send_header('Content-Length', str(len(b))); self.end_headers()
            self.wfile.write(b)
        except (BrokenPipeError, ConnectionResetError):
            pass   # il caso 8: la vedetta ha già smesso di aspettare

    def do_GET(self): self.giro('GET')
    def do_POST(self): self.giro('POST')
    def do_PATCH(self): self.giro('PATCH')

    def giro(self, metodo):
        u = urllib.parse.urlparse(self.path)
        dati = None
        if metodo in ('POST', 'PATCH'):
            n = int(self.headers.get('Content-Length') or 0)
            dati = json.loads(self.rfile.read(n) or b'null')
        if u.path == '/ok':
            if GUASTI['rete']: return self.rispondi(GUASTI['rete'], 'giù')
            return self.rispondi(204, '')
        if u.path.startswith('/gh/'):
            CHIAMATE.append((metodo, u.path + ('?' + u.query if u.query else ''), dati))
            return self.github(metodo, u, dati)
        m = re.match(r'^/([a-z]+)(/api/stato\.php|/stato|/)$', u.path)
        if not m or m.group(1) not in SITI: return self.rispondi(404, 'no')
        s = SITI[m.group(1)]
        if m.group(2) == '/stato':                       # la Centrale (dal 13/12/26)
            if 'centrale' not in s: return self.rispondi(404, 'no')
            c, corpo = s['centrale']
            return self.rispondi(c, corpo, 'application/json')
        s['visite'] = s.get('visite', 0) + (m.group(2) == '/')
        if s.get('ritardo'): time.sleep(s['ritardo'])
        if m.group(2) == '/' and s.get('cade', 0) > 0:
            s['cade'] -= 1
            return self.rispondi(503, 'singhiozzo')
        c, corpo = s['home'] if m.group(2) == '/' else s['stato']
        return self.rispondi(c, corpo, 'text/html' if m.group(2) == '/' else 'application/json')

    def github(self, metodo, u, dati):
        if GUASTI['api'] and metodo != 'GET': return self.rispondi(500, {'message': 'rotto'}, 'application/json')
        if metodo == 'GET' and u.path == '/gh/repos/o/r/issues':
            q = urllib.parse.parse_qs(u.query)
            el = [a for a in AVVISI if not a.get('cancellato') and any(l['name'] == q.get('labels', [''])[0] for l in a['labels'])]
            if GUASTI['elenco']: el = [a for a in el if GUASTI['elenco'](a)]   # il guasto del 22/10/26: 200, ma incompleto
            return self.rispondi(200, sorted(el, key=lambda a: a['updated_at'], reverse=True), 'application/json')
        if metodo == 'POST' and u.path == '/gh/repos/o/r/issues':
            a = {'number': len(AVVISI) + 1, 'title': dati['title'], 'body': dati['body'], 'state': 'open', 'commenti': [],
                 'labels': [{'name': l} for l in dati.get('labels', [])], 'created_at': ora(), 'updated_at': ora(), 'closed_at': None}
            AVVISI.append(a)
            return self.rispondi(201, a, 'application/json')
        m = re.match(r'^/gh/repos/o/r/issues/(\d+)(/comments)?$', u.path)
        if m:
            n = int(m.group(1))
            if metodo == 'GET' and not m.group(2):
                if GUASTI['numero']: return self.rispondi(502, {'message': 'Bad Gateway'}, 'application/json')
                if n > len(AVVISI): return self.rispondi(404, {'message': 'Not Found'}, 'application/json')
                if AVVISI[n - 1].get('cancellato'): return self.rispondi(410, {'message': 'This issue was deleted'}, 'application/json')
                return self.rispondi(200, AVVISI[n - 1], 'application/json')
            a = AVVISI[n - 1]
            if metodo == 'POST' and m.group(2):
                a['commenti'].append(dati['body']); a['updated_at'] = ora()
                return self.rispondi(201, {'id': 1}, 'application/json')
            if metodo == 'PATCH':
                if 'body' in dati: a['body'] = dati['body']
                if 'state' in dati:
                    a['state'] = dati['state']; a['closed_at'] = ora() if dati['state'] == 'closed' else None
                if 'labels' in dati: a['labels'] = [{'name': l} for l in dati['labels']]
                a['updated_at'] = ora()
                return self.rispondi(200, a, 'application/json')
        return self.rispondi(404, {'message': 'Not Found'}, 'application/json')


SERVER = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Finto)
threading.Thread(target=SERVER.serve_forever, daemon=True).start()
P = SERVER.server_address[1]
_s = socket.socket(); _s.bind(('127.0.0.1', 0)); CHIUSO = _s.getsockname()[1]; _s.close()   # una porta dove nessuno ascolta


def stato(**orologi):
    base = {'ascolta_da': 86400, 'ultima_chiamata': 60, 'ultimo_ok': 60, 'ultimo_rifiuto': None, 'esito': 'ok'}
    return {'database': True, 'orologi': {n: {**base, **orologi.get(n, {})} for n in ('avvisi', 'posta', 'pulizia')}}


def sito(chiave, home=(200, APERTA), st=None, **kw):
    SITI[chiave] = {'home': home, 'stato': (200, st if st is not None else stato()), **kw}


def avviso(chiave, sito_, stato_='open', labels=('vedetta',), creato=3600, aggiornato=3600, chiuso=None):
    AVVISI.append({'number': len(AVVISI) + 1, 'title': f'{sito_}: vecchio', 'body': f'testo\n\n<!-- vedetta:{sito_}:{chiave} -->\n',
                   'state': stato_, 'commenti': [], 'labels': [{'name': l} for l in labels], 'created_at': ora(creato),
                   'updated_at': ora(aggiornato), 'closed_at': ora(chiuso) if chiuso is not None else None})
    return AVVISI[-1]


def giro(elenco, *argomenti, controllo=None, ora_=None):
    """Fa girare vedetta.py vero coi siti di elenco: [(chiave, nome, orologi, giù?)]. Torna (codice, uscita).
    Di giorno (le 12 di Roma) se il caso non dice un'altra ora: le regole della notte le prova il caso 28."""
    CHIAMATE.clear()
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f:
        json.dump({'siti': [{'nome': n, 'chiave': k, 'indirizzo': f'http://127.0.0.1:{CHIUSO if giu else P}/{k}', 'orologi': o,
                             **({'tipo': tipo[0]} if tipo else {})}
                            for k, n, o, giu, *tipo in elenco]}, f)
    env = {**os.environ, 'VEDETTA_SITI': f.name, 'GITHUB_API_URL': f'http://127.0.0.1:{P}/gh', 'GITHUB_REPOSITORY': 'o/r',
           'GITHUB_TOKEN': 'finto', 'VEDETTA_CONTROLLO': controllo or f'http://127.0.0.1:{P}/ok', 'VEDETTA_TEMPO': '1',
           'VEDETTA_ATTESA': '0.05', 'VEDETTA_TENTATIVI': '3', 'VEDETTA_AVVISA': 'autuoridesign',
           'VEDETTA_ORA': ora_ or oggi_alle(12)}
    r = subprocess.run([sys.executable, str(VEDETTA), *argomenti], env=env, capture_output=True, text=True, timeout=120)
    os.unlink(f.name)
    return r.returncode, r.stdout + r.stderr


def azzera():
    SITI.clear(); AVVISI.clear(); CHIAMATE.clear(); GUASTI.update(rete=None, api=False, elenco=None, numero=False)


def scritte(): return [c for c in CHIAMATE if c[0] != 'GET']
def aperti(): return [a for a in AVVISI if a['state'] == 'open']


A = ('a', 'Alfa', {'avvisi': 20}, False)
B = ('b', 'Beta', {'pulizia': 1560}, False)
C = ('c', 'Gamma', {}, False)


def casi():
    # 1 tutto a posto
    azzera(); sito('a'); sito('b', home=(403, CHIUSA)); sito('c')
    c, u = giro([A, B, C])
    prova('1 tutto a posto (aperto, chiuso con la password, senza orologi): nessun avviso, esce 0', c == 0 and not scritte(), (c, scritte(), u))

    # 2 giù: rifiuta la connessione
    azzera(); sito('b', home=(403, CHIUSA))
    c, u = giro([('a', 'Alfa', {'avvisi': 20}, True), B])
    a = AVVISI[0] if AVVISI else {}
    prova('2 sito giù: un avviso solo, esce 0', c == 0 and len(AVVISI) == 1, (c, AVVISI, u))
    prova('2 il titolo dice chi e cosa', a.get('title') == 'Alfa: il sito non risponde', a.get('title'))
    prova('2 il perché e i tentativi', 'rifiuta la connessione' in a.get('body', '') and '3 tentativi' in a.get('body', ''), a.get('body'))
    prova('2 chiama Marco (così l\'email arriva) e porta il segno', '@autuoridesign' in a.get('body', '') and '<!-- vedetta:a:sito -->' in a.get('body', ''), a.get('body'))
    prova('2 con l\'etichetta vedetta', [l['name'] for l in a.get('labels', [])] == ['vedetta'], a.get('labels'))
    prova('2 dice che si chiude da solo dopo 4 ore di fila a posto', 'a posto da 4 ore di fila' in a.get('body', ''), a.get('body'))
    letture = [p for m, p, _ in CHIAMATE if m == 'GET' and re.match(r'^/gh/repos/o/r/issues/\d+$', p)]
    prova('2 prima di aprirlo, una lettura sola col numero (il primo che non c\'è)', letture == ['/gh/repos/o/r/issues/1'], letture)

    # 3 di nuovo
    c, u = giro([('a', 'Alfa', {'avvisi': 20}, True), B])
    prova('3 ancora giù: niente di nuovo (né avviso né commento)', c == 0 and not scritte() and len(AVVISI) == 1, (scritte(), u))

    # 4 torna su: nessuna email subito; da quando è a posto lo dice il testo, e dopo 4 ore di fila si chiude (un'email sola)
    sito('a')
    c, u = giro([A, B])
    a = AVVISI[0]
    prova('4 tornato su: l\'avviso resta aperto, il testo dice da quando è a posto, nessun commento (nessuna email)',
          a['state'] == 'open' and 'A posto dalle 12:00' in a['body'] and not a['commenti'] and len(scritte()) == 1, (a, scritte(), u))
    c, u = giro([A, B], ora_=oggi_alle(15))
    prova('4 a posto da 3 ore: ancora aperto, niente scritture', a['state'] == 'open' and not scritte(), (a, scritte(), u))
    c, u = giro([A, B], ora_=oggi_alle(16))
    prova('4 a posto da 4 ore di fila: chiuso con «risolto» in una scrittura sola (un\'email), senza commenti',
          a['state'] == 'closed' and {l['name'] for l in a['labels']} == {'vedetta', 'risolto'} and not a['commenti']
          and len(scritte()) == 1 and 'Tornato a posto alle 12:00' in a['body'] and 'a-posto' not in a['body'], (a, scritte(), u))

    # 5 errore 500
    azzera(); sito('a', home=(500, 'boom')); sito('b', home=(403, CHIUSA))
    c, u = giro([A, B])
    prova('5 la prima pagina in errore: avviso «errore (500)»', len(AVVISI) == 1 and 'errore (500)' in AVVISI[0]['title'], (AVVISI, u))

    # 6 un 403 che non è la pagina della password
    azzera(); sito('a', home=(403, '<html><body>Forbidden by firewall</body></html>')); sito('b', home=(403, CHIUSA))
    c, u = giro([A, B])
    prova('6 un 403 qualunque è un sito giù; quello con la password no', len(AVVISI) == 1 and AVVISI[0]['title'].startswith('Alfa:') and '403' in AVVISI[0]['title'], (AVVISI, u))

    # 7 il database
    azzera(); sito('a'); SITI['a']['stato'] = (503, {'database': False}); sito('b', home=(403, CHIUSA))
    c, u = giro([A, B])
    prova('7 stato.php: il database non risponde → avviso che lo dice', len(AVVISI) == 1 and 'non dice come sta' in AVVISI[0]['title'] and 'database non risponde' in AVVISI[0]['body'], (AVVISI, u))

    # 8 non risponde in tempo
    azzera(); sito('a', ritardo=1.5); sito('b', home=(403, CHIUSA))
    c, u = giro([A, B])
    prova('8 risponde troppo tardi: avviso «non risponde entro»', len(AVVISI) == 1 and 'non risponde entro' in AVVISI[0]['body'], (AVVISI, u))

    # 9 singhiozzo
    azzera(); sito('a', cade=1); sito('b', home=(403, CHIUSA))
    c, u = giro([A, B])
    prova('9 un singhiozzo: nessun avviso, e il secondo tentativo c\'è stato', not AVVISI and SITI['a']['visite'] == 2, (AVVISI, SITI['a'].get('visite'), u))

    # 10 orologio fermo
    azzera(); sito('a', st=stato(avvisi={'ultimo_ok': 3000, 'ultima_chiamata': 3000})); sito('b', home=(403, CHIUSA))
    c, u = giro([A, B])
    t = AVVISI[0] if AVVISI else {}
    prova('10 orologio fermo: «l\'orologio degli avvisi è fermo», con da quanto', len(AVVISI) == 1 and t['title'] == "Alfa: l'orologio degli avvisi è fermo"
          and '50 minuti fa' in t['body'] and '<!-- vedetta:a:orologio:avvisi -->' in t['body'], (AVVISI, u))

    # 11 rifiutato anche nelle prime ore
    azzera(); sito('a'); sito('b', home=(403, CHIUSA), st=stato(pulizia={'ascolta_da': 7200, 'ultimo_ok': None, 'ultima_chiamata': None, 'ultimo_rifiuto': 3600, 'esito': ''}))
    c, u = giro([A, B])
    prova('11 rifiutata (chiave sbagliata) anche appena caricato', len(AVVISI) == 1 and AVVISI[0]['title'] == 'Beta: la pulizia della notte è rifiutata'
          and 'chiave sbagliata' in AVVISI[0]['body'] and 'la chiama' in AVVISI[0]['body'], (AVVISI, u))

    # 12 errore
    azzera(); sito('a', st=stato(avvisi={'ultimo_ok': 5000, 'ultima_chiamata': 60, 'esito': 'errore'})); sito('b', home=(403, CHIUSA))
    c, u = giro([A, B])
    prova('12 finisce con un errore', len(AVVISI) == 1 and 'finisce con un errore' in AVVISI[0]['title'], (AVVISI, u))

    # 13 appena caricato, mai chiamato
    azzera(); sito('a', st=stato(avvisi={'ascolta_da': 600, 'ultimo_ok': None, 'ultima_chiamata': None, 'esito': ''})); sito('b', home=(403, CHIUSA))
    c, u = giro([A, B])
    prova('13 mai chiamato ma il sito lo segna da 10 minuti: si aspetta', not AVVISI, (AVVISI, u))

    # 14 mai chiamato da troppo
    azzera(); sito('a', st=stato(avvisi={'ascolta_da': 5000, 'ultimo_ok': None, 'ultima_chiamata': None, 'esito': ''})); sito('b', home=(403, CHIUSA))
    c, u = giro([A, B])
    prova('14 mai chiamato da più del limite: «non è mai partito»', len(AVVISI) == 1 and 'non è mai partito' in AVVISI[0]['title'], (AVVISI, u))

    # 15 un orologio che quel sito non deve avere
    azzera(); sito('a'); sito('b', home=(403, CHIUSA), st=stato(avvisi={'ultimo_ok': 99999, 'ultima_chiamata': 99999}, posta={'ultimo_ok': None, 'ultima_chiamata': None, 'ascolta_da': 99999}))
    c, u = giro([A, B])
    prova('15 gli orologi che il sito non deve avere non si guardano', not AVVISI, (AVVISI, u))

    # 16 sito giù: l'avviso del suo orologio resta aperto
    azzera(); sito('b', home=(403, CHIUSA)); vecchio = avviso('orologio:avvisi', 'a')
    c, u = giro([('a', 'Alfa', {'avvisi': 20}, True), B])
    prova('16 sito giù: l\'avviso del suo orologio non si chiude (non si è potuto guardare)', vecchio['state'] == 'open' and not vecchio['commenti'] and 'a-posto' not in vecchio['body']
          and len(AVVISI) == 2 and AVVISI[1]['title'] == 'Alfa: il sito non risponde', (AVVISI, u))

    # 17 stato.php senza orologi
    azzera(); sito('a', st={'database': True, 'orologi': None}); sito('c', st={'database': True, 'orologi': None}); vecchio = avviso('orologio:avvisi', 'a')
    c, u = giro([A, C])
    nuovi = AVVISI[1:]
    prova('17 senza orologi: avviso solo per il sito che li deve avere, quello vecchio resta aperto',
          len(nuovi) == 1 and nuovi[0]['title'] == 'Alfa: il sito non dice come vanno gli orologi' and vecchio['state'] == 'open' and not vecchio['commenti'] and 'a-posto' not in vecchio['body'], (AVVISI, u))

    # 18 promemoria
    azzera(); sito('b', home=(403, CHIUSA)); vecchio = avviso('sito', 'a', creato=90000, aggiornato=90000); fresco = avviso('sito', 'd', creato=3600, aggiornato=3600)
    c, u = giro([('a', 'Alfa', {}, True), ('d', 'Delta', {}, True), B])
    prova('18 un giorno dopo: un promemoria «Ancora così»; aggiornato da un\'ora: niente', len(vecchio['commenti']) == 1 and 'Ancora così' in vecchio['commenti'][0]
          and not fresco['commenti'] and len(AVVISI) == 2, (AVVISI, u))

    # 19 chiuso da Marco
    azzera(); sito('b', home=(403, CHIUSA))
    avviso('sito', 'a', stato_='closed', chiuso=2 * 86400); avviso('sito', 'd', stato_='closed', chiuso=8 * 86400); avviso('sito', 'e', stato_='closed', labels=('vedetta', 'risolto'), chiuso=86400)
    c, u = giro([('a', 'Alfa', {}, True), ('d', 'Delta', {}, True), ('e', 'Epsilon', {}, True), B])
    titoli = sorted(a['title'] for a in AVVISI[3:])
    prova('19 chiuso da Marco 2 giorni fa: zitto; 8 giorni fa: di nuovo; chiuso da «risolto»: subito', titoli == ['Delta: il sito non risponde', 'Epsilon: il sito non risponde'], (titoli, u))

    # 20 la rete del giro
    for guasto in (500, 'rifiutata'):
        azzera(); sito('b', home=(403, CHIUSA)); GUASTI['rete'] = 500 if guasto == 500 else None
        c, u = giro([('a', 'Alfa', {}, True), B], controllo=f'http://127.0.0.1:{CHIUSO}/ok' if guasto == 'rifiutata' else None)
        prova(f'20 la rete del giro non va ({guasto}): rosso, e GitHub non si tocca', c != 0 and not CHIAMATE and not AVVISI, (c, CHIAMATE, u))

    # 21 l'avviso di prova
    azzera()
    c, u = giro([A], '--prova')
    a = AVVISI[0] if AVVISI else {}
    prova('21 la prova: un avviso aperto e chiuso subito, chiama Marco', c == 0 and len(AVVISI) == 1 and a['state'] == 'closed' and 'Prova della vedetta' in a['title']
          and '@autuoridesign' in a['body'] and {l['name'] for l in a['labels']} == {'vedetta', 'risolto'}, (AVVISI, u))

    # 22 GitHub che rifiuta
    azzera(); sito('b', home=(403, CHIUSA)); GUASTI['api'] = True
    c, u = giro([('a', 'Alfa', {}, True), B])
    prova('22 GitHub rifiuta l\'avviso: il giro finisce in rosso', c != 0, (c, u))

    # 23 due siti giù
    azzera()
    c, u = giro([('a', 'Alfa', {}, True), ('b', 'Beta', {}, True)])
    prova('23 due siti giù: due avvisi', sorted(a['title'] for a in AVVISI) == ['Alfa: il sito non risponde', 'Beta: il sito non risponde'], (AVVISI, u))

    # 24 in corso
    azzera(); sito('a', st=stato(avvisi={'ultimo_ok': 5000, 'ultima_chiamata': 30, 'esito': 'in corso'})); sito('b', home=(403, CHIUSA), st=stato(pulizia={'ultimo_ok': 99000, 'ultima_chiamata': 1000, 'esito': 'in corso'}))
    c, u = giro([A, B])
    prova('24 «in corso» da 30 secondi: si aspetta; da un quarto d\'ora passato: «non finisce»', [a['title'] for a in AVVISI] == ['Beta: la pulizia della notte non finisce'], (AVVISI, u))

    # 25 un orologio tolto da siti.json
    azzera(); sito('a'); vecchio = avviso('orologio:posta', 'a')
    giro([A])
    c, u = giro([A], ora_=oggi_alle(16))
    prova('25 un orologio tolto dall\'elenco: il suo avviso si chiude (dopo le 4 ore di fila)', vecchio['state'] == 'closed', (AVVISI, u))

    # 26 stato.php 500 con «database: true»
    azzera(); sito('a'); SITI['a']['stato'] = (500, {'database': True, 'orologi': None}); sito('b', home=(403, CHIUSA))
    c, u = giro([A, B])
    prova('26 stato.php 500 anche con «database: true»: giù', len(AVVISI) == 1 and 'non dice come sta' in AVVISI[0]['title'], (AVVISI, u))

    # 27 la regola del database da sola: 200, ma «database: false»
    azzera(); sito('a'); SITI['a']['stato'] = (200, {'database': False}); sito('b', home=(403, CHIUSA))
    c, u = giro([A, B])
    prova('27 stato.php 200 ma «database: false»: giù, e lo dice', len(AVVISI) == 1 and 'database non risponde' in AVVISI[0]['body'], (AVVISI, u))

    # 28 la notte
    rifiutata = stato(pulizia={'ascolta_da': 7200, 'ultimo_ok': None, 'ultima_chiamata': None, 'ultimo_rifiuto': 600, 'esito': ''})
    azzera(); sito('b', home=(403, CHIUSA), st=rifiutata)
    c, u = giro([('a', 'Alfa', {}, True), B], ora_=oggi_alle(3))
    prova('28 alle 3 di notte: il sito giù avvisa subito, l\'orologio rifiutato aspetta', [a['title'] for a in AVVISI] == ['Alfa: il sito non risponde'], (AVVISI, u))
    c, u = giro([('a', 'Alfa', {}, True), B], ora_=oggi_alle(8))
    prova('28 alle 8: l\'avviso dell\'orologio parte', [a['title'] for a in AVVISI] == ['Alfa: il sito non risponde', 'Beta: la pulizia della notte è rifiutata'], (AVVISI, u))

    # 29 l'elenco di GitHub vuoto (il guasto del 22/10/26: sei avvisi uguali in due ore)
    azzera(); sito('b', home=(403, CHIUSA)); avviso('sito', 'a'); avviso('sito', 'd', stato_='closed', chiuso=2 * 86400)
    GUASTI['elenco'] = lambda a: False
    c, u = giro([('a', 'Alfa', {}, True), ('d', 'Delta', {}, True), B])
    prova('29 l\'elenco di GitHub vuoto: l\'avviso aperto e quello chiuso da Marco si leggono col numero, nessun doppione',
          c == 0 and len(AVVISI) == 2 and not scritte(), (c, AVVISI[2:], u))

    # 30 l'elenco coi buchi, e un numero cancellato in mezzo
    azzera(); sito('b', home=(403, CHIUSA))
    avviso('sito', 'a')                                                                    # 1 aperto: l'elenco non lo mostra
    avviso('sito', 'e', stato_='closed', labels=('vedetta', 'risolto'), chiuso=86400)       # 2 l'elenco mostra solo questo
    avviso('sito', 'x', stato_='closed', labels=('vedetta', 'risolto'), chiuso=86400)       # 3 cancellato
    AVVISI[-1]['cancellato'] = True
    avviso('sito', 'd')                                                                    # 4 aperto: l'elenco non lo mostra
    GUASTI['elenco'] = lambda a: a['number'] == 2
    c, u = giro([('a', 'Alfa', {}, True), ('d', 'Delta', {}, True), B])
    prova('30 l\'elenco coi buchi e un numero cancellato: gli avvisi aperti si trovano lo stesso, nessun doppione',
          c == 0 and len(AVVISI) == 4 and not scritte(), (c, AVVISI[4:], u))

    # 31 la lettura col numero che non risponde
    azzera(); sito('b', home=(403, CHIUSA)); avviso('sito', 'a'); GUASTI['elenco'] = lambda a: False; GUASTI['numero'] = True
    c, u = giro([('a', 'Alfa', {}, True), ('d', 'Delta', {}, True), B])
    prova('31 l\'elenco vuoto e la lettura col numero che non risponde: nessun avviso nuovo, il giro resta verde, e lo dice',
          c == 0 and len(AVVISI) == 1 and not scritte() and 'aspetta il giro dopo' in u, (c, AVVISI[1:], u))

    # 32 va e viene (Top Color, 9-11/12/26: 18 avvisi in tre giorni, tre email l'uno): un avviso solo, nessuna email in mezzo
    azzera(); sito('a'); sito('b', home=(403, CHIUSA))
    giu, su = [('a', 'Alfa', {}, True), B], [('a', 'Alfa', {}, False), B]
    giro(giu)
    a = AVVISI[0] if AVVISI else {'body': '', 'commenti': [], 'state': ''}
    primo = a['body']
    giro(su, ora_=oggi_alle(12, 10))
    riga = a['body']
    giro(giu, ora_=oggi_alle(12, 20))
    tornato, s1 = a['body'], len(scritte())
    giro(su, ora_=oggi_alle(12, 30))
    giro(su, ora_=oggi_alle(16, 29))
    s2 = len(scritte())
    c, u = giro(su, ora_=oggi_alle(16, 30))
    prova('32 su dopo giù: la riga «a posto» con l\'ora della chiusura, l\'avviso resta aperto', 'A posto dalle 12:10' in riga and 'alle 16:10' in riga, riga)
    prova('32 giù di nuovo prima delle 4 ore: la riga si cancella e il testo torna uguale, nessun avviso nuovo',
          tornato == primo and len(AVVISI) == 1 and s1 == 1, (tornato, primo, AVVISI))
    prova('32 a posto da 3 ore e 59 minuti: ancora aperto, niente scritture', s2 == 0, s2)
    prova('32 a posto da 4 ore di fila: chiuso in una scrittura sola; in tutto un avviso e nessun commento (due email: apertura e chiusura)',
          a['state'] == 'closed' and len(scritte()) == 1 and len(AVVISI) == 1 and not a['commenti'] and 'Tornato a posto alle 12:30' in a['body'], (a, scritte(), u))


    # 33-40 la Centrale (13/12/26): /stato dice che è viva e com'è andato l'ultimo giro della notte
    Z = ('z', 'Centrale', {}, False, 'centrale')
    prima = lambda s: (datetime.datetime.fromisoformat(oggi_alle(12)) - datetime.timedelta(seconds=s)).isoformat()
    # posta: None = la Centrale di prima (la chiave non c'è), 'rotta' = la chiave c'è ma non si legge (null), se no lo stato
    # fonti (16/12/26): None = la Centrale di prima (la chiave non c'è), 'rotta' = la chiave c'è ma è null, se no {giro, servizi}
    def centrale(esito='finito', partito=8 * 3600, codice=200, viva=True, giro=True, posta=None, accesa=5 * 86400, fonti=None):
        p = prima(partito)
        g = {'partito': p, 'finito': None if esito == 'in corso' else p, 'esito': esito} if giro else None
        corpo = {'viva': viva, 'ora': p, 'ultimo_giro': g}
        if posta is not None:
            corpo['posta'] = None if posta == 'rotta' else posta
        if fonti is not None:
            corpo['fonti'] = None if fonti == 'rotta' else fonti
        if (posta is not None or fonti is not None) and accesa is not None: corpo['accesa_il'] = prima(accesa)
        SITI['z'] = {'home': (404, 'no'), 'stato': (404, 'no'), 'centrale': (codice, corpo)}
    def posta(passo=120, ferma=None, fallite=0, rifiutate=0, accesa=True):
        return {'passo': prima(passo), 'accesa': accesa, 'ferma': ferma, 'fallite_di_fila': fallite, 'rifiutate_24h': rifiutate}
    titoli = lambda: [a['title'] for a in AVVISI]
    azzera(); centrale()
    c, u = giro([Z])
    prova('33 la Centrale viva col giro di stanotte finito: nessun avviso (né la prima pagina né stato.php si guardano)', c == 0 and not scritte(), (c, scritte(), u))
    azzera()
    c, u = giro([('z', 'Centrale', {}, True, 'centrale')])
    prova('34 la Centrale giù: «la Centrale non risponde»', [a['title'] for a in AVVISI] == ['Centrale: la Centrale non risponde'], (AVVISI, u))
    azzera(); centrale(viva=False)
    c, u = giro([Z])
    prova('34 la Centrale che non dice «viva»: avviso', [a['title'] for a in AVVISI] == ['Centrale: la Centrale non dice che è viva'], (AVVISI, u))
    azzera(); centrale(giro=False)
    c, u = giro([Z])
    prova('35 nessun giro: «il giro della notte non è mai partito»', [a['title'] for a in AVVISI] == ['Centrale: il giro della notte non è mai partito'], (AVVISI, u))
    azzera(); centrale(esito='interrotto')
    c, u = giro([Z])
    prova('36 il giro interrotto: avviso', [a['title'] for a in AVVISI] == ['Centrale: il giro della notte si è interrotto'], (AVVISI, u))
    azzera(); centrale(esito='caduto')
    c, u = giro([Z])
    prova('36 il giro caduto (morto senza chiudere): avviso', [a['title'] for a in AVVISI] == ['Centrale: il giro della notte è caduto'], (AVVISI, u))
    azzera(); centrale(esito='in corso', partito=600)
    c, u = giro([Z])
    prova('37 il giro in corso da 10 minuti: niente', not AVVISI, (AVVISI, u))
    azzera(); centrale(esito='in corso', partito=2 * 3600)
    c, u = giro([Z])
    prova('37 il giro in corso da 2 ore: «fermo a metà»', [a['title'] for a in AVVISI] == ['Centrale: il giro della notte è fermo a metà'], (AVVISI, u))
    azzera(); centrale(partito=30 * 3600)
    c, u = giro([Z])
    prova('38 l\'ultimo giro di 30 ore fa: «il giro della notte non parte»', [a['title'] for a in AVVISI] == ['Centrale: il giro della notte non parte']
          and '30 ore fa' in AVVISI[0]['body'], (AVVISI, u))
    azzera(); centrale(partito=30 * 3600)
    c, u = giro([Z], ora_=oggi_alle(3))
    prova('39 alle 3 di notte il giro vecchio aspetta le 8', not AVVISI, (AVVISI, u))
    azzera(); centrale(esito='errori')
    c, u = giro([Z])
    prova('40 il giro con errori della Centrale: avviso', [a['title'] for a in AVVISI] == ['Centrale: il giro della notte ha errori della Centrale'], (AVVISI, u))
    azzera(); centrale(); avviso('giro', 'z', creato=6 * 3600, aggiornato=5 * 3600)
    giro([Z])
    a = AVVISI[0]
    prova('40 il giro di nuovo a posto: l\'avviso scrive «a posto» e aspetta le 4 ore', a['state'] == 'open' and 'a-posto' in a['body'], a)

    # 41-49 la posta della Centrale (15/12/26): /stato dice anche com'è andato l'ultimo passo della posta
    azzera(); centrale(posta=posta())
    c, u = giro([Z])
    prova('41 la posta passata 2 minuti fa, niente di fermo: nessun avviso', c == 0 and not scritte(), (c, scritte(), u))
    azzera(); centrale(posta=posta(ferma='spenta', accesa=False))
    c, u = giro([Z])
    prova('41 la posta spenta (nessun destinatario): nessun avviso', c == 0 and not scritte(), (c, scritte(), u))
    azzera(); centrale(posta=posta(ferma='attesa', fallite=3))
    c, u = giro([Z])
    prova('41 in attesa dopo 3 tentativi non partiti: ancora niente', c == 0 and not scritte(), (c, scritte(), u))
    azzera(); centrale(); a = avviso('posta', 'z')
    c, u = giro([Z])
    prova('41 la Centrale di prima (senza la posta in /stato): un avviso della posta già aperto resta com\'è', c == 0 and not scritte() and a['state'] == 'open', (c, scritte(), a, u))
    azzera(); centrale(posta=posta(passo=40 * 60))
    c, u = giro([Z])
    prova('42 l\'ultimo passo di 40 minuti fa: «la posta della Centrale è ferma»', titoli() == ['Centrale: la posta della Centrale è ferma']
          and '40 minuti fa' in AVVISI[0]['body'], (AVVISI, u))
    azzera(); centrale(posta=posta(passo=25 * 60))
    c, u = giro([Z])
    prova('42 l\'ultimo passo di 25 minuti fa: ancora niente', not AVVISI, (AVVISI, u))
    azzera(); centrale(posta=posta(passo=2 * 3600), accesa=3 * 60)
    c, u = giro([Z])
    prova('43 accesa da 3 minuti, col passo di prima dello spegnimento: non si giudica, nessun avviso', c == 0 and not AVVISI, (c, AVVISI, u))
    azzera(); centrale(posta=posta(), accesa=3 * 60); a = avviso('posta', 'z')
    c, u = giro([Z])
    prova('43 accesa da 3 minuti con la posta a posto: un avviso della posta già aperto resta com\'è (non si chiude)',
          c == 0 and not scritte() and 'a-posto' not in a['body'], (c, scritte(), a, u))
    azzera(); centrale(posta=posta(passo=2 * 3600), accesa=15 * 60)
    c, u = giro([Z])
    prova('43 accesa da 15 minuti e ancora nessun passo nuovo: «ferma»', titoli() == ['Centrale: la posta della Centrale è ferma'], (AVVISI, u))
    azzera(); centrale(posta=posta(passo=2 * 3600), accesa=None)
    c, u = giro([Z])
    prova('43 /stato senza l\'ora di accensione: si giudica', titoli() == ['Centrale: la posta della Centrale è ferma'], (AVVISI, u))
    azzera(); centrale(posta=posta(ferma='errore'))
    c, u = giro([Z])
    prova('44 il passo finito con un errore: avviso', titoli() == ['Centrale: la posta della Centrale ha un errore'], (AVVISI, u))
    azzera(); centrale(posta=posta(ferma='attesa', fallite=4))
    c, u = giro([Z])
    prova('45 4 tentativi di fila non partiti: «le email della Centrale non partono»', titoli() == ['Centrale: le email della Centrale non partono']
          and '4 tentativi' in AVVISI[0]['body'], (AVVISI, u))
    azzera(); centrale(posta=posta(rifiutate=1))
    c, u = giro([Z])
    prova('46 un\'email rifiutata dal server nelle 24 ore: avviso', titoli() == ['Centrale: il server di posta rifiuta le email della Centrale']
          and 'per sempre un\'email' in AVVISI[0]['body'], (AVVISI, u))
    azzera(); centrale(posta=posta(ferma='tetto'))
    c, u = giro([Z])
    prova('47 il tetto delle email pieno: avviso', titoli() == ['Centrale: la posta della Centrale è al tetto'], (AVVISI, u))
    azzera(); centrale(posta='rotta')
    c, u = giro([Z])
    prova('48 la posta in /stato che non si legge (null): avviso', titoli() == ['Centrale: la posta della Centrale non si legge'], (AVVISI, u))
    azzera(); centrale(posta={'passo': 'ieri', 'accesa': True, 'ferma': None, 'fallite_di_fila': 0, 'rifiutate_24h': 0})
    c, u = giro([Z])
    prova('48 un passo con un\'ora che non si legge: avviso, e la vedetta non cade', c == 0 and titoli() == ['Centrale: la posta della Centrale non si legge'], (c, AVVISI, u))
    azzera(); centrale(esito='errori', posta=posta(ferma='errore'))
    c, u = giro([Z])
    prova('49 il giro e la posta insieme: due avvisi', sorted(titoli()) == ['Centrale: il giro della notte ha errori della Centrale', 'Centrale: la posta della Centrale ha un errore'], (AVVISI, u))
    azzera(); centrale(posta=posta(passo=2 * 3600))
    c, u = giro([Z], ora_=oggi_alle(3))
    prova('49 alle 3 di notte la posta ferma aspetta le 8', not AVVISI, (AVVISI, u))
    azzera(); centrale(posta=posta()); a = avviso('posta', 'z', creato=6 * 3600, aggiornato=5 * 3600)
    giro([Z])
    prova('49 la posta di nuovo a posto: l\'avviso scrive «a posto» e aspetta le 4 ore', a['state'] == 'open' and 'a-posto' in a['body'], a)

    # 50-57 gli Aggiornamenti della Centrale (16/12/26): il giro delle fonti delle 6 e il controllo dei servizi ogni 15 minuti
    def lavoro(partito, esito='finito', ferme=0, come='orologio'):
        q = prima(partito)
        return {'partito': q, 'finito': None if esito == 'in corso' else q, 'esito': esito, 'ferme': None if esito == 'in corso' else ferme, 'come': come}
    def fonti(g=6 * 3600, s=5 * 60, eg='finito', es='finito', ferme=0, come='orologio'):
        return {'giro': None if g is None else lavoro(g, eg, ferme, come), 'servizi': None if s is None else lavoro(s, es, ferme)}
    azzera(); centrale(posta=posta(), fonti=fonti())
    c, u = giro([Z])
    prova('50 il giro delle fonti di stamattina e il passo dei servizi di 5 minuti fa: nessun avviso', c == 0 and not scritte(), (c, scritte(), u))
    azzera(); centrale(fonti=fonti(ferme=3))
    c, u = giro([Z])
    prova('50 con tre fonti che non rispondono: nessun avviso (le dice la Centrale)', c == 0 and not scritte(), (c, scritte(), u))
    azzera(); centrale(); a = avviso('fonti', 'z'); b = avviso('servizi', 'z')
    c, u = giro([Z])
    prova('50 la Centrale di prima (senza gli Aggiornamenti in /stato): gli avvisi già aperti restano com\'erano',
          c == 0 and not scritte() and 'a-posto' not in a['body'] + b['body'], (c, scritte(), u))
    azzera(); centrale(fonti=fonti(g=None, s=None))
    c, u = giro([Z])
    prova('51 nessun giro e nessun passo: due avvisi', sorted(titoli()) == ['Centrale: il controllo dei servizi non è mai partito', 'Centrale: il giro degli Aggiornamenti non è mai partito'], (AVVISI, u))
    azzera(); centrale(fonti='rotta')
    c, u = giro([Z])
    prova('51 gli Aggiornamenti in /stato che non si leggono (null): due avvisi', len(AVVISI) == 2 and 'mai partito' in AVVISI[0]['title'], (AVVISI, u))
    for esito_, titolo in (('interrotto', 'si è interrotto'), ('caduto', 'è caduto'), ('errori', 'ha errori della Centrale'), ('boh', 'non si legge')):
        azzera(); centrale(fonti=fonti(eg=esito_))
        c, u = giro([Z])
        prova(f'52 il giro delle fonti «{esito_}»: «{titolo}»', titoli() == [f'Centrale: il giro degli Aggiornamenti {titolo}'], (AVVISI, u))
    azzera(); centrale(fonti=fonti(eg='interrotto'))
    c, u = giro([Z])
    prova('52 il giro interrotto dice quanti giri fa la Centrale (3 in tutto, non 3 in più)', bool(AVVISI) and '3 giri in tutto al massimo' in AVVISI[0]['body'], (AVVISI, u))
    for esito_ in ('interrotto', 'errori'):
        azzera(); centrale(fonti=fonti(eg=esito_, come='a mano'))
        c, u = giro([Z])
        prova(f'52 il giro delle fonti lanciato a mano da Dudu e «{esito_}»: nessun avviso', not AVVISI, (AVVISI, u))
    azzera(); centrale(fonti=fonti(g=30 * 3600, eg='interrotto', come='a mano'))
    c, u = giro([Z])
    prova('52 il giro a mano interrotto di 30 ore fa: «non parte»', titoli() == ['Centrale: il giro degli Aggiornamenti non parte'], (AVVISI, u))
    azzera(); centrale(fonti=fonti(g=10 * 60, eg='in corso'))
    c, u = giro([Z])
    prova('53 il giro delle fonti in corso da 10 minuti: niente', not AVVISI, (AVVISI, u))
    azzera(); centrale(fonti=fonti(g=2 * 3600, eg='in corso'))
    c, u = giro([Z])
    prova('53 il giro delle fonti in corso da 2 ore: «fermo a metà»', titoli() == ['Centrale: il giro degli Aggiornamenti è fermo a metà'], (AVVISI, u))
    azzera(); centrale(fonti=fonti(g=30 * 3600))
    c, u = giro([Z])
    prova('54 l\'ultimo giro delle fonti di 30 ore fa: «non parte»', titoli() == ['Centrale: il giro degli Aggiornamenti non parte'] and '30 ore fa' in AVVISI[0]['body'], (AVVISI, u))
    azzera(); centrale(fonti=fonti(g=25 * 3600))
    c, u = giro([Z])
    prova('54 l\'ultimo giro delle fonti di 25 ore fa: ancora niente', not AVVISI, (AVVISI, u))
    azzera(); centrale(fonti=fonti(g=30 * 3600))
    c, u = giro([Z], ora_=oggi_alle(3))
    prova('54 alle 3 di notte il giro delle fonti vecchio aspetta le 8', not AVVISI, (AVVISI, u))
    azzera(); centrale(fonti=fonti(s=2 * 3600))
    c, u = giro([Z])
    prova('55 l\'ultimo passo dei servizi di 2 ore fa: «il controllo dei servizi è fermo»', titoli() == ['Centrale: il controllo dei servizi è fermo'] and '2 ore fa' in AVVISI[0]['body'], (AVVISI, u))
    azzera(); centrale(fonti=fonti(s=40 * 60))
    c, u = giro([Z])
    prova('55 l\'ultimo passo dei servizi di 40 minuti fa: ancora niente', not AVVISI, (AVVISI, u))
    azzera(); centrale(fonti=fonti(s=45 * 60, es='in corso'))
    c, u = giro([Z])
    prova('55 un passo dei servizi in corso da 45 minuti: «fermo a metà»', titoli() == ['Centrale: il controllo dei servizi è fermo a metà'], (AVVISI, u))
    azzera(); centrale(fonti=fonti(s=60, es='in corso'))
    c, u = giro([Z])
    prova('55 un passo dei servizi in corso da un minuto: niente', not AVVISI, (AVVISI, u))
    azzera(); centrale(fonti=fonti(es='caduto'))
    c, u = giro([Z])
    prova('55 l\'ultimo passo dei servizi caduto: «non finisce»', titoli() == ['Centrale: il controllo dei servizi non finisce'] and 'morto a metà' in AVVISI[0]['body'], (AVVISI, u))
    azzera(); centrale(fonti=fonti(es='errori'))
    c, u = giro([Z])
    prova('55 l\'ultimo passo dei servizi con errori: «non finisce»', titoli() == ['Centrale: il controllo dei servizi non finisce'] and 'errori della Centrale' in AVVISI[0]['body'], (AVVISI, u))
    azzera(); centrale(fonti=fonti(g=None, s=None), accesa=3 * 60)
    c, u = giro([Z])
    prova('56 accesa da 3 minuti, senza giro né passo: non si giudica, nessun avviso', c == 0 and not AVVISI, (c, AVVISI, u))
    azzera(); centrale(fonti=fonti(g=None, s=None), accesa=15 * 60)
    c, u = giro([Z])
    prova('56 accesa da 15 minuti e ancora niente: due avvisi', len(AVVISI) == 2, (AVVISI, u))
    azzera(); centrale(fonti={'giro': {'partito': 'stamattina', 'finito': None, 'esito': 'finito', 'ferme': 0}, 'servizi': {'partito': 12, 'esito': 'finito'}})
    c, u = giro([Z])
    prova('57 un\'ora che non si legge: «non si legge», e la vedetta non cade',
          c == 0 and sorted(titoli()) == ['Centrale: il controllo dei servizi non si legge', 'Centrale: il giro degli Aggiornamenti non si legge'], (c, AVVISI, u))
    azzera(); centrale(esito='errori', posta=posta(ferma='errore'), fonti=fonti(eg='errori', es='errori'))
    c, u = giro([Z])
    prova('57 il giro della notte, la posta e gli Aggiornamenti insieme: quattro avvisi', len(AVVISI) == 4, (AVVISI, u))
    azzera(); centrale(fonti=fonti()); a = avviso('fonti', 'z', creato=6 * 3600, aggiornato=5 * 3600)
    giro([Z])
    prova('57 il giro delle fonti di nuovo a posto: l\'avviso scrive «a posto» e aspetta le 4 ore', a['state'] == 'open' and 'a-posto' in a['body'], a)


# ---------------------------------------------------------------------------------------------------------------------
# I morsi: ogni rottura si scrive in una copia di vedetta.py, le prove girano su quella e il caso indicato deve diventare
# rosso. Il file vero non si tocca.
MORSI = [
    ('un tentativo solo', 'for i in range(TENTATIVI):', 'for i in range(1):', '9 '),
    ('ogni 403 è un sito su', "(c == 403 and PAGINA_CHIUSA in t)", "(c == 403)", '6 '),
    ('il database non si guarda', "j.get('database') is not True", "j.get('database') is None", '27 '),
    ('la pazienza copre anche i rifiuti', '        if recente(ok): continue', '        if recente(ok) or (ok is None and num(da) and da <= lim): continue', '11 '),
    ('si chiude anche quello che non si è guardato', 'for chiave in sorted(noti):', "for chiave in sorted(noti | {'orologi', 'orologio:avvisi', 'orologio:posta', 'orologio:pulizia'}):", '16 '),
    ('un avviso a ogni giro', '                if s in aperti:\n', '                if False:\n', '3 '),
    ('chiuso da Marco non conta', '                elif s in zitti:', '                elif False:', '19 '),
    ('nessuno chiama Marco', "\\n\\n@{AVVISA}\\n\\n{segno(sito, chiave)}", "\\n\\n{segno(sito, chiave)}", '2 '),
    ('la rete del giro non si guarda', "        return 2\n", "        pass\n", '20 '),
    ('un promemoria a ogni giro', '< PROMEMORIA: return', '< 0: return', '18 '),
    ('si guardano tutti gli orologi', '    for nome, minuti in attesi.items():', "    for nome, minuti in {**{n: 20 for n in OROLOGI}, **attesi}.items():", '15 '),
    ('«in corso» da poco è un avviso', "esito == 'in corso' and chiamata < 900:", "esito == 'in corso' and chiamata < 0:", '24 '),
    ('di notte gli orologi avvisano lo stesso', "elif chiave != 'sito' and notte():", 'elif False:', '28 '),
    ('di notte tace anche il sito giù', "elif chiave != 'sito' and notte():", 'elif notte():', '28 '),
    ('l\'elenco di GitHub si crede sempre', '                if s not in aperti and s not in zitti and not riletto:', '                if False:', '29 '),
    ('i buchi dell\'elenco non si leggono', '        letti += [numero(m) for m in buchi]', '        pass', '30 '),
    ('un numero cancellato ferma la ricerca', '        if e.code == 410: return {}', '        if e.code == 410: return None', '30 '),
    ('GitHub che non risponde fa aprire lo stesso', '                elif not sicuro: print(', '                elif False: print(', '31 '),
    ('si chiude al primo giro buono', '                apposto(sito, chiave, aperti[s])', '                chiudi(sito, chiave, aperti[s], adesso().timestamp())', '4 '),
    ('la calma non si aspetta', '    elif ora_.timestamp() - da >= CALMA:', '    elif True:', '4 '),
    ('la riga «a posto» non si scrive', "        api('PATCH', f'/repos/{REPO}/issues/{avviso[\"number\"]}', {'body': corpo_con(avviso, riga)})", '        pass', '4 '),
    ('il ritorno non cancella la riga', '                    if a_posto_da(aperti[s]) is not None: di_nuovo(', '                    if False: di_nuovo(', '32 '),
    ('la Centrale si guarda come un sito', "    if sito.get('tipo') == 'centrale':\n        c, t = leggi(base + '/stato')", "    if False:\n        c, t = leggi(base + '/stato')", '33 '),
    ('il giro vecchio non conta', '    elif da > GIRO_VECCHIO:', '    elif False:', '38 '),
    ('il giro interrotto va bene', "    elif esito == 'interrotto':", "    elif esito == 'interrottissimo':", '36 '),
    ('il giro caduto non si conosce', "    elif esito == 'caduto':", "    elif esito == 'cadutissimo':", '36 '),
    ('in corso va sempre bene', '        if da < GIRO_IN_CORSO: return {}, {\'giro\'}', '        return {}, {\'giro\'}', '37 '),
    ('nessun giro va bene', "    if not isinstance(g, dict):\n        return {'giro': ('il giro della notte non è mai partito'", "    if False:\n        return {'giro': ('il giro della notte non è mai partito'", '35 '),
    ('la posta non si guarda', 'giro_della_notte(stato), posta_della_centrale(stato)', 'giro_della_notte(stato), ({}, set())', '42 '),
    ('il giro e la posta: uno solo', 'return {**p, **pp, **pa}', 'return {**pp, **p, **pa} if not p or not pp else {**p, **pa}', '49 '),
    ('la Centrale di prima si giudica', "if 'posta' not in stato or appena_accesa(stato): return {}, set()", "if 'posta' not in stato: return {}, {'posta'}\n    if appena_accesa(stato): return {}, set()", '41 '),
    ('appena accesa si giudica', '(adesso() - accesa).total_seconds() < POSTA_GRAZIA', '(adesso() - accesa).total_seconds() < 0', '43 '),
    ('accesa da poco non si giudica mai', 'return accesa is not None and (adesso()', 'return (adesso()', '43 '),
    ('gli Aggiornamenti non si guardano', 'posta_della_centrale(stato), aggiornamenti_della_centrale(stato)', 'posta_della_centrale(stato), ({}, set())', '51 '),
    ('la Centrale di prima si giudica (Aggiornamenti)', "if 'fonti' not in stato or appena_accesa(stato): return {}, set()", "if 'fonti' not in stato: return {}, {'fonti', 'servizi'}\n    if appena_accesa(stato): return {}, set()", '50 '),
    ('appena accesa si giudica (Aggiornamenti)', "if 'fonti' not in stato or appena_accesa(stato):", "if 'fonti' not in stato:", '56 '),
    ('un giro solo fra fonti e servizi', "        if t: problemi[chiave] = t", "        if t and not problemi: problemi[chiave] = t", '51 '),
    ('il giro delle fonti vecchio non conta', '    if da > FONTI_VECCHIO:', '    if False:', '54 '),
    ('il giro delle fonti in corso va sempre bene', '        if da < FONTI_IN_CORSO: return None', '        return None', '53 '),
    ('il giro a mano conta come quello dell\'orologio', "    if g.get('come') == 'a mano' and esito in", "    if False and esito in", '52 '),
    ('il giro delle fonti caduto va bene', "    if esito == 'caduto':\n        return ('il giro degli Aggiornamenti", "    if esito == 'cadutissimo':\n        return ('il giro degli Aggiornamenti", '52 '),
    ('nessun giro delle fonti va bene', "        return ('il giro degli Aggiornamenti non è mai partito'", "        return None\n        return ('il giro degli Aggiornamenti non è mai partito'", '51 '),
    ('i servizi fermi non contano', '    if da > SERVIZI_FERMI:', '    if False:', '55 '),
    ('i servizi in corso vanno sempre bene', '        if da < SERVIZI_IN_CORSO: return None', '        return None', '55 '),
    ('il passo dei servizi caduto va bene', "    if esito in come:", "    if esito == 'errori':", '55 '),
    ('un\'ora che non si legge fa cadere la vedetta (Aggiornamenti)', "    try: p = momento(l.get('partito'))\n    except (TypeError, ValueError, AttributeError): p = None",
     "    p = momento(l.get('partito'))", '57 '),
    ('il passo vecchio non conta', '    if da > POSTA_FERMA:', '    if False:', '42 '),
    ('l\'errore della posta non conta', "    elif ferma == 'errore':", "    elif ferma == 'errorissimo':", '44 '),
    ('4 tentativi non partiti non bastano', 'fallite >= POSTA_FALLITE', 'fallite > POSTA_FALLITE', '45 '),
    ('le email rifiutate non contano', 'rifiutate > 0:', 'rifiutate > 1:', '46 '),
    ('il tetto non conta', "    elif ferma == 'tetto':", "    elif ferma == 'tettissimo':", '47 '),
    ('la posta spenta è un avviso', "    elif ferma == 'tetto':", "    elif ferma in ('tetto', 'spenta'):", '41 '),
    ('la posta che non si legge va bene', "    if passo is None:\n        return {'posta'", "    if passo is None:\n        return {}, {'posta'}\n        return {'posta'", '48 '),
    ('un\'ora che non si legge fa cadere la vedetta', "    try: passo = momento(p.get('passo')) if isinstance(p, dict) else None\n    except (TypeError, ValueError, AttributeError): passo = None",
     "    passo = momento(p.get('passo')) if isinstance(p, dict) else None", '48 '),
    ('la chiusura con un commento (due email)', "{'body': corpo, 'state': 'closed'",
     "{'body': corpo, 'x': api('POST', f'/repos/{REPO}/issues/{avviso[\"number\"]}/comments', {'body': riga}), 'state': 'closed'", '4 '),
]


def morsi():
    vero = VEDETTA.read_text(encoding='utf-8')
    impronta = hashlib.sha256(vero.encode()).hexdigest()
    presi = 0
    with tempfile.TemporaryDirectory() as d:
        for nome, prima, dopo, caso in MORSI:
            if vero.count(prima) != 1:
                print(f'  ??   {nome}: il pezzo da rompere non c\'è una volta sola'); continue
            copia = pathlib.Path(d) / 'vedetta.py'
            copia.write_text(vero.replace(prima, dopo), encoding='utf-8')
            r = subprocess.run([sys.executable, __file__], env={**os.environ, 'VEDETTA_FILE': str(copia)}, capture_output=True, text=True, timeout=600)
            rossi = [l.strip() for l in r.stdout.splitlines() if l.startswith('  NO')]
            visto = any(l.startswith('NO   ' + caso) for l in rossi)
            presi += r.returncode != 0 and visto
            print(('  MORDE ' if r.returncode != 0 and visto else '  NON MORDE ') + f'{nome} (deve vederlo il {caso.strip()}): ' + (rossi[0][:140] if rossi else 'tutto verde'))
    ok = hashlib.sha256(VEDETTA.read_text(encoding='utf-8').encode()).hexdigest() == impronta
    print(f'\n{presi} morsi su {len(MORSI)}' + ('' if ok else '  ← vedetta.py È CAMBIATO'))
    return presi == len(MORSI) and ok


if __name__ == '__main__':
    if '--morsi' in sys.argv:
        sys.exit(0 if morsi() else 1)
    casi()
    print(f'\n{sum(esiti)} su {len(esiti)}' + ('' if all(esiti) else '  ← ROSSO'))
    sys.exit(0 if all(esiti) else 1)
