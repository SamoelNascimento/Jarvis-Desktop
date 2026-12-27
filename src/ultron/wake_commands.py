# Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
"""Explicit spoken routine commands, separate from the once-per-boot clap gate."""
import re
import unicodedata
import logging
import math

_JARVIS = re.compile(r'^\W*ol[aá][\s,.!]+j[aá]rvis\W*$', re.IGNORECASE)
log = logging.getLogger('ultron.desktop')


def is_jarvis_greeting(text: str) -> bool:
    return bool(_JARVIS.search(text.strip()))


def confirm_jarvis_greeting(model, audio, *, language: str) -> bool:
    """Confirm a tiny-model candidate without prompting the entire greeting.

    This runs only after speaker verification, never for ordinary background
    bursts. It cannot invoke apps or speak the decoded result.
    """
    try:
        segments, _ = model.transcribe(audio, language=language, beam_size=5,
            vad_filter=True, condition_on_previous_text=False,
            initial_prompt=None, hotwords='Jarvis', without_timestamps=True)
        segments = list(segments)
        if not segments:
            return False
        for segment in segments:
            probability = getattr(segment, 'avg_logprob', None)
            silence = getattr(segment, 'no_speech_prob', None)
            if (probability is None or silence is None
                    or not math.isfinite(probability) or not math.isfinite(silence)
                    or probability < -1.0 or silence >= 0.6):
                log.info('Ignored welcome candidate: unconfirmed speech confidence (logprob=%s, silence=%s)', probability, silence)
                return False
        text = ' '.join(segment.text for segment in segments)
        confirmed = is_jarvis_greeting(text)
        if not confirmed:
            log.info('Ignored welcome candidate: full transcription did not confirm greeting (%r)', text[:80])
        return confirmed
    except Exception as error:
        log.warning('Welcome phrase confirmation unavailable (%s); no routine started', type(error).__name__)
        return False


def is_stop_music(text: str) -> bool:
    text = ''.join(c for c in unicodedata.normalize('NFKD', text.lower())
                   if not unicodedata.combining(c))
    text = re.sub(r'[^\w\s]', ' ', text)
    text = ' '.join(text.split())
    return bool(re.fullmatch(
        r'(?:(?:ola|oi|hey) )?(?:(?:ultron|jarvis) )?(?:por favor )?'
        r'(?:(?:pode|poderia) )?(?:para|pare|parar|pause|pausa|pausar|desliga|desligue|desligar|interrompa|stop) '
        r'(?:(?:a|o|essa|esta|esse|este|the) )?(?:musica|som|music|song|faixa)'
        r'(?: de abertura)?(?: ai)?(?: por favor)?(?: (?:ultron|jarvis))?', text))
