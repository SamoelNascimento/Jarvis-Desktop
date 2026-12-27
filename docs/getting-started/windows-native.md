# Jarvis no Windows

## Primeira instalação

Use Windows 10 ou 11 de 64 bits, internet e uma pasta com permissão de escrita. O instalador prepara a edição para computador na pasta em que você extraiu os arquivos. Não use uma pasta temporária ou dentro do ZIP.

1. Acesse [SamoelNascimento/Jarvis-Desktop](https://github.com/SamoelNascimento/Jarvis-Desktop) e escolha **Code → Download ZIP**.
2. Extraia os arquivos. Abra **Instalar Jarvis.cmd**. Se algum componente estiver ausente, o instalador usa o WinGet e o uv. O Windows poderá pedir confirmação.
3. Aguarde o preparo do Python 3.12, das dependências de voz, da interface e do Ollama. O modelo inicial é `qwen3.5:2b`. Se ele já existir, o instalador reutiliza a cópia.
4. Preencha nome e cidade. Escolha se quer ativar o resumo com duas palmas e, se quiser, cole o caminho de um arquivo de música. Pressione Enter para pular.
5. Mantenha o Ollama local ou selecione outro provedor. Uma API externa pode enviar mensagens ao provedor escolhido. Confirme o perfil para salvar os dados neste computador.
6. Cadastre a voz no Jarvis. Veja [voz, palmas e música](voice-assistant.md).

## Uso diário

- **Configurar Jarvis.cmd** permite mudar o perfil. Encerre e reabra o Jarvis para aplicar as alterações.

- **Abrir Jarvis.vbs** inicia sem console após a configuração inicial.
- **Iniciar Jarvis.cmd** mostra o progresso no terminal. Acrescente `--setup` para reconfigurar ou `--no-start` para diagnosticar sem abrir o painel.
- **Conectar Gmail.cmd** e **Conectar Agenda.cmd** testam o acesso antes de guardar as credenciais pelo Windows DPAPI. Nunca compartilhe a senha de app ou o endereço iCal secreto.
- Para iniciar junto com o Windows, crie um atalho para **Abrir Jarvis.vbs** na pasta que se abre com **Win+R → shell:startup**. Se já houver uma instalação ativa, mantenha um único atalho de inicialização.

## Dados e atualização

O perfil fica em `%LOCALAPPDATA%\\Jarvis\\config`, a menos que você defina `OPENJARVIS_HOME`. Mantenha essa pasta fora do Git. Encerre pelo menu antes de atualizar os arquivos. Em uma cópia Git limpa, use `git pull --ff-only` e reabra **Instalar Jarvis.cmd**. O instalador preserva o perfil externo. Se trocar a pasta do projeto, atualize os atalhos.

[Resolver problemas](installation.md) · [Primeiros passos](quickstart.md)
