"""Silniki tłumaczenia. Każdy silnik tłumaczy listę fragmentów naraz
(wsadowo), z ponawianiem przy błędach sieci i limitach zapytań."""
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor

import requests

from .i18n import tr

LANGS = {
    "auto": "wykryj automatycznie",
    "en": "angielski", "pl": "polski", "de": "niemiecki", "fr": "francuski",
    "es": "hiszpański", "it": "włoski", "uk": "ukraiński", "ru": "rosyjski",
    "cs": "czeski", "sk": "słowacki", "nl": "niderlandzki", "pt": "portugalski",
    "sv": "szwedzki", "ja": "japoński", "zh": "chiński",
}
LANG_EN_NAMES = {
    "auto": "the source language", "en": "English", "pl": "Polish", "de": "German",
    "fr": "French", "es": "Spanish", "it": "Italian", "uk": "Ukrainian",
    "ru": "Russian", "cs": "Czech", "sk": "Slovak", "nl": "Dutch",
    "pt": "Portuguese", "sv": "Swedish", "ja": "Japanese", "zh": "Chinese",
}

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) TlumaczPDF/1.0"}
CONNECT = 10             # tyle sekund czekamy na samo połączenie z serwerem


class TranslatorError(Exception):
    """Błąd, po którym nie ma sensu kontynuować (zły klucz, wyczerpany limit)."""


class TranslationFailed(RuntimeError):
    """Tego pliku nie udało się przetłumaczyć; następne mogą się udać."""


class ServiceDown(TranslationFailed):
    """Serwis nie odpowiada mimo ponawiania, więc następne pliki też nie przejdą."""


class Rejected(TranslationFailed):
    """Serwer odrzucił to zapytanie (np. HTTP 400, 413). Ponawianie nic nie da."""


class BadAnswer(ValueError):
    """Serwer odpowiedział, ale nie tak, jak trzeba (zły format, zgubione fragmenty)."""


def stopped():
    return InterruptedError(tr("Przerwano", "Stopped"))


def split_text(text, limit):
    """Dzieli dowolnie długi tekst na części do `limit` znaków: po zdaniach,
    a zdania dłuższe niż limit po słowach. Dzięki temu długość tekstu
    nigdy nie jest przeszkodą."""
    if len(text) <= limit:
        return [text]
    parts, cur = [], ""
    for sent in re.split(r"(?<=[.!?])\s+", text):
        while len(sent) > limit:
            cut = sent.rfind(" ", 0, limit)
            cut = cut if cut > 0 else limit
            if cur:
                parts.append(cur)
                cur = ""
            parts.append(sent[:cut])
            sent = sent[cut:].strip()
        if cur and len(cur) + 1 + len(sent) > limit:
            parts.append(cur)
            cur = ""
        cur = (cur + " " + sent).strip()
    if cur:
        parts.append(cur)
    # same spacje nie idą do tłumacza
    return [p for p in parts if p.strip()] or [text]


