# Voz, palmas e música

## Saudação

Dê permissão ao microfone nas configurações de privacidade do Windows, escolha o dispositivo correto e cadastre sua voz. Aguarde o microfone ficar pronto. Diga **“Olá, Jarvis”** com uma breve pausa antes e depois.

A saudação verificada inicia o resumo com horário, clima configurado, e-mails não lidos e agenda, conforme as integrações disponíveis. Ao fim da fala o Jarvis pode abrir o navegador e o editor. Se houver outras pessoas perto, lembre que dados pessoais poderão ser ouvidos.

## Música

Use **Configurar Jarvis.cmd** para indicar o caminho de um MP3 ou WAV seu. Sem uma faixa configurada, o resumo é falado sem música. Se escolher uma faixa, ela toca inteira, com ganho de 30% e redução para 14% enquanto o Jarvis fala. Esses valores valem dentro do aplicativo. O volume do Windows continua independente.

- Diga **“Jarvis, pare a música”** ou clique em **Parar música**.
- Uma nova saudação reconhecida reinicia a faixa.
- Para silenciar, acrescente `ULTRON_WELCOME_AUDIO=off` ao arquivo local `cloud-keys.env`.
- Para trocar a música, use o caminho completo, por exemplo `ULTRON_WELCOME_AUDIO=C:\Musicas\minha-faixa.mp3`. Use `off` para desativar.

## Palmas e dados locais

Para habilitar a rotina por palmas uma vez por inicialização do PC, inclua as duas linhas em `%LOCALAPPDATA%\Jarvis\config\cloud-keys.env` e reabra o aplicativo.

```ini
ULTRON_CLAP_ONCE=1
ULTRON_CLAP_BRIEF=1
```

O arquivo pode conter segredos. Não o envie ao GitHub. Para o Gmail e a agenda, prefira os conectores da pasta principal. Para o clima, preencha a cidade no assistente ou use `ULTRON_HOME_CITY`. A saudação usa o nome cadastrado, com prioridade para `JARVIS_USER_NAME` quando definido.

## Aplicativos após a fala

Para abrir abas, salve um arquivo `welcome-workspace.json` na pasta do perfil. Ajuste o executável e o diretório do perfil do navegador. Consulte **Caminho do perfil** em `chrome://version` no perfil desejado. Se usar o editor, informe o caminho do executável no campo `antigravity`. Um campo vazio desativa esse aplicativo.

```json
{
  "browser": {
    "executable": "C:/Program Files/Google/Chrome/Application/chrome.exe",
    "profile": "Default",
    "urls": ["https://github.com/", "https://mail.google.com/"]
  },
  "antigravity": ""
}
```

Mantenha os arquivos pessoais fora do repositório.
