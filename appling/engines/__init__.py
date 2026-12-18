"""Execution adapters. Project state never depends on a provider transcript."""
from __future__ import annotations
import json
import os
import shutil
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable
from .. import procs


@dataclass
class Run:
    root: Path
    instructions: str
    prompt: str
    model: str = ''
    effort: str = ''
    session: str | None = None
    readonly: bool = False
    connection_test: bool = False
    managed_worker: bool = False
    native_delegation: bool = False
    cancel: threading.Event = field(default_factory=threading.Event)
    emit: Callable = lambda *a, **k: None
    ask: Callable = lambda *a, **k: 'deny'
    recall: Callable = lambda q: []
    save_session: Callable = lambda s: None
    save_usage: Callable = lambda u: None


def result_json(text):
    try:
        data = json.loads(text.strip().removeprefix('```json').removeprefix('```').removesuffix('```').strip())
        if isinstance(data, dict):
            return data
    except ValueError:
        pass
    decoder = json.JSONDecoder()
    for i, char in enumerate(text):
        if char == '{':
            try:
                data, end = decoder.raw_decode(text[i:])
                if isinstance(data, dict) and not text[i + end:].strip().strip('`'):
                    return data
            except ValueError:
                pass
    raise ValueError('The AI did not return a valid task result. Work is saved; retry this step or choose another connection.')


def available():
    return [dict(id=id_, label=label, installed=bool(shutil.which(binary))) for id_, label, binary in
            [('codex','Codex CLI','codex'),('claude-cli','Claude Code CLI','claude'),('copilot','GitHub Copilot CLI','copilot')]]


def codex_home():
    """Appling's own Codex folder. Codex saves every conversation in its home folder and the
    ChatGPT/Codex desktop app lists that folder, so Appling keeps its build conversations, sign-in
    and Codex settings apart from the owner's personal ones."""
    home = Path(os.environ.get('APPLING_CODEX_HOME') or Path.home() / '.appling' / 'codex').expanduser()
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    config = home / 'config.toml'
    if not config.exists():
        config.write_text(_carried_codex_settings(), encoding='utf-8')
    return home


# Builds keep behaving as they did in the owner's own Codex folder: the default model, effort,
# approval reviewer and service tier carry over. Nothing else does (no sign-in, projects, plugins,
# MCP servers or notification hooks), so Appling's tools stay stable.
_CARRIED = ('model', 'model_reasoning_effort', 'approvals_reviewer', 'service_tier')


def _carried_codex_settings():
    source = Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex') / 'config.toml'
    try:
        import tomllib
        settings = tomllib.loads(source.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        settings = {}
    lines = ['# Appling\'s own Codex settings. Copied once from your Codex settings; edit freely.']
    lines += [f'{key} = {json.dumps(settings[key])}' for key in _CARRIED if isinstance(settings.get(key), str)]
    return '\n'.join(lines) + '\n'


def codex_login_command():
    home = str(codex_home())
    return f'set "CODEX_HOME={home}" && codex login' if os.name == 'nt' else f'CODEX_HOME="{home}" codex login'


def environment():
    # CLI login stays in its normal credential store. Do not forward unrelated secrets.
    allowed = {'PATH','HOME','USER','LOGNAME','SHELL','TMPDIR','TEMP','TMP','LANG','LC_ALL','SYSTEMROOT',
               'OPENAI_API_KEY','ANTHROPIC_API_KEY','CLAUDE_CODE_OAUTH_TOKEN','GH_TOKEN','GITHUB_TOKEN',
               'GITHUB_COPILOT_TOKEN','COPILOT_GITHUB_TOKEN','HTTPS_PROXY','HTTP_PROXY','NO_PROXY'}
    allowed.update({'PLAYWRIGHT_BROWSERS_PATH','npm_config_cache','APPLING_RUN'})   # APPLING_RUN: see children.py
    env=procs.pick(allowed)
    env['APPLING_HEADLESS']='1'   # automated browser checks never open windows on the owner's screen
    env['CODEX_HOME']=str(codex_home())   # never the owner's personal Codex history, even if CODEX_HOME is set
    return env


def execute(connection, run):
    engine = connection['engine']
    if engine == 'codex':
        from .codex import execute as impl
    elif engine in {'claude-cli','copilot'}:
        from .cli import execute as impl
    elif engine in {'ollama','openai-compatible','anthropic'}:
        from .api import execute as impl
    else:
        raise ValueError(f'Unsupported engine: {engine}')
    return impl(connection, run)
