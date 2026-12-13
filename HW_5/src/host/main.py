import argparse
import logging
import tomllib
from pathlib import Path
from core.loader import load_modules


def main():
    parser = argparse.ArgumentParser(description='Модульная банковская система')
    parser.add_argument('--config', default='config.toml')
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s', handlers=[logging.FileHandler('bank.log', encoding='utf-8'), logging.StreamHandler()])
    try:
        with Path(args.config).open('rb') as f:
            ctx = load_modules(tomllib.load(f))
    except (ValueError, OSError) as exc:
        parser.exit(1, f'Ошибка запуска: {exc}\n')
    print('Банковская система. help — команды, exit — выход.')
    try:
        while True:
            try:
                line = input('bank> ').strip()
                if line in ('exit', 'quit'):
                    break
                result = ctx.cli.execute(line)
                if result is not None:
                    print(result)
            except (ValueError, OSError) as exc:
                print(f'Ошибка: {exc}')
            except (EOFError, KeyboardInterrupt):
                print('\nВыход')
                break
    finally:
        ctx.repo.close()

if __name__ == '__main__':
    main()