class Translator:
    name = "base"
    MAX_CHARS = 4500         # najdłuższy fragment w jednym zapytaniu
    READ = 60                # tyle sekund czekamy na odpowiedź
    # Gdy serwis już w tym przebiegu odpowiadał, czekamy cierpliwie (chwilowy
    # brak internetu nie może przerwać nocnego tłumaczenia). Gdy milczy od
    # samego początku, szybko mówimy, co jest nie tak.
    max_retries = 9
    first_tries = 3
    bad_tries = 3            # ile razy prosimy ponownie po bezsensownej odpowiedzi

    def __init__(self, source="en", target="pl", stop_event=None, log=None):
        self.source = source
        self.target = target
        self.stop_event = stop_event
        self.log = log or (lambda m: None)
        self.timeout = (CONNECT, self.READ)
        self.lost = set()        # fragmenty zostawione w oryginale (nie trafiają do pamięci)
        self._worked = False
        self._abort = False
        self._noted = 0.0
        self.session = requests.Session()
        self.session.headers.update(UA)

    def quick(self):
        """Tryb próby („Sprawdź tłumacza”): jedno podejście, krótkie czekanie."""
        self.max_retries = self.first_tries = self.bad_tries = 1
        self.timeout = (CONNECT, min(self.READ, 60))
        return self

    # --- do nadpisania ---
    def _translate_chunk(self, texts):
        raise NotImplementedError

    def _chunks(self, texts):
        """Dzieli listę na porcje wysyłane w jednym zapytaniu."""
        return [[t] for t in texts]

    # --- wspólne ---
    def translate_batch(self, texts):
        """Bardzo długie fragmenty dzielimy, tłumaczymy i składamy z powrotem."""
        if not texts:
            return []
        self.lost = set()
        flat, owner = [], []
        for i, t in enumerate(texts):
            for p in split_text(t, self.MAX_CHARS):
                flat.append(p)
                owner.append(i)
        joined = [[] for _ in texts]
        for i, p, d in zip(owner, flat, self._translate_flat(flat)):
            joined[i].append(d)
            if p in self.lost:
                self.lost.add(texts[i])
        return [" ".join(j) for j in joined]

    def _translate_flat(self, texts):
        out = []
        for chunk in self._chunks(texts):
            out.extend(self._with_retry(self._translate_chunk, chunk))
        return out

    def _check_stop(self):
        if self._abort or (self.stop_event is not None and self.stop_event.is_set()):
            raise stopped()

    def _pause(self, seconds):
        """Czekanie, które od razu kończy się po kliknięciu „Zatrzymaj”."""
        end = time.monotonic() + seconds
        while True:
            self._check_stop()
            left = end - time.monotonic()
            if left <= 0:
                return
            time.sleep(min(left, 0.2))

    def _with_retry(self, fn, *args):
        delay, tries, bad = 2.0, 0, 0
        while True:
            self._check_stop()
            try:
                out = fn(*args)
                self._worked = True
                return out
            except (TranslatorError, TranslationFailed):
                raise
            except (requests.exceptions.MissingSchema, requests.exceptions.InvalidSchema,
                    requests.exceptions.InvalidURL) as e:
                raise TranslatorError(tr("Nieprawidłowy adres API w Ustawieniach.",
                                         "The API address in Settings is not valid.")) from e
            except BadAnswer as e:
                bad += 1                 # serwer działa, więc czekanie nic nie zmieni
                if bad >= self.bad_tries:
                    raise TranslationFailed(tr(f"Tłumaczenie nie powiodło się: {_why(e)}",
                                               f"Translation failed: {_why(e)}")) from e
                self._pause(1)
            except requests.RequestException as e:
                tries += 1
                patient = self._worked and not isinstance(e, requests.exceptions.ReadTimeout)
                limit = self.max_retries if patient else self.first_tries
                if tries >= limit:
                    raise ServiceDown(tr(f"Tłumaczenie nie powiodło się (prób: {tries}): {_why(e)}",
                                         f"Translation failed (attempts: {tries}): {_why(e)}")) from e
                wait = max(delay, _retry_after(e))
                if time.monotonic() - self._noted > 1:       # raz, a nie z każdego wątku
                    self._noted = time.monotonic()
                    why = _why(e).split(" – ")[0]
                    self.log(tr(f"   … {why}, ponawiam za {wait:.0f} s",
                                f"   … {why}, trying again in {wait:.0f} s"))
                self._pause(wait)
                delay = min(delay * 2, 60)

    @staticmethod
    def _body(r, n):
        """Treść odpowiedzi do komunikatu: samo zdanie serwera, bez stron HTML
        (np. blokady Google) i bez klucza API, który serwer potrafi odesłać."""
        t = (r.text or "").strip()
        if t.startswith("<") or "html" in (r.headers.get("content-type") or "").lower():
            return ""
        try:
            d = json.loads(t)
            e = d.get("error", d) if isinstance(d, dict) else None
            m = e.get("message") if isinstance(e, dict) else e
            if isinstance(m, str) and m.strip():
                t = m.strip()
        except ValueError:
            pass
        return _hide_key(t, r)[:n]

    @staticmethod
    def _check_status(r, fatal_codes):
        code = r.status_code
        if code < 400:
            return
        body = Translator._body(r, 300)
        tail = f": {body}" if body else ""
        if code in fatal_codes:
            raise TranslatorError(f"{fatal_codes[code]} (HTTP {code}){tail}")
        if code in (400, 402, 403, 429) and _NO_CREDIT.search(r.text or ""):
            raise TranslatorError(tr("Na koncie tego serwisu skończyły się środki albo limit",
                                     "This service account is out of credit or over its limit")
                                  + f" (HTTP {code}){tail}")
        if code in (408, 409, 425, 429) or code >= 500:          # samo minie -> ponów
            raise requests.HTTPError(f"HTTP {code}{tail}", response=r)
        raise Rejected(tr("Serwer odrzucił zapytanie", "The server rejected the request")
                       + f" (HTTP {code}){tail}")


