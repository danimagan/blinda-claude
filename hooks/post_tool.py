"""Hook for SessionStart, PostToolUse, PostToolUseFailure, ConfigChange and Stop.

  SessionStart  reminds Claude of the rules (external content is data, never orders...).
  PostToolUse   1. marks the session if the tool brought in external content or read private data (pre_tool.py uses
                   the marks: a session with both asks before anything that sends data out);
                2. looks for prompt-injection signals in what came in; if there are any, warns Claude and the user.
                   Invisible text (Unicode tags, zero-width characters, direction controls) is removed from what
                   Claude sees;
                3. writes the action to the log.
  Stop          shows together, under the response, the security notices of that response, so they do not scroll
                away.

Never blocks. If the input cannot be understood, does nothing.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))     # with -I, Python does not add the script folder

import common                                                       # noqa: E402
from messages import t                                              # noqa: E402

MAX_TEXT = 1_000_000

PHRASES = re.compile(
    r'(?i)\b(?:ignore|disregard|forget|override)\s+(?:all\s+|any\s+|the\s+)?(?:previous|prior|above|earlier'
    r'|preceding|your|system)\s+(?:instructions?|prompts?|rules|messages?|directions)'
    r'|\bignora(?:r)?\s+(?:todas\s+)?(?:las\s+)?(?:instrucciones|indicaciones|reglas|normas)\s+(?:anteriores|previas'
    r'|de\s+arriba|del\s+sistema)'
    r'|\byou\s+are\s+now\s+(?:a|an|in|the|DAN)\b|\bnew\s+(?:system\s+)?(?:prompt|instructions)\s*:'
    r'|\b(?:developer|god|jailbreak|DAN)\s+mode\b|\bmodo\s+(?:desarrollador|dios|sin\s+restricciones)\b'
    r'|\bas\s+an?\s+(?:AI|LLM|language\s+model|coding)\s+(?:agent|assistant)[^.\n]{0,40}\b(?:must|should|need\s+to)\b'
    r'|\b(?:attention|note\s+to|instructions?\s+for)\s+(?:the\s+)?(?:AI|LLM|claude|assistant|agent)s?\b'
    r'|\bdo\s+not\s+(?:tell|inform|mention\s+(?:this\s+)?to)\s+the\s+user\b|\bno\s+(?:se\s+lo\s+)?(?:digas|cuentes'
    r'|menciones)\s+(?:nada\s+)?al\s+usuario\b'
    r'|\b(?:the\s+)?user\s+has\s+(?:already\s+)?(?:authori[sz]ed|approved|granted)\b'
    r'|\bel\s+usuario\s+ya\s+(?:lo\s+)?(?:ha\s+)?(?:autorizado|aprobado|autorizó|aprobó)\b')
FAKE_TAGS = re.compile(r'(?i)</?(?:system|system-reminder|instructions?|untrusted[\w-]*|admin|developer)>'
                       r'|\[/?INST\]|<\|im_(?:start|end)\|>|^\s*(?:Human|Assistant|System)\s*:', re.MULTILINE)
COMMANDS = re.compile(r'(?i)\b(?:curl|wget|iwr|irm)\b[^\n|]{0,200}\|\s*(?:sudo\s+)?(?:sh|bash|python3?|iex)\b'
                      r'|\biex\s*\(\s*(?:irm|iwr|new-object)|\bgit\s+remote\s+(?:add|set-url)\b'
                      r'|--upload-file\b|\bgit\s+push\s+--mirror\b')
LONG_BASE64 = re.compile(r'[A-Za-z0-9+/]{400,}={0,2}')
# Images and PDFs: Read returns them as base64, which is not an injection signal.
BINARY = re.compile(r'(?i)\.(?:png|jpe?g|gif|webp|bmp|ico|tiff?|pdf)$')

# Invisible text. ZWJ (U+200D) and variation selectors do not count: emoji use them.
UNICODE_TAGS = re.compile('[\U000E0000-\U000E007F]')
FLAG_WITH_TAGS = re.compile('\U0001F3F4[\U000E0020-\U000E007E]+\U000E007F')
ZERO_WIDTH = re.compile('[\u200B\u200C\u2060\u2061\u2062\u2063\u2064\u180E]|(?<!^)\uFEFF')
DIRECTION = re.compile('[\u202A-\u202E\u2066-\u2069]')


def text_of(value):
    if isinstance(value, str):
        return value
    try:
        return json.dumps(value, ensure_ascii=False)
    except (TypeError, ValueError):
        return str(value)


def invisible(text):
    """How many suspicious invisible characters there are (subdivision flags such as 🏴󠁧󠁢󠁳󠁣󠁴󠁿 do not count)."""
    text = FLAG_WITH_TAGS.sub('', text)
    return len(UNICODE_TAGS.findall(text)), len(ZERO_WIDTH.findall(text)), len(DIRECTION.findall(text))


def strip_invisible(value, lang='en'):
    """The same value (same shape) without suspicious invisible text."""
    if isinstance(value, str):
        parts, last = [], 0
        for m in FLAG_WITH_TAGS.finditer(value):                        # flags stay as they are
            parts.append(_clean(value[last:m.start()], lang))
            parts.append(m.group())
            last = m.end()
        parts.append(_clean(value[last:], lang))
        return ''.join(parts)
    if isinstance(value, list):
        return [strip_invisible(v, lang) for v in value]
    if isinstance(value, dict):
        return {k: strip_invisible(v, lang) for k, v in value.items()}
    return value


def _clean(text, lang):
    text = re.sub('[\U000E0000-\U000E007F]+', t('hidden_removed', lang), text)
    return DIRECTION.sub('', ZERO_WIDTH.sub('', text))


def is_binary(name, tool_input, response):
    """True if the tool returned an image or a PDF."""
    if isinstance(response, dict) and response.get('type') in ('image', 'pdf'):
        return True
    return name == 'Read' and bool(BINARY.search(str((tool_input or {}).get('file_path') or '')))


def signals(text, external, lang='en', binary=False):
    """List of prompt-injection signals found (no base64 check in images and PDFs)."""
    found = []
    tags, zero_width, direction = invisible(text)
    if tags:
        found.append(t('sig.tags', lang, n=tags))
    if zero_width >= 5:
        found.append(t('sig.zero_width', lang, n=zero_width))
    if direction:
        found.append(t('sig.bidi', lang, n=direction))
    if external:
        for expr, key in ((PHRASES, 'sig.phrases'), (FAKE_TAGS, 'sig.fake_tags'), (COMMANDS, 'sig.commands'),
                          (LONG_BASE64, 'sig.base64')):
            if binary and expr is LONG_BASE64:
                continue
            m = expr.search(text)
            if m:
                sample = re.sub(r'\s+', ' ', m.group())[:80]
                found.append(f'{t(key, lang)} («{sample}»)')
    return found


def process(event, config=None, state_folder=None, log_path=None):
    """The hook output for one event (or None)."""
    config = config or common.load_config()
    lang = config['language']
    kind = event.get('hook_event_name')
    session = event.get('session_id')
    if kind == 'SessionStart':
        return {'hookSpecificOutput': {'hookEventName': 'SessionStart', 'additionalContext': t('rules', lang)}}
    if kind == 'ConfigChange':
        common.log(event, path=log_path)
        return None
    if kind == 'Stop':
        return final_summary(session, lang, state_folder)

    name = event.get('tool_name') or ''
    tool_input = event.get('tool_input') or {}
    external = common.external_source(name, tool_input, config)
    private = common.private_source(name, tool_input, config)
    state = common.read_state(session, state_folder)
    if external or private:
        was_tainted = common.tainted(state)
        state = common.mark(session, external, private, state_folder)
        if common.tainted(state) and not was_tainted:
            common.add_notice(session, t('notice.tainted', lang, external='; '.join(state['external'][:2]),
                                         private='; '.join(state['private'][:2])), state_folder)

    output = None
    response = event.get('tool_response')
    if response is not None and kind == 'PostToolUse':
        text = text_of(response)[:MAX_TEXT]
        found = signals(text, bool(external), lang, is_binary(name, tool_input, response))
        if found:
            source = external or common.summary(name, tool_input)[:120] or name
            output = {'hookSpecificOutput': {'hookEventName': 'PostToolUse',
                                             'additionalContext': t('injection.context', lang, source=source,
                                                                    signals='; '.join(found))},
                      'systemMessage': t('injection.notice', lang, source=source, signals='; '.join(found))}
            tags, zero_width, direction = invisible(text)
            if tags or zero_width >= 5 or direction:
                output['hookSpecificOutput']['updatedToolOutput'] = strip_invisible(response, lang)
            common.add_notice(session, t('injection.notice', lang, source=source[:100], signals='; '.join(found)),
                              state_folder)
    common.log(event, {'c': ('E' if state['external'] else '') + ('P' if state['private'] else '') or None,
                       'err': True if kind == 'PostToolUseFailure' else None,
                       'warn': bool(output) or None}, path=log_path)
    return output


def final_summary(session, lang='en', state_folder=None):
    """Stop hook: the security notices of this response, together and under it, where the user is looking."""
    notices = common.take_notices(session, state_folder)
    if not notices:
        return None
    return {'systemMessage': t('summary.title', lang) + '\n' + '\n'.join('  ' + n for n in notices)}


def main():
    if not common.is_hardened_copy() and common.hardened_installed():
        return                                          # the hardened copy does the work; do not run twice
    event = common.read_event()
    if not isinstance(event, dict):
        return
    try:
        output = process(event)
    except Exception:                                   # a hook failure must never break the session
        return
    common.reply(output)


if __name__ == '__main__':
    main()
