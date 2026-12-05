# Dependencias

## Politica de pins
- `requirements.txt`: dependencias diretas, com faixas (major pinada onde a API importa).
- `constraints.txt`: versoes exatas de TODAS as dependencias (diretas e transitivas) instaladas no venv de referencia. Gera builds reproduziveis.
- Instalacao: `pip install -r requirements.txt -c constraints.txt` (CI e agendador).
- GitHub Actions pinadas por SHA do commit, com a versao em comentario.

## Pins fixos
- `moviepy==1.0.3`: a 2.x removeu `moviepy.editor` e renomeou metodos. O projeto inteiro usa a API 1.x.
- `Pillow` (teto aberto): moviepy 1.0.3 usa `Image.ANTIALIAS`, removido no Pillow 10. Um shim em `bot_main.py` resolve. Nao fixar numa versao antiga.

## Como atualizar
1. Em um venv limpo: `pip install -r requirements.txt`.
2. Regerar `constraints.txt` com o fecho das dependencias de `requirements.txt` (`pip freeze` filtrado, sem ferramentas de dev como pip-audit).
3. Rodar `python -m unittest discover -s tests` e `pip-audit` (abaixo).
4. O Dependabot abre PRs semanais (pip e github-actions). Para actions, mantenha o pin por SHA e atualize o comentario de versao.

## Auditoria
- `pip-audit -r constraints.txt --no-deps --disable-pip` (o pip-audit nao aceita `-c`; como o constraints pina tudo, `--no-deps` cobre o fecho).
- O passo roda no `ci.yml` e falha em vulnerabilidade com correcao disponivel (pip-audit sem `--ignore-vuln`).