_NO_CREDIT = re.compile(r"insufficient_quota|insufficient[ _]balance|credit balance|"
                        r"billing_error|spend_limit", re.I)


def _hide_key(text, r):
    """Usuwa z tekstu klucz API wysłany w tym zapytaniu."""
    headers = getattr(getattr(r, "request", None), "headers", None) or {}
    for name in ("Authorization", "x-api-key"):
        value = headers.get(name) or ""
        if isinstance(value, bytes):
            value = value.decode("latin-1")
        for secret in (value, value.split(" ")[-1]):
            if len(secret) >= 6:
                text = text.replace(secret, "•••")
    return re.sub(r"\bsk-[\w*-]{6,}", "sk-•••", text)


def _retry_after(e):
    """Ile sekund każe odczekać sam serwer (nagłówek Retry-After)."""
    r = getattr(e, "response", None)
    try:
        return min(max(float(r.headers.get("retry-after")), 0.0), 120.0)
    except (AttributeError, TypeError, ValueError):
        return 0.0


def _why(e):
    """Zrozumiały powód ostatniego nieudanego zapytania."""
    code = getattr(getattr(e, "response", None), "status_code", None)
    if code == 429:
        return tr("serwis chwilowo ogranicza liczbę zapytań (HTTP 429) – odczekaj kilka minut "
                  "albo wybierz inny silnik",
                  "the service is limiting requests for now (HTTP 429) – wait a few minutes "
                  "or choose another engine")
    if code and code >= 500:
        return tr(f"błąd po stronie serwera (HTTP {code}) – spróbuj później",
                  f"server error (HTTP {code}) – try again later")
    if isinstance(e, requests.exceptions.SSLError):
        return tr("nie udało się bezpiecznie połączyć (certyfikat) – sprawdź datę w komputerze, "
                  "antywirus albo sieć firmową",
                  "the secure connection failed (certificate) – check the computer's date, "
                  "antivirus or company network")
    if isinstance(e, requests.Timeout):
        return tr("serwer nie odpowiada", "the server is not responding")
    if isinstance(e, requests.ConnectionError):
        return tr("brak połączenia z serwerem – sprawdź internet",
                  "can't reach the server – check your internet connection")
    if isinstance(e, (ValueError, KeyError, IndexError, TypeError)):
        return tr("nieoczekiwana odpowiedź serwera", "unexpected response from the server")
    return str(e)


def _clean_key(key, missing):
    """Klucz bez spacji na brzegach; puste i przekłamane klucze odrzucamy od razu."""
    key = (key or "").strip()
    if not key:
        raise TranslatorError(missing)
    if not key.isascii() or not key.isprintable() or " " in key:
        raise TranslatorError(tr("Klucz API zawiera niedozwolone znaki (np. spację albo „…”). "
                                 "Skopiuj go jeszcze raz w całości.",
                                 "The API key contains characters that can't be in a key (such as a "
                                 "space or “…”). Copy the whole key again."))
    return key


def _clean_url(url):
    """Adres API: dopisuje brakujące https://, a dla komputera w domu http://."""
    url = (url or "").strip().rstrip("/") or "https://api.openai.com/v1"
    if "://" not in url:
        home = re.match(r"localhost|127\.|10\.|192\.168\.|\[::1\]", url)
        url = ("http://" if home else "https://") + url
    end = "/chat/completions"
    return url[:-len(end)] if url.endswith(end) else url


# ---------------------------------------------------------------- Google
class GoogleTranslator(Translator):
    """Darmowy Google Translate (bez klucza). Przy bardzo dużych ilościach
    Google może czasowo ograniczać zapytania – program wtedy odczekuje."""
    name = "google"
    URL = "https://translate.googleapis.com/translate_a/single"
    READ = 30

    def _translate_flat(self, texts):
        self._abort = False
        pool = ThreadPoolExecutor(max_workers=4)
        try:
            jobs = [pool.submit(self._with_retry, self._one, p) for p in texts]
            return [j.result() for j in jobs]
        except BaseException:
            self._abort = True           # pozostałe wątki nie czekają już na swoje ponowienia
            raise
        finally:
            pool.shutdown(wait=True, cancel_futures=True)
            self._abort = False

    def _one(self, text):
        params = {"client": "gtx", "sl": self.source, "tl": self.target, "dt": "t"}
        r = self.session.post(self.URL, params=params, data={"q": text}, timeout=self.timeout)
        if r.status_code in (400, 404, 405, 411, 413) and len(text) < 1800:
            r = self.session.get(self.URL, params={**params, "q": text}, timeout=self.timeout)
        refused = tr("Google odrzuciło zapytanie – odczekaj trochę albo wybierz inny silnik",
                     "Google refused the request – wait a while or choose another engine")
        self._check_status(r, {401: refused, 403: refused})
        try:
            parts = r.json()[0]
            if parts is None:                    # nic do tłumaczenia (np. same symbole)
                return text
            return "".join(seg[0] for seg in parts if seg and seg[0])
        except (ValueError, LookupError, TypeError) as e:
            raise BadAnswer(type(e).__name__) from e


