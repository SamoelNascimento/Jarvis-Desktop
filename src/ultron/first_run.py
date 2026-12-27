"""Configuração do Jarvis para Windows. Adaptado do Open Ultron, veja NOTICE.

Asks which AI Ultron should think with, its key, which Ollama and local models to
use (an Ollama already running here or on another PC works), and the optional
extras, then writes ~/.openjarvis/cloud-keys.env. Every question can be left
empty, and the whole setup can be skipped: the file is then written with empty
values, ready to fill in by hand. `Iniciar Jarvis.cmd --setup` asks again, keeping
what is already there as the defaults.

Keys are typed hidden, only ever shown masked, and never logged.
"""

from __future__ import annotations

import getpass
import json
import os
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import httpx

from ultron.core.paths import get_config_dir

Ask = Callable[[str], str]
Say = Callable[[str], None]

DEFAULT_LOCAL_MODEL = "qwen3.5:2b"  # small, runs on CPU, and can read images
DEFAULT_OLLAMA = "http://localhost:11434"
# Ollama's address, the model that answers locally, the model that reads the screen.
LOCAL_KEYS = ("OLLAMA_HOST", "OMNIROUTE_LOCAL_FALLBACK", "ULTRON_VISION_MODEL")
SETUP_HINT = "Iniciar Jarvis.cmd --setup"


def keys_file() -> Path:
    return get_config_dir() / "cloud-keys.env"


def config_file() -> Path:
    return get_config_dir() / "config.toml"


@dataclass(frozen=True)
class Choice:
    label: str
    provider: str = ""  # ULTRON_PROVIDER; "" = OmniRoute or local only
    url: str = ""  # where to get a key
    check: bool = True  # GET <base>/models with the key tells a bad key from a good one
    omniroute: bool = False


# Base URLs, key names and default models come from the brain (one source of truth).
CHOICES: tuple[Choice, ...] = (
    Choice("NVIDIA Nemotron", "nvidia", "https://build.nvidia.com"),
    Choice("OpenRouter · modelos gratuitos", "openrouter", "https://openrouter.ai/keys"),
    Choice("Google Gemini · plano gratuito", "gemini", "https://aistudio.google.com/apikey"),
    Choice("Z.ai GLM", "glm", "https://z.ai"),
    Choice("OpenAI (pago)", "openai", "https://platform.openai.com/api-keys"),
    Choice(
        "Anthropic Claude (pago)",
        "claude",
        "https://console.anthropic.com",
        check=False,  # its /models wants x-api-key, not the Bearer the brain sends
    ),
    Choice("DeepSeek (pago)", "deepseek", "https://platform.deepseek.com"),
    Choice("Outro serviço compatível com OpenAI (Groq, Mistral, LM Studio...)", "custom"),
    Choice("OmniRoute · roteador de modelos", omniroute=True),
    Choice("Ollama neste computador · recomendado"),
)

# What the file holds, in order: (key, question, secret). The provider block is
# filled from the AI choice; the rest are the optional extras.
PROVIDER_KEYS = ("ULTRON_PROVIDER", "ULTRON_API_BASE", "ULTRON_BRAIN_MODEL")
EXTRAS: tuple[tuple[str, str, bool], ...] = (
    ("ULTRON_CREATOR", "Seu nome para a saudação", False),
    ("ULTRON_HOME_CITY", "Sua cidade para o clima e o resumo", False),
    ("TELEGRAM_BOT_TOKEN", "Token do Telegram fornecido pelo @BotFather", True),
    ("GMAIL_ADDRESS", "Endereço do Gmail", False),
    ("GMAIL_APP_PASSWORD", "Senha de app do Gmail", True),
    ("GOOGLE_CALENDAR_ICS", 'Endereço secreto do Google Agenda em formato iCal', True),
)


def providers() -> dict[str, tuple[str, str, str]]:
    """The brain's table: name -> (base URL, key name, default model)."""
    from ultron.server.ultron_brain import PROVIDERS

    return PROVIDERS


