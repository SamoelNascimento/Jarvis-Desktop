# Solução de problemas no Windows

| Problema | O que verificar |
| --- | --- |
| Instalação incompleta | Extraia o ZIP inteiro e abra **Instalar Jarvis.cmd** em uma pasta com permissão de escrita. |
| WinGet indisponível | Instale [uv](https://docs.astral.sh/uv/), [Node.js 22.22+](https://nodejs.org/) e [Ollama](https://ollama.com/download) e abra novamente o instalador. |
| Modelo não encontrado | Abra o Ollama e execute `ollama list`. Se faltar o modelo, execute `ollama pull qwen3.5:2b`. |
| A janela fecha | Use **Iniciar Jarvis.cmd** para acompanhar o diagnóstico. O comando `& ".\\Iniciar Jarvis.cmd" --no-start` faz apenas as verificações. |
| A saudação não responde | Verifique se o microfone está ativo, se o Windows autorizou o acesso e se o cadastro corresponde à sua voz. |
| Música ausente | Confira o volume do aplicativo, o MP3 na pasta de áudio e a opção `ULTRON_WELCOME_AUDIO`. |
| Duas janelas ou duas saudações | Verifique os atalhos na inicialização do Windows e mantenha uma única instância ativa. |

[Voltar ao guia de instalação](windows-native.md)
