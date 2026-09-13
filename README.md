# Playtomic UI Collector

Coletor somente de leitura para o aplicativo Android Playtomic via Appium e UiAutomator2. Ele preserva a sessao existente (`noReset=true`), navega de Home para Learn e filtra `Private classes`. Nenhuma acao de booking, pagamento ou confirmacao e executada.

## Preparacao

1. Inicie o Android Emulator e confirme o dispositivo com `adb devices` (`emulator-5554`).
2. Inicie o Appium: `appium --address 127.0.0.1 --port 4723`.
3. Ative o ambiente: `.\.venv\Scripts\Activate.ps1`.
4. Instale dependencias quando necessario: `pip install -r requirements.txt`.

## Diagnostico

Para salvar screenshot, XML, textos visiveis e elementos clicaveis da tela atual:

```powershell
python -m playtomic.scripts.inspect_screen --label current_screen
```

Os artefatos ficam em `playtomic/data/diagnostics/` e nao entram no Git.

## Coleta de coaching

```powershell
python -m playtomic.scripts.collect_coaching
python -m playtomic.scripts.collect_coaching --weeks 4
python -m playtomic.scripts.collect_coaching --weeks 6 --private-only
```

O comando grava em `playtomic/data/playtomic.sqlite` e exporta JSON e CSV em `playtomic/data/exports/`. A tabela `coaching` contem o ultimo estado de cada oferta e `coaching_history` recebe uma nova observacao quando preco, moeda, vagas ou disponibilidade mudam. O coletor percorre a lista ate ela se estabilizar.

Consulta rapida no SQLite:

```powershell
sqlite3 playtomic/data/playtomic.sqlite "SELECT date, start_time, venue, coach, price, currency FROM coaching ORDER BY date, start_time;"
```

O app atualmente mostra `We can't determine your location` no emulator. Configure uma localizacao London no Emulator ou pelo seletor de localizacao do Playtomic para que a lista reflita Londres; o coletor armazena apenas os dados que a UI exibe.

No build atual do app observado, o detalhe de uma aula privada mostra sete dias, sem controle acessivel para avancar semanas. O argumento `--weeks` fica registrado no comando para o proximo incremento, mas a coleta atual se limita a ofertas e datas que a UI efetivamente mostrar. Execute `inspect_screen` depois de configurar Londres para descobrir o controle de periodo antes de habilitar varredura de 3 a 6 semanas.