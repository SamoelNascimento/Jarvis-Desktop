/* Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE. */
import { useEffect, useRef, useState } from 'react';
import { Check, Mic, Square } from 'lucide-react';
import { authHeaders } from '../lib/api';

/** First-run tour of the Ultron window; step VOICE records the owner's voiceprint. */
export const VOICE = 4;
const MAX_MS = 10000;

type Clip = { blob: Blob; secs: number };
type Voice = { lines: string[]; enrolled: boolean } | null;

// What Ultron can do, grouped, with something to say for each (matches its tools).
const SKILLS: Array<[string, string, string]> = [
  ['Everyday', 'Weather, web search, news, reminders, your Google Calendar, a morning brief', '“Ultron, remind me at 6 to call mom”'],
  ['Mail', 'Reads your unread Gmail and drafts replies; nothing is sent until you say yes', '“Ultron, any new email?”'],
  ['Your PC', 'Opens and closes apps and sites, finds and moves files, music and volume, brightness, lock, sleep, startup apps, clean temp files', '“Ultron, open Spotify and turn the volume up”'],
  ['Screen and browser', 'Reads what is on your screen, drives a browser (open, click, type, read pages)', '“Ultron, what is on my screen?”'],
  ['System', 'Live CPU, memory, graphics and app usage; a full system check scored in percent', '“Ultron, system check please”'],
  ['Memory', 'Remembers facts you tell it, recalls or forgets them', '“Ultron, remember I live in Pune”'],
  ['Itself', 'Runs its own regression tests, checks the health of your PC, and restarts itself', '“Ultron, run a self test”'],
  ['Security', 'Bug-bounty recon on programs you are authorized for, with findings and a report', '“Ultron, start a bug bounty on example.com”'],
  ['Your voice', 'Answers only your voice once it has learned it. Reset it any time in Settings', '“Ultron, learn my voice” · “forget my voice”'],
];

/** Asks the server for the voice state until it answers: the window can open before the
 *  server does (#219). Each failure is reported. Returns a function that stops asking. */
export function loadVoice(onOk: (v: NonNullable<Voice>) => void, onErr: (why: string) => void, retryMs = 2000) {
  let timer = 0;
  let gone = false;
  const load = () =>
    fetch('/v1/ultron/voice', { headers: authHeaders() })
      .then(async (r) => {
        if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `error ${r.status}`);
        return r.json();
      })
      .then((v) => !gone && onOk(v))
      .catch((e) => {
        if (gone) return;
        onErr((e as Error).message);
        timer = window.setTimeout(load, retryMs);
      });
  void load();
  return () => {
    gone = true;
    clearTimeout(timer);
  };
}