def key_names() -> list[str]:
    return list(dict.fromkeys(k for _, k, _ in providers().values()))


# -- the keys file ------------------------------------------------------------------


def read_keys(path: Path | None = None) -> dict[str, str]:
    """KEY=value lines of the keys file ({} when it doesn't exist)."""
    path = path or keys_file()
    values: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError:
        return values
    for raw in text.splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            v = v.strip()
            if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
                v = v[1:-1]
            values[k.strip()] = v
    return values


def render(values: dict[str, str]) -> str:
    """The keys file: every known setting, empty ones included, so it can be edited
    by hand later. Settings this setup doesn't know about are kept at the end."""
    v = dict(values)
    lines = [
        "# Configurações privadas do Jarvis. Após editar, encerre o aplicativo",
        "# pelo menu e abra novamente. Não compartilhe este arquivo.",
        f"# Para reconfigurar, execute {SETUP_HINT}",
        "",
        "# Provedores disponíveis: nvidia, openrouter, gemini, glm, openai,",
        "# claude, deepseek ou custom. Em branco usa OmniRoute, se instalado, ou o modelo local.",
    ]
    lines += [f"{k}={v.pop(k, '')}" for k in PROVIDER_KEYS]
    lines += ["", "# Chaves dos provedores. Preencha apenas a do serviço escolhido."]
    lines += [f"{k}={v.pop(k, '')}" for k in key_names()]
    lines += ["", "# Recursos opcionais"]
    lines += [f"{k}={v.pop(k, '')}" for k, _, _ in EXTRAS]
    lines += [
        "",
        "# Ollama local. Endereço, modelo de conversa e modelo de visão.",
        "# Valores padrão para os campos vazios:",
        "# http://localhost:11434 e qwen3.5:2b.",
    ]
    lines += [f"{k}={v.pop(k, '')}" for k in LOCAL_KEYS]
    if v:
        lines += ["", "# Outras configurações"] + [f"{k}={val}" for k, val in v.items()]
    return "\n".join(lines) + "\n"


def write_keys(values: dict[str, str], path: Path | None = None) -> Path:
    path = path or keys_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(render(values), encoding="utf-8")
    os.replace(tmp, path)  # never a half-written keys file
    return path


def mask(value: str, is_password: bool = False) -> str:
    """A secret as it may be shown, also in a screenshot of the setup window. Nothing
    of a password, token or private address; only the last 4 characters of a long key
    (enough to tell two keys apart), and nothing of a short one."""
    if not value:
        return "(não definido)"
    if is_password or len(value) < 16:
        return "*" * 8
    return f"...{value[-4:]}"


def is_password_setting(name: str) -> bool:
    """Settings shown as nothing at all: everything secret except an API key."""
    return name.endswith(("_TOKEN", "_PASSWORD", "_ICS"))


# -- checks -------------------------------------------------------------------------


def check_key(base: str, key: str) -> bool | None:
    """True: the provider accepts the key. False: it refuses it. None: can't tell
    (offline, or the provider has no models list)."""
    try:
        r = httpx.get(
            f"{base.rstrip('/')}/models",
            headers={"Authorization": f"Bearer {key}"},
            timeout=8,
        )
    except httpx.HTTPError:
        return None
    if r.status_code in (401, 403):
        return False
    return True if r.is_success else None


@dataclass(frozen=True)
class LocalModel:
    name: str
    size_gb: float
    vision: bool | None  # can it read images? None: this Ollama doesn't say


