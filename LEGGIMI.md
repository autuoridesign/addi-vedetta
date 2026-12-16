# La vedetta

Guarda da fuori i siti di FusynPlatform e avvisa Marco se **un sito cade** o **un orologio si ferma** (i lavori che il
pannello di Ergonet fa partire a orario: gli avvisi, la lettura della posta, la pulizia della notte).

Gira su GitHub ogni 10 minuti, fuori da Ergonet: se cade il server dei siti, la vedetta no. Gratis (il repository è
pubblico), nessun abbonamento.

## Chi la sveglia

L'orario di GitHub da solo non basta: GitHub lo fa partire quando ha posto, e dal 19/10/26 la vedetta partiva ogni 2,5-6,5
ore. La sveglia vera la dà **cron-job.org** (gratis, nessun abbonamento): ai minuti 3, 13, 23, 33, 43 e 53 di ogni ora preme
«Run workflow» da fuori, con una chiave di GitHub che può solo far partire la vedetta (le Actions di questo repository e
basta; non scade). L'orario di GitHub resta di riserva.

- **Se il campanello non riesce** (la chiave cancellata, GitHub che rifiuta 3 volte di fila): cron-job.org manda un'email a
  Marco, un'altra quando torna a posto e una se spegne il campanello.
- **Prepararlo, o cambiare una chiave**: `python3 campanello.py` sul Mac. Chiede la chiave di cron-job.org (Settings, API) e
  quella di GitHub senza mostrarle, prova quella di GitHub facendo partire un giro, poi crea il campanello su cron-job.org o
  lo aggiorna. La chiave di GitHub resta solo su cron-job.org.
- **Spegnerlo**: su cron-job.org (Cronjobs), oppure cancellando la chiave «Campanello della vedetta» su GitHub (Settings,
  Developer settings, Fine-grained tokens).

## Cosa guarda

Per ogni sito di `siti.json`:

1. la prima pagina risponde (anche chiusa con la password);
2. `/api/stato.php` dice che il database risponde;
3. gli orologi che quel sito deve avere sono finiti bene di recente. Se no, dice perché: fermo, rifiutato (la chiave
   sbagliata nel pannello di Ergonet), finito con un errore, interrotto a metà, mai partito.

Un sito che non risponde si riprova 3 volte, a 15 secondi l'una dall'altra: un singhiozzo non è un avviso.

**La Centrale FusynPlatform** (dal 13/12/26; in `siti.json` col «tipo»: «centrale») si guarda in un altro modo: `/stato`
deve dire che è viva, e com'è andato l'ultimo giro della notte (parte alle 3:30). È un avviso: la Centrale che non risponde
(subito, anche di notte); un giro mai partito, fermo a metà da più di un'ora, interrotto, caduto (morto senza chiudere),
finito con errori della Centrale, o più vecchio di 26 ore (questi di notte aspettano le 8, come gli orologi).

Dal 15/12/26 `/stato` dice anche **la posta della Centrale** (le sue email di avviso a Marco). È un avviso (di notte aspetta
le 8): l'ultimo passo della posta più vecchio di 30 minuti (ne parte uno ogni 5), un passo finito con un errore, 4 tentativi
di fila non partiti, un'email rifiutata per sempre dal server di posta nelle ultime 24 ore, il tetto delle email pieno, lo
stato della posta che non si legge. La posta spenta (nessun destinatario) non è un avviso. Nei primi 10 minuti dopo
l'accensione della Centrale (`accesa_il` in `/stato`) la posta non si giudica, e nemmeno con la Centrale di prima, che la
posta non la dice.

Dal 16/12/26 `/stato` dice anche **gli Aggiornamenti della Centrale**: l'ultimo giro delle fonti (le falle e le notizie di
quello che usiamo, ogni mattina alle 6) e l'ultimo passo del controllo dei servizi (GitHub, Stripe, PayPal, Brevo, Google,
jsDelivr e il VPS, ogni 15 minuti). È un avviso (di notte aspetta le 8): il giro mai partito, fermo a metà da più di
un'ora, interrotto, caduto, finito con errori della Centrale, o più vecchio di 26 ore; il controllo dei servizi mai partito,
fermo da più di un'ora, fermo a metà da più di mezz'ora, o che non finisce (interrotto, caduto, con errori). Un giro
lanciato a mano da Dudu e fermato, o finito con errori, non è un guasto dell'orologio: per quello conta solo che non sia
vecchio. Come per la posta, nei primi 10 minuti dopo l'accensione non si giudicano, e nemmeno con la Centrale di prima. Le
fonti che non rispondono non sono un avviso della vedetta: le dice già la Centrale, con le sue email.

## Come arrivano gli avvisi

Ogni problema è un avviso (una «issue» di questo repository): GitHub manda l'**email** a Marco, e la notifica sull'app
GitHub del telefono se c'è. Uno solo per problema: finché c'è, resta aperto (un promemoria al giorno). Quando passa, la
vedetta scrive nel testo dell'avviso da quando è a posto (cambiare il testo non manda email) e lo chiude da sola solo dopo
**4 ore di fila senza il problema**, con un'email sola. Se il problema torna prima, l'avviso resta quello: un problema che va
e viene è un avviso solo, cioè due email in tutto (aperto e chiuso). Fino all'11/12/26 ogni ritorno era un avviso nuovo con
tre email (aperto, «tornato a posto», chiuso): con Top Color che andava e veniva, 18 avvisi in tre giorni.

- **Di notte** (dalle 22 alle 8) un sito giù avvisa subito; un orologio fermo aspetta le 8 (è un problema lento).
- **Una cosa voluta?** Chiudi tu l'avviso: la vedetta non lo riapre per 7 giorni.
- **L'elenco di GitHub incompleto**: il 22/10/26, in un guasto di GitHub, l'elenco degli avvisi arrivava senza quelli già
  aperti e la vedetta ne ha aperti sei uguali in due ore. Ora, prima di aprirne uno nuovo, rilegge col numero quelli che
  l'elenco non ha mostrato; se GitHub non risponde bene, l'avviso aspetta il giro dopo.
- **La vedetta stessa non può lavorare** (la sua rete, GitHub): il giro finisce in rosso e GitHub manda la sua email
  «Run failed». Anche questo è un avviso.
- **Provare che le email arrivano**: Actions → Vedetta → Run workflow → spunta «prova». Arriva un avviso di prova, già
  chiuso.

## Aggiungere un sito o un orologio

In `siti.json`: il nome, l'indirizzo, e gli orologi che il pannello di Ergonet deve chiamare con i minuti oltre i quali
sono fermi (avvisi e posta ogni 5 minuti: 20; pulizia una volta al giorno: 1560, cioè 26 ore). Un orologio che non è
nell'elenco non si guarda. Il sito deve avere `/api/stato.php` (FusynPlatform dal 18/10/26).

## Le prove

    python3 prova_vedetta.py            57 prove con siti e GitHub finti, nessuna rete vera
    python3 prova_vedetta.py --morsi    29 rotture di vedetta.py: ognuna deve far diventare rosso il suo caso
    python3 prova_campanello.py         15 prove con GitHub e cron-job.org finti (~1 secondo)
    python3 prova_campanello.py --morsi 9 rotture di campanello.py

Girano anche su GitHub a ogni modifica (Actions → Prove).
