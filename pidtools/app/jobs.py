"""
Dlouhé výpočty jako úlohy (identifikace, optimalizace ladění, nejistota, APC): běží v samostatném procesu,
hlásí průběh, dají se zrušit a mají časový limit; výsledek se uloží do cache podle klíče vstupů.

Každá úloha má vlastní proces (multiprocessing, „spawn“ – stejně na Windows i Linuxu): běžící výpočet v numpy /
scipy nejde přerušit jinak než ukončením procesu, a to musí být okamžité (zrušení do 1 s). Funkce úlohy musí být
importovatelná (definovaná na úrovni modulu) a její argumenty i výsledek přenositelné (pickle). Přijímá-li funkce
argument `progress`, dostane funkci progress(podíl 0–1, text=""); přijímá-li `partial`, dostane funkci partial(data) pro
částečné výsledky (po každé hotové části), které se v procesu správce předají `on_partial(data)` – zrušená úloha
tak zachová, co už bylo hotové.

    jm = JobManager(max_parallel=2)
    jid = jm.submit(mdl.identify_all, ts, pv, mv, Ts, d, s, key=("ident", ...), timeout=600)
    jm.status(jid)      # {"state": "running", "progress": 0.4, "text": "P1D", ...}
    jm.result(jid, timeout=60)
    jm.cancel(jid)

Výpočet, který se skládá z nezávislých částí (modely identifikace), jde spustit ve více procesech najednou (TICKET-035):

    jm.submit(fn, *args, parts=["P1D", "P2D"], finish=slož)  # fn(*args, část) pro každou část, slož([výsledky v pořadí částí])

Úloha dostane tolik procesů, kolik je právě volných (`max_procs`), nejméně jeden; další proces přibude, jakmile se uvolní.
Jeden proces počítá víc částí po sobě, takže na jednom jádru se nic nezpomalí. Proces dostane vždy jen svou část, ne všechny
(část může nést data celé smyčky).

Data identifikace jsou malá, víc vláken OpenBLAS na úlohu jen brání souběžným úlohám (TICKET-042): procesy úloh běží
s jedním vláknem, pokud správce proměnnou `OPENBLAS_NUM_THREADS` nenastavil sám.

Bez závislosti na UI; použije ho API (docs/cs/milniky.md, M5 / M6).
"""
import inspect
import itertools
import multiprocessing as mp
import os
import pickle
import queue
import sys
import threading
import time
import traceback
import types
from collections import OrderedDict
from contextlib import contextmanager

from .. import i18n

STATES = ("queued", "running", "done", "error", "cancelled", "timeout")
FINAL = ("done", "error", "cancelled", "timeout")


class ResultCache:
    """Výsledky podle klíče (LRU) s limitem velikosti (odhad z délky pickle)."""

    def __init__(self, max_bytes=256 * 2 ** 20):
        self.max_bytes = int(max_bytes)
        self._d = OrderedDict()             # klíč → (výsledek, velikost)
        self._size = 0
        self._lock = threading.Lock()
        self.hits = self.misses = 0

    def get(self, key, default=None):
        with self._lock:
            if key in self._d:
                self._d.move_to_end(key)
                self.hits += 1
                return self._d[key][0]
            self.misses += 1
            return default

    def __contains__(self, key):
        with self._lock:
            return key in self._d

    def put(self, key, value):
        try:
            size = len(pickle.dumps(value, protocol=pickle.HIGHEST_PROTOCOL))
        except Exception:
            return False
        if size > self.max_bytes:
            return False
        with self._lock:
            if key in self._d:
                self._size -= self._d.pop(key)[1]
            self._d[key] = (value, size)
            self._size += size
            while self._size > self.max_bytes and self._d:
                _, (_, s) = self._d.popitem(last=False)
                self._size -= s
        return True

    def clear(self):
        with self._lock:
            self._d.clear()
            self._size = 0

    @property
    def size(self):
        return self._size

    def __len__(self):
        return len(self._d)