def ollama_url(text: str | None = None) -> str:
    """A full Endereço do Ollama from what people type, or from OLLAMA_HOST when text is
    None: 'localhost', '192.168.1.20', ':11435' and '0.0.0.0:11434' (a server bind
    address, reached as localhost) all become http://host:port."""
    if text is None:
        text = os.environ.get("OLLAMA_HOST", "")
    raw = text.strip() or DEFAULT_OLLAMA
    if raw.startswith(":"):
        raw = "localhost" + raw
    if "://" not in raw:
        raw = f"http://{raw}"
    u = urlparse(raw)
    host = u.hostname or "localhost"
    if host in ("0.0.0.0", "::"):
        host = "localhost"
    if ":" in host:  # IPv6
        host = f"[{host}]"
    try:
        port = u.port or 11434
    except ValueError:
        port = 11434
    return f"{u.scheme}://{host}:{port}"


def ollama_host() -> str:
    """OLLAMA_HOST as an address to call. A full one (https, its own port or path) stays
    as it is; Ollama's short form ('0.0.0.0', 'localhost:11434') is completed."""
    raw = os.environ.get("OLLAMA_HOST", "").strip().rstrip("/")
    if "://" in raw and urlparse(raw).hostname not in ("0.0.0.0", "::"):
        return raw
    return ollama_url(raw)


def ollama_list(url: str | None = None) -> list[LocalModel] | None:
    """The models in an Ollama, or None when nothing answers there."""
    try:
        r = httpx.get(f"{ollama_url(url)}/api/tags", timeout=3)
        r.raise_for_status()
        found = []
        for m in r.json().get("models", []):
            caps = m.get("capabilities")
            found.append(
                LocalModel(
                    m.get("name", ""),
                    round((m.get("size") or 0) / 1e9, 1),
                    None if caps is None else "vision" in caps,
                )
            )
        return found
    except (httpx.HTTPError, ValueError, AttributeError, TypeError):
        return None


def ollama_models(url: str | None = None) -> list[str] | None:
    """Model names in an Ollama, or None when nothing answers there."""
    models = ollama_list(url)
    return None if models is None else [m.name for m in models]


def has_model(models: list[str], wanted: str) -> bool:
    wanted = wanted if ":" in wanted else f"{wanted}:latest"
    return wanted in models