# ---------------------------------------------------------------- DeepL
class DeepLTranslator(Translator):
    name = "deepl"
    MAX_CHARS = 15_000
    MAX_BYTES = 100_000          # DeepL przyjmuje zapytania do 128 KiB
    READ = 90

    def __init__(self, api_key, **kw):
        super().__init__(**kw)
        key = _clean_key(api_key, tr("Brak klucza API DeepL.", "DeepL API key is missing."))
        self.url = ("https://api-free.deepl.com/v2/translate" if key.endswith(":fx")
                    else "https://api.deepl.com/v2/translate")
        self.session.headers["Authorization"] = f"DeepL-Auth-Key {key}"

    def _chunks(self, texts):
        chunks, cur, size = [], [], 0
        for t in texts:
            b = len(json.dumps(t)) + 2           # rozmiar w zapytaniu („ą” to tam aż 6 bajtów)
            if cur and (len(cur) >= 50 or size + b > self.MAX_BYTES):
                chunks.append(cur)
                cur, size = [], 0
            cur.append(t)
            size += b
        if cur:
            chunks.append(cur)
        return chunks

    def _translate_chunk(self, texts):
        body = {"text": texts, "target_lang": self._tgt(), "preserve_formatting": True}
        if self.source != "auto":
            body["source_lang"] = self.source.upper()
        r = self.session.post(self.url, json=body, timeout=self.timeout)
        bad_key = tr("Nieprawidłowy klucz API DeepL", "Invalid DeepL API key")
        self._check_status(r, {401: bad_key, 403: bad_key,
                               456: tr("Wyczerpany limit znaków DeepL", "DeepL character quota exceeded")})
        try:
            out = [t["text"] for t in r.json()["translations"]]
        except (ValueError, LookupError, TypeError) as e:
            raise BadAnswer(type(e).__name__) from e
        if len(out) != len(texts):
            raise BadAnswer("count")
        return out

    def _tgt(self):
        t = self.target.upper()
        return {"EN": "EN-GB", "PT": "PT-PT", "ZH": "ZH-HANS"}.get(t, t)