@contextmanager
def _one_blas_thread():
    """
    Proces úlohy zdědí prostředí rodiče a OpenBLAS čte počet vláken při načtení numpy, proto se proměnná nastaví jen
    po dobu startu procesu; hodnota od správce má přednost a prostředí serveru zůstane beze změny.
    """
    name = "OPENBLAS_NUM_THREADS"
    if os.environ.get(name):
        yield
        return
    os.environ[name] = "1"
    try:
        yield
    finally:
        os.environ.pop(name, None)


@contextmanager
def _bare_main():
    """
    Při startu procesu „spawn“ by se v něm znovu spustil hlavní skript rodiče (sys.modules["__main__"]) – např.
    aplikace Streamlit v testech nebo spouštěcí skript. Funkce úloh se importují ze svých modulů, hlavní skript
    proces nepotřebuje: po dobu startu se nahradí prázdným modulem.
    """
    main = sys.modules.get("__main__")
    sys.modules["__main__"] = types.ModuleType("__main__")
    try:
        yield
    finally:
        if main is not None:
            sys.modules["__main__"] = main


def _wants(fn, name):
    try:
        return name in inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return False


def _worker(wid, inp, q):
    """
    Tělo procesu úlohy: z roury `inp` přečte funkci s argumenty a pak části (číslo, argumenty části); None = konec. Frontou posílá
    („p“, wid, podíl, text) = průběh, („r“, wid, data) = částečný výsledek, („ok“, wid, část, výsledek) / („err“, wid, text, trace).
    """
    try:
        fn, args, kwargs, lang, dec = pickle.loads(inp.recv_bytes())
        i18n.set_lang(lang)                     # texty výsledku a chyb v jazyce toho, kdo úlohu zadal
        i18n.set_decimal(dec)
        if _wants(fn, "progress"):
            def progress(frac, text=""):
                q.put(("p", wid, float(frac), str(text)))
            kwargs = dict(kwargs, progress=progress)
        if _wants(fn, "partial"):
            kwargs = dict(kwargs, partial=lambda data: q.put(("r", wid, data)))
        while (part := inp.recv()) is not None:
            q.put(("ok", wid, part[0], fn(*args, *part[1], **kwargs)))
    except EOFError:                     # správce skončil
        return
    except BaseException as ex:          # noqa: BLE001 – chyba se předá volajícímu, proces končí
        q.put(("err", wid, f"{type(ex).__name__}: {ex}", traceback.format_exc()))


class _Proc:
    """Jeden proces úlohy a část, kterou právě počítá (None = další už nedostane a sám skončí)."""

    def __init__(self, proc, out, part):
        self.proc, self.out, self.part = proc, out, part
        self.progress, self.text = 0.0, ""


def _send(out, *data):
    """Připravené bajty do roury procesu; volá se ve vlákně, protože nový proces je začne číst až po svém startu."""
    try:
        for b in data:
            out.send_bytes(b)
    except (OSError, ValueError, TypeError):        # proces mezitím skončil nebo správce rouru zavřel
        pass