export function UltronTour({ start, onClose }: { start: number; onClose: () => void }) {
  const [step, setStep] = useState(start);
  const [voice, setVoice] = useState<Voice>(null);
  const [voiceErr, setVoiceErr] = useState('');
  useEffect(() => loadVoice((v) => (setVoice(v), setVoiceErr('')), setVoiceErr), []);
  const steps = ['Boas-vindas', 'Como conversar', 'Recursos', 'Sua tela', 'Sua voz', 'Pronto'];
  const last = step === steps.length - 1;
  // Skipping or finishing without a voiceprint still asks for one (it's what keeps
  // Ultron from obeying its own voice, videos and other people). "Later" on that step closes.
  const close = () => (voice && !voice.enrolled && step !== VOICE ? setStep(VOICE) : onClose());
  return (
    <div className="jv-scrim jv-tour-scrim">
      <section className="jv-panel jv-tour" role="dialog" aria-modal="true" aria-label={`Setup: ${steps[step]}`}>
        <div className="jv-tour-dots" aria-hidden>
          {steps.map((s, i) => <span key={s} className={i === step ? 'on' : i < step ? 'done' : ''} />)}
        </div>
        <small className="jv-tour-count">Etapa {step + 1} de {steps.length} · {steps[step]}</small>
        {step === 0 && (
          <>
            <h2>À sua disposição, senhor</h2>
            <p>Sou o assistente pessoal neste computador. Posso responder perguntas, abrir aplicativos e criar lembretes por voz. E-mail e agenda precisam de conexão adicional.</p>
            <p>Este guia apresenta a interface e permite gravar sua voz para distinguir você de outras pessoas.</p>
          </>
        )}
        {step === 1 && (
          <>
            <h2>Como conversar comigo</h2>
            <ul>
              <li>Comece dizendo <b>“Ultron”</b> e faça seu pedido. Após a resposta, você pode continuar a conversa.</li>
              <li>Pressione <kbd>Espaço</kbd>, clique na esfera ou ative <b>Mãos livres</b> para conversar.</li>
              <li>Para interromper, clique na esfera ou use o botão de parar.</li>
              <li>Prefere digitar? Use o campo na parte inferior.</li>
              <li>Ações como enviar, excluir, pagar ou publicar pedem sua confirmação.</li>
            </ul>
          </>
        )}
        {step === 2 && (
          <>
            <h2>O que posso fazer</h2>
            <dl className="jv-skills">
              {SKILLS.map(([name, what, ex]) => (
                <div key={name}>
                  <dt>{name}</dt>
                  <dd>{what}<small>{ex}</small></dd>
                </div>
              ))}
            </dl>
          </>
        )}
        {step === 3 && (
          <>
            <h2>Sua tela</h2>
            <ul>
              <li><b>Esquerda:</b> histórico da conversa.</li>
              <li><b>Direita:</b> status do computador e minhas ações recentes.</li>
              <li>Clique no título de um painel para recolhê-lo.</li>
              <li><b>Acima, à direita:</b> histórico de ações e preferências. Nas preferências, você pode gravar sua voz e rever este guia.</li>
            </ul>
          </>
        )}
        {step === VOICE && <VoiceSetup voice={voice} setVoice={setVoice} loadErr={voiceErr} />}
        {last && (
          <>
            <h2>Tudo pronto, senhor</h2>
            <p>Experimente dizer:</p>
            <ul>
              <li>“Ultron, como está o tempo hoje?”</li>
              <li>“Ultron, como está meu computador?”</li>
              <li>“Ultron, lembre-me de alongar daqui a dez minutos.”</li>
            </ul>
            <p>Pressione <kbd>Espaço</kbd> ou ative <b>Mãos livres</b> abaixo da esfera.</p>
          </>
        )}
        <footer className="jv-tour-foot">
          {!last && <button className="jv-reset" onClick={step === VOICE ? onClose : close}>{step === VOICE ? 'Mais tarde' : 'Pular guia'}</button>}
          <span />
          {step > 0 && <button className="jv-reset" onClick={() => setStep(step - 1)}>Voltar</button>}
          <button className="jv-reset jv-go" onClick={() => (last ? close() : setStep(step + 1))} autoFocus>
            {last ? 'Concluir' : 'Avançar'}
          </button>
        </footer>
      </section>
    </div>
  );
}

/** The read-aloud lines and a record button each. While the server has not answered
 *  yet, say so: three bare "…" boxes read as broken setup (issue #219). */
export function VoiceLines({
  lines, loadErr, clips, rec, secs, onRecord,
}: {
  lines: string[]; loadErr: string; clips: (Clip | null)[]; rec: number | null;
  secs: number; onRecord: (i: number) => void;
}) {
  if (!lines.length) {
    return (
      <p className="jv-voice-wait" role="status">
        {loadErr
          ? `I can't reach my server yet (${loadErr}), so the sentences aren't here. Trying again every 2 seconds.`
          : 'Carregando as frases para leitura…'}
      </p>
    );
  }
  const next = clips.findIndex((c) => !c);
  return (
    <ol className="jv-voice">
      {lines.map((line, i) => (
        <li key={i} className={rec === i ? 'rec' : clips[i] ? 'ok' : i === next ? 'next' : ''}>
          <span className="jv-voice-line">“{line}”</span>
          <button
            className="jv-icon"
            onClick={() => onRecord(i)}
            disabled={rec !== null && rec !== i}
            aria-label={rec === i ? 'Parar gravação' : clips[i] ? 'Gravar novamente' : 'Gravar'}
          >
            {rec === i ? <Square size={16} /> : clips[i] ? <Check size={16} /> : <Mic size={16} />}
          </button>
          {rec === i && <small className="jv-voice-rec">● Gravando {secs.toFixed(1)} s · clique para parar</small>}
        </li>
      ))}
    </ol>
  );
}

