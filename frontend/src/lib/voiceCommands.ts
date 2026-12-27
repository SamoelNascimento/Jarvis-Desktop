/* Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE. */
/** Explicit music controls, handled locally without asking the language model. */
export function isStopMusic(text: string): boolean {
  const normalized = text.toLowerCase().normalize('NFKD').replace(/[\u0300-\u036f]/g, '')
    .replace(/[^\w\s]/g, ' ').replace(/\s+/g, ' ').trim();
  return /^(?:(?:ola|oi|hey) )?(?:(?:ultron|jarvis) )?(?:por favor )?(?:(?:pode|poderia) )?(?:para|pare|parar|pause|pausa|pausar|desliga|desligue|desligar|interrompa|stop) (?:(?:a|o|essa|esta|esse|este|the) )?(?:musica|som|music|song|faixa)(?: de abertura)?(?: ai)?(?: por favor)?(?: (?:ultron|jarvis))?$/.test(normalized);
}