class Job:
    def __init__(self, jid, fn, args, kwargs, key, timeout, on_done=None, on_partial=None, parts=None, finish=None,
                 on_part=None, note=None):
        self.id, self.fn, self.args, self.kwargs, self.key, self.timeout = jid, fn, args, kwargs, key, timeout
        self.on_done, self.on_partial, self.on_part = on_done, on_partial, on_part
        self.parts, self.finish, self.note = parts, finish, note
        self.n = 1 if parts is None else len(parts)
        self.todo = list(range(self.n))     # části, které ještě nikdo nepočítá
        self.out: dict = {}                 # hotové části {pořadí: výsledek}
        self.parts_done: list = []          # popis hotových částí pro uživatele (on_part)
        self.state, self.progress, self.text = "queued", 0.0, ""
        self.result = self.error = self.trace = None
        self.cached, self.lang, self.dec = False, i18n.lang(), i18n.chosen_decimal()
        self.created, self.started, self.finished = time.time(), None, None
        self.procs: dict[int, _Proc] = {}
        self.q = self.payload = None
        self.done = threading.Event()

    def info(self):
        return dict(id=self.id, state=self.state, progress=self.progress, text=self.text, error=self.error,
                    cached=self.cached, created=self.created, started=self.started, finished=self.finished,
                    parts=list(self.parts_done))

    def release(self):
        """Hotová úloha se drží kvůli stavu a výsledku; vstupy (data smyčky) a roury už nepotřebuje."""
        for w in self.procs.values():
            w.out.close()
        self.args, self.kwargs, self.payload, self.finish, self.out = (), {}, None, None, {}
        self.parts = None if self.parts is None else []

    def pack(self, part):
        """Část pro proces: (číslo, argumenty navíc) jako bajty."""
        return pickle.dumps((part, () if self.parts is None else (self.parts[part],)), protocol=pickle.HIGHEST_PROTOCOL)