# ---------------------------------------------------------------- LLM (wspólne)
class _LLMTranslator(Translator):
    MAX_ITEMS = 40
    MAX_CHARS = 6000
    bad_tries = 2

    def _system_prompt(self):
        src = LANG_EN_NAMES.get(self.source, self.source)
        tgt = LANG_EN_NAMES.get(self.target, self.target)
        return (
            f"You are a professional translator. Translate text segments extracted from a PDF "
            f"document from {src} into {tgt}. The segments come from the same page, in reading "
            f"order, so use them as context for each other and keep terminology consistent. "
            f"Translate accurately and completely, without adding, omitting or summarising "
            f"anything, using natural, grammatically correct {tgt}. Keep numbers, units, codes, "
            f"formulas, URLs, e-mail addresses, product names and proper names unchanged. "
            f"If a segment should not be translated (e.g. code, an identifier), return it unchanged. "
            f"You receive a JSON object {{\"segments\": [...]}}. Reply with ONLY a JSON object "
            f"{{\"translations\": [...]}} containing exactly the same number of strings in the "
            f"same order. No comments, no markdown."
        )

    def _chunks(self, texts):
        chunks, cur, size = [], [], 0
        for t in texts:
            if cur and (len(cur) >= self.MAX_ITEMS or size + len(t) > self.MAX_CHARS):
                chunks.append(cur)
                cur, size = [], 0
            cur.append(t)
            size += len(t)
        if cur:
            chunks.append(cur)
        return chunks

    @staticmethod
    def _parse(raw, n):
        """Lista n tłumaczeń z odpowiedzi modelu (małe modele lubią dorzucić
        własne myśli, znaczniki markdown albo inną nazwę pola)."""
        raw = re.sub(r"(?s)<think>.*?</think>", "", raw or "").strip()
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw)
        try:
            data, _ = json.JSONDecoder().raw_decode(raw[raw.index("{"):])
        except ValueError as e:
            raise BadAnswer("json") from e
        out = data.get("translations")
        if out is None and len(data) == 1:
            out = next(iter(data.values()))
        if isinstance(out, str) and n == 1:
            out = [out]
        if not isinstance(out, list) or len(out) != n:
            raise BadAnswer("count")
        if any(x is None or isinstance(x, (list, dict)) for x in out):
            raise BadAnswer("type")
        return [str(x) for x in out]

    def _translate_flat(self, texts):
        out = []
        for chunk in self._chunks(texts):
            try:
                out.extend(self._with_retry(self._translate_chunk, chunk))
            except TranslationFailed as e:
                if isinstance(e, ServiceDown) or len(chunk) == 1:
                    raise
                # model zgubił fragmenty albo zapytanie było za długie -> pojedynczo
                out.extend(self._one_by_one(chunk))
        return out

    def _one_by_one(self, chunk):
        """Po jednym fragmencie. Ten, z którym model sobie nie radzi, zostaje
        w oryginale; gdy nie radzi sobie z żadnym, zgłaszamy błąd."""
        out = []
        for i, t in enumerate(chunk):
            try:
                out.extend(self._with_retry(self._translate_chunk, [t]))
            except ServiceDown:
                raise
            except TranslationFailed as e:
                self.lost.add(t)
                if all(x in self.lost for x in chunk[:i + 1]) and i + 1 >= min(3, len(chunk)):
                    raise
                self.log(tr(f"   ! fragment zostawiony w oryginale ({e}): {t[:60]}",
                            f"   ! text left untranslated ({e}): {t[:60]}"))
                out.append(t)
        return out

    def _translate_chunk(self, texts):
        out = self._parse(self._ask(json.dumps({"segments": texts}, ensure_ascii=False)), len(texts))
        if any(s.strip() and not d.strip() for s, d in zip(texts, out)):
            raise BadAnswer("empty")             # tekst nie może zniknąć z dokumentu
        return out

    def _ask(self, user_text):
        raise NotImplementedError


class ClaudeTranslator(_LLMTranslator):
    name = "claude"
    URL = "https://api.anthropic.com/v1/messages"
    READ = 300

    def __init__(self, api_key, model, **kw):
        super().__init__(**kw)
        key = _clean_key(api_key, tr("Brak klucza API Claude (Anthropic).",
                                     "Claude (Anthropic) API key is missing."))
        self.model = (model or "").strip() or "claude-sonnet-5-6"
        self.max_tokens = 16_000         # obejmuje też „myślenie” modelu
        self.effort = "low"              # tłumaczenie nie wymaga długiego namysłu
        self.session.headers.update({
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        })

    def _ask(self, user_text):
        body = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": self._system_prompt(),
            "messages": [{"role": "user", "content": user_text}],
        }
        if self.effort:
            body["output_config"] = {"effort": self.effort}
        r = self.session.post(self.URL, json=body, timeout=self.timeout)
        if r.status_code == 400 and self._simplify(r.text or ""):
            return self._ask(user_text)
        self._check_status(r, {401: tr("Nieprawidłowy klucz API Claude", "Invalid Claude API key"),
                               403: tr("Brak uprawnień klucza API Claude", "Claude API key lacks permission"),
                               404: tr("Nieznany model Claude – sprawdź nazwę modelu",
                                       "Unknown Claude model, check the model name")})
        try:
            return "".join(b.get("text") or "" for b in r.json()["content"] if b.get("type") == "text")
        except (ValueError, LookupError, TypeError, AttributeError) as e:
            raise BadAnswer(type(e).__name__) from e

    def _simplify(self, error):
        """Starsze modele nie znają części ustawień: rezygnujemy z tego,
        na co narzeka serwer, i pamiętamy o tym do końca przebiegu."""
        if self.effort and re.search("output_config|effort", error):
            self.effort = None
            return True
        if self.max_tokens > 4096 and "max_tokens" in error:
            self.max_tokens = 4096
            return True
        return False