function VoiceSetup({ voice, setVoice, loadErr }: { voice: Voice; setVoice: (v: Voice) => void; loadErr: string }) {
  const lines = voice?.lines ?? [];
  const enrolled = !!voice?.enrolled;
  const setEnrolled = (e: boolean) => setVoice({ lines, enrolled: e });
  const [clips, setClips] = useState<(Clip | null)[]>([null, null, null]);
  const [rec, setRec] = useState<number | null>(null); // line being recorded
  const [secs, setSecs] = useState(0);
  const [status, setStatus] = useState('');
  const recRef = useRef<{ r: MediaRecorder; stream: MediaStream; t0: number; timer: number } | null>(null);

  useEffect(() => () => recRef.current?.stream.getTracks().forEach((t) => t.stop()), []);

  const stop = () => recRef.current?.r.state === 'recording' && recRef.current.r.stop();

  const record = async (i: number) => {
    if (rec !== null) return stop();
    setStatus('');
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
      const r = new MediaRecorder(stream);
      const parts: Blob[] = [];
      r.ondataavailable = (e) => e.data.size && parts.push(e.data);
      const t0 = performance.now();
      r.onstop = () => {
        clearInterval(recRef.current?.timer);
        stream.getTracks().forEach((t) => t.stop());
        const s = (performance.now() - t0) / 1000;
        recRef.current = null;
        setRec(null);
        if (s < 1.5) return setStatus('A gravação ficou curta. Clique em gravar, leia a frase inteira e então pare.');
        setClips((c) => c.map((x, j) => (j === i ? { blob: new Blob(parts, { type: r.mimeType }), secs: s } : x)));
      };
      r.start();
      const timer = window.setInterval(() => {
        const ms = performance.now() - t0;
        setSecs(ms / 1000);
        if (ms > MAX_MS) r.stop();
      }, 100);
      recRef.current = { r, stream, t0, timer };
      setSecs(0);
      setRec(i);
    } catch (e) {
      setStatus(`Microfone indisponível: ${(e as Error).message}`);
    }
  };

  const save = async () => {
    const form = new FormData();
    clips.forEach((c, i) => c && form.append(`clip${i}`, c.blob, `clip${i}.webm`));
    setStatus('Aprendendo sua voz…');
    try {
      const r = await fetch('/v1/ultron/voice', { method: 'POST', headers: authHeaders(), body: form });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(d.detail || `error ${r.status}`);
      setEnrolled(true);
      setClips([null, null, null]);
      setStatus('Pronto. Sua identificação de voz foi salva.');
    } catch (e) {
      setStatus(`Não foi possível salvar: ${(e as Error).message}`);
    }
  };

  const forget = async () => {
    await fetch('/v1/ultron/voice', { method: 'DELETE', headers: authHeaders() }).catch(() => undefined);
    setEnrolled(false);
    setStatus('Identificação removida. Grave sua voz novamente para ativar o reconhecimento.');
  };

  const next = clips.findIndex((c) => !c);
  return (
    <>
      <h2>Sua voz</h2>
      <p>
        {enrolled
          ? 'Já existe uma voz cadastrada. Se não foi você quem gravou, use gravar novamente para substituí-la.'
          : 'Leia cada frase em voz alta, com sua voz normal. Essas gravações ficam neste PC e ajudam a distinguir você de vídeos, outras pessoas e da minha própria voz.'}
      </p>
      <VoiceLines
        lines={lines}
        loadErr={loadErr}
        clips={clips}
        rec={rec}
        secs={secs}
        onRecord={(i) => void record(i)}
      />
      <div className="jv-voice-actions">
        <button
          className="jv-reset jv-go"
          onClick={() => void save()}
          disabled={!lines.length || next !== -1 || rec !== null}
        >
          Salvar como minha voz
        </button>
        {enrolled && <button className="jv-reset" onClick={() => void forget()}>Redefinir minha voz</button>}
      </div>
      <p className="jv-voice-status" role="status">
        {status}
      </p>
    </>
  );
}