class JobManager:
    """
    Fronta úloh: nejvýš max_parallel současně běžících úloh, ostatní čekají. Úloha složená z částí si vezme další volné
    procesy, dokud jich dohromady neběží max_procs (výchozí = max_parallel). Hotové úlohy se drží keep_s sekund
    (pak se zapomenou, výsledek zůstává v cache).
    """

    def __init__(self, max_parallel=2, cache=None, keep_s=3600.0, poll_s=0.05, max_procs=None):
        self.max_parallel = max(1, int(max_parallel))
        self.max_procs = max(1, int(max_procs or max_parallel))
        self.cache = cache if cache is not None else ResultCache()
        self.keep_s, self.poll_s = float(keep_s), float(poll_s)
        self._ctx = mp.get_context("spawn")
        self._jobs = OrderedDict()
        self._lock = threading.RLock()
        self._ids = itertools.count(1)
        self._wids = itertools.count(1)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="pidtools-jobs", daemon=True)
        self._thread.start()

    # ---- veřejné rozhraní
    def submit(self, fn, *args, key=None, timeout=None, on_done=None, on_partial=None, parts=None, finish=None, on_part=None,
               note=None, **kwargs):
        """
        Nová úloha; s klíčem v cache je hotová hned (cached=True). on_done(výsledek) se zavolá v procesu správce
        po úspěšném dokončení (např. uložení výsledku do pracovního prostoru); jeho chyba úlohu označí jako chybnou.
        on_partial(data) dostane každý částečný výsledek, který funkce úlohy pošle přes `partial` (i u úlohy, která
        se pak zruší). parts = seznam nezávislých částí: počítá se fn(*args, část, **kwargs) ve více procesech a výsledek je
        seznam v pořadí částí. finish(výsledek) → konečný výsledek (složení částí, doplnění údajů); běží v procesu správce,
        musí být rychlé. on_part(část, výsledek) → popis hotové části pro stav úlohy (`parts`). note([texty právě počítaných
        částí]) → text průběhu celé úlohy (bez něj se texty spojí čárkou; po dokončení dostane prázdný seznam). Vrací ID úlohy.
        """
        jid = f"j{next(self._ids)}"
        job = Job(jid, fn, args, kwargs, key, timeout, on_done, on_partial, parts, finish, on_part, note)
        if key is not None and key in self.cache:
            job.result, job.cached = self.cache.get(key), True
            self._finish(job, "done", progress=1.0)
        with self._lock:
            self._jobs[jid] = job
        return jid

    def status(self, jid):
        return self._get(jid).info()

    def result(self, jid, timeout=None):
        """Výsledek hotové úlohy (čeká nejvýš timeout s); jinak RuntimeError se stavem / chybou úlohy."""
        job = self._get(jid)
        job.done.wait(timeout)
        if job.state != "done":
            raise RuntimeError(job.error or job.state)
        return job.result

    def cancel(self, jid):
        """Zrušit čekající nebo běžící úlohu (běžící proces se ukončí). Vrací True, když se úloha zrušila."""
        job = self._get(jid)
        with self._lock:
            if job.state == "running":
                self._drain(job)                     # částečné výsledky, které už proces poslal, se nezahodí
            if job.state in FINAL:
                return False
            self._kill(job)
            self._finish(job, "cancelled")
        return True

    def jobs(self):
        with self._lock:
            return [j.info() for j in self._jobs.values()]

    def shutdown(self):
        self._stop.set()
        with self._lock:
            for j in self._jobs.values():
                if j.state not in FINAL:
                    self._kill(j)
                    self._finish(j, "cancelled")
        self._thread.join(2)

    # ---- vnitřek
    def _get(self, jid):
        with self._lock:
            if jid not in self._jobs:
                raise KeyError(jid)
            return self._jobs[jid]

    def _finish(self, job, state, progress=None, error=None):
        if state == "done" and job.on_done is not None:
            try:
                job.on_done(job.result)
            except Exception as ex:                 # noqa: BLE001 – výsledek nešel použít
                state, error = "error", f"{type(ex).__name__}: {ex}"
        job.state = state
        job.finished = time.time()
        if progress is not None:
            job.progress = progress
        if error is not None:
            job.error = error
        job.release()
        job.done.set()

    def _kill(self, job):
        alive = [w.proc for w in job.procs.values() if w.proc.is_alive()]
        for p in alive:
            p.terminate()
        for p in alive:
            p.join(1.0)
            if p.is_alive():
                p.kill()

    def _start(self, job):
        job.q = self._ctx.Queue()
        job.state, job.started = "running", time.time()
        try:
            if not job.n:                           # žádné části (např. nezvolený žádný model) = hned složit prázdný výsledek
                job.result = job.finish([]) if job.finish is not None else []
                self._finish(job, "done", progress=1.0)
                return
            job.payload = pickle.dumps((job.fn, job.args, job.kwargs, job.lang, job.dec), protocol=pickle.HIGHEST_PROTOCOL)
            self._add_proc(job)
        except Exception as ex:                     # noqa: BLE001 – nepřenositelný vstup nebo proces nejde spustit: chyba úlohy
            self._finish(job, "error", error=f"{type(ex).__name__}: {ex}")

    def _add_proc(self, job):
        """Další proces úlohy s první volnou částí."""
        wid, part = next(self._wids), job.todo[0]
        data = job.pack(part)
        inp, out = self._ctx.Pipe(duplex=False)
        proc = self._ctx.Process(target=_worker, args=(wid, inp, job.q), daemon=True)
        with _bare_main(), _one_blas_thread():
            proc.start()
        del job.todo[0]
        inp.close()                                 # čte jen proces úlohy; po jeho konci zápis skončí chybou, nečeká
        job.procs[wid] = _Proc(proc, out, part)
        threading.Thread(target=_send, args=(out, job.payload, data), daemon=True).start()

    def _part_done(self, job, w, part, value):
        """Hotová část: proces dostane další (nebo skončí) a z posledních částí se složí výsledek úlohy."""
        job.out[part] = value
        w.part, w.progress, w.text = (job.todo.pop(0) if job.todo else None), 0.0, w.text if job.parts is None else ""
        try:
            if job.on_part is not None:
                job.parts_done.append(job.on_part(job.parts[part], value))
            if len(job.out) < job.n:
                if w.part is None:
                    w.out.send(None)
                else:                               # ve vlákně: velká část by jinak zdržela správce i ostatní úlohy
                    threading.Thread(target=_send, args=(w.out, job.pack(w.part)), daemon=True).start()
                self._note(job)
                return
            res = value if job.parts is None else [job.out[i] for i in range(job.n)]
            job.result = job.finish(res) if job.finish is not None else res
        except Exception as ex:                     # noqa: BLE001 – části nešly složit
            self._kill(job)
            self._finish(job, "error", error=f"{type(ex).__name__}: {ex}")
            return
        if job.key is not None:
            self.cache.put(job.key, job.result)
        if job.note is not None:
            job.text = job.note([])
        self._finish(job, "done", progress=1.0)

    @staticmethod
    def _note(job):
        """Průběh úlohy z hotových a právě počítaných částí."""
        run = [w for w in job.procs.values() if w.part is not None]
        job.progress = (len(job.out) + sum(w.progress for w in run)) / job.n
        texts = [w.text for w in run if w.text]
        job.text = ", ".join(texts) if job.note is None else job.note(texts)

    def _drain(self, job):
        while job.state == "running":
            try:
                kind, wid, *msg = job.q.get_nowait()
            except queue.Empty:
                return
            w = job.procs[wid]
            if kind == "p":
                w.progress, w.text = msg
                self._note(job)
            elif kind == "r":
                try:
                    if job.on_partial is not None:
                        job.on_partial(msg[0])
                except Exception as ex:             # noqa: BLE001 – částečný výsledek nešel použít: úloha končí chybou
                    self._kill(job)
                    self._finish(job, "error", error=f"{type(ex).__name__}: {ex}")
            elif kind == "ok":
                self._part_done(job, w, *msg)
            else:
                job.trace = msg[1]
                self._kill(job)
                self._finish(job, "error", error=msg[0])

    @staticmethod
    def _crashed(job):
        """Kód konce procesu, který skončil dřív, než dopočítal svou část (např. došla paměť); None = vše v pořádku."""
        return next((w.proc.exitcode for w in job.procs.values() if w.part is not None and not w.proc.is_alive()), None)

    def _spread(self):
        """Volné procesy pro části běžících úloh; dřív dostane ta, která jich má méně. Čekající úloha má přednost."""
        run = [j for j in self._jobs.values() if j.state == "running"]
        n = sum(w.part is not None for j in run for w in j.procs.values())
        while n < self.max_procs and (todo := [j for j in run if j.todo]):
            job = min(todo, key=lambda j: sum(w.part is not None for w in j.procs.values()))
            try:
                self._add_proc(job)
            except OSError:                         # systém další proces nedovolí (limit procesů, paměť): počítá se s dosavadními
                return
            except Exception as ex:                 # noqa: BLE001 – nepřenositelná část: chyba úlohy, ne správce
                self._kill(job)
                self._finish(job, "error", error=f"{type(ex).__name__}: {ex}")
                continue
            n += 1

    def _loop(self):
        while not self._stop.is_set():
            with self._lock:
                now = time.time()
                running = [j for j in self._jobs.values() if j.state == "running"]
                for j in running:
                    self._drain(j)
                    if j.state != "running":
                        for w in j.procs.values():
                            w.proc.join(0)                 # proces po odeslání výsledku končí; nečekat se zámkem
                    elif j.timeout and now - j.started > j.timeout:
                        self._kill(j)
                        self._finish(j, "timeout", error=f"timeout {j.timeout:g} s")
                    elif self._crashed(j) is not None:
                        self._drain(j)                     # výsledek mohl přijít těsně před koncem procesu
                        code = self._crashed(j) if j.state == "running" else None
                        if code is not None:
                            self._kill(j)
                            self._finish(j, "error", error=f"process exited ({code})")
                n_run = sum(j.state == "running" for j in self._jobs.values())
                for j in self._jobs.values():
                    if n_run >= self.max_parallel:
                        break
                    if j.state == "queued":
                        self._start(j)
                        n_run += j.state == "running"
                self._spread()
                for jid in [k for k, j in self._jobs.items() if j.state in FINAL and now - j.finished > self.keep_s]:
                    del self._jobs[jid]
            time.sleep(self.poll_s)