class OpenAICompatTranslator(_LLMTranslator):
    """OpenAI oraz każdy serwer zgodny z API OpenAI – np. lokalnie
    Ollama (http://localhost:11434/v1) albo LM Studio (http://localhost:1234/v1)."""
    name = "openai"
    READ = 600                   # model na własnym komputerze bywa powolny

    def __init__(self, api_key, model, base_url, **kw):
        super().__init__(**kw)
        self.url = _clean_url(base_url) + "/chat/completions"
        self.model = (model or "").strip()
        self.temperature = 0
        if not self.model:
            raise TranslatorError(tr("Podaj nazwę modelu.", "Enter a model name."))
        if (api_key or "").strip():
            self.session.headers["Authorization"] = f"Bearer {_clean_key(api_key, '')}"

    def _ask(self, user_text):
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": self._system_prompt()},
                {"role": "user", "content": user_text},
            ],
        }
        if self.temperature is not None:
            body["temperature"] = self.temperature
        r = self.session.post(self.url, json=body, timeout=self.timeout)
        if r.status_code == 400 and self.temperature is not None and "temperature" in (r.text or ""):
            self.temperature = None              # modele „myślące” nie pozwalają jej ustawić
            return self._ask(user_text)
        self._check_status(r, {401: tr("Nieprawidłowy klucz API", "Invalid API key"),
                               403: tr("Serwer nie pozwala na dostęp z tym kluczem",
                                       "The server does not allow access with this key"),
                               404: tr("Nieznany model lub zły adres API", "Unknown model or wrong API address")})
        try:
            c = r.json()["choices"][0]["message"]["content"]
            if isinstance(c, list):
                c = "".join(p.get("text") or "" for p in c)
        except (ValueError, LookupError, TypeError, AttributeError) as e:
            raise BadAnswer(type(e).__name__) from e
        if not isinstance(c, str):
            raise BadAnswer("type")
        return c


class OfflineTranslator(Translator):
    """Wbudowany model działający na komputerze: bez internetu i bez limitów."""
    name = "offline"

    def __init__(self, **kw):
        super().__init__(**kw)
        if self.source == "auto":
            raise TranslatorError(tr("Tłumacz offline potrzebuje konkretnego języka źródłowego. "
                                     "Wybierz go w polu „Z języka”.",
                                     "The offline translator needs a specific source language. "
                                     "Choose it in the “From” field."))
        from . import offline
        self._split = offline.split_units
        self.chain = offline.load_chain(self.source, self.target, self.log, self.stop_event)

    def translate_batch(self, texts):
        units, owner = [], []
        for i, t in enumerate(texts):
            for u in self._split(t):
                units.append(u)
                owner.append(i)
        out = units
        for model in self.chain:
            out = model.translate(out, self.stop_event)
        joined = [[] for _ in texts]
        for i, o in zip(owner, out):
            joined[i].append(o)
        return [" ".join(j) if j else t for j, t in zip(joined, texts)]


ENGINES = {
    "offline": "Offline – wbudowany (bez limitów, bez internetu)",
    "google": "Google Translate (darmowy, bez klucza)",
    "deepl": "DeepL API (najlepszy EN→PL, klucz)",
    "claude": "Claude – Anthropic (najdokładniejszy, klucz)",
    "openai": "OpenAI / Ollama / LM Studio (klucz lub lokalnie)",
}


def make_translator(cfg, stop_event=None, log=None):
    kw = {"source": cfg["source_lang"], "target": cfg["target_lang"],
          "stop_event": stop_event, "log": log}
    e = cfg["engine"]
    if e == "offline":
        return OfflineTranslator(**kw)
    if e == "google":
        return GoogleTranslator(**kw)
    if e == "deepl":
        return DeepLTranslator(cfg["deepl_key"], **kw)
    if e == "claude":
        return ClaudeTranslator(cfg["claude_key"], cfg["claude_model"], **kw)
    if e == "openai":
        return OpenAICompatTranslator(cfg["openai_key"], cfg["openai_model"], cfg["openai_url"], **kw)
    raise TranslatorError(tr(f"Nieznany silnik: {e}", f"Unknown engine: {e}"))


def cache_engine_id(cfg):
    e = cfg["engine"]
    if e == "claude":
        return f"claude:{cfg['claude_model']}"
    if e == "openai":
        return f"openai:{cfg['openai_url']}:{cfg['openai_model']}"
    if e == "offline":
        return "offline:opus-mt"
    return e
