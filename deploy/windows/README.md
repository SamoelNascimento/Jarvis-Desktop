# Jarvis no Windows

Para o aplicativo de voz, use **Instalar Jarvis.cmd** na raiz do projeto. Sem parâmetros de serviço, o script local `install.ps1` também inicia esse instalador. [Leia o guia de instalação](../../docs/getting-started/windows-native.md).

## Serviço de API opcional

Os parâmetros avançados `-Service`, `-SkipService` e `-Force` selecionam a instalação técnica do servidor, que exige Git. O diretório padrão desse fluxo é `%LOCALAPPDATA%\\Jarvis-Service`. O serviço pode precisar de ferramentas de compilação do Rust e do Visual Studio. Não registre o serviço apenas para iniciar o painel com o Windows. O painel usa o atalho descrito no guia.

A [referência original](README-OpenUltron.md) documenta a infraestrutura herdada. Créditos em [NOTICE](../../NOTICE).
