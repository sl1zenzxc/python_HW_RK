# ДЗ 7. Основы тестирования Python

Модуль `text_utils.py` из задания дополнен функцией `capitalize_words` (сохраняет пробельные символы, остальные буквы слова приводит к нижнему регистру). Тесты: unittest, параметризация pytest, общая фикстура `long_text`, mock времени и HTTP-ответов. Реальная сеть не используется.

## Запуск (PowerShell)

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_unittest.py -v
.\.venv\Scripts\python.exe -m pytest -v --cov=text_utils --cov-report=term-missing --cov-fail-under=90
```

## TDD

В `tdd/` сохранены три версии исходника и реальные журналы их проверки: Red — 5 тестов падают (функция отсутствует), Green — 5 проходят после добавления реализации, Refactor — 5 проходят после упрощения через регулярное выражение.

Для скриншотов можно повторить этапы в отдельной временной папке, не изменяя итоговый `text_utils.py`:

```powershell
$demo = Join-Path $env:TEMP ('hw7-tdd-' + [guid]::NewGuid())
New-Item -ItemType Directory $demo | Out-Null
Copy-Item tests $demo -Recurse
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
foreach ($stage in 'red','green','refactor') {
    Copy-Item "tdd/$stage.py.txt" "$demo/text_utils.py" -Force
    Push-Location $demo
    Write-Host "TDD: $stage"
    & $python -B -m pytest -q tests/test_pytest.py -k capitalize_words
    Pop-Location
    Read-Host 'Сделай скриншот и нажми Enter'
}
```

Предварительный запуск: 5 unittest-тестов, 30 тестов суммарно через pytest, покрытие строк 100% (28 из 28). Журналы `unittest-results.txt` и `coverage-report.txt` получены в среде разработки; на своём ПК можно повторить проверку.

Для подтверждения этапов также приложена отдельная воспроизводимая Git-история `tdd/tdd-history.bundle` и её вывод `tdd/git-history.txt`. Это история демонстрационного повторного выполнения трёх этапов в отдельном репозитории; тесты реально запускались между изменениями. Просмотр истории:

```powershell
git clone tdd/tdd-history.bundle ..\HW7_TDD_demo
git -C ..\HW7_TDD_demo log --reverse --oneline
```