def pull(url: str, model: str, say: Say) -> bool:
    """Download a model into the Ollama at url, showing progress. True when done.
    Through Ollama's API, so it works for an Ollama on another PC too."""
    shown = None
    try:
        with httpx.stream(
            "POST",
            f"{url}/api/pull",
            json={"model": model},
            timeout=httpx.Timeout(30, read=None),
        ) as r:
            r.raise_for_status()
            for raw in r.iter_lines():
                if not raw.strip():
                    continue
                d = json.loads(raw)
                if d.get("error"):
                    say(f"  [X] {d['error']}")
                    return False
                status = d.get("status", "")
                pct = (
                    (100 * d.get("completed", 0) // d["total"])
                    if d.get("total")
                    else -1
                )
                if (status, pct // 10) != shown:  # a line per status and each 10%
                    shown = (status, pct // 10)
                    say(f"  {status}" + (f" {pct}%" if pct >= 0 else ""))
                if status == "success":
                    return True
    except (httpx.HTTPError, ValueError) as e:
        say(f"  [X] Falha no download: {e}")
    return False


def omniroute_installed() -> bool:
    appdata = os.environ.get("APPDATA")
    if appdata and (Path(appdata) / "npm" / "omniroute.cmd").exists():
        return True
    return shutil.which("omniroute") is not None


# -- the questions ------------------------------------------------------------------


class Skip(Exception):
    """The user chose to skip the setup."""


def _yes(ask: Ask, question: str, default: bool) -> bool:
    hint = "[S/n]" if default else "[s/N]"
    while True:
        a = ask(f"{question} {hint}: ").strip().lower()
        if not a:
            return default
        if a in ("s", "sim", "y", "yes"):
            return True
        if a in ("n", "não", "nao", "no"):
            return False


def _value(
    ask: Ask,
    secret: Ask,
    question: str,
    current: str,
    hidden: bool,
    is_password: bool = False,
) -> str:
    """One setting. Enter keeps the current value; '-' clears it. A hidden one is
    typed hidden and shown masked (as nothing at all when it is a password)."""
    if current:
        shown = mask(current, is_password) if hidden else current
        question += f" [Enter mantém {shown}, - limpa]"
    else:
        question += " [Enter para pular]"
    a = (secret if hidden else ask)(f"{question}: ").strip()
    if a == "-":
        return ""
    return a or current


def _pick(ask: Ask, say: Say, current: str) -> Choice:
    say("")
    say("Qual IA o Jarvis deve usar?")
    for i, c in enumerate(CHOICES, 1):
        say(f"  {i:>2}) {c.label}")
    default = next(
        (i for i, c in enumerate(CHOICES, 1) if current and c.provider == current), len(CHOICES)
    )
    while True:
        a = ask(f"Escolha de 1 a {len(CHOICES)} [{default}] ou P para pular: ").strip()
        if a.lower() in ("p", "pular", "s", "skip"):
            raise Skip
        n = int(a) if a.isdigit() else (default if not a else 0)
        if 1 <= n <= len(CHOICES):
            return CHOICES[n - 1]
        say(f"Digite um número entre 1 e {len(CHOICES)}.")


def _ask_key(
    ask: Ask,
    secret: Ask,
    say: Say,
    choice: Choice,
    base: str,
    key_name: str,
    current: str,
) -> str:
    if choice.url:
        say(f"Obtenha sua chave em {choice.url}")
    say("A chave ficará oculta. Cole com Ctrl+V e pressione Enter.")
    while True:
        key = _value(ask, secret, f"{key_name}", current, hidden=True)
        if not key or key == current or not choice.check or not base:
            return key
        say("Verificando a chave...")
        ok = check_key(base, key)
        if ok:
            say("  [OK] Chave aceita.")
            return key
        if ok is None:
            say("  [!] Não foi possível verificar a chave agora.")
            say("      Você poderá salvá-la mesmo assim.")
            return key
        say("  [X] O serviço recusou a chave.")
        if not _yes(ask, "Digitar novamente?", True):
            return key


def _ai(ask: Ask, secret: Ask, say: Say, v: dict[str, str]) -> Choice:
    choice = _pick(ask, say, v.get("ULTRON_PROVIDER", ""))
    if not choice.provider:  # OmniRoute or local only: no provider settings
        for k in PROVIDER_KEYS:
            v[k] = ""
        if choice.omniroute:
            _omniroute(say)
        else:
            say("O Jarvis usará o Ollama. Escolha o modelo a seguir.")
        return choice
    base, key_name, default_model = providers()[choice.provider]
    v["ULTRON_PROVIDER"] = choice.provider
    if choice.provider == "custom":
        while True:
            base = _value(
                ask,
                secret,
                "URL do serviço terminada em /v1 (exemplo: https://api.groq.com/openai/v1)",
                v.get("ULTRON_API_BASE", ""),
                hidden=False,
            )
            if base.startswith(("http://", "https://")) or not base:
                break
            say("Use um endereço que comece com http:// ou https://")
        v["ULTRON_API_BASE"] = base
    else:
        v["ULTRON_API_BASE"] = ""
    v[key_name] = _ask_key(
        ask, secret, say, choice, base, key_name, v.get(key_name, "")
    )
    model_q = "Modelo de IA"
    if default_model:
        model_q += f" (padrão = {default_model})"
    current = v.get("ULTRON_BRAIN_MODEL", "")
    if current == default_model:
        current = ""
    v["ULTRON_BRAIN_MODEL"] = _value(ask, secret, model_q, current, hidden=False)
    return choice


def _omniroute(say: Say) -> None:
    if omniroute_installed():
        say("O Jarvis iniciará o OmniRoute instalado.")
    else:
        say("O OmniRoute não está instalado. O Jarvis usará o modelo local.")
        say("  Para instalar, execute npm install -g omniroute")
    say("  Abra http://127.0.0.1:20128, adicione as chaves e crie uma")
    say('  combinação chamada "ultron-free".')
    cfg = config_file()
    if not cfg.exists():
        cfg.parent.mkdir(parents=True, exist_ok=True)
        cfg.write_text(
            '[intelligence]\ndefault_model = "ultron-free"\n', encoding="utf-8"
        )
        say(f"  Configuração salva em {cfg}")


def _extras(ask: Ask, secret: Ask, say: Say, v: dict[str, str]) -> None:
    say("")
    if not _yes(
        ask, "Configurar nome, cidade e integrações opcionais agora?", False
    ):
        return
    for key, question, hidden in EXTRAS:
        if key == "GMAIL_ADDRESS":
            say("Para proteção pelo Windows, pule os campos Google e use Conectar Gmail.cmd e Conectar Agenda.cmd.")
            say("As credenciais digitadas aqui são guardadas em texto no arquivo local de configuração.")
        v[key] = _value(
            ask, secret, question, v.get(key, ""), hidden, is_password_setting(key)
        )


def _ollama_address(ask: Ask, say: Say, current: str) -> tuple[str, list | None]:
    """Ask where Ollama runs until one answers, or the user leaves it.
    ('', None) when skipped; (url, None) when kept although nothing answered."""
    say("Onde o Ollama está rodando? Use localhost:11434 neste PC")
    say("ou o endereço de outro computador da sua rede.")
    while True:
        a = ask("Endereço do Ollama [Enter para pular]: ").strip()
        if not a:
            return "", None
        url = ollama_url(a)
        models = ollama_list(url)
        if models is not None:
            say(f"  [OK] Ollama encontrado em {url} com {len(models)} modelo(s).")
            return url, models
        say(f"  [X] Nenhuma resposta de {url}.")
        if not _yes(ask, "Tentar outro endereço?", True):
            if _yes(ask, f"Salvar {url} para usar depois?", False):
                return url, None
            return "", None


def _pick_model(
    ask: Ask,
    say: Say,
    url: str,
    models: list[LocalModel],
    current: str,
    vision: bool = False,
) -> str:
    """One model from this Ollama, by number; or a name to download. '' = none."""
    names = [m.name for m in models]
    shown = [m for m in models if m.vision is not False] if vision else list(models)
    for i, m in enumerate(shown, 1):
        tag = "  (aceita imagens)" if m.vision else ""
        say(f"  {i:>2}) {m.name}  {m.size_gb} GB{tag}")
    if not has_model(names, DEFAULT_LOCAL_MODEL):
        say(
            f"   d) Baixar {DEFAULT_LOCAL_MODEL} (cerca de 2 GB, aceita imagens)"
        )
    say("   Ou digite o nome de outro modelo de ollama.com/library para baixar.")
    default = next(
        (str(i) for i, m in enumerate(shown, 1) if current and m.name == current),
        "",
    ) or next(
        (
            str(i)
            for i, m in enumerate(shown, 1)
            if has_model([m.name], DEFAULT_LOCAL_MODEL)
        ),
        "",
    )
    if not default:
        default = "1" if shown else "d"
    while True:
        a = ask(f"Escolha [{default}] ou - para nenhum: ").strip() or default
        if a == "-":
            return ""
        if a.isdigit() and 1 <= int(a) <= len(shown):
            return shown[int(a) - 1].name
        name = DEFAULT_LOCAL_MODEL if a.lower() == "d" else a
        if a.isdigit() or " " in name:
            say("Digite um número da lista, d, um nome de modelo ou -.")
            continue
        if has_model(names, name):
            return name
        if _yes(ask, f"Baixar {name} no Ollama em {url} agora?", True):
            say(f"Baixando {name}...")
            if pull(url, name, say):
                say(f"  [OK] Modelo {name} pronto.")
                return name
            say("  O download falhou. Escolha outro modelo ou - para nenhum.")
            continue
        return name  # saved by name; download it later with: ollama pull <name>


def _ollama(ask: Ask, say: Say, v: dict[str, str], local_only: bool) -> None:
    """Which Ollama (one already running here, another port, another PC) and which of
    its models answer and read the screen."""
    say("")
    say("-- IA local (Ollama) --")
    if local_only:
        say("A IA será executada no seu computador.")
    else:
        say("Usada como alternativa à nuvem e para analisar sua tela localmente.")
    url = ollama_url(v.get("OLLAMA_HOST") or None)
    models = ollama_list(url)
    if models is not None:
        say(f"Ollama encontrado em {url} com {len(models)} modelo(s).")
        if not _yes(ask, "Usar este Ollama?", True):
            url, models = _ollama_address(ask, say, url)
    else:
        say(f"O Ollama não respondeu em {url}.")
        say("(Ainda não instalou? Acesse https://ollama.com/download)")
        url, models = _ollama_address(ask, say, url)
    if not url:
        if local_only:
            say("[!] Sem Ollama ou IA na nuvem, o Jarvis só executa comandos")
            say("    diretos de hora, volume e aplicativos. Reconfigure a IA depois.")
        return
    v["OLLAMA_HOST"] = url
    if models is None:  # saved for later: its models can't be listed now
        say("Tente configurar novamente quando o Ollama estiver aberto.")
        return
    say("")
    say("Qual modelo deve responder" + (":" if local_only else " sem internet:"))
    chat = _pick_model(
        ask, say, url, models, v.get("OMNIROUTE_LOCAL_FALLBACK") or DEFAULT_LOCAL_MODEL
    )
    v["OMNIROUTE_LOCAL_FALLBACK"] = chat
    models = ollama_list(url) or models  # a download added one
    picked = next((m for m in models if m.name == chat), None)
    if picked is not None and picked.vision:
        say(f"O modelo {chat} também pode analisar imagens da tela.")
        v["ULTRON_VISION_MODEL"] = chat
        return
    say("")
    say('Qual modelo deve analisar sua tela?')
    if models and all(m.vision is False for m in models):
        say("Nenhum modelo instalado aceita imagens.")
    v["ULTRON_VISION_MODEL"] = _pick_model(
        ask,
        say,
        url,
        models,
        v.get("ULTRON_VISION_MODEL") or DEFAULT_LOCAL_MODEL,
        vision=True,
    )


def run(
    ask: Ask = input,
    secret: Ask = getpass.getpass,
    say: Say = print,
    first_time: bool = True,
) -> dict[str, str] | None:
    """Ask the setup questions. The settings to save, or None when skipped."""
    v = read_keys()
    say("")
    say("=" * 64)
    say("  Configuração do Jarvis" + ("" if not first_time else " · primeiro acesso"))
    say("=" * 64)
    say("Pressione Enter para aceitar a opção entre colchetes.")
    say("O modelo local funciona sem uma chave de API.")
    say(f"Para configurar novamente, execute {SETUP_HINT}")
    try:
        choice = _ai(ask, secret, say, v)
        _ollama(ask, say, v, local_only=not choice.provider and not choice.omniroute)
        _extras(ask, secret, say, v)
    except (Skip, KeyboardInterrupt, EOFError):
        say("")
        say("Configuração adiada.")
        return None
    say("")
    say("Confira suas preferências")
    for k in (*PROVIDER_KEYS, *key_names(), *LOCAL_KEYS, *(k for k, _, _ in EXTRAS)):
        if v.get(k):
            hidden = k.endswith("_KEY") or is_password_setting(k)
            say(f"  {k} = {mask(v[k], is_password_setting(k)) if hidden else v[k]}")
    try:
        if not _yes(ask, f"Salvar em {keys_file()}?", True):
            say("Alterações descartadas.")
            return None
    except (KeyboardInterrupt, EOFError):
        return None
    return v


def desktop_profile(ask: Ask = input, say: Say = print, secret: Ask = getpass.getpass) -> dict[str, str] | None:
    """Keep the desktop's local profile separate from the advanced provider questions."""
    v = read_keys()
    say("Configuração do Jarvis · Este computador")
    say("Enter mantém a preferência atual ou pula uma pergunta. Digite - para limpar um campo.")
    try:
        key = "JARVIS_USER_NAME" if v.get("JARVIS_USER_NAME") else "ULTRON_CREATOR"
        v[key] = _value(ask, secret, "Como você quer ser chamado no resumo?", v.get(key, ""), False)
        say("A cidade é usada para consultar a previsão do tempo na internet.")
        v["ULTRON_HOME_CITY"] = _value(
            ask, secret, "Qual é a sua cidade?", v.get("ULTRON_HOME_CITY", ""), False
        )
        say("O resumo pode ler e-mails e compromissos em voz alta se você conectar essas contas.")
        claps = _yes(ask, "Iniciar o resumo com duas palmas uma vez por inicialização do PC?",
                     v.get("ULTRON_CLAP_ONCE") == "1" and v.get("ULTRON_CLAP_BRIEF") == "1")
        v["ULTRON_CLAP_ONCE"] = v["ULTRON_CLAP_BRIEF"] = "1" if claps else "0"
        say("Música do resumo · Cole o caminho de um MP3 ou WAV do computador.")
        while True:
            track = _value(ask, secret, "Arquivo de música (off para silêncio)",
                           v.get("ULTRON_WELCOME_AUDIO", ""), False).strip('"')
            if not track or track.casefold() in {"off", "none", "0"}:
                v["ULTRON_WELCOME_AUDIO"] = track
                break
            path = Path(track).expanduser()
            if path.is_file() and path.suffix.lower() in {".wav", ".mp3", ".flac", ".ogg"}:
                v["ULTRON_WELCOME_AUDIO"] = str(path.resolve())
                break
            say("Não encontrei um arquivo de áudio válido. Tente novamente ou digite off.")

        if not v.get("ULTRON_PROVIDER"):
            v.setdefault("OMNIROUTE_LOCAL_FALLBACK", DEFAULT_LOCAL_MODEL)
            v.setdefault("ULTRON_VISION_MODEL", DEFAULT_LOCAL_MODEL)
        current = v.get("ULTRON_PROVIDER") or "Ollama · " + (v.get("OMNIROUTE_LOCAL_FALLBACK") or DEFAULT_LOCAL_MODEL)
        say(f"IA configurada · {current}")
        if _yes(ask, "Alterar o modelo ou configurar outro provedor de IA?", False):
            choice = _ai(ask, secret, say, v)
            _ollama(ask, say, v, local_only=not choice.provider and not choice.omniroute)
        if _yes(ask, "Salvar estas preferências no computador?", True):
            say("Cadastre sua voz no painel antes de dizer “Olá, Jarvis”.")
            say("Para conectar o Google, abra Conectar Gmail.cmd e Conectar Agenda.cmd na pasta do Jarvis.")
            say("Para alterar suas escolhas depois, abra Configurar Jarvis.cmd.")
            return v
    except (Skip, EOFError, KeyboardInterrupt):
        pass
    say("Preferências não alteradas. Use Configurar Jarvis.cmd quando quiser.")
    return None


def ensure(force: bool = False, interactive: bool = True, say: Say = print,
           *, desktop: bool = False) -> Path:
    """First start (no keys file), or force: ask the setup questions and save. Skipped
    on a first start, the file is still made, with empty values to fill in later."""
    path = keys_file()
    if path.exists() and not force:
        return path
    first = not path.exists()
    values = None
    if interactive:
        values = desktop_profile(say=say) if desktop else run(say=say, first_time=first)
    if values is not None:
        write_keys(values, path)
        say(f"[OK] Configuração salva em {path}")
    elif first:
        write_keys({}, path)
        say(f"Arquivo criado em {path}. Para configurar, execute {SETUP_HINT}")
    return path
