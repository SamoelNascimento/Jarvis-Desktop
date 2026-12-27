# Jarvis · Assistente pessoal em português

Edição para Windows derivada do [Open Ultron](https://github.com/codeWithNitish01/OpenUltron), com interface em português brasileiro, entrada por voz e texto e suporte a modelos locais pelo Ollama.

![Painel do Jarvis com dados simulados](assets/jarvis-dashboard.png)

## Recursos desta edição

- Esfera que reage à voz e pausa a animação quando o painel está oculto. A barra flutuante oferece acesso rápido pelo robô.
- **Alt+J** abre os atalhos da Central. **Alt+C** abre a conversa. Os controles para cancelar uma atividade e parar a música aparecem durante o uso.
- A Central reúne projetos, tarefas, arquivos, comandos, diagnóstico, temas e modos de interação.
- A saudação “Olá, Jarvis” inicia o resumo. O usuário pode configurar clima, Gmail, Google Agenda, música local e abertura de aplicativos ao fim da fala.
- O carregamento sob demanda adia a inicialização de módulos de voz e recursos opcionais.

## Instalação no Windows

**Requisitos** · Windows 10 ou 11 de 64 bits, internet para os downloads e vários GB livres. O instalador usa o WinGet para obter ferramentas ausentes.

1. [Baixe o ZIP](https://github.com/SamoelNascimento/Jarvis-Desktop/archive/refs/heads/main.zip) e extraia tudo em uma pasta permanente, por exemplo `C:\Jarvis`.
2. Abra **Instalar Jarvis.cmd** com um duplo clique. O instalador usa a própria pasta extraída. Ele verifica uv, Python 3.12, Node.js, Ollama e o modelo local, instala as dependências e monta a interface. O Windows pode pedir confirmação para instalar programas ausentes pelo WinGet. Reserve alguns GB e mantenha a internet ligada na primeira vez.
3. O Jarvis pergunta como chamar você, a cidade para o clima, se deseja usar duas palmas e qual música local tocar. Pressione **Enter** para pular ou manter o valor. O modelo sugerido roda no Ollama. Confirme para salvar o perfil neste PC.
4. No painel, cadastre sua voz, autorize o microfone e teste “Olá, Jarvis”. O resumo pode tocar música e ler informações pessoais em voz alta.

O cadastro de voz, Gmail, Agenda, atalhos de inicialização e perfil do navegador são próprios de cada PC. [Como abrir abas e aplicativos após a fala](docs/getting-started/voice-assistant.md#aplicativos-após-a-fala).

Depois da primeira configuração, abra **Abrir Jarvis.vbs** para iniciar sem console. **Iniciar Jarvis.cmd** mostra o diagnóstico. Para mudar o perfil, abra **Configurar Jarvis.cmd**. Para as opções avançadas de IA e integrações, execute `& ".\Iniciar Jarvis.cmd" --advanced` no PowerShell. A instalação não substitui atalhos nem ativa a inicialização automática do Windows.

[Guia do Windows](docs/getting-started/windows-native.md) · [Voz e música](docs/getting-started/voice-assistant.md) · [Solução de problemas](docs/getting-started/installation.md)

### Instalação manual

Use Git, [uv](https://docs.astral.sh/uv/), Python 3.12, Node.js 22.22 ou superior e [Ollama](https://ollama.com/). Com o Ollama aberto, execute os comandos abaixo no PowerShell, na raiz do projeto.

```powershell
ollama pull qwen3.5:2b
uv sync --python 3.12 --extra desktop --extra voice --extra ultron-desktop --extra browser
Set-Location frontend
npx -y npm@11.19.0 ci
npm run build
Set-Location ..
& ".\Iniciar Jarvis.cmd" --setup
```

Na configuração inicial, escolha o modelo local para usar o Ollama. Autorize o microfone e cadastre sua voz no painel antes de testar a saudação. Depois da configuração, use **Abrir Jarvis.vbs** para iniciar sem deixar um terminal aberto. Para ver mensagens de diagnóstico, abra **Iniciar Jarvis.cmd**.

## Configurações pessoais

Por padrão, os iniciadores desta edição usam `%LOCALAPPDATA%\Jarvis\config`. A variável `OPENJARVIS_HOME` permite escolher outra pasta fora do repositório. Os arquivos de uso pessoal ficam somente no computador. O relógio segue o fuso do Windows.

| Recurso | Como configurar |
| --- | --- |
| Nome no resumo | Informe seu nome no assistente ou em **Configurar Jarvis.cmd**. Sem nome, a saudação usa “senhor”. |
| Clima | Informe a cidade na configuração inicial ou defina `ULTRON_HOME_CITY`. |
| Gmail | Abra **Conectar Gmail.cmd** e use uma senha de app do Google. |
| Google Agenda | Abra **Conectar Agenda.cmd** e informe o endereço secreto iCal da sua agenda. |
| Música | Cole o caminho de um MP3 ou WAV seu no assistente. Para silenciar, digite `off`. |
| Palmas | Ative as duas palmas no assistente para iniciar o resumo uma vez por inicialização. |
| Aplicativos | Configure `welcome-workspace.json` na pasta de dados com o executável, o perfil do navegador e URLs HTTPS de sua escolha. |

As conexões do Google são opcionais. Os assistentes de configuração protegem os dados de acesso com o Windows DPAPI. Não envie senhas, links privados, gravações de voz, pastas de dados ou arquivos de configuração pessoal ao GitHub. O resumo pode ler informações em voz alta. Verifique as permissões antes de habilitar ações no computador. O processamento local do modelo não dispensa internet para serviços externos como Gmail, previsão do tempo e síntese de voz online.

## Música de abertura

A faixa completa toca a 30% e baixa para 14% durante a fala. Para interromper, diga “Jarvis, pare a música” ou use **Parar música**. Uma nova saudação aceita reinicia a faixa. O projeto não inclui músicas. Sem um arquivo local configurado, o resumo funciona normalmente com voz.

## Créditos e licença

Esta é uma adaptação independente de **Open Ultron**, de Nitish e colaboradores, baseada em **OpenJarvis**, de seus autores e colaboradores. O código original mantém a licença [Apache 2.0](LICENSE). Consulte [NOTICE](NOTICE), [modificações desta edição](MODIFICACOES.md) e a [documentação original](README-OpenUltron.md). Os ícones Phosphor têm [licença própria](frontend/public/PHOSPHOR-LICENSE.txt).

Os scripts de publicação do projeto de origem e o binário do Ollama para macOS foram omitidos desta edição para Windows. A imagem do painel usa dados simulados.
